"""Muestra qué datos contiene una demo: uv run python scripts/inspect_demo.py demos/x.dem"""

import sys

import polars as pl
from awpy import Demo

sys.stdout.reconfigure(encoding="utf-8")
demo = Demo(sys.argv[1])
print(demo.header)
for name in ("rounds", "kills", "damages", "blinds", "bomb", "shots", "grenades", "fires", "smokes"):
    frame = getattr(demo, name)
    nulls = {c: n for c, n in frame.null_count().row(0, named=True).items() if n} if frame.height else {}
    print(f"\n{name}: {frame.height} filas\n  columnas: {', '.join(frame.columns)}\n  nulos: {nulls}")
print("\njugadores:", demo.players.filter(pl.col("side").is_not_null()).select("steamid", "name").rows())
print("\neventos:", demo.events.counts)
