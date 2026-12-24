"""Emparejamiento de puntos de medida de Madrid con aristas de la red de SUMO.

Cada punto trae coordenadas y un nombre del tipo «Pº Castellana N-S - Ayala-Pl. Colon»:
calle, sentido de circulación (N-S = hacia el sur) y calles de cruce. Para cada punto se
buscan aristas cercanas y se puntúan por tres criterios:
  1. distancia al punto,
  2. parecido entre el nombre de la calle y el de la arista,
  3. acuerdo entre el sentido declarado y la orientación local de la arista.
"""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from itertools import pairwise

# Sentido declarado -> vector unitario de avance (x = este, y = norte).
_DIRS = {"N": (0.0, 1.0), "S": (0.0, -1.0), "E": (1.0, 0.0), "O": (-1.0, 0.0)}

# Palabras que no distinguen una calle de otra (tipos de vía, artículos, tratamientos).
_STOP = {
    "calle",
    "c",
    "avenida",
    "av",
    "avda",
    "paseo",
    "po",
    "plaza",
    "pl",
    "pza",
    "glorieta",
    "gta",
    "ronda",
    "carrera",
    "cra",
    "camino",
    "carretera",
    "via",
    "travesia",
    "costanilla",
    "cuesta",
    "puente",
    "tunel",
    "de",
    "del",
    "la",
    "las",
    "los",
    "el",
    "y",
    "doctor",
    "dr",
    "general",
    "gral",
    "santa",
    "san",
    "don",
    "dona",
    "nuestra",
    "senora",
    "debajo",
    "acceso",
    "salida",
    "entrada",
    "lateral",
}
_PREFIX = re.compile(r"^\s*(\((?:micro|tactico|aforos)\)\s*)+", re.IGNORECASE)
_SENTIDO = re.compile(r"\b([NSEO])\s*-\s*([NSEO])\b")


def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def normalize(name: str) -> str:
    """Nombre de calle reducido a sus palabras distintivas: «Calle del Doctor Esquerdo» -> «esquerdo»."""
    s = strip_accents(name.lower()).replace("º", "o").replace("´", "").replace("'", "")
    s = re.sub(r"[^a-z\s]", " ", s)
    return " ".join(w for w in s.split() if w not in _STOP and len(w) > 1)


@dataclass(frozen=True)
class ParsedName:
    street: str  # nombre normalizado de la calle del punto
    heading: tuple[float, float] | None  # vector de avance declarado, o None si no se reconoce
    partial: bool  # mide un carril, un giro o un acceso (no el flujo total de la calle)
    tunnel: bool  # el punto está en un túnel o en su boca


def parse_point_name(nombre: str) -> ParsedName:
    raw = _PREFIX.sub("", str(nombre))
    low = strip_accents(raw.lower())
    partial = bool(
        re.search(r"delante|grupo|p\.m\.|edificio|ministerios|giro|parking|interior", low)
    )
    tunnel = "tunel" in low
    m = _SENTIDO.search(raw)
    if m:
        street_part = raw[: m.start()]
        a, b = _DIRS[m.group(1)], _DIRS[m.group(2)]
        # «N-S»: de norte a sur, avance = destino − origen.
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy)
        heading = (dx / n, dy / n)
    else:
        street_part, heading = raw.split("(")[0], None
    street_part = re.sub(
        r"\(.*?\)|,?\s*\d+.*$", "", street_part
    )  # quita paréntesis y números de portal
    return ParsedName(normalize(street_part), heading, partial, tunnel)


def name_similarity(a: str, b: str) -> float:
    """Parecido entre dos nombres ya normalizados (0–1)."""
    if not a or not b:
        return 0.0
    ta, tb = set(a.split()), set(b.split())
    overlap = len(ta & tb) / min(len(ta), len(tb))
    return max(overlap, SequenceMatcher(None, a, b).ratio())


def local_heading(shape: list[tuple[float, float]], x: float, y: float) -> tuple[float, float]:
    """Dirección unitaria del segmento de la polilínea más cercano al punto (x, y)."""
    best, best_d = (1.0, 0.0), math.inf
    for (x1, y1), (x2, y2) in pairwise(shape):
        dx, dy = x2 - x1, y2 - y1
        seg2 = dx * dx + dy * dy
        if seg2 == 0:
            continue
        t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / seg2))
        d = math.hypot(x - (x1 + t * dx), y - (y1 + t * dy))
        if d < best_d:
            n = math.sqrt(seg2)
            best, best_d = (dx / n, dy / n), d
    return best


@dataclass(frozen=True)
class Match:
    edge_id: str | None
    edge_name: str
    distance_m: float
    name_score: float
    dir_cos: float | None
    confidence: str  # "alta" | "media" | "baja" | "sin"


def utm_to_net(net, utm_x: float, utm_y: float) -> tuple[float, float]:
    """UTM 30N -> coordenadas de la red. La red de SUMO es UTM 30N (WGS84) desplazada por `netOffset`;
    ETRS89 y WGS84 difieren en menos de 1 m, despreciable aquí. Evita depender de pyproj."""
    ox, oy = net.getLocationOffset()
    return utm_x + ox, utm_y + oy


def match_point(net, x: float, y: float, nombre: str, radius: float = 60.0) -> Match:
    """Mejor arista para un punto de medida en coordenadas de la red (ver `utm_to_net`)."""
    p = parse_point_name(nombre)
    best: tuple[float, Match] | None = None
    for edge, dist in net.getNeighboringEdges(x, y, radius):
        if edge.getFunction() == "internal" or not edge.allows("passenger"):
            continue
        ns = name_similarity(p.street, normalize(edge.getName() or ""))
        cos = None
        if p.heading is not None:
            hx, hy = local_heading(edge.getShape(), x, y)
            cos = hx * p.heading[0] + hy * p.heading[1]
        # Puntuación: el nombre y el sentido pesan más que la distancia.
        score = 2.0 * ns + (1.5 * cos if cos is not None else 0.0) - dist / radius
        m = Match(
            edge.getID(),
            edge.getName() or "",
            round(dist, 1),
            round(ns, 2),
            None if cos is None else round(cos, 2),
            "",
        )
        if best is None or score > best[0]:
            best = (score, m)
    if best is None:
        return Match(None, "", math.inf, 0.0, None, "sin")
    m = best[1]
    edge_tunnel = "tunel" in strip_accents(m.edge_name.lower())
    if p.partial or p.heading is None or p.tunnel != edge_tunnel:
        # Carril/giro (flujo parcial), sentido desconocido o ambigüedad túnel/superficie: no se usa.
        conf = "baja"
    elif m.name_score >= 0.8 and m.dir_cos >= 0.5 and m.distance_m <= 30:
        conf = "alta"
    elif (
        (m.name_score >= 0.6 and m.dir_cos >= 0.5 and m.distance_m <= 60)
        # Mismo nombre y encima de la calle: en calles diagonales la etiqueta «N-S» es aproximada.
        or (m.name_score >= 0.95 and m.dir_cos > 0 and m.distance_m <= 20)
        # Sobre la línea y con la misma dirección: el tramo tiene otro nombre en OSM (p. ej. un puente).
        or (m.distance_m <= 2 and m.dir_cos >= 0.9)
    ):
        conf = "media"
    else:
        conf = "baja"
    return Match(m.edge_id, m.edge_name, m.distance_m, m.name_score, m.dir_cos, conf)
