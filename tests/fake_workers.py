"""Sustitutos del análisis para probar la cola. Se ejecutan en un proceso aparte."""

import os
import time
from pathlib import Path


def scripted(demo, data_root, channel):
    """Se comporta según el nombre del archivo."""
    name = Path(demo).stem
    channel.send(("progress", "Etapa", 0.5))
    if name.startswith("lenta"):
        time.sleep(60)
    if name.startswith("muere"):
        os._exit(7)
    if name.startswith("mala"):
        channel.send(("failed", "La demo está dañada."))
    else:
        channel.send(("cancelled", None))  # final sin partida real asociada
    channel.close()
