"""Localiza la instalación de SUMO del venv (paquete `eclipse-sumo`) y expone sus herramientas Python."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def sumo_home() -> Path:
    import sumo  # paquete eclipse-sumo (extra `sim`)

    home = Path(sumo.SUMO_HOME)
    os.environ.setdefault("SUMO_HOME", str(home))
    tools = str(home / "tools")
    if tools not in sys.path:
        sys.path.append(tools)
    return home


def tool(name: str) -> Path:
    """Ruta a un script de SUMO_HOME/tools (p. ej. 'randomTrips.py', 'routeSampler.py')."""
    p = sumo_home() / "tools" / name
    if not p.exists():
        raise FileNotFoundError(p)
    return p
