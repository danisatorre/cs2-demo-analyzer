import polars as pl
from builders import blind, hit, kill, make_match, throw

from cs2da.metrics import duel_record, duels, utility


def test_duels_ignore_assists_teamkills_and_other_players():
    match = make_match(
        kills=[
            kill(1, "t1", "c1", weapon="awp"),
            kill(2, "c1", "t1", round=1, weapon="ak47"),
            kill(3, "t2", "c2", assister="t1"),
            kill(4, "t2", "t1"),
            kill(5, None, "t1"),
            kill(6, "t1", "t1"),
        ]
    )
    rows = duels(match, "t1")
    assert rows.select("rival_id", "won", "weapon", "side").rows() == [
        ("c1", True, "awp", "T"),
        ("c1", False, "ak47", "T"),
    ]
    assert duel_record(rows, "rival_id").rows() == [("c1", 1, 1, 2, 50.0)]


def test_distance_bands_are_closed_on_the_left():
    distances = [0.0, 9.99, 10.0, 20.0, 30.0, 80.0]
    match = make_match(kills=[kill(i, "t1", "c1", distance=d) for i, d in enumerate(distances)])
    assert duels(match, "t1")["band"].cast(pl.String).to_list() == [
        "0-10 m", "0-10 m", "10-20 m", "20-30 m", "30+ m", "30+ m",
    ]  # fmt: skip


def test_no_duels():
    assert duel_record(duels(make_match(), "t1"), "weapon").is_empty()


def test_utility_separates_enemies_mates_and_self():
    match = make_match(
        throws=[throw("t1", "flash"), throw("t1", "flash"), throw("t1", "smoke"), throw("c1", "he")],
        damages=[
            hit(1, "t1", "c1", 40, weapon="hegrenade"),
            hit(2, "t1", "t2", 30, weapon="hegrenade"),
            hit(3, "t1", "c1", 5, weapon="inferno"),
            hit(4, "t1", "c1", 2, weapon="molotov"),
            hit(5, "t1", "c1", 90),
        ],
        blinds=[blind("t1", "c1", 2.0), blind("t1", "c2", 1.5), blind("t1", "t2", 3.0), blind("t1", "t1", 0.5)],
    )
    result = utility(match).row(by_predicate=pl.col("player_id") == "t1", named=True)
    assert (result["flash_thrown"], result["smoke_thrown"], result["he_thrown"]) == (2, 1, 0)
    assert (result["he_damage"], result["fire_damage"]) == (40, 7)
    assert (result["enemies_flashed"], result["enemy_blind_s"]) == (2, 3.5)
    assert (result["mates_flashed"], result["mate_blind_s"]) == (1, 3.0)
    assert (result["self_flashed"], result["self_blind_s"]) == (1, 0.5)


def test_player_without_grenades_has_zeros():
    result = utility(make_match()).row(by_predicate=pl.col("player_id") == "c3", named=True)
    assert all(value == 0 for key, value in result.items() if key != "player_id")


def test_effective_flashes_count_each_grenade_once():
    first, second, team_only = (blind("t1", "c1", 1.0) | {"tick": tick} for tick in (10, 20, 30))
    match = make_match(
        blinds=[first, first | {"victim_id": "c2"}, second, team_only | {"victim_id": "t2", "victim_side": "T"}]
    )
    result = utility(match).row(by_predicate=pl.col("player_id") == "t1", named=True)
    assert (result["effective_flashes"], result["enemies_flashed"], result["mates_flashed"]) == (2, 3, 1)


def test_utility_by_side_adds_up():
    match = make_match(throws=[throw("t1", "flash")], blinds=[blind("t1", "c1", 2.0)])
    rows = utility(match, by=("player_id", "side")).filter(pl.col("player_id") == "t1").to_dicts()
    assert [(r["side"], r["flash_thrown"], r["enemies_flashed"]) for r in rows] == [("T", 1, 1)]
