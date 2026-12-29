"""Paso de coordenadas del juego a posiciones sobre la imagen del radar."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import polars as pl

IMAGE_SIZE = 1024


@dataclass(frozen=True)
class Radar:
    map_name: str
    pos_x: float  # coordenadas del juego de la esquina superior izquierda
    pos_y: float
    scale: float  # unidades del juego por píxel
    floor: float | None  # altura que separa los dos niveles; None si solo hay uno
    images: dict[str, Path]  # "upper" y, si existe, "lower"

    @classmethod
    def from_overview(cls, map_name: str, data: dict, images: dict[str, Path]) -> Radar:
        sections = data.get("verticalsections") or {}
        floor = float(sections["default"]["AltitudeMin"]) if "lower" in images and "default" in sections else None
        return cls(map_name, float(data["pos_x"]), float(data["pos_y"]), float(data["scale"]), floor, images)

    @property
    def levels(self) -> list[str]:
        return ["upper"] if self.floor is None else ["upper", "lower"]

    def project(self, x: str, y: str, z: str, prefix: str = "") -> list[pl.Expr]:
        """Columnas ``u``, ``v`` (de 0 a 1 desde la esquina superior izquierda) y ``level``."""
        side = self.scale * IMAGE_SIZE
        low = pl.lit(False) if self.floor is None else pl.col(z) < self.floor
        return [
            ((pl.col(x).cast(pl.Float64) - self.pos_x) / side).round(4).alias(f"{prefix}u"),
            ((self.pos_y - pl.col(y).cast(pl.Float64)) / side).round(4).alias(f"{prefix}v"),
            pl.when(low).then(pl.lit("lower")).otherwise(pl.lit("upper")).alias(f"{prefix}level"),
        ]
