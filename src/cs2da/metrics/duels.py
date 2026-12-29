"""Duelos: cada kill entre el jugador y un rival. Las asistencias no cuentan."""

from __future__ import annotations

import polars as pl

from ..parser.model import ParsedMatch

DISTANCE_BANDS = ("0-10 m", "10-20 m", "20-30 m", "30+ m")


def duels(match: ParsedMatch, player_id: str) -> pl.DataFrame:
    """Una fila por duelo, ganado o perdido.

    ``weapon`` es el arma que mató: la tuya si ganas y la del rival si pierdes.
    """
    kills = match.kills.filter(pl.col("attacker_side") != pl.col("victim_side"))
    won = pl.col("attacker_id") == player_id
    return (
        kills.filter(won | (pl.col("victim_id") == player_id))
        .with_columns(won=won)
        .select(
            "round",
            "tick",
            "won",
            "weapon",
            "headshot",
            "distance_m",
            rival_id=pl.when("won").then("victim_id").otherwise("attacker_id"),
            side=pl.when("won").then("attacker_side").otherwise("victim_side"),
            band=_band(pl.col("distance_m")),
        )
    )


def _band(distance: pl.Expr) -> pl.Expr:
    near, middle, far, very_far = (pl.lit(label) for label in DISTANCE_BANDS)
    return (
        pl.when(distance < 10).then(near)
        .when(distance < 20).then(middle)
        .when(distance < 30).then(far)
        .when(distance.is_not_null()).then(very_far)
    )  # fmt: skip


def duel_record(rows: pl.DataFrame, by: str) -> pl.DataFrame:
    """Ganados y perdidos agrupados por ``rival_id``, ``weapon`` o ``band``."""
    return (
        rows.group_by(by)
        .agg(won=pl.col("won").sum(), lost=(~pl.col("won")).sum(), total=pl.len())
        .with_columns(win_pct=pl.col("won") / pl.col("total") * 100)
        .sort(["total", by], descending=[True, False])
    )
