"""Contraste con demos reales: contadores del juego y marcador leído con otro parser."""

from functools import lru_cache
from pathlib import Path

import polars as pl
import pytest

from cs2da import maps
from cs2da.cli import compare
from cs2da.metrics import advice, duels, player_rounds, summarize, suspicion, utility
from cs2da.parser import DamagedDemoError, parse_demo
from cs2da.parser.reader import file_hash, read_game_counters
from cs2da.paths import DataPaths

DEMOS = sorted((Path(__file__).parent.parent / "demos").glob("*.dem"))
pytestmark = [pytest.mark.demo, pytest.mark.skipif(not DEMOS, reason="no hay demos en ./demos")]
# Un grupo por demo: cada proceso de pytest-xdist lee la suya una sola vez.
each_demo = pytest.mark.parametrize(
    "path", [pytest.param(p, id=p.stem[-20:], marks=pytest.mark.xdist_group(p.stem)) for p in DEMOS]
)
parsed = lru_cache(maxsize=1)(parse_demo)


@each_demo
def test_scoreboard_matches_the_game(path):
    difference = compare(parsed(path), read_game_counters(path))
    assert difference.height == parsed(path).round_players["player_id"].n_unique()
    for exact in ("kills", "assists", "headshots"):
        assert difference[exact].to_list() == [0] * difference.height, exact
    # El juego cuenta como muerte desconectarse en el tiempo de compra; nosotros no.
    assert difference["deaths"].is_in([0, -1]).all()
    assert difference["deaths"].sum() >= -1
    # El juego suma decimales y la demo registra enteros: nunca damos de más y falta muy poco.
    # De quien abandona no hay contador de daño fiable y se queda fuera.
    rounds = parsed(path).rounds.height
    assert difference["damage"].count() >= 6
    assert difference["damage"].is_between(-2 * rounds, 0).all()


@each_demo
def test_final_score_matches_an_independent_parser(path):
    demoparser2 = pytest.importorskip("demoparser2")
    match = parsed(path)
    end = match.rounds["end_tick"].max()
    ticks = demoparser2.DemoParser(str(path)).parse_ticks(["team_num", "team_rounds_total"], ticks=[end + 60])
    # Quien ha abandonado la partida ya no tiene equipo.
    present = ticks.dropna(subset=["team_num"])
    official = {int(row.team_num): int(row.team_rounds_total) for row in present.itertuples()}
    last = match.rounds.sort("round").row(-1, named=True)
    ct, t = last["ct_team"], "B" if last["ct_team"] == "A" else "A"
    assert (match.score[ct], match.score[t]) == (official[3], official[2])


@each_demo
def test_totals_are_consistent(path):
    match = parsed(path)
    rounds = player_rounds(match)
    totals = summarize(rounds)
    sides = (
        summarize(rounds, by=("player_id", "side")).group_by("player_id").agg(pl.col("kills", "deaths", "damage").sum())
    )
    both = totals.join(sides, on="player_id", suffix="_sides")
    for column in ("kills", "deaths", "damage"):
        assert (both[column] == both[f"{column}_sides"]).all()
    assert rounds.group_by("round").agg(pl.col("opening_kill").sum())["opening_kill"].max() == 1
    assert match.throws.height == utility(match).select(pl.selectors.ends_with("_thrown")).sum_horizontal().sum()
    for player in totals["player_id"]:
        assert duels(match, player)["won"].sum() == totals.filter(pl.col("player_id") == player)["kills"][0]


@each_demo
def test_every_throw_has_its_path_and_effect(path):
    match = parsed(path)
    flights = match.trajectories.group_by("grenade").agg(pl.col("type", "player_id", "round").n_unique())
    assert flights.select(pl.exclude("grenade")).max().row(0) == (1, 1, 1)
    first = match.trajectories.unique("grenade")
    by_type = ["type", "player_id"]
    thrown = match.throws.group_by(by_type).len().sort(by_type)
    assert first.group_by(by_type).len().sort(by_type).equals(thrown.select(*by_type, "len"))
    effects = match.effects
    assert (effects["end_tick"] >= effects["tick"]).all()
    for kind in ("he", "flash", "smoke"):
        missing = thrown.filter(type=kind)["len"].sum() - effects.filter(type=kind).height
        # Un humo que sale del mapa cae sin fin y no llega a estallar.
        lost = match.trajectories.filter((pl.col("type") == kind) & (pl.col("z") < -2000))["grenade"].n_unique()
        assert missing == (lost if kind == "smoke" else 0), kind
    # Un molotov puede apagarse en el aire o dentro de un humo sin llegar a arder.
    assert effects.filter(type="molotov").height <= thrown.filter(type="molotov")["len"].sum()


@each_demo
def test_advice_agrees_with_the_other_metrics(path):
    match = parsed(path)
    found = advice.signals(match, match.positions)
    assert (found["cases"] <= found["chances"]).all()
    totals = summarize(player_rounds(match))
    thrown = utility(match)
    for player in totals["player_id"]:
        own = found.filter(player_id=player).group_by("rule").agg(pl.col("chances", "cases").sum())
        count = {rule: (cases, chances) for rule, chances, cases in own.iter_rows()}
        row = totals.row(by_predicate=pl.col("player_id") == player, named=True)
        assert count["opening_death"] == (row["opening_deaths"], row["rounds"])
        lost = duels(match, player).filter(pl.col("distance_m").is_not_null())
        assert count.get("distance", (0, 0)) == ((~lost["won"]).sum(), lost.height)
        flashes = thrown.row(by_predicate=pl.col("player_id") == player, named=True)["flash_thrown"]
        assert count.get("wasted_flash", (0, 0))[1] == flashes
        points = advice.advise([advice.tally(match, found, player)])
        assert len(points) <= 5
        for point in points:
            assert 0 < len(point["rounds"]) <= point["cases"]


@each_demo
def test_hostages_appear_only_in_hostage_maps(path):
    match = parsed(path)
    hostages = match.bomb.filter(pl.col("event").str.starts_with("hostage_"))
    if not match.info.map_name.startswith("cs_"):
        assert hostages.is_empty()
        return
    assert match.bomb.height == hostages.height
    sides = hostages.join(match.round_players, on=["round", "player_id"], how="left")["side"]
    assert set(sides) <= {"CT"}
    won = set(match.rounds.filter(reason="hostages_rescued")["round"])
    assert won <= set(hostages.filter(event="hostage_rescue")["round"])


@each_demo
def test_original_is_untouched_and_positions_are_sampled(path):
    match = parsed(path)
    assert file_hash(path) == match.info.sha256
    per_second = match.positions.unique("tick")["tick"].diff().drop_nulls().min()
    assert match.info.tick_rate / per_second == 8
    assert match.positions["player_id"].null_count() == 0


@each_demo
def test_aim_is_recorded_up_to_each_first_shot(path):
    match = parsed(path)
    aim = match.aim
    assert aim["encounter"].n_unique() > 50
    assert (aim["tick"] <= aim["shot_tick"]).all()
    assert aim.filter(pl.col("tick") == pl.col("shot_tick"))["encounter"].n_unique() == aim["encounter"].n_unique()
    # Al disparar, la mira está cerca del rival al que acaba acertando.
    last = suspicion._with_miss(aim.filter(pl.col("tick") == pl.col("shot_tick")).with_columns(suspicion._eyes()))
    assert last["miss"].median() < 3


@each_demo
def test_ordinary_players_are_not_accused(path):
    """Usa la geometría si la aplicación ya la tiene descargada."""
    match = parsed(path)
    mesh = maps.find_mesh(DataPaths.default(), match.info.map_name)
    players = suspicion.analyse(match, match.positions, match.aim, maps.load_sight(mesh) if mesh else None)
    assert len(players) == match.round_players["player_id"].n_unique()
    assert max(p["score"] or 0 for p in players) < 20
    if mesh:
        assert all(200 < p["reaction"]["ms"] < 1500 for p in players if p["reaction"] and p["reaction"]["level"])


@pytest.mark.xdist_group("damaged")
def test_truncated_demo_is_reported(tmp_path):
    path = tmp_path / "cortada.dem"
    with DEMOS[0].open("rb") as source:
        path.write_bytes(source.read(20_000_000))
    with pytest.raises(DamagedDemoError, match="dañada, incompleta"):
        parse_demo(path)
