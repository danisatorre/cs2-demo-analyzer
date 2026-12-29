"""Evolución de un jugador: agregados de varias partidas por mapa y por periodo."""

from __future__ import annotations

import polars as pl

from .combat import summarize

RECENT = 5


def by_map(rounds: pl.DataFrame, matches: list[dict]) -> list[dict]:
    """Totales por mapa. ``rounds`` son las métricas por ronda del jugador, con ``match_id``."""
    maps: dict[str, list[dict]] = {}
    for match in matches:
        maps.setdefault(match["map_name"], []).append(match)
    rows = [{"map_name": name} | _together(rounds, played) for name, played in maps.items()]
    return sorted(rows, key=lambda row: (-row["matches"], row["map_name"]))


def by_period(rounds: pl.DataFrame, matches: list[dict]) -> dict | None:
    """Las últimas partidas frente a las anteriores. Con menos de 4 no hay dos grupos que comparar."""
    recent = min(RECENT, len(matches) // 2)
    if recent < 2:
        return None
    ordered = sorted(matches, key=lambda m: (m["played_at"], m["id"]), reverse=True)
    return {"recent": _together(rounds, ordered[:recent]), "before": _together(rounds, ordered[recent:])}


def _together(rounds: pl.DataFrame, matches: list[dict]) -> dict:
    """Se suman las rondas de todas las partidas, no se promedian los promedios."""
    ids = [match["id"] for match in matches]
    totals = summarize(rounds.filter(pl.col("match_id").is_in(ids))).row(0, named=True)
    results = [match["result"] for match in matches]
    return totals | {"matches": len(matches), "wins": results.count("win"), "losses": results.count("loss")}
