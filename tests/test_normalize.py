from datetime import UTC, datetime

import polars as pl
import pytest

from cs2da.parser import NotADemoError, parse_demo
from cs2da.parser.normalize import (
    assign_round,
    assign_teams,
    cap_damage,
    clean_rounds,
    estimate_played_at,
    fill_authors,
    fill_sides,
    hostage_events,
    late_purchases,
    player_id_expr,
    player_slots,
    released,
)


def raw_round(number, start, *, winner="terrorist", knife=False, last=False):
    return {
        "round_num": number, "start_tick": start, "freeze_end_tick": start + 100, "end_tick": start + 800,
        "official_end_tick": None if last else start + 1000, "winner_side": winner,
        "reason_name": "ct_win", "is_knife_round": knife,
    }  # fmt: skip


def test_restart_discards_the_rounds_played_before():
    raw = pl.DataFrame([raw_round(1, 0), raw_round(2, 1000), raw_round(1, 2000), raw_round(2, 3000, last=True)])
    rounds = clean_rounds(raw)
    assert rounds["start_tick"].to_list() == [2000, 3000]
    assert rounds["round"].to_list() == [1, 2]


def test_round_backup_replays_only_the_restored_rounds():
    raw = pl.DataFrame([raw_round(1, 0), raw_round(2, 1000), raw_round(3, 2000), raw_round(2, 3000)])
    assert clean_rounds(raw)["start_tick"].to_list() == [0, 3000]


def test_knife_round_is_removed_and_numbers_are_consecutive():
    raw = pl.DataFrame([raw_round(1, 0, knife=True), raw_round(2, 1000), raw_round(3, 2000)])
    rounds = clean_rounds(raw)
    assert rounds.select("round", "start_tick").rows() == [(1, 1000), (2, 2000)]


def test_events_outside_live_play_are_dropped():
    rounds = clean_rounds(pl.DataFrame([raw_round(1, 1000), raw_round(2, 2000, last=True)]))
    ticks = [50, 1050, 1100, 1900, 2000, 2100, 2800, 2801]
    #        calentamiento, compra, inicio, tras el final, compra, inicio, último tick, tras la partida
    result = assign_round(pl.DataFrame({"tick": ticks}), rounds)
    assert result.select("tick", "round").rows() == [(1100, 1), (1900, 1), (2100, 2), (2800, 2)]


def roster(ct, t):
    return {p: "CT" for p in ct} | {p: "T" for p in t}


def test_teams_follow_players_through_halftime_and_overtime():
    a, b = ("a1", "a2", "a3", "a4", "a5"), ("b1", "b2", "b3", "b4", "b5")
    # 12 + 12 rondas y dos prórrogas de 3 + 3.
    ct_by_round = [a] * 12 + [b] * 12 + [b] * 3 + [a] * 3 + [a] * 3 + [b] * 3
    rosters = {n: roster(ct, b if ct is a else a) for n, ct in enumerate(ct_by_round, 1)}
    expected = ["A" if ct is a else "B" for ct in ct_by_round]
    assert list(assign_teams(rosters).values()) == expected


def test_teams_survive_disconnections_and_substitutes():
    rosters = {
        1: roster(("a1", "a2"), ("b1", "b2")),
        2: roster(("a1", "a3"), ("b1",)),  # a2 se va y entra a3
        3: roster(("b1", "b3"), ("a3",)),  # cambio de bando; a1 ausente
        4: {},  # nadie registrado: se mantiene la asignación anterior
    }
    assert assign_teams(rosters) == {1: "A", 2: "A", 3: "B", 4: "B"}


def test_damage_is_capped_at_the_remaining_health_and_resets_each_round():
    hits = pl.DataFrame(
        {
            "round": [1, 1, 1, 2],
            "victim_id": ["x", "x", "y", "x"],
            "dmg_health": [91, 84, 400, 120],
            "health_post": [9, 0, 0, 0],
        }
    )
    assert cap_damage(hits)["damage"].to_list() == [91, 9, 100, 100]


def test_player_ids_are_text_and_bots_are_told_apart():
    frame = pl.DataFrame(
        {"s": [76561190000000001, 0, 0, None], "n": ["Yo", "Bot Ana", "Bot Leo", None]},
        schema={"s": pl.UInt64, "n": pl.String},
    )
    ids = frame.select(player_id_expr("s", "n").alias("id"))["id"].to_list()
    assert ids == ["76561190000000001", "BOT:Bot Ana", "BOT:Bot Leo", None]


def test_date_comes_from_the_match_id_only_when_plausible():
    file_time = datetime(2026, 12, 29, tzinfo=UTC)
    name = "match730_003862000000000000000_0000000001_001.dem"
    assert estimate_played_at(name, file_time) == (datetime(2026, 12, 27, 15, 4, 51, tzinfo=UTC), "match_id")
    assert estimate_played_at(name, datetime(2025, 1, 1, tzinfo=UTC))[1] == "file"
    assert estimate_played_at("match730_000000000000000000001_1_1.dem", file_time) == (file_time, "file")
    assert estimate_played_at("faceit.dem", file_time) == (file_time, "file")


@pytest.mark.parametrize(
    ("content", "message"),
    [(b"", "no es una demo"), (b"hola" * 100, "no es una demo"), (b"HL2DEMO\0" + b"\0" * 100, "CS:GO")],
)
def test_files_that_are_not_cs2_demos(tmp_path, content, message):
    path = tmp_path / "x.dem"
    path.write_bytes(content)
    with pytest.raises(NotADemoError, match=message):
        parse_demo(path)


def test_missing_file(tmp_path):
    with pytest.raises(NotADemoError, match="No existe"):
        parse_demo(tmp_path / "nada.dem")


def _hits(*rows):
    """Impactos (tick, autor, víctima) y sus eventos originales, con los puestos 1 (ana) y 2 (leo)."""
    slots = {"ana": ("1", 11), "leo": ("2", 22), None: ("65535", None)}
    frame, events = [], []
    for tick, author, victim, resolved in rows:
        known = author if resolved else None
        frame.append((tick, slots[known][1], known, slots[victim][1], victim))
        events.append((tick, slots[author][0], slots[victim][0]))
    columns = ["tick", "attacker_steamid", "attacker_name", "victim_steamid", "victim_name"]
    types = [pl.Int32, pl.UInt64, pl.String, pl.UInt64, pl.String]
    return (
        pl.DataFrame(frame, schema=dict(zip(columns, types, strict=True)), orient="row"),
        pl.DataFrame(events, schema={"tick": pl.Int64, "attacker": pl.String, "userid": pl.String}, orient="row"),
    )


def test_author_who_died_before_the_fire_is_recovered():
    frame, events = _hits((1, "ana", "leo", True), (2, "ana", "leo", False), (3, None, "leo", False))
    result = fill_authors(frame, events, player_slots(frame, events))
    assert result["attacker_name"].to_list() == ["ana", "ana", None]  # la caída sigue sin autor
    assert result["attacker_steamid"].to_list() == [11, 11, None]
    assert result.columns == frame.columns


def test_author_is_not_guessed_if_the_slot_had_two_players():
    frame, events = _hits((1, "ana", "leo", True), (2, "ana", "leo", False), (3, "leo", "ana", True))
    events = events.with_columns(attacker=pl.lit("1"))
    assert fill_authors(frame, events, player_slots(frame, events))["attacker_name"][1] is None


def test_authors_are_left_alone_if_the_events_do_not_line_up():
    frame, events = _hits((1, "ana", "leo", True), (2, "ana", "leo", False))
    assert fill_authors(frame, events.head(1), player_slots(frame, events)).equals(frame)
    assert player_slots(frame, events.head(1)).is_empty()


def test_recovered_author_gets_the_side_of_that_round():
    events = pl.DataFrame({"round": [1, 13, 13], "attacker_id": ["a", "a", None], "attacker_side": ["CT", None, None]})
    players = pl.DataFrame({"round": [1, 13], "player_id": ["a", "a"], "side": ["CT", "T"]})
    assert fill_sides(events, players)["attacker_side"].to_list() == ["CT", "T", None]


def test_late_purchases_subtract_refunds_but_not_kill_rewards():
    money = {"a": [3000, 100, 3000, 300], "b": [500, 800, 150, 150], "c": [500, 500, 500, 500]}
    samples = pl.DataFrame(
        [
            {"round": 1, "tick": 8 * i, "player_id": player, "money": value}
            for player, values in money.items()
            for i, value in enumerate(values)
        ],
        schema_overrides={"tick": pl.Int32},
    )
    kills = pl.DataFrame({"tick": [5, 6], "attacker_id": ["b", None]})
    result = late_purchases(samples, kills, 16)
    assert dict(result.select("player_id", "spent").iter_rows()) == {"a": 2700, "b": 650, "c": 0}


def test_grenade_that_never_left_the_hand_is_not_a_throw():
    throws = pl.DataFrame({"tick": [100, 200, 300], "player_id": ["a", "a", "b"], "type": ["he", "he", "he"]})
    flights = pl.DataFrame({"start_tick": [106, 306, 306], "player_id": ["a", "a", "b"], "type": ["he", "he", "he"]})
    assert released(throws, flights, 32)["tick"].to_list() == [100, 300]


def _carried(player, *hostages):
    return [{"tick": 10 * i, "player_id": player, "hostage": h} for i, h in enumerate(hostages)]


def test_hostage_is_picked_up_dropped_and_rescued():
    rows = _carried("a", None, 5, None, 5, 5, None) + _carried("b", None, None, 7, 7, 7, 7)
    frame = pl.DataFrame(rows, schema_overrides={"hostage": pl.Int64})
    events = hostage_events(frame, [50], 4).select("player_id", "tick", "event").sort("player_id", "tick").rows()
    assert events == [
        ("a", 10, "hostage_pickup"),
        ("a", 20, "hostage_drop"),
        ("a", 30, "hostage_pickup"),
        ("a", 50, "hostage_rescue"),
        ("b", 20, "hostage_pickup"),  # murió con él: no hay más eventos
    ]


def test_hostages_without_any_rescue():
    events = hostage_events(pl.DataFrame(_carried("a", None, 5, None), schema_overrides={"hostage": pl.Int64}), [], 4)
    assert events["event"].to_list() == ["hostage_pickup", "hostage_drop"]
