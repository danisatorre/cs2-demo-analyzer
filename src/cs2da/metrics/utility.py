"""Granadas: lanzamientos, daño y cegados."""

from __future__ import annotations

from collections.abc import Sequence

import polars as pl

from ..parser.model import ParsedMatch

THROW_TYPES = ("flash", "he", "smoke", "molotov", "decoy")
_FIRE = ["inferno", "molotov", "incgrenade"]


def utility(match: ParsedMatch, *, by: Sequence[str] = ("player_id",)) -> pl.DataFrame:
    """Una fila por jugador, o por jugador y bando. Cegarse a uno mismo va aparte de cegar a compañeros."""
    keys = list(by)
    author = {"player_id": "attacker_id", "side": "attacker_side"}
    renamed = [pl.col(author[key]).alias(key) for key in keys]
    base = match.round_players.select(keys).unique(maintain_order=True)

    throws = match.throws.group_by(keys).agg(
        (pl.col("type") == kind).sum().alias(f"{kind}_thrown") for kind in THROW_TYPES
    )

    enemy = pl.col("attacker_side") != pl.col("victim_side")
    damage = (
        match.damages.filter(enemy)
        .group_by(renamed)
        .agg(
            he_damage=pl.col("damage").filter(pl.col("weapon") == "hegrenade").sum(),
            fire_damage=pl.col("damage").filter(pl.col("weapon").is_in(_FIRE)).sum(),
        )
    )

    own = pl.col("attacker_id") == pl.col("victim_id")
    mate = ~enemy & ~own
    blinds = match.blinds.group_by(renamed).agg(
        # Todos los cegados por una misma flash comparten el tick de la explosión.
        effective_flashes=pl.col("tick").filter(enemy).n_unique(),
        enemies_flashed=enemy.sum(),
        enemy_blind_s=pl.col("duration").filter(enemy).sum(),
        mates_flashed=mate.sum(),
        mate_blind_s=pl.col("duration").filter(mate).sum(),
        self_flashed=own.sum(),
        self_blind_s=pl.col("duration").filter(own).sum(),
    )

    result = base
    for frame in (throws, damage, blinds):
        result = result.join(frame, on=keys, how="left", maintain_order="left")
    return result.with_columns(pl.exclude(keys).fill_null(0))
