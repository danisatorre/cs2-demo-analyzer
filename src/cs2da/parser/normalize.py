"""Limpieza de los datos en bruto. Funciones puras, sin awpy, para poder probarlas."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

import polars as pl

SIDES = {"terrorist": "T", "counter-terrorist": "CT"}
_MATCH_ID = re.compile(r"match730_(\d{21})_")
_CS2_LAUNCH = datetime(2023, 3, 1, tzinfo=UTC)


def side_expr(column: str) -> pl.Expr:
    """Bando corto; espectadores y desconocidos pasan a null."""
    return pl.col(column).cast(pl.String).replace_strict(SIDES, default=None, return_dtype=pl.String)


def player_id_expr(steamid: str, name: str) -> pl.Expr:
    """SteamID64 como texto. Los bots no tienen SteamID, así que se identifican por nombre."""
    return (
        pl.when(pl.col(steamid) > 0)
        .then(pl.col(steamid).cast(pl.String))
        .when(pl.col(name).is_not_null())
        .then(pl.lit("BOT:") + pl.col(name))
        .otherwise(None)
    )


def clean_rounds(raw: pl.DataFrame) -> pl.DataFrame:
    """Quita rondas de cuchillo, incompletas y reiniciadas, y renumera desde 1.

    Si el contador de rondas retrocede (reinicio o copia de seguridad), solo valen las
    rondas jugadas después: las anteriores con ese número o mayor se descartan.
    """
    kept: list[dict] = []
    for row in raw.sort("end_tick").iter_rows(named=True):
        while kept and kept[-1]["round_num"] >= row["round_num"]:
            kept.pop()
        kept.append(row)
    kept = [
        r for r in kept if not r["is_knife_round"] and r["winner_side"] in SIDES and r["freeze_end_tick"] is not None
    ]
    return pl.DataFrame(
        [
            {
                "round": number,
                "start_tick": r["start_tick"] if r["start_tick"] is not None else r["freeze_end_tick"],
                "freeze_end_tick": r["freeze_end_tick"],
                "end_tick": r["end_tick"],
                "close_tick": max(r["official_end_tick"] or 0, r["end_tick"]),
                "winner": SIDES[r["winner_side"]],
                "reason": r["reason_name"],
            }
            for number, r in enumerate(kept, 1)
        ],
        schema={
            "round": pl.Int32,
            "start_tick": pl.Int32,
            "freeze_end_tick": pl.Int32,
            "end_tick": pl.Int32,
            "close_tick": pl.Int32,
            "winner": pl.String,
            "reason": pl.String,
        },
    )


def assign_round(events: pl.DataFrame, rounds: pl.DataFrame) -> pl.DataFrame:
    """Añade ``round`` y descarta lo que ocurre fuera de juego.

    Una ronda va del fin del tiempo de compra hasta que empieza la siguiente. Quedan fuera el
    calentamiento, las rondas descartadas, el tiempo de compra y lo posterior a la partida.
    """
    windows = rounds.select("round", _from="freeze_end_tick", _to="close_tick").sort("_from")
    return (
        events.with_columns(pl.col("tick").cast(pl.Int32))
        .sort("tick", maintain_order=True)
        .join_asof(windows, left_on="tick", right_on="_from", strategy="backward")
        # El tick de cierre ya es de la ronda siguiente, salvo en la última.
        .filter((pl.col("tick") < pl.col("_to")) | (pl.col("tick") == rounds["end_tick"].max()))
        .drop("_from", "_to", strict=False)
    )


def assign_teams(rosters: dict[int, dict[str, str]]) -> dict[int, str]:
    """Qué equipo (A o B) juega de CT en cada ronda.

    ``rosters`` es ``{ronda: {jugador: bando}}``. Se sigue a los jugadores en vez de contar
    rondas, y así funciona con cualquier formato, prórrogas incluidas. A empieza de CT.
    """
    team_of: dict[str, str] = {}
    result: dict[int, str] = {}
    ct_team = "A"
    for number in sorted(rosters):
        votes = {"A": 0, "B": 0}
        for player, side in rosters[number].items():
            if player in team_of:
                team = team_of[player]
                votes[team if side == "CT" else _other(team)] += 1
        if votes["A"] != votes["B"]:
            ct_team = max(votes, key=votes.__getitem__)
        for player, side in rosters[number].items():
            team_of[player] = ct_team if side == "CT" else _other(ct_team)
        result[number] = ct_team
    return result


def _other(team: str) -> str:
    return "B" if team == "A" else "A"


def cap_damage(hits: pl.DataFrame) -> pl.DataFrame:
    """Añade ``damage``: el daño del impacto limitado a la vida que le quedaba a la víctima."""
    health: dict[tuple, int] = {}
    real: list[int] = []
    for number, victim, raw, after in hits.select("round", "victim_id", "dmg_health", "health_post").iter_rows():
        key = (number, victim)
        real.append(max(0, min(raw, health.get(key, 100))))
        health[key] = after
    return hits.with_columns(pl.Series("damage", real, dtype=pl.Int32))


def estimate_played_at(file_name: str, file_time: datetime) -> tuple[datetime, str]:
    """Fecha de la partida: del ID del nombre oficial de Valve o, si no, la del archivo.

    La relación entre el ID y la fecha (ID / 2^31 = segundos Unix) es una observación, no está
    documentada por Valve. Por eso solo se acepta si es posterior a CS2 y no supera la del archivo.
    """
    found = _MATCH_ID.search(file_name)
    if found:
        date = datetime.fromtimestamp(int(found.group(1)) >> 31, UTC)
        if _CS2_LAUNCH <= date <= file_time + timedelta(days=1):
            return date, "match_id"
    return file_time, "file"
