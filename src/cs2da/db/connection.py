"""Apertura y migración de la base de datos."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from .migrations import MIGRATIONS


class NewerDatabaseError(Exception):
    """La base de datos es de una versión posterior de la aplicación."""


def connect(path: Path) -> sqlite3.Connection:
    # Una conexión por petición: FastAPI puede abrirla en un hilo y usarla en otro, nunca a la vez.
    connection = sqlite3.connect(path, timeout=15, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA synchronous = NORMAL")
    return connection


def migrate(path: Path, migrations: list[str] = MIGRATIONS) -> None:
    """Crea la base de datos o la actualiza. Cada migración se aplica entera o no se aplica."""
    connection = connect(path)
    try:
        connection.execute("PRAGMA journal_mode = WAL")  # leer mientras se importa
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version > len(migrations):
            raise NewerDatabaseError(
                "La base de datos es de una versión más reciente de la aplicación. Actualízala para abrirla."
            )
        for number, script in enumerate(migrations[version:], version + 1):
            try:
                connection.executescript(f"BEGIN;\n{script}\nPRAGMA user_version = {number};\nCOMMIT;")
            except sqlite3.Error:
                if connection.in_transaction:
                    connection.rollback()
                raise
    finally:
        connection.close()
