"""Radares y calibración. Se descargan de awpy-data una vez y después se usan sin conexión."""

from __future__ import annotations

import json
import socket
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType

from ..paths import DataPaths
from .radar import Radar

_TIMEOUT_SECONDS = 20
_COMPLETE = ".images.zip.done"  # awpy la crea al terminar de extraer las imágenes
_lock = threading.Lock()


class DownloadError(Exception):
    """No se han podido obtener los datos de un mapa. El mensaje se muestra al usuario."""


def find_radar(paths: DataPaths, map_name: str) -> Radar | None:
    """Radar ya descargado, de la versión más reciente que lo tenga. No usa la red."""
    if not paths.maps.is_dir():
        return None
    versions = sorted((d for d in paths.maps.iterdir() if d.name.isdigit()), key=lambda d: int(d.name), reverse=True)
    for folder in versions:
        if not (folder / _COMPLETE).exists():
            continue
        radar = _read(folder, map_name)
        if radar:
            return radar
    return None


def _read(folder: Path, map_name: str) -> Radar | None:
    try:
        data = json.loads((folder / "map_data.json").read_text(encoding="utf-8")).get(map_name)
    except (OSError, ValueError):
        return None
    files = {"upper": folder / "radars" / f"{map_name}.png", "lower": folder / "radars" / f"{map_name}_lower.png"}
    images = {level: file for level, file in files.items() if file.is_file()}
    return Radar.from_overview(map_name, data, images) if data and "upper" in images else None


def download(paths: DataPaths, map_name: str) -> Radar:
    """Descarga la última versión de los radares, que incluye todos los mapas."""
    with fetching(paths.maps, "No hay radar disponible para este mapa.") as data:
        found = find_radar(paths, map_name)
        if found:
            return found
        version = int(data.latest_version())
        data.map_data(version)
        data.radar_path(map_name, version)
    found = find_radar(paths, map_name)
    if found is None:
        raise DownloadError("No hay radar disponible para este mapa.")
    return found


@contextmanager
def fetching(folder: Path, missing: str) -> Iterator[ModuleType]:
    """Presta ``awpy.data`` apuntando a ``folder``, una descarga cada vez, y explica sus errores."""
    from awpy import data

    with _lock:
        data.AWPY_DATA_DIR = folder
        previous = socket.getdefaulttimeout()
        socket.setdefaulttimeout(_TIMEOUT_SECONDS)  # awpy no pone límite y podría esperar para siempre
        try:
            yield data
        except FileNotFoundError as error:
            raise DownloadError(missing) from error
        except (OSError, RuntimeError, ValueError) as error:
            raise DownloadError(
                "No se ha podido completar la descarga. Comprueba la conexión a internet y vuelve a intentarlo."
            ) from error
        finally:
            socket.setdefaulttimeout(previous)
