"""Datos para reproducir una ronda sobre el radar.

Los tiempos son segundos desde que acaba la compra. Las muestras de los jugadores comparten ``times``.
"""

from __future__ import annotations

import polars as pl

from ..maps import Radar
from ..maps.radar import IMAGE_SIZE
from ..parser.model import ParsedMatch

# Radio aproximado en unidades del juego. La demo da el centro de cada efecto, no su forma.
EFFECT_RADIUS = {"smoke": 144, "molotov": 120, "he": 120, "flash": 90}


def build(match: ParsedMatch, number: int, positions: pl.DataFrame, trajectories: pl.DataFrame, radar: Radar) -> dict:
    """``positions`` y ``trajectories`` son las de esa ronda."""
    round_ = match.rounds.row(by_predicate=pl.col("round") == number, named=True)
    start, close = round_["freeze_end_tick"], round_["close_tick"]
    rate = match.info.tick_rate

    def seconds(column: str) -> pl.Expr:
        return ((pl.col(column).clip(start, close) - start) / rate).round(3)

    point = radar.project("x", "y", "z")
    ticks = positions.select(pl.col("tick").unique().sort())
    players = []
    for row in match.round_players.filter(pl.col("round") == number).to_dicts():
        own = positions.filter((pl.col("player_id") == row["player_id"]) & (pl.col("health") > 0))
        # Sin datos (null) cuando está muerto o desconectado.
        track = ticks.join(own, on="tick", how="left", maintain_order="left").with_columns(
            pl.when(pl.col("x").is_not_null()).then(expression).alias(name)
            for expression, name in zip(point, ("u", "v", "level"), strict=True)
        )
        columns = track.select("u", "v", "level", pl.col("yaw").round(0), "health", "weapon", "has_bomb")
        players.append({key: row[key] for key in ("player_id", "name", "side")} | columns.to_dict(as_series=False))

    def in_round(frame: pl.DataFrame) -> pl.DataFrame:
        return frame.filter(pl.col("round") == number)

    flights = trajectories.filter(pl.col("tick") <= close).with_columns(*point, time=seconds("tick"))
    grenades = [
        {**group.select("type", "side").row(0, named=True)}
        | group.select("time", "u", "v", "level").to_dict(as_series=False)
        for group in flights.partition_by("grenade", maintain_order=True)
    ]
    side = radar.scale * IMAGE_SIZE
    effects = in_round(match.effects).select(
        "type", "side", *point, start=seconds("tick"), end=seconds("end_tick"),
        radius=(pl.col("type").replace_strict(EFFECT_RADIUS, return_dtype=pl.Float64) / side).round(4),
    )  # fmt: skip
    bomb = in_round(match.bomb).filter(pl.col("x").is_not_null()).select(
        "event", "site", "player_id", *point, time=seconds("tick")
    )  # fmt: skip
    blinds = in_round(match.blinds).select(player_id="victim_id", start=seconds("tick"), duration="duration")
    return {
        "end": (round_["end_tick"] - start) / rate,
        "close": (close - start) / rate,
        "times": ticks.select(seconds("tick"))["tick"].to_list(),
        "players": players,
        "grenades": grenades,
        "effects": effects.to_dicts(),
        "bomb": bomb.to_dicts(),
        "blinds": blinds.to_dicts(),
    }
