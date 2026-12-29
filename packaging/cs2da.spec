"""Ejecutable de Windows. Se construye con scripts/construir.ps1."""

import tomllib
from pathlib import Path

from PyInstaller.utils.hooks import copy_metadata
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

ROOT = Path(SPECPATH).parent
NAME = "CS2 Demo Analyzer"
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
NUMBERS = (*map(int, VERSION.split(".")), 0)

analysis = Analysis(
    [str(ROOT / "packaging" / "arranque.py")],
    pathex=[str(ROOT / "src")],
    datas=[(str(ROOT / "src" / "cs2da" / "web"), "cs2da/web"), *copy_metadata("awpy")],
    # El proceso de importación los carga dentro de una función.
    hiddenimports=["cs2da.parser.reader", "awpy.data"],
    # Solo se usan en desarrollo o son dependencias opcionales que la aplicación no toca.
    excludes=["pandas", "pyarrow", "demoparser2", "pytest", "matplotlib", "tkinter", "IPython"],
)
version = VSVersionInfo(
    ffi=FixedFileInfo(filevers=NUMBERS, prodvers=NUMBERS),
    kids=[
        StringFileInfo([
            StringTable("0C0A04B0", [
                StringStruct("FileDescription", NAME),
                StringStruct("ProductName", NAME),
                StringStruct("FileVersion", VERSION),
                StringStruct("ProductVersion", VERSION),
            ])
        ]),
        VarFileInfo([VarStruct("Translation", [0x0C0A, 1200])]),
    ],
)  # fmt: skip
exe = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    exclude_binaries=True,
    name=NAME,
    icon=str(ROOT / "packaging" / "icono.ico"),
    version=version,
    console=False,
    upx=False,
)
# En carpeta y no en un único archivo: así no se descomprime entero en cada arranque ni en cada importación.
COLLECT(exe, analysis.binaries, analysis.datas, name=NAME, upx=False)
