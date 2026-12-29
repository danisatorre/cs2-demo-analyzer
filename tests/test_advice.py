from dataclasses import replace

import polars as pl
import pytest
from builders import ROUND_TICKS, TEAM_CT, blind, hit, kill, make_match, side_of, throw

from cs2da.metrics import advice
from cs2da.parser import model

METRE = 1 / model.UNITS_TO_METERS


def at(places, *, tick=100, round=1):
    """Posiciones de los jugadores, en metros sobre el eje x."""
    rows = [
        {"round": round, "tick": round * ROUND_TICKS + tick, "player_id": p, "side": side_of(p), "health": 100}
        | {"x": x * METRE, "y": 0, "z": 0}
        for p, x in places.items()
    ]
    return pl.DataFrame(rows, schema={k: model.POSITIONS[k] for k in rows[0]} if rows else model.POSITIONS)


def die(tick, attacker, victim, metres=0.0, **extra):
    return kill(tick, attacker, victim, **extra), {"victim_x": metres * METRE, "victim_y": 0.0, "victim_z": 0.0}


def match_with(deaths=(), **data):
    match = make_match(kills=[k for k, _ in deaths], **data)
    if deaths:
        places = pl.DataFrame([p for _, p in deaths], schema={f"victim_{a}": pl.Float32 for a in "xyz"})
        match = replace(match, kills=match.kills.with_columns(places))
    return match


def count(match, rule, player, positions=None, detail=None):
    """(fallos, ocasiones, rondas con fallo) de un jugador en una regla."""
    empty = pl.DataFrame(schema=model.POSITIONS)
    found = advice.signals(match, empty if positions is None else positions)
    rows = found.filter(pl.col("rule") == rule, pl.col("player_id") == player)
    if detail:
        rows = rows.filter(detail=detail)
    return rows["cases"].sum(), rows["chances"].sum(), rows.filter(pl.col("cases") > 0)["round"].sort().to_list()


def test_opening_deaths_and_rounds_without_damage():
    deaths = [die(10, "c1", "t1"), die(20, "c1", "t2"), die(10, "t2", "c1", round=2)]
    match = match_with(deaths, winners=("CT", "T"), damages=[hit(5, "t1", "c1", 30, round=2)])
    assert count(match, "opening_death", "t1") == (1, 2, [1])
    assert count(match, "opening_death", "t2") == (0, 2, [])
    assert count(match, "no_damage", "t1") == (1, 2, [1])


def test_alone_measures_the_nearest_living_mate():
    match = match_with([die(100, "c1", "t1", 0.0)])
    assert count(match, "alone", "t1", at({"t2": 50, "t3": 25})) == (1, 1, [1])
    assert count(match, "alone", "t1", at({"t2": 50, "t3": 19})) == (0, 1, [])
    # Un rival al lado no acompaña, y sin compañeros vivos no hay ocasión.
    assert count(match, "alone", "t1", at({"c2": 1, "t2": 30})) == (1, 1, [1])
    assert count(match, "alone", "t1", at({"c2": 1})) == (0, 0, [])
    # Una posición antigua es de alguien que ya no está.
    assert count(match, "alone", "t1", at({"t2": 5}, tick=50)) == (0, 0, [])


def test_mate_nearby_without_revenge():
    near = at({"t2": 10, "t3": 40})
    alone = match_with([die(100, "c1", "t1")])
    assert count(alone, "no_trade", "t2", near) == (1, 1, [1])
    assert count(alone, "no_trade", "t3", near) == (0, 0, [])
    avenged = match_with([die(100, "c1", "t1"), die(200, "t4", "c1")])
    assert count(avenged, "no_trade", "t2", near) == (0, 1, [])


def test_blind_deaths_only_while_the_flash_lasts():
    flashes = [blind("c1", "t1", 1.0), blind("c1", "t2", 1.0)]  # en el tick 100, a 64 por segundo
    match = match_with([die(150, "c1", "t1"), die(170, "c1", "t2")], blinds=flashes)
    assert count(match, "blind", "t1") == (1, 1, [1])
    assert count(match, "blind", "t2") == (0, 1, [])


def test_snipers_and_distance():
    deaths = [die(1, "c1", "t1", weapon="awp", distance=35.0), die(2, "t1", "c2", round=2, distance=35.0)]
    match = match_with(deaths, winners=("T", "T"))
    assert count(match, "snipers", "t1") == (1, 1, [1])
    assert count(match, "distance", "t1", detail="30+ m") == (1, 2, [1])


def test_same_spot_needs_a_repeated_place():
    deaths = [die(1, "c1", "t1", x, round=n) for n, x in enumerate((0, 100, 3, 200), 1)]
    match = match_with(deaths, winners=("CT",) * 4)
    assert count(match, "same_spot", "t1") == (2, 4, [1, 3])
    assert count(match_with(deaths[:2], winners=("CT",) * 2), "same_spot", "t1") == (0, 2, [])


def test_flashes_by_who_they_blind():
    match = match_with(
        winners=("T", "T", "T"),
        throws=[throw("t1", "flash"), throw("t1", "flash"), throw("t1", "flash", round=2), throw("t1", "he", round=3)],
        # La primera ciega a dos rivales y cuenta una vez. Cegarse a uno mismo o muy poco no cuenta.
        blinds=[
            blind("t1", "c1", 2.0), blind("t1", "c2", 2.0),
            blind("t1", "t2", 1.5, round=2), blind("t1", "t1", 3.0), blind("t1", "t3", 0.5),
        ],
    )  # fmt: skip
    assert count(match, "wasted_flash", "t1") == (2, 3, [1, 2])
    assert count(match, "mate_flash", "t1") == (1, 3, [2])
    assert count(match, "wasted_flash", "t2") == (0, 0, [])


def test_buying_less_than_the_team():
    def worth(value, money):
        match = match_with(throws=[throw("t2", "smoke")])
        own = pl.col("player_id") == "t1"
        return replace(
            match,
            round_players=match.round_players.with_columns(
                pl.when(own).then(value).otherwise("equipment_value").cast(pl.Int32).alias("equipment_value"),
                pl.when(own).then(money).otherwise("money").cast(pl.Int32).alias("money"),
            ),
        )

    assert count(worth(1000, 5000), "underbuy", "t1") == (1, 1, [1])
    assert count(worth(1000, 500), "underbuy", "t1") == (0, 1, [])  # no le llegaba
    assert count(worth(4000, 0), "underbuy", "t1") == (0, 1, [])
    assert count(worth(4000, 0), "no_utility", "t1") == (1, 1, [1])
    assert count(worth(4000, 0), "no_utility", "t2") == (0, 1, [])
    assert count(worth(1000, 0), "no_utility", "t1") == (0, 0, [])  # sin compra completa no hay ocasión


def tally(rule="x", *, cases, chances, expected, detail=None):
    row = {"rule": rule, "detail": detail, "chances": chances, "cases": cases, "rounds": list(range(cases))}
    row |= {"mates_chances": 40, "mates_cases": 10, "expected": float(expected)}
    return pl.DataFrame([row], schema_overrides={"detail": pl.String})


def test_points_are_ordered_and_flagged():
    clear = tally("claro", cases=8, chances=20, expected=4)
    few = tally("pocos", cases=6, chances=6, expected=1)
    weak = tally("leve", cases=4, chances=20, expected=3)
    better = tally("mejor", cases=2, chances=20, expected=5)
    points = advice.advise([pl.concat([weak, better, clear, few])])
    assert [(p["rule"], p["clear"], p["small"]) for p in points] == [
        ("pocos", True, True), ("claro", True, False), ("leve", False, False),
    ]  # fmt: skip
    assert (points[1]["rate"], points[1]["mates_rate"], points[1]["rounds"]) == (40, 20, list(range(8)))


@pytest.mark.parametrize(("clear", "weak", "shown"), [(7, 0, 5), (4, 3, 4), (1, 5, 3), (0, 1, 1), (0, 0, 0)])
def test_between_three_and_five_points_if_there_are_data(clear, weak, shown):
    rows = [tally(f"c{i}", cases=10, chances=20, expected=2) for i in range(clear)]
    rows += [tally(f"w{i}", cases=4, chances=20, expected=3) for i in range(weak)]
    rows.append(tally("mejor", cases=0, chances=20, expected=5))
    assert len(advice.advise([pl.concat(rows)])) == shown


def test_only_the_worst_distance_is_shown():
    rows = [tally("distance", detail=d, cases=c, chances=10, expected=3) for d, c in (("a", 6), ("b", 8))]
    assert [p["detail"] for p in advice.advise([pl.concat(rows)])] == ["b"]


def test_several_matches_add_up_and_demand_more():
    once = tally(cases=5, chances=20, expected=3.2)
    assert advice.advise([once])[0]["clear"] is False
    many = [tally(cases=5, chances=10, expected=3), tally(cases=1, chances=10, expected=3)]
    point = advice.advise([*many, *many[:1]])[0]
    assert (point["cases"], point["chances"], point["matches"], point["matches_worse"]) == (11, 30, 3, 2)
    assert point["clear"] is False  # 2 de más en 3 partidas entra en lo normal
    assert "rounds" not in point
    assert advice.advise([]) == []


def test_reference_are_the_mates_of_that_match():
    match = match_with(winners=("T",), damages=[hit(1, "t2", "c1", 50), hit(1, "t3", "c1", 50)])
    found = advice.signals(match, pl.DataFrame(schema=model.POSITIONS))
    row = advice.tally(match, found, "t1").filter(rule="no_damage").row(0, named=True)
    assert (row["cases"], row["mates_cases"], row["mates_chances"], row["expected"]) == (1, 2, 4, 0.5)


def test_someone_without_mates_has_no_reference():
    match = match_with(rosters={1: ("t1", *TEAM_CT)})
    found = advice.signals(match, pl.DataFrame(schema=model.POSITIONS))
    assert advice.advise([advice.tally(match, found, "t1")]) == []
