from dataclasses import replace

import polars as pl
from builders import END, ROUND_TICKS, blind, frame, make_match

from cs2da.maps import Radar
from cs2da.metrics import replay
from cs2da.parser import model
from cs2da.parser.normalize import thin_trajectories

RADAR = Radar("de_test", pos_x=0, pos_y=0, scale=1.0, floor=-100, images={})
ORIGIN = {"x": 0.0, "y": 0.0, "z": 0.0}


def at(tick, player="t1", *, x=0.0, z=0.0, health=100):
    place = {"x": x, "y": -512.0, "z": z, "yaw": 90.4, "weapon": "ak47", "has_bomb": False}
    return place | {"round": 1, "tick": ROUND_TICKS + tick, "player_id": player, "side": "T", "health": health}


def build(match, positions=(), points=()):
    return replay.build(match, 1, frame(positions, model.POSITIONS), frame(points, model.TRAJECTORIES), RADAR)


def test_players_share_the_times_and_disappear_when_dead_or_gone():
    rows = [at(0, x=512.0), at(8, z=-200.0), at(16, health=0), at(0, "c1"), at(16, "c1")]
    result = build(make_match(), rows)
    assert result["times"] == [0, 0.125, 0.25]
    players = {p["player_id"]: p for p in result["players"]}
    assert len(players) == 10
    assert players["t1"]["u"] == [0.5, 0, None]
    assert players["t1"]["level"] == ["upper", "lower", None]
    assert players["t1"]["health"] == [100, 100, None]
    assert players["c1"]["u"] == [0, None, 0]
    assert players["t2"]["u"] == [None, None, None]


def test_times_count_from_the_end_of_the_buy_and_stop_at_the_close():
    close = ROUND_TICKS + END + 448
    effect = {"type": "smoke", "round": 1, "player_id": "t1", "side": "T", **ORIGIN}
    effects = [effect | {"tick": ROUND_TICKS + 640, "end_tick": close + 1000}, effect | {"round": 2, "tick": 1}]
    bomb = [{"round": 1, "tick": ROUND_TICKS + 1280, "event": "finish_plant", "site": "A", **ORIGIN}]
    match = replace(make_match(bomb=bomb, blinds=[blind("t1", "c1", 2.5)]), effects=frame(effects, model.EFFECTS))
    result = build(match)
    assert (result["end"], result["close"]) == (END / 64, (END + 448) / 64)
    assert [(e["start"], e["end"]) for e in result["effects"]] == [(10, (END + 448) / 64)]
    assert result["effects"][0]["radius"] == round(144 / 1024, 4)
    assert [(b["event"], b["site"], b["time"]) for b in result["bomb"]] == [("finish_plant", "A", 20)]
    assert result["blinds"] == [{"player_id": "c1", "start": 1.562, "duration": 2.5}]


def test_each_grenade_keeps_its_own_path():
    def point(grenade, tick, kind):
        return {"round": 1, "grenade": grenade, "tick": ROUND_TICKS + tick, "type": kind, "side": "T", **ORIGIN}

    points = [point(1, 0, "he"), point(1, 64, "he"), point(2, 32, "flash"), point(2, END + 9999, "flash")]
    first, second = build(make_match(), points=points)["grenades"]
    assert (first["type"], first["time"]) == ("he", [0, 1])
    assert (second["type"], second["time"]) == ("flash", [0.5])


def test_trajectories_keep_both_ends_and_the_round_of_the_throw():
    points = pl.DataFrame(
        {"grenade": [1] * 11 + [2], "tick": [*range(100, 111), 105], "round": [1] * 6 + [2] * 5 + [2]}
    )
    result = thin_trajectories(points, 4)
    assert result.filter(grenade=1)["tick"].to_list() == [100, 104, 108, 110]
    assert result.filter(grenade=1)["round"].to_list() == [1] * 4
    assert result.filter(grenade=2)["tick"].to_list() == [105]
