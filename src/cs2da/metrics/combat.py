"""Métricas de combate. Las definiciones están en docs/metricas.md."""

from __future__ import annotations

from collections import defaultdict
from itertools import groupby

import polars as pl

from ..parser.model import UTILITY_WEAPONS, ParsedMatch

TRADE_SECONDS = 5.0

PLAYER_ROUNDS = {
    "round": pl.Int32,
    "player_id": pl.String,
    "side": pl.String,
    "team": pl.String,
    "won": pl.Boolean,
    "kills": pl.Int32,
    "deaths": pl.Int32,
    "assists": pl.Int32,
    "headshots": pl.Int32,
    "damage": pl.Int32,
    "utility_damage": pl.Int32,
    "opening_kill": pl.Boolean,
    "opening_death": pl.Boolean,
    "trade_kills": pl.Int32,
    "traded_death": pl.Boolean,
    "survived": pl.Boolean,
    "kast": pl.Boolean,
    "clutch_vs": pl.Int32,  # rivales vivos al quedarse solo; null si no hubo clutch
    "clutch_won": pl.Boolean,
}


def is_enemy(event: dict) -> bool:
    """El atacante y la víctima son de bandos distintos (excluye suicidios y fuego amigo)."""
    attacker, victim = event["attacker_side"], event["victim_side"]
    return attacker is not None and victim is not None and attacker != victim


def find_trades(kills: list[dict], window_ticks: float) -> tuple[set[int], set[int]]:
    """Índices de (kills que vengan a un compañero, muertes vengadas) en una ronda.

    Una muerte está vengada si un compañero mata a quien la causó dentro del margen. Una sola
    kill puede vengar varias muertes, pero cuenta como un único trade para quien la hace.
    """
    trades: set[int] = set()
    traded: set[int] = set()
    for i, death in enumerate(kills):
        if not is_enemy(death):
            continue
        for j in range(i + 1, len(kills)):
            revenge = kills[j]
            if revenge["tick"] - death["tick"] > window_ticks:
                break
            if revenge["victim_id"] == death["attacker_id"]:
                if is_enemy(revenge) and revenge["attacker_side"] == death["victim_side"]:
                    trades.add(j)
                    traded.add(i)
                break
    return trades, traded


def find_clutches(sides: dict[str, str], kills: list[dict], end_tick: int) -> dict[str, int]:
    """``{jugador: rivales vivos}`` para quien se queda solo contra al menos un rival.

    El número de rivales se fija al quedarse solo. No cuenta si el bando ya empezó con un único
    jugador, ni si se queda solo en el mismo instante en que se decide la ronda.
    """
    alive = {side: {p for p, s in sides.items() if s == side} for side in ("T", "CT")}
    pending = {side for side in alive if len(alive[side]) > 1}
    clutches: dict[str, int] = {}
    before_end = [k for k in kills if k["tick"] < end_tick]
    for _, deaths in groupby(before_end, key=lambda k: k["tick"]):
        for death in deaths:
            for side in alive.values():
                side.discard(death["victim_id"])
        for side in sorted(pending):
            rivals = alive["CT" if side == "T" else "T"]
            if len(alive[side]) == 1:
                pending.discard(side)
                if rivals:
                    clutches[next(iter(alive[side]))] = len(rivals)
    return clutches


def player_rounds(match: ParsedMatch) -> pl.DataFrame:
    """Una fila por jugador y ronda jugada. Todos los resúmenes salen de aquí."""
    window = TRADE_SECONDS * match.info.tick_rate
    kills_by_round = _by_round(match.kills)
    damage_by_round = _by_round(match.damages)
    players_by_round = _by_round(match.round_players)
    rows: list[dict] = []

    for round_ in match.rounds.iter_rows(named=True):
        number = round_["round"]
        kills = kills_by_round[number]
        stats: dict[str, dict] = {}
        for player in players_by_round[number]:
            stats[player["player_id"]] = {
                "round": number,
                "player_id": player["player_id"],
                "side": player["side"],
                "team": player["team"],
                "won": player["side"] == round_["winner"],
                **dict.fromkeys(
                    ("kills", "deaths", "assists", "headshots", "damage", "utility_damage", "trade_kills"), 0
                ),
                "opening_kill": False,
                "opening_death": False,
                "traded_death": False,
                "clutch_vs": None,
                "clutch_won": None,
            }

        trades, traded = find_trades(kills, window)
        opening_done = False
        for index, kill in enumerate(kills):
            victim = stats.get(kill["victim_id"])
            if victim:
                victim["deaths"] += 1
                victim["traded_death"] |= index in traded
            # Como en el juego, vale haber dañado a un rival aunque lo remate un compañero suyo.
            assister = stats.get(kill["assister_id"])
            if assister and kill["assister_side"] != kill["victim_side"]:
                assister["assists"] += 1
            if not is_enemy(kill):
                continue
            attacker = stats.get(kill["attacker_id"])
            if attacker:
                attacker["kills"] += 1
                attacker["headshots"] += bool(kill["headshot"])
                attacker["trade_kills"] += index in trades
            if not opening_done:
                opening_done = True
                if attacker:
                    attacker["opening_kill"] = True
                if victim:
                    victim["opening_death"] = True

        for hit in damage_by_round[number]:
            attacker = stats.get(hit["attacker_id"])
            if attacker and is_enemy(hit):
                attacker["damage"] += hit["damage"]
                if hit["weapon"] in UTILITY_WEAPONS:
                    attacker["utility_damage"] += hit["damage"]

        sides = {player: row["side"] for player, row in stats.items()}
        for player, rivals in find_clutches(sides, kills, round_["end_tick"]).items():
            stats[player]["clutch_vs"] = rivals
            stats[player]["clutch_won"] = stats[player]["won"]

        for row in stats.values():
            row["survived"] = row["deaths"] == 0
            row["kast"] = bool(row["kills"] or row["assists"] or row["survived"] or row["traded_death"])
            rows.append(row)

    return pl.DataFrame(rows, schema=PLAYER_ROUNDS)


def summarize(rounds: pl.DataFrame, *, by_side: bool = False) -> pl.DataFrame:
    """Totales por jugador, o por jugador y bando. Los ratios usan las rondas jugadas."""
    keys = ["player_id", "side"] if by_side else ["player_id"]
    kills = pl.col("kills")
    return (
        rounds.group_by(keys, maintain_order=True)
        .agg(
            rounds=pl.len(),
            rounds_won=pl.col("won").sum(),
            kills=kills.sum(),
            deaths=pl.col("deaths").sum(),
            assists=pl.col("assists").sum(),
            headshots=pl.col("headshots").sum(),
            damage=pl.col("damage").sum(),
            adr=pl.col("damage").sum() / pl.len(),
            kast=pl.col("kast").mean() * 100,
            hs_pct=pl.when(kills.sum() > 0).then(pl.col("headshots").sum() / kills.sum() * 100),
            utility_damage=pl.col("utility_damage").sum(),
            opening_kills=pl.col("opening_kill").sum(),
            opening_deaths=pl.col("opening_death").sum(),
            trade_kills=pl.col("trade_kills").sum(),
            traded_deaths=pl.col("traded_death").sum(),
            clutches=pl.col("clutch_vs").count(),
            clutches_won=pl.col("clutch_won").sum(),
            k2=(kills == 2).sum(),
            k3=(kills == 3).sum(),
            k4=(kills == 4).sum(),
            k5=(kills >= 5).sum(),
        )
        .sort("kills", "damage", descending=True)
    )


def _by_round(frame: pl.DataFrame) -> defaultdict[int, list[dict]]:
    grouped: defaultdict[int, list[dict]] = defaultdict(list)
    for row in frame.iter_rows(named=True):
        grouped[row["round"]].append(row)
    return grouped
