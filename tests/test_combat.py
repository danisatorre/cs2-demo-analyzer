import polars as pl
import pytest
from builders import END, TEAM_CT, TEAM_T, hit, kill, make_match

from cs2da.metrics import player_rounds, summarize


def row(match, player, round=1):
    return player_rounds(match).row(
        by_predicate=(pl.col("player_id") == player) & (pl.col("round") == round), named=True
    )


def total(match, player, **kwargs):
    return summarize(player_rounds(match), **kwargs).filter(pl.col("player_id") == player).to_dicts()


def test_kills_deaths_and_headshots():
    match = make_match(kills=[kill(100, "t1", "c1", headshot=True), kill(900, "t1", "c2")])
    summary = total(match, "t1")[0]
    assert (summary["kills"], summary["deaths"], summary["headshots"], summary["hs_pct"]) == (2, 0, 1, 50)
    assert row(match, "c1")["deaths"] == 1


def test_no_kills_has_no_headshot_percentage():
    assert total(make_match(), "t1")[0]["hs_pct"] is None


@pytest.mark.parametrize("attacker", ["t2", "t1", None])
def test_teamkill_suicide_and_world_only_count_as_death(attacker):
    match = make_match(kills=[kill(100, attacker, "t1")])
    assert row(match, "t1")["deaths"] == 1
    assert player_rounds(match)["kills"].sum() == 0
    assert not player_rounds(match)["opening_kill"].any()
    assert not player_rounds(match)["opening_death"].any()


def test_assist_needs_the_victim_to_be_an_enemy():
    assert row(make_match(kills=[kill(100, "t1", "c1", assister="t2")]), "t2")["assists"] == 1
    assert row(make_match(kills=[kill(100, "t1", "c1", assister="c2")]), "c2")["assists"] == 0
    # El rival dañó a c1 y lo remató un compañero de c1: el juego da la asistencia.
    assert row(make_match(kills=[kill(100, "c2", "c1", assister="t2")]), "t2")["assists"] == 1


def test_adr_uses_only_enemy_damage_and_rounds_played():
    rosters = {1: TEAM_T + TEAM_CT, 2: TEAM_T[1:] + TEAM_CT}  # t1 se desconecta en la ronda 2
    match = make_match(
        winners=("T", "CT"),
        rosters=rosters,
        damages=[hit(1, "t1", "c1", 80), hit(2, "t1", "t2", 50), hit(3, "t1", "t1", 20), hit(4, None, "c1", 9)],
    )
    summary = total(match, "t1")[0]
    assert (summary["rounds"], summary["damage"], summary["adr"]) == (1, 80, 80)
    assert total(match, "t2")[0]["rounds"] == 2


def test_utility_damage_is_part_of_damage():
    match = make_match(
        damages=[
            hit(1, "t1", "c1", 40, weapon="hegrenade"),
            hit(2, "t1", "c1", 8, weapon="inferno"),
            hit(3, "t1", "c2", 30),
        ]
    )
    assert (row(match, "t1")["damage"], row(match, "t1")["utility_damage"]) == (78, 48)


def test_opening_is_the_first_enemy_kill_of_each_round():
    match = make_match(
        winners=("T", "T"),
        kills=[kill(50, "c1", "c5"), kill(100, "t1", "c1"), kill(200, "c2", "t1"), kill(60, "c3", "t4", round=2)],
    )
    assert row(match, "t1")["opening_kill"] and row(match, "c1")["opening_death"]
    assert not row(match, "c2")["opening_kill"]
    assert row(match, "c3", 2)["opening_kill"] and row(match, "t4", 2)["opening_death"]


@pytest.mark.parametrize(("delay", "expected"), [(320, True), (321, False)])  # 5 s a 64 ticks/s
def test_trade_window(delay, expected):
    match = make_match(kills=[kill(1000, "c1", "t1"), kill(1000 + delay, "t2", "c1")])
    assert row(match, "t1")["traded_death"] is expected
    assert row(match, "t2")["trade_kills"] == int(expected)


def test_one_revenge_trades_several_deaths_but_is_one_trade_kill():
    match = make_match(kills=[kill(10, "c1", "t1"), kill(20, "c1", "t2"), kill(30, "t3", "c1")])
    assert row(match, "t1")["traded_death"] and row(match, "t2")["traded_death"]
    assert row(match, "t3")["trade_kills"] == 1


def test_no_trade_when_the_killer_dies_to_his_own_team_or_another_enemy_dies():
    assert not row(make_match(kills=[kill(10, "c1", "t1"), kill(20, "c2", "c1")]), "t1")["traded_death"]
    assert not row(make_match(kills=[kill(10, "c1", "t1"), kill(20, "t2", "c2")]), "t1")["traded_death"]


def test_teamkill_cannot_be_traded():
    match = make_match(kills=[kill(10, "t2", "t1"), kill(20, "c1", "t2")])
    assert not row(match, "t1")["traded_death"]
    assert row(match, "c1")["trade_kills"] == 0


def test_kast_components():
    match = make_match(
        kills=[
            kill(10, "c1", "t1"),  # t1: vengado
            kill(20, "t2", "c1", assister="t3"),  # t2: kill; t3: asistencia
            kill(2000, "c2", "t2"),
            kill(3000, "c2", "t3"),
            kill(4000, "c2", "t4"),  # t4: nada; t5: sobrevive
        ]
    )
    kast = {p: row(match, p)["kast"] for p in TEAM_T}
    assert kast == {"t1": True, "t2": True, "t3": True, "t4": False, "t5": True}


def test_multikills_are_exact():
    kills = [kill(i, "t1", f"c{i}") for i in range(1, 6)] + [kill(i, "t1", f"c{i}", round=2) for i in (1, 2, 3)]
    summary = total(make_match(winners=("T", "T"), kills=kills), "t1")[0]
    assert (summary["k2"], summary["k3"], summary["k4"], summary["k5"]) == (0, 1, 0, 1)


def leave_alone(player="t1", rivals=5):
    """Mueren los compañeros de `player` y los rivales necesarios."""
    dead_rivals = [kill(10 + i, "t2", c) for i, c in enumerate(TEAM_CT[rivals:])]
    return dead_rivals + [kill(100 + i, "c1", t) for i, t in enumerate(TEAM_T) if t != player]


@pytest.mark.parametrize("rivals", [1, 2, 3, 4, 5])
def test_clutch_counts_rivals_alive_when_left_alone(rivals):
    result = row(make_match(kills=leave_alone(rivals=rivals)), "t1")
    assert (result["clutch_vs"], result["clutch_won"]) == (rivals, True)


def test_clutch_size_does_not_change_and_can_be_lost():
    kills = [*leave_alone(rivals=3), kill(500, "t1", "c1"), kill(600, "c2", "t1")]
    result = row(make_match(winners=("CT",), kills=kills), "t1")
    assert (result["clutch_vs"], result["clutch_won"]) == (3, False)


def test_both_players_clutch_in_a_one_versus_one():
    match = make_match(kills=leave_alone(rivals=1))
    # c1 ya estaba solo contra varios antes de llegar al 1 contra 1.
    assert row(match, "c1")["clutch_vs"] == 5
    assert row(match, "c1")["clutch_won"] is False


def test_no_clutch_without_rivals_or_when_the_round_is_already_decided():
    late = [kill(END, "c1", "t2") if k["victim_id"] == "t2" else k for k in leave_alone()]
    assert row(make_match(kills=late), "t1")["clutch_vs"] is None
    # Los dos últimos caen en el mismo tick: nadie queda solo contra nadie.
    same = [kill(5, "t1", c) for c in TEAM_CT] + [kill(5, "c1", t) for t in TEAM_T[1:]]
    assert row(make_match(kills=same), "t1")["clutch_vs"] is None


def test_starting_the_round_alone_is_not_a_clutch():
    match = make_match(rosters={1: ("t1", *TEAM_CT)}, kills=[kill(10, "t1", "c1")])
    assert row(match, "t1")["clutch_vs"] is None


def test_disconnection_leaves_the_mate_in_a_clutch():
    kills = [k for k in leave_alone(rivals=2) if k["victim_id"] != "t5"] + [kill(900, "t5", "t5", weapon="world")]
    assert row(make_match(kills=kills), "t1")["clutch_vs"] == 2


def test_summary_by_side():
    rosters = {1: TEAM_T + TEAM_CT}
    match = make_match(rosters=rosters, kills=[kill(1, "t1", "c1")])
    assert [r["side"] for r in total(match, "t1", by=("player_id", "side"))] == ["T"]


def test_match_without_events():
    summary = summarize(player_rounds(make_match()))
    assert summary.height == 10
    assert summary["kast"].to_list() == [100.0] * 10
