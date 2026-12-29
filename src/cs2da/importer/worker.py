"""Análisis de una demo. Se ejecuta en un proceso propio, que devuelve la RAM al terminar."""

from __future__ import annotations

import traceback
from multiprocessing.connection import Connection
from pathlib import Path

from ..paths import DataPaths


def run_import(demo: str, data_root: str, channel: Connection) -> None:
    """Envía ``("progress", etapa, fracción)`` y al final ``("done" | "duplicate", id)`` o ``("failed", error)``."""
    paths = DataPaths(Path(data_root))
    try:
        channel.send(_import(Path(demo), paths, channel))
    except MemoryError:
        channel.send(("failed", "No hay memoria suficiente para analizar esta demo."))
    except Exception as error:  # noqa: BLE001 - se informa al usuario y se registra
        channel.send(("failed", _explain(error, demo, paths)))
    finally:
        channel.close()


def _import(demo: Path, paths: DataPaths, channel: Connection) -> tuple:
    # Se importan aquí para que el proceso principal no cargue awpy.
    from ..db import connect, store
    from ..parser import parse_demo
    from ..parser.reader import check_format, file_hash

    def progress(stage: str, fraction: float) -> None:
        channel.send(("progress", stage, fraction))

    progress("Comprobando el archivo", 0.02)
    check_format(demo)
    connection = connect(paths.database)
    try:
        existing = store.find_current(connection, file_hash(demo))
        if existing is not None:
            return "duplicate", existing
        match = parse_demo(demo, progress)
        progress("Calculando y guardando", 0.8)
        return "done", store.save_match(connection, paths, match)
    except store.DuplicateMatchError as error:
        return "duplicate", error.match_id
    finally:
        connection.close()


def _explain(error: Exception, demo: str, paths: DataPaths) -> str:
    from ..parser import DemoError

    if isinstance(error, DemoError):
        return str(error)
    if isinstance(error, PermissionError):
        return "No se puede leer el archivo. Comprueba los permisos o si otro programa lo está usando."
    with paths.log.open("a", encoding="utf-8") as log:
        log.write(f"--- {demo}\n{traceback.format_exc()}\n")
    return f"Error inesperado: {error}. El detalle está en {paths.log}."
