"""Dónde mata, muere y se mueve un jugador, sobre el radar."""

from __future__ import annotations

import polars as pl

from ..maps import Radar
from ..parser.model import ParsedMatch

POSITIONS_PER_SECOND = 2


def events(match: ParsedMatch, player_id: str, radar: Radar) -> pl.DataFrame:
    """Kills a rivales y todas las muertes. El punto es el jugador; ``rival_*``, la otra persona.

    En las muertes sin rival (caída, bomba, suicidio) no hay datos del rival.
    """
    enemy = pl.col("attacker_side") != pl.col("victim_side")
    kind = match.kills.join(match.rounds.select("round", "freeze_end_tick"), on="round", maintain_order="left")
    kind = kind.with_columns(second=((pl.col("tick") - pl.col("freeze_end_tick")) / match.info.tick_rate).round(1))
    parts = []
    for label, me, other, condition in (
        ("kill", "attacker", "victim", enemy),
        ("death", "victim", "attacker", pl.lit(True)),
    ):
        other_known = pl.col(f"{other}_id").is_not_null() & (pl.col(f"{other}_id") != pl.col(f"{me}_id"))
        rival = ["rival_u", "rival_v", "rival_level", "rival_id", "distance_m"]
        parts.append(
            kind.filter((pl.col(f"{me}_id") == player_id) & condition & pl.col(f"{me}_x").is_not_null())
            .with_columns(
                *radar.project(f"{me}_x", f"{me}_y", f"{me}_z"),
                *radar.project(f"{other}_x", f"{other}_y", f"{other}_z", "rival_"),
                kind=pl.lit(label),
                side=pl.col(f"{me}_side"),
                rival_id=pl.col(f"{other}_id"),
            )
            .with_columns(pl.when(other_known).then(pl.col(rival)).name.keep())
            .select("kind", "round", "tick", "second", "side", "weapon", "headshot", "u", "v", "level", *rival)
        )
    return pl.concat(parts).sort("tick")


def positions(match: ParsedMatch, sampled: pl.DataFrame, player_id: str, radar: Radar) -> pl.DataFrame:
    """Posiciones en vida, desde el fin de la compra hasta que se decide la ronda.

    ``sampled`` son las posiciones guardadas de la partida. Se reducen a unas pocas por segundo:
    para un mapa de calor bastan, y todas pesan lo mismo porque el intervalo es constante.
    """
    ticks = sampled.select(pl.col("tick").unique().sort())
    step = ticks["tick"].diff().min() or 1
    keep = max(1, round(match.info.tick_rate / step / POSITIONS_PER_SECOND))
    return (
        sampled.filter((pl.col("player_id") == player_id) & (pl.col("health") > 0))
        .join(match.rounds.select("round", "freeze_end_tick", "end_tick"), on="round")
        .filter(pl.col("tick") <= pl.col("end_tick"))
        .filter(((pl.col("tick") - pl.col("freeze_end_tick")) // step) % keep == 0)
        .sort("tick")
        .with_columns(radar.project("x", "y", "z"))
        .select("round", "side", "weapon", "u", "v", "level")
    )
