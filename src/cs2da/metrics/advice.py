"""Consejos: en qué falla un jugador más que sus propios compañeros de esa partida.

Cada regla cuenta ocasiones (``chances``) y fallos (``cases``) por ronda para los diez jugadores.
La referencia es la proporción de fallos de los compañeros, y los puntos se ordenan por los fallos
de más respecto a ella. Las reglas y sus umbrales están explicados en docs/metricas.md.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import polars as pl

from ..parser.model import UNITS_TO_METERS, ParsedMatch
from .combat import TRADE_SECONDS, find_trades, player_rounds
from .duels import duels

MAX_POINTS = 5
MIN_POINTS = 3  # si hay menos claros, se completa con los de menor diferencia
MIN_CASES = 3
MIN_CHANCES = 5
MIN_EXCESS = 1.5  # fallos de más para considerarlo claro
MIN_GAP = 0.10  # diferencia mínima de proporción para considerarlo claro
SMALL_SAMPLE = 10  # con menos ocasiones se avisa

ALONE_METERS = 20.0
HELP_METERS = 15.0
SPOT_METERS = 6.0
MATE_BLIND_SECONDS = 1.0
FULL_BUY = 3700  # fusil, chaleco y casco
SNIPERS = ("awp", "ssg08", "g3sg1", "scar20")

SIGNALS = {
    "rule": pl.String,
    "detail": pl.String,  # tramo de distancia; null en las demás reglas
    "player_id": pl.String,
    "round": pl.Int32,
    "chances": pl.Int32,
    "cases": pl.Int32,
}


@dataclass(frozen=True)
class _Context:
    match: ParsedMatch
    rounds: pl.DataFrame  # player_rounds
    deaths: pl.DataFrame  # muertes a manos de un rival, con ``traded``
    near: pl.DataFrame  # compañeros vivos en cada muerte y a qué distancia


def signals(match: ParsedMatch, positions: pl.DataFrame) -> pl.DataFrame:
    """Ocasiones y fallos de cada jugador, regla y ronda. ``positions`` son todas las de la partida."""
    deaths = _deaths(match)
    context = _Context(match, player_rounds(match), deaths, _near(match, deaths, positions))
    frames = []
    for rule, count in RULES.items():
        frame = count(context)
        if "detail" not in frame.columns:
            frame = frame.with_columns(detail=pl.lit(None, pl.String))
        frames.append(
            frame.with_columns(rule=pl.lit(rule)).select(pl.col(name).cast(dtype) for name, dtype in SIGNALS.items())
        )
    return pl.concat(frames).filter(pl.col("chances") > 0)


def tally(match: ParsedMatch, found: pl.DataFrame, player_id: str) -> pl.DataFrame:
    """Lo que hizo el jugador en cada regla, y cuántos fallos tendría con la proporción de sus compañeros."""
    team = dict(match.round_players.select("player_id", "team").iter_rows())
    mates = [p for p, t in team.items() if t == team[player_id] and p != player_id]
    keys = ["rule", "detail"]
    own = (
        found.filter(player_id=player_id)
        .group_by(keys)
        .agg(pl.col("chances", "cases").sum(), rounds=pl.col("round").filter(pl.col("cases") > 0).unique().sort())
    )
    reference = (
        found.filter(pl.col("player_id").is_in(mates))
        .group_by(keys)
        .agg(mates_chances=pl.col("chances").sum(), mates_cases=pl.col("cases").sum())
    )
    # Sin compañeros con quienes comparar no hay referencia, y la regla no se aplica.
    return own.join(reference, on=keys, nulls_equal=True).with_columns(
        expected=pl.col("mates_cases") / pl.col("mates_chances") * pl.col("chances")
    )


def advise(tallies: Sequence[pl.DataFrame]) -> list[dict]:
    """De 3 a 5 puntos de mejora de una o varias partidas, del más al menos importante.

    ``clear`` indica que la diferencia es clara; ``small``, que hay pocas ocasiones. Pueden salir
    menos de 3 si los datos no dan para más.
    """
    if not tallies:
        return []
    worse = pl.col("cases") > pl.col("expected")
    total = (
        pl.concat(tallies)
        .group_by("rule", "detail")
        .agg(
            pl.col("chances", "cases", "expected", "mates_chances", "mates_cases").sum(),
            rounds=pl.col("rounds").first(),
            matches=pl.len(),
            matches_worse=worse.sum(),
        )
    )
    # Con más partidas, el azar acumula más fallos de más: el mínimo crece con la raíz.
    enough = MIN_EXCESS * math.sqrt(len(tallies))
    excess = pl.col("cases") - pl.col("expected")
    points = (
        total.with_columns(
            excess=excess,
            rate=pl.col("cases") / pl.col("chances") * 100,
            mates_rate=pl.col("expected") / pl.col("chances") * 100,
            small=pl.col("chances") < SMALL_SAMPLE,
            clear=(excess >= enough)
            & (excess / pl.col("chances") >= MIN_GAP)
            & (pl.col("cases") >= MIN_CASES)
            & (pl.col("chances") >= MIN_CHANCES),
        )
        .filter((pl.col("excess") > 0) & (pl.col("cases") >= 2))
        .sort(["clear", "excess", "rule"], descending=[True, True, False])
        # De los tramos de distancia interesa solo el peor.
        .unique("rule", keep="first", maintain_order=True)
    )
    shown = min(MAX_POINTS, max(MIN_POINTS, points["clear"].sum()))
    points = points.head(shown)
    return (points if len(tallies) == 1 else points.drop("rounds")).to_dicts()


def _deaths(match: ParsedMatch) -> pl.DataFrame:
    window = TRADE_SECONDS * match.info.tick_rate
    traded: list[bool] = []
    kills = match.kills.sort("round", "tick", maintain_order=True)
    for group in kills.partition_by("round", maintain_order=True):
        rows = group.to_dicts()
        _, avenged = find_trades(rows, window)
        traded += [i in avenged for i in range(len(rows))]
    kills = kills.with_columns(traded=pl.Series(traded, dtype=pl.Boolean)).with_row_index("death")
    return kills.filter(pl.col("attacker_side") != pl.col("victim_side"))


def _near(match: ParsedMatch, deaths: pl.DataFrame, positions: pl.DataFrame) -> pl.DataFrame:
    """Para cada muerte, los compañeros vivos y su distancia en metros."""
    alive = positions.filter(pl.col("health") > 0).select("tick", "round", "side", "player_id", "x", "y", "z")
    people = match.round_players.select("round", "player_id", victim_side="side")
    squares = [(pl.col(a) - pl.col(f"victim_{a}")).cast(pl.Float64) ** 2 for a in "xyz"]
    return (
        deaths.join(people, on=["round", "victim_side"])
        .filter(pl.col("player_id") != pl.col("victim_id"))
        .sort("tick")
        .join_asof(
            alive.sort("tick").drop("side"),
            on="tick",
            by=["round", "player_id"],
            tolerance=round(match.info.tick_rate / 4),
            check_sortedness=False,
        )
        .filter(pl.col("x").is_not_null())
        .select(
            "death", "round", "victim_id", "player_id", "traded",
            meters=(squares[0] + squares[1] + squares[2]).sqrt() * UNITS_TO_METERS,
        )
    )  # fmt: skip


def _count(frame: pl.DataFrame, case: pl.Expr, player: str = "player_id") -> pl.DataFrame:
    """Cada fila es una ocasión, y un fallo si cumple ``case``."""
    return frame.group_by(pl.col(player).alias("player_id"), "round").agg(chances=pl.len(), cases=case.sum())


def _opening(c: _Context) -> pl.DataFrame:
    return _count(c.rounds, pl.col("opening_death"))


def _no_damage(c: _Context) -> pl.DataFrame:
    return _count(c.rounds, pl.col("damage") == 0)


def _alone(c: _Context) -> pl.DataFrame:
    nearest = c.near.group_by("death", "round", "victim_id").agg(pl.col("meters").min())
    return _count(nearest, pl.col("meters") > ALONE_METERS, "victim_id")


def _no_trade(c: _Context) -> pl.DataFrame:
    return _count(c.near.filter(pl.col("meters") <= HELP_METERS), ~pl.col("traded"))


def _blind(c: _Context) -> pl.DataFrame:
    blinds = c.match.blinds.select(
        "round", "victim_id", start="tick", until=pl.col("tick") + pl.col("duration") * c.match.info.tick_rate
    )
    blinded = (
        c.deaths.join(blinds, on=["round", "victim_id"])
        .filter(pl.col("tick").is_between("start", "until"))
        .select("death")
        .unique()
        .with_columns(blinded=pl.lit(True))
    )
    return _count(c.deaths.join(blinded, on="death", how="left"), pl.col("blinded").fill_null(False), "victim_id")


def _snipers(c: _Context) -> pl.DataFrame:
    return _count(c.deaths, pl.col("weapon").is_in(SNIPERS), "victim_id")


def _same_spot(c: _Context) -> pl.DataFrame:
    """Fallo: morir en la zona donde más ha muerto ese jugador con ese bando."""
    rows = []
    placed = c.deaths.drop_nulls(["victim_x", "victim_y", "victim_z"])
    for (player, _), group in placed.group_by("victim_id", "victim_side"):
        points = group.select("victim_x", "victim_y", "victim_z").rows()
        reach = (SPOT_METERS / UNITS_TO_METERS) ** 2
        around = [
            {j for j, q in enumerate(points) if sum((a - b) ** 2 for a, b in zip(p, q, strict=True)) <= reach}
            for p in points
        ]
        biggest = max(around, key=len)
        for i, number in enumerate(group["round"]):
            rows.append(
                {"player_id": player, "round": number, "chances": 1, "cases": int(len(biggest) > 1 and i in biggest)}
            )
    return pl.DataFrame(rows, schema={k: SIGNALS[k] for k in ("player_id", "round", "chances", "cases")})


def _distance(c: _Context) -> pl.DataFrame:
    frames = [
        duels(c.match, player).with_columns(player_id=pl.lit(player))
        for player in c.match.round_players["player_id"].unique()
    ]
    return (
        pl.concat(frames)
        .filter(pl.col("band").is_not_null())
        .group_by("player_id", "round", detail="band")
        .agg(chances=pl.len(), cases=(~pl.col("won")).sum())
    )


def _flashes(c: _Context, blinded: pl.DataFrame, *, wasted: bool) -> pl.DataFrame:
    """Flashes lanzadas en cada ronda y cuántas cegaron, o no, a quien dice ``blinded``."""
    keys = ["round", "player_id"]
    thrown = c.match.throws.filter(type="flash").group_by(keys).agg(chances=pl.len())
    hits = blinded.group_by("round", player_id="attacker_id").agg(hits=pl.col("tick").n_unique())
    hit = pl.min_horizontal("chances", pl.col("hits").fill_null(0)).cast(pl.Int32)
    return thrown.join(hits, on=keys, how="left").with_columns(
        cases=(pl.col("chances").cast(pl.Int32) - hit) if wasted else hit
    )


def _wasted_flash(c: _Context) -> pl.DataFrame:
    enemies = c.match.blinds.filter(pl.col("attacker_side") != pl.col("victim_side"))
    return _flashes(c, enemies, wasted=True)


def _mate_flash(c: _Context) -> pl.DataFrame:
    mates = c.match.blinds.filter(
        (pl.col("attacker_side") == pl.col("victim_side"))
        & (pl.col("attacker_id") != pl.col("victim_id"))
        & (pl.col("duration") >= MATE_BLIND_SECONDS)
    )
    return _flashes(c, mates, wasted=False)


def _no_utility(c: _Context) -> pl.DataFrame:
    keys = ["round", "player_id"]
    used = c.match.throws.select(keys).unique().with_columns(used=pl.lit(True))
    bought = c.match.round_players.filter(pl.col("equipment_value") >= FULL_BUY)
    return _count(bought.join(used, on=keys, how="left"), pl.col("used").is_null())


def _underbuy(c: _Context) -> pl.DataFrame:
    """Ocasión: los compañeros llevan compra completa. Fallo: no llevarla teniendo dinero para ello."""
    value = c.match.round_players.filter(pl.col("equipment_value").is_not_null())
    mates = (
        value.join(value.select("round", "team", mate="player_id", worth="equipment_value"), on=["round", "team"])
        .filter(pl.col("player_id") != pl.col("mate"))
        .group_by("round", "player_id", "equipment_value", "money")
        .agg(pl.col("worth").median())
        .filter(pl.col("worth") >= FULL_BUY)
    )
    own = pl.col("equipment_value")
    return _count(mates, (own < FULL_BUY) & (own + pl.col("money") >= FULL_BUY))


RULES: dict[str, Callable[[_Context], pl.DataFrame]] = {
    "opening_death": _opening,
    "no_damage": _no_damage,
    "alone": _alone,
    "no_trade": _no_trade,
    "blind": _blind,
    "snipers": _snipers,
    "same_spot": _same_spot,
    "distance": _distance,
    "wasted_flash": _wasted_flash,
    "mate_flash": _mate_flash,
    "no_utility": _no_utility,
    "underbuy": _underbuy,
}
