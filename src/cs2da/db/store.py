"""Guardar y leer partidas. Es el único módulo con SQL de partidas, jugadores y ajustes."""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterable
from datetime import UTC, datetime

import polars as pl

from ..metrics import player_rounds
from ..metrics.combat import PLAYER_ROUNDS
from ..parser import model
from ..paths import DataPaths

# Súbela al cambiar lo que se extrae o cómo se calcula: marca las partidas que conviene reimportar.
DATA_VERSION = 5

_EVENTS = {
    "kills": ("kills", model.KILLS),
    "damages": ("damages", model.DAMAGES),
    "blinds": ("blinds", model.BLINDS),
    "throws": ("grenades", model.THROWS),
    "bomb": ("bomb_events", model.BOMB),
    "effects": ("grenade_effects", model.EFFECTS),
    "shots": ("shots", model.SHOTS),
}


class DuplicateMatchError(Exception):
    def __init__(self, match_id: int) -> None:
        super().__init__("Esta demo ya estaba importada.")
        self.match_id = match_id


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def find_current(connection: sqlite3.Connection, sha256: str) -> int | None:
    """Partida ya importada con la versión actual. Las antiguas se pueden volver a importar."""
    row = connection.execute(
        "SELECT id FROM matches WHERE sha256 = ? AND data_version >= ?", (sha256, DATA_VERSION)
    ).fetchone()
    return row["id"] if row else None


def save_match(connection: sqlite3.Connection, paths: DataPaths, match: model.ParsedMatch) -> int:
    """Guarda la partida completa o nada. Las posiciones y la puntería van a archivos Parquet aparte.

    Si existe con una versión de datos anterior, la sustituye y conserva su id y la fecha corregida a mano.
    """
    info = match.info
    existing = find_current(connection, info.sha256)
    if existing is not None:
        raise DuplicateMatchError(existing)

    metrics = player_rounds(match).drop("side", "team")
    round_players = match.round_players.join(metrics, on=["round", "player_id"], how="left")
    teams = dict(match.round_players.select("player_id", "team").iter_rows())
    names = match.names()

    files = {paths.positions_file(info.sha256): match.positions, paths.aim_file(info.sha256): match.aim}
    temporary = {target: target.with_suffix(f".{os.getpid()}.tmp") for target in files}
    try:
        for target, frame in files.items():
            frame.write_parquet(temporary[target], compression="zstd")
        with connection:
            score = match.score
            played_at = info.played_at.astimezone(UTC).isoformat(timespec="seconds")
            source, match_id = info.played_at_source, None
            old = connection.execute("SELECT * FROM matches WHERE sha256 = ?", (info.sha256,)).fetchone()
            if old:
                match_id = old["id"]
                if old["played_at_source"] == "manual":
                    played_at, source = old["played_at"], "manual"
                connection.execute("DELETE FROM matches WHERE id = ?", (match_id,))
            match_id = connection.execute(
                """INSERT INTO matches (id, sha256, file_name, map_name, tick_rate, played_at, played_at_source,
                       server_name, score_a, score_b, parser_version, data_version, imported_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    match_id, info.sha256, info.file_name, info.map_name, info.tick_rate,
                    played_at, source,
                    info.server_name, score["A"], score["B"], info.parser_version, DATA_VERSION, now(),
                ),
            ).lastrowid  # fmt: skip
            connection.executemany(
                "INSERT INTO match_players (match_id, player_id, name, team) VALUES (?, ?, ?, ?)",
                [(match_id, player, names[player], teams[player]) for player in names],
            )
            _insert(connection, "rounds", match_id, match.rounds)
            _insert(connection, "round_players", match_id, round_players)
            for attribute, (table, _) in _EVENTS.items():
                _insert(connection, table, match_id, getattr(match, attribute))
            _insert(connection, "trajectories", match_id, match.trajectories)
            for target, written in temporary.items():
                os.replace(written, target)
    finally:
        for written in temporary.values():
            written.unlink(missing_ok=True)
    return match_id


def _insert(connection: sqlite3.Connection, table: str, match_id: int, frame: pl.DataFrame) -> None:
    columns = ", ".join(["match_id", *frame.columns])
    marks = ", ".join("?" * (len(frame.columns) + 1))
    connection.executemany(
        f"INSERT INTO {table} ({columns}) VALUES ({marks})", ((match_id, *row) for row in frame.iter_rows())
    )


def _select(
    connection: sqlite3.Connection, table: str, schema: dict, where: str, args: Iterable, order: str
) -> pl.DataFrame:
    rows = connection.execute(
        f"SELECT {', '.join(schema)} FROM {table} WHERE {where} ORDER BY {order}", tuple(args)
    ).fetchall()
    return pl.DataFrame(
        [
            pl.Series(name, [row[i] for row in rows], strict=False).cast(dtype)
            for i, (name, dtype) in enumerate(schema.items())
        ]
    )


def load_match(connection: sqlite3.Connection, match_id: int) -> model.ParsedMatch | None:
    """Reconstruye la partida para las métricas. No carga posiciones, puntería ni recorridos, que quedan vacíos."""
    row = connection.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
    if row is None:
        return None
    where = ("match_id = ?", (match_id,))
    return model.ParsedMatch(
        info=model.MatchInfo(
            file_name=row["file_name"],
            sha256=row["sha256"],
            map_name=row["map_name"],
            tick_rate=row["tick_rate"],
            played_at=datetime.fromisoformat(row["played_at"]),
            played_at_source=row["played_at_source"],
            server_name=row["server_name"],
            parser_version=row["parser_version"],
        ),
        rounds=_select(connection, "rounds", model.ROUNDS, *where, "round"),
        round_players=_select(connection, "round_players", model.ROUND_PLAYERS, *where, "round, side, name"),
        positions=pl.DataFrame(schema=model.POSITIONS),
        trajectories=pl.DataFrame(schema=model.TRAJECTORIES),
        aim=pl.DataFrame(schema=model.AIM),
        **{
            attribute: _select(connection, table, schema, *where, "id")
            for attribute, (table, schema) in _EVENTS.items()
        },
    )


def load_positions(paths: DataPaths, match: model.ParsedMatch, **where: str | int) -> pl.DataFrame:
    """Posiciones guardadas que cumplen ``where`` (``player_id`` o ``round``). Lanza FileNotFoundError si se ha borrado el archivo."""
    file = paths.positions_file(match.info.sha256)
    if not file.is_file():
        raise FileNotFoundError(file)
    return pl.scan_parquet(file).filter(**where).collect()


def load_aim(paths: DataPaths, match: model.ParsedMatch) -> pl.DataFrame:
    """Puntería guardada de todos los enfrentamientos. Lanza FileNotFoundError si se ha borrado el archivo."""
    file = paths.aim_file(match.info.sha256)
    if not file.is_file():
        raise FileNotFoundError(file)
    return pl.read_parquet(file)


def load_trajectories(connection: sqlite3.Connection, match_id: int, number: int) -> pl.DataFrame:
    """Recorrido de las granadas de una ronda."""
    where = "match_id = ? AND round = ?"
    return _select(connection, "trajectories", model.TRAJECTORIES, where, (match_id, number), "grenade, tick")


def load_player_rounds(
    connection: sqlite3.Connection, *, match_id: int | None = None, player_id: str | None = None
) -> pl.DataFrame:
    """Métricas por ronda ya calculadas, de una partida o de un jugador en todas."""
    filters = {"match_id": match_id, "player_id": player_id}
    used = {column: value for column, value in filters.items() if value is not None}
    return _select(
        connection,
        "round_players",
        {"match_id": pl.Int64, **PLAYER_ROUNDS},
        " AND ".join(f"{column} = ?" for column in used) or "1",
        used.values(),
        "match_id, round, player_id",
    )


def list_matches(connection: sqlite3.Connection, player_id: str | None = None) -> list[dict]:
    """Partidas de la más reciente a la más antigua, con el equipo del jugador si participó."""
    rows = connection.execute(
        """SELECT m.*, p.team AS player_team FROM matches m
           LEFT JOIN match_players p ON p.match_id = m.id AND p.player_id = ?
           ORDER BY m.played_at DESC, m.id DESC""",
        (player_id,),
    )
    return [_public(row) for row in rows]


def get_match(connection: sqlite3.Connection, match_id: int, player_id: str | None = None) -> dict | None:
    row = connection.execute(
        """SELECT m.*, p.team AS player_team FROM matches m
           LEFT JOIN match_players p ON p.match_id = m.id AND p.player_id = ? WHERE m.id = ?""",
        (player_id, match_id),
    ).fetchone()
    return _public(row) if row else None


def _public(row: sqlite3.Row) -> dict:
    match = dict(row)
    match["outdated"] = match.pop("data_version") < DATA_VERSION
    team = match["player_team"]
    match["result"] = None
    if team:
        own, rival = match["score_a"], match["score_b"]
        if team == "B":
            own, rival = rival, own
        match["result"] = "win" if own > rival else "loss" if own < rival else "draw"
    return match


def match_players(connection: sqlite3.Connection, match_id: int) -> dict[str, dict]:
    rows = connection.execute("SELECT player_id, name, team FROM match_players WHERE match_id = ?", (match_id,))
    return {row["player_id"]: {"name": row["name"], "team": row["team"]} for row in rows}


def set_played_at(connection: sqlite3.Connection, match_id: int, played_at: datetime) -> bool:
    with connection:
        cursor = connection.execute(
            "UPDATE matches SET played_at = ?, played_at_source = 'manual' WHERE id = ?",
            (played_at.astimezone(UTC).isoformat(timespec="seconds"), match_id),
        )
    return cursor.rowcount > 0


def delete_match(connection: sqlite3.Connection, paths: DataPaths, match_id: int) -> bool:
    """Borra el análisis guardado. Nunca toca la demo original."""
    row = connection.execute("SELECT sha256 FROM matches WHERE id = ?", (match_id,)).fetchone()
    if row is None:
        return False
    with connection:
        connection.execute("DELETE FROM matches WHERE id = ?", (match_id,))
    for file in (paths.positions_file(row["sha256"]), paths.aim_file(row["sha256"])):
        file.unlink(missing_ok=True)
    return True


def list_players(connection: sqlite3.Connection) -> list[dict]:
    """Personas de todas las partidas, con su nombre más reciente. Sin bots."""
    rows = connection.execute(
        """SELECT player_id, name, matches FROM (
               SELECT p.player_id, p.name, COUNT(*) OVER (PARTITION BY p.player_id) AS matches,
                      ROW_NUMBER() OVER (PARTITION BY p.player_id ORDER BY m.played_at DESC, m.id DESC) AS recent
               FROM match_players p JOIN matches m ON m.id = p.match_id
               WHERE p.player_id NOT LIKE 'BOT:%')
           WHERE recent = 1 ORDER BY matches DESC, name COLLATE NOCASE"""
    )
    return [dict(row) for row in rows]


def get_setting(connection: sqlite3.Connection, key: str) -> str | None:
    row = connection.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def set_setting(connection: sqlite3.Connection, key: str, value: str | None) -> None:
    with connection:
        if value is None:
            connection.execute("DELETE FROM settings WHERE key = ?", (key,))
        else:
            connection.execute(
                "INSERT INTO settings VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                (key, value),
            )
