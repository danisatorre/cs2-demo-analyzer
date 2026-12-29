from dataclasses import replace
from math import atan2, degrees

import polars as pl
import pytest
from builders import ROUND_TICKS, blind, frame, kill, make_match

from cs2da.metrics import suspicion
from cs2da.parser import model
from cs2da.parser.normalize import first_shots

BEFORE = 192  # ticks guardados antes del disparo


def open_air(start, end):
    return pl.repeat(True, start.height, eager=True)


def wall(start, end):
    """Pared en x = 500: solo se ve lo que queda a este lado."""
    return end["x"] < 500


def encounter(number, *, appears=30, player="t1", victim="c1", yaw=lambda left: 0.0, round=1):
    """El atacante mira hacia +x. El rival sale de detrás de la pared ``appears`` ticks antes del disparo."""
    shot = round * ROUND_TICKS + 1000
    return [
        {
            "encounter": number, "round": round, "tick": shot - left, "shot_tick": shot,
            "player_id": player, "victim_id": victim, "weapon": "ak47",
            "x": 0.0, "y": 0.0, "z": 0.0, "yaw": yaw(left), "pitch": 0.0, "crouched": False,
            "victim_x": 400.0 if left <= appears else 600.0, "victim_y": 0.0, "victim_z": 0.0,
            "victim_crouched": False,
        }
        for left in range(BEFORE, -1, -1)
    ]  # fmt: skip


def analyse(match, sight=wall):
    players = suspicion.analyse(match, match.positions, match.aim, sight)
    return {p["player_id"]: p for p in players}


def aiming(count=20, **kwargs):
    return make_match(aim=[row for n in range(count) for row in encounter(n, **kwargs)])


def points(player, rule):
    return next(s for s in player["signals"] if s["rule"] == rule)["points"]


@pytest.mark.parametrize(("ticks", "level"), [(29, "normal"), (18, "normal"), (17, "low"), (8, "low")])
def test_reaction_counts_from_when_the_rival_appears(ticks, level):
    reaction = analyse(aiming(appears=ticks))["t1"]["reaction"]
    assert reaction == {"ms": 1000 * ticks / 64, "samples": 20, "level": level}


def test_a_normal_player_scores_zero_and_a_superhuman_one_does_not():
    assert analyse(aiming(appears=29))["t1"]["score"] == 0
    fast = analyse(aiming(appears=8))["t1"]
    assert (fast["score"], len(fast["moments"])) == (60, 20)
    assert fast["moments"][0] == {
        "rule": "reaction", "round": 1, "tick": ROUND_TICKS + 1000, "value": 125, "second": 1000 / 64, "rival": "c1"
    }  # fmt: skip


def test_few_encounters_give_no_verdict():
    player = analyse(aiming(count=5, appears=8))["t1"]
    assert (player["score"], player["confidence"], player["reaction"]["level"]) == (None, None, None)
    assert analyse(aiming())["t5"]["score"] is None


def test_no_reaction_if_the_rival_was_always_or_never_visible():
    assert analyse(aiming(), sight=open_air)["t1"]["reaction"] is None
    assert analyse(aiming(appears=-1))["t1"]["reaction"] is None


def test_a_flicker_is_not_a_new_appearance():
    hidden = suspicion._ticks_since_seen
    assert hidden([False] * 20 + [True] * 10 + [False] * 5 + [True] * 10, 16) == 24
    assert hidden([False] * 20 + [True] * 10 + [False] * 16 + [True] * 10, 16) == 9


def test_smoke_hides_the_rival():
    cloud = {
        "round": 1,
        "tick": ROUND_TICKS,
        "end_tick": ROUND_TICKS + 2000,
        "type": "smoke",
        "x": 200.0,
        "y": 0.0,
        "z": 0.0,
    }
    match = aiming()
    smoked = replace(match, effects=frame([cloud], model.EFFECTS))
    assert analyse(smoked)["t1"]["reaction"] is None
    aside = replace(match, effects=frame([cloud | {"y": 400.0}], model.EFFECTS))
    assert analyse(aside)["t1"]["reaction"]["samples"] == 20


def test_snaps_are_instant_and_a_fast_human_flick_is_not():
    instant = analyse(aiming(yaw=lambda left: 0.0 if left <= 1 else 12.0))["t1"]
    assert points(instant, "snap") == 70
    human = analyse(aiming(yaw=lambda left: min(12.0, 2.0 * left)))["t1"]
    assert points(human, "snap") == 0


def test_without_geometry_the_other_signals_remain():
    player = analyse(aiming(yaw=lambda left: 0.0 if left <= 1 else 12.0), sight=None)["t1"]
    assert player["reaction"] is None
    assert {s["rule"] for s in player["signals"]} == {"snap"}
    assert points(player, "snap") == 70


def tracked(follow, sight):
    """El rival cruza por detrás de la pared y el jugador lo sigue o mira a un punto fijo."""
    rows = []
    for i in range(8 * 60 * 6):
        phase = i % 80
        y = -200.0 + 400 * phase / 80
        yaw = degrees(atan2(y, 600.0)) if follow else 0.0
        if phase >= 60:
            yaw = 180.0  # deja de mirar antes de la siguiente pasada
        base = {"round": 1 + i // 600, "tick": (1 + i // 600) * ROUND_TICKS + (i % 600) * 8, "health": 100}
        rows.append(base | {"player_id": "t1", "side": "T", "x": 0.0, "y": 0.0, "z": 0.0, "yaw": yaw, "pitch": 0.0,
                            "crouched": False})  # fmt: skip
        rows.append(base | {"player_id": "c1", "side": "CT", "x": 600.0, "y": y, "z": 0.0, "yaw": 0.0, "pitch": 0.0,
                            "crouched": False})  # fmt: skip
    match = make_match(winners=("T",) * 5, positions=rows)
    return next(s for s in analyse(match, sight)["t1"]["signals"] if s["rule"] == "tracking")


def test_tracking_needs_to_follow_someone_hidden():
    assert tracked(True, wall)["points"] == 60
    assert tracked(False, wall)["value"] == 0
    assert tracked(True, open_air)["value"] == 0


def sprays(wobble, count=8):
    return [
        {"round": 1, "tick": ROUND_TICKS + n * 200 + bullet * 6, "player_id": "t1", "weapon": "ak47",
         "yaw": 179.0 + bullet * 0.4 + wobble * (n % 2) * bullet, "pitch": float(bullet)}
        for n in range(count)
        for bullet in range(10)
    ]  # fmt: skip


def test_identical_sprays_are_suspicious():
    assert points(analyse(make_match(shots=sprays(0)))["t1"], "recoil") == 40
    assert points(analyse(make_match(shots=sprays(1)))["t1"], "recoil") == 0
    few = analyse(make_match(shots=sprays(0, count=4)))["t1"]["signals"][0]
    assert (few["enough"], few["points"]) == (False, 0)


def test_kills_without_seeing_the_rival():
    kills = [
        kill(10, "t1", "c1") | {"through_smoke": True},
        kill(20, "t1", "c2") | {"penetrated": 1},
        kill(150, "t1", "c3"),  # cegado
        kill(400, "t1", "c4"),
        kill(500, "t1", "t2") | {"through_smoke": True},  # compañero
        kill(600, "t1", "c5", weapon="hegrenade") | {"through_smoke": True},
    ]
    player = analyse(make_match(kills=kills, blinds=[blind("c1", "t1", 3.0)]))["t1"]
    signal = next(s for s in player["signals"] if s["rule"] == "blind_kills")
    assert (signal["value"], signal["samples"], signal["enough"]) == (75, 4, False)
    assert [m["rule"] for m in player["moments"]] == ["smoke_kill", "wall_kill", "blind_kill"]


def test_first_shot_of_the_burst_that_hits():
    def shot(tick):
        return {"round": 1, "tick": tick, "player_id": "t1", "weapon": "ak47", "yaw": 0.0, "pitch": 0.0}

    def hurt(tick, victim="c1", weapon="ak47"):
        return kill(0, "t1", victim, weapon=weapon) | {"tick": tick, "damage": 20}

    shots = frame([shot(t) for t in (100, 106, 112, 200, 206, 900)], model.SHOTS)
    damages = frame([hurt(206), hurt(212), hurt(500, "c2", "inferno"), hurt(900)], model.DAMAGES)
    assert first_shots(damages, shots, 64)["shot_tick"].to_list() == [200, 900]
