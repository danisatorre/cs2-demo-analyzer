"""Líneas de visión contra la geometría 3D del mapa, que se descarga aparte de los radares."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import polars as pl

from ..paths import DataPaths
from .assets import DownloadError, fetching

_COMPLETE = ".geometry.zip.done"  # awpy la crea al terminar de extraer
# Recibe los extremos de cada línea como tres columnas y dice cuáles no cruzan ninguna pared.
Sight = Callable[[pl.DataFrame, pl.DataFrame], pl.Series]


def find_mesh(paths: DataPaths, map_name: str) -> Path | None:
    """Geometría ya descargada, de la versión más reciente que la tenga. No usa la red."""
    if not paths.maps.is_dir():
        return None
    versions = sorted((d for d in paths.maps.iterdir() if d.name.isdigit()), key=lambda d: int(d.name), reverse=True)
    meshes = (d / "geometry" / f"{map_name}.mesh" for d in versions if (d / _COMPLETE).exists())
    return next((mesh for mesh in meshes if mesh.is_file()), None)


def download_mesh(paths: DataPaths, map_name: str) -> Path:
    """Descarga la geometría de todos los mapas, unos 47 MB."""
    with fetching(paths.maps, "No hay geometría disponible para este mapa.") as data:
        # Otra petición pudo terminar de descargarla mientras esta esperaba su turno.
        if find_mesh(paths, map_name) is None:
            data.mesh_path(map_name, int(data.latest_version()))
    mesh = find_mesh(paths, map_name)
    if mesh is None:
        raise DownloadError("No hay geometría disponible para este mapa.")
    return mesh


def load_sight(mesh: Path) -> Sight:
    from awpy import VisibilityChecker

    checker = VisibilityChecker(mesh)
    points = pl.all().cast(pl.Float64)
    return lambda start, end: checker.is_visible_many(start.select(points).rows(), end.select(points).rows())
