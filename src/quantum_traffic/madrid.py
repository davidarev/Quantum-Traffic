"""Lectura de los datos abiertos de tráfico del Ayuntamiento de Madrid (datos.madrid.es).

Los ficheros brutos viven en ``data/raw/`` (ignorado por git). Aquí solo hay lectores.
"""

from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

import pandas as pd

_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def _col_index(ref: str) -> int:
    letters = re.match(r"[A-Z]+", ref).group()
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def read_xlsx(path: str | Path) -> pd.DataFrame:
    """Lee la primera hoja de un .xlsx (con cabecera) usando solo la biblioteca estándar."""
    with zipfile.ZipFile(path) as z:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            root = ET.fromstring(z.read("xl/sharedStrings.xml"))
            shared = ["".join(t.text or "" for t in si.iter(f"{{{_NS['m']}}}t")) for si in root]
        rows: list[list[object]] = []
        sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
        for row in sheet.iter(f"{{{_NS['m']}}}row"):
            vals: dict[int, object] = {}
            for c in row.iter(f"{{{_NS['m']}}}c"):
                v = c.find("m:v", _NS)
                if c.get("t") == "inlineStr":
                    vals[_col_index(c.get("r"))] = "".join(
                        t.text or "" for t in c.iter(f"{{{_NS['m']}}}t")
                    )
                elif v is None or v.text is None:
                    continue
                elif c.get("t") == "s":
                    vals[_col_index(c.get("r"))] = shared[int(v.text)]
                elif c.get("t") in ("str", "e", "b"):
                    vals[_col_index(c.get("r"))] = v.text
                else:
                    vals[_col_index(c.get("r"))] = float(v.text)
            if vals:
                rows.append([vals.get(i) for i in range(max(vals) + 1)])
    header, body = rows[0], rows[1:]
    width = len(header)
    return pd.DataFrame([r + [None] * (width - len(r)) for r in body], columns=header)


def read_locations(path: str | Path) -> pd.DataFrame:
    """Puntos de medida: id, tipo_elem, nombre, longitud/latitud (WGS84) y utm_x/utm_y (ETRS89 UTM 30N)."""
    df = read_xlsx(path)
    df["id"] = df["id"].astype(int)
    return df[["id", "tipo_elem", "distrito", "nombre", "longitud", "latitud", "utm_x", "utm_y"]]
