"""Arranque del servidor local para desarrollo. La ventana de escritorio llegará en la fase 3."""

from __future__ import annotations

import argparse
import multiprocessing
import secrets
import socket

import uvicorn

from ..paths import DataPaths
from .app import create_app


def open_socket(port: int = 0) -> socket.socket:
    """Solo escucha en este equipo. Con el puerto 0, Windows elige uno libre."""
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.bind(("127.0.0.1", port))
    return listener


def main() -> None:
    multiprocessing.freeze_support()
    parser = argparse.ArgumentParser(prog="cs2da-servidor", description="API local de CS2 Demo Analyzer.")
    parser.add_argument("--puerto", type=int, default=0, help="por defecto, uno libre")
    args = parser.parse_args()

    paths = DataPaths.default()
    token = secrets.token_urlsafe(32)
    listener = open_socket(args.puerto)
    app = create_app(paths, token)
    print(
        f"Datos:  {paths.root}\nPrueba: http://127.0.0.1:{listener.getsockname()[1]}/docs\nToken:  {token}", flush=True
    )
    uvicorn.Server(uvicorn.Config(app, log_level="warning")).run(sockets=[listener])


if __name__ == "__main__":
    main()
