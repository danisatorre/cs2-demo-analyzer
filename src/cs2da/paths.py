"""Carpetas de datos de la aplicación."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DataPaths:
    root: Path

    @classmethod
    def default(cls) -> DataPaths:
        """%LOCALAPPDATA%\\CS2DemoAnalyzer, o CS2DA_DATA_DIR si está definida (desarrollo)."""
        custom = os.environ.get("CS2DA_DATA_DIR")
        return cls(Path(custom) if custom else Path(os.environ["LOCALAPPDATA"]) / "CS2DemoAnalyzer")

    @property
    def database(self) -> Path:
        return self.root / "analyzer.db"

    @property
    def positions(self) -> Path:
        return self.root / "positions"

    @property
    def maps(self) -> Path:
        return self.root / "maps"

    @property
    def log(self) -> Path:
        return self.root / "errores.log"

    def positions_file(self, sha256: str) -> Path:
        return self.positions / f"{sha256}.parquet"

    def aim_file(self, sha256: str) -> Path:
        return self.positions / f"{sha256}.aim.parquet"

    def create(self) -> None:
        self.positions.mkdir(parents=True, exist_ok=True)
