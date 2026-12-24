"""Caché en JSON: cada ejecución se guarda en un fichero cuyo nombre depende de sus parámetros, y no se
recalcula si ya existe. Sin pickles."""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Callable
from pathlib import Path

import numpy as np

RESULTS = Path(__file__).resolve().parents[3] / "results"


def key(params: dict) -> str:
    """Huella corta y estable de un diccionario de parámetros."""
    return hashlib.sha1(json.dumps(params, sort_keys=True, default=str).encode()).hexdigest()[:10]


def seed_for(params: dict) -> int:
    """Semilla fija derivada de los parámetros (reproducible y distinta para cada configuración)."""
    h = hashlib.sha1(json.dumps(params, sort_keys=True, default=str).encode()).hexdigest()
    return int(h[:8], 16) % 2**31  # dwave-samplers exige semillas < 2^31


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, np.ndarray):
        return _clean(o.tolist())
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        f = float(o)
        return None if math.isnan(f) else ("inf" if math.isinf(f) else f)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(_clean(data), indent=1, ensure_ascii=False))
    tmp.replace(path)


def cached(path: Path, compute: Callable[[], dict]) -> dict:
    if path.exists():
        return json.loads(path.read_text())
    res = compute()
    write_json(path, res)
    return json.loads(path.read_text())
