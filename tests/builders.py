"""Partidas sintéticas mínimas. Solo se usan en tests."""

from datetime import UTC, datetime

import polars as pl

from cs2da.parser import model

TEAM_T = ("t1", "t2", "t3", "t4", "t5")
TEAM_CT = ("c1", "c2", "c3", "c4", "c5")
ROUND_TICKS = 10_000
END = 5_000  # tick, dentro de la ronda, en que se decide


def side_of(player):
    return None if player is None else {"t": "T", "c": "CT"}[player[0]]


def frame(rows, schema):
    return pl.DataFrame([{k: r.get(k) for k in schema} for r in rows], schema=schema)


def kill(tick, attacker, victim, *, round=1, assister=None, headshot=False, weapon="ak47", distance=15.0):
    return {
        "round": round, "tick": round * ROUND_TICKS + tick,
        "attacker_id": attacker, "attacker_side": side_of(attacker),
        "victim_id": victim, "victim_side": side_of(victim),
        "assister_id": assister, "assister_side": side_of(assister), "assist_flash": False,
        "weapon": weapon, "headshot": headshot, "distance_m": distance,
    }  # fmt: skip


def hit(tick, attacker, victim, damage, *, round=1, weapon="ak47"):
    return kill(tick, attacker, victim, round=round, weapon=weapon) | {"damage": damage, "hitgroup": "chest"}


def blind(attacker, victim, duration, *, round=1):
    return kill(100, attacker, victim, round=round) | {"duration": duration}


def throw(player, kind, *, round=1):
    return {"round": round, "tick": round * ROUND_TICKS, "player_id": player, "side": side_of(player), "type": kind}


def make_match(
    *,
    winners=("T",),
    kills=(),
    damages=(),
    blinds=(),
    throws=(),
    bomb=(),
    shots=(),
    aim=(),
    positions=(),
    effects=(),
    rosters=None,
):
    """``rosters`` permite indicar quién juega cada ronda; por defecto, un 5 contra 5."""
    rounds, players = [], []
    for number, winner in enumerate(winners, 1):
        base = number * ROUND_TICKS
        rounds.append({
            "round": number, "start_tick": base - 1000, "freeze_end_tick": base, "end_tick": base + END,
            "close_tick": base + END + 448, "winner": winner, "reason": "test", "ct_team": "A",
            "winner_team": "A" if winner == "CT" else "B",
        })  # fmt: skip
        for player in (rosters or {}).get(number, TEAM_T + TEAM_CT):
            side = side_of(player)
            players.append({
                "round": number, "player_id": player, "name": player, "side": side,
                "team": "A" if side == "CT" else "B", "equipment_value": 4000, "money": 1000,
            })  # fmt: skip
    return model.ParsedMatch(
        info=model.MatchInfo("x.dem", "0", "de_test", 64.0, datetime(2026, 1, 1, tzinfo=UTC), "file", None, "test"),
        rounds=frame(rounds, model.ROUNDS),
        round_players=frame(players, model.ROUND_PLAYERS),
        kills=frame(kills, model.KILLS),
        damages=frame(damages, model.DAMAGES),
        blinds=frame(blinds, model.BLINDS),
        throws=frame(throws, model.THROWS),
        bomb=frame(bomb, model.BOMB),
        effects=frame(effects, model.EFFECTS),
        positions=frame(positions, model.POSITIONS),
        trajectories=frame([], model.TRAJECTORIES),
        aim=frame(aim, model.AIM),
        shots=frame(shots, model.SHOTS),
    )
