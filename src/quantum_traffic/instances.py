"""Instancias de TFO a partir de la demanda calibrada de Madrid.

Pipeline:
  1. ``read_vehicles``: vehículos de la demanda calibrada que salen en una ventana de tiempo.
  2. ``k_alternatives``: k rutas por vehículo (método de penalización de aristas), la primera es la más rápida.
  3. ``trajectories``: trayectoria en flujo libre de cada ruta, muestreada cada α = 10 s (como en el paper,
     donde se predice con un motor de rutas y no se simula la congestión).
  4. ``Pool``: todo lo anterior + penalizaciones por proximidad en forma dispersa.
  5. ``select_cluster``: subconjunto de N vehículos fuertemente conectados (sustituto sencillo del
     clustering con Leiden del paper) y ``problem_for``, que devuelve el ``TFOProblem`` de ese subconjunto.
"""

from __future__ import annotations

import heapq
import xml.etree.ElementTree as ET
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .qubo import (
    ALPHA,
    GAMMA,
    TFOProblem,
    build_constraint_matrix,
    conflict_weights,
    diagonal_costs,
    penalty_lambda,
)

TLS_DELAY_S = 10.0  # retardo medio por cruce semaforizado en flujo libre (sin colas)


# ---------------------------------------------------------------- rutas alternativas (grafo genérico) --


def shortest_path(
    src: str, dst: str, cost: Mapping[str, float], outgoing: Mapping[str, Sequence[str]]
) -> list[str] | None:
    """Dijkstra sobre aristas de la red: el coste de un camino es la suma de los costes de sus aristas."""
    dist = {src: cost[src]}
    prev: dict[str, str] = {}
    heap = [(cost[src], src)]
    while heap:
        d, e = heapq.heappop(heap)
        if e == dst:
            path = [e]
            while path[-1] != src:
                path.append(prev[path[-1]])
            return path[::-1]
        if d > dist.get(e, float("inf")):
            continue
        for n in outgoing.get(e, ()):
            nd = d + cost[n]
            if nd < dist.get(n, float("inf")):
                dist[n], prev[n] = nd, e
                heapq.heappush(heap, (nd, n))
    return None


def _overlap(a: Sequence[str], b: Sequence[str], length: Mapping[str, float]) -> float:
    """Fracción de la longitud de la ruta más corta que comparte con la otra."""
    shared = sum(length[e] for e in set(a) & set(b))
    return shared / min(sum(length[e] for e in a), sum(length[e] for e in b))


def k_alternatives(
    src: str,
    dst: str,
    k: int,
    cost: Mapping[str, float],
    length: Mapping[str, float],
    outgoing: Mapping[str, Sequence[str]],
    *,
    penalty: float = 0.5,
    max_overlap: float = 0.8,
    max_tries: int = 10,
) -> list[list[str]] | None:
    """k rutas distintas entre ``src`` y ``dst``; la primera es la más rápida.

    Método de penalización: tras cada ruta, las aristas usadas se encarecen (``1 + penalty * usos``) y se
    vuelve a buscar. Una candidata se acepta si comparte ≤ ``max_overlap`` de su longitud con las ya aceptadas.
    Devuelve ``None`` si no se encuentran k alternativas suficientemente distintas.
    """
    usos: Counter[str] = Counter()
    rutas: list[list[str]] = []
    for _ in range(max_tries):
        pen = {e: c * (1.0 + penalty * usos[e]) for e, c in cost.items()} if usos else cost
        p = shortest_path(src, dst, pen, outgoing)
        if p is None:
            return None
        usos.update(p)
        if all(_overlap(p, r, length) <= max_overlap for r in rutas):
            rutas.append(p)
            if len(rutas) == k:
                return rutas
    return None


# -------------------------------------------------------------------------------- trayectorias --


def trajectory(
    edges: Sequence[str],
    depart: float,
    t0: float,
    length: Mapping[str, float],
    speed: Mapping[str, float],
    *,
    alpha: float = ALPHA,
) -> tuple[float, list[tuple[float, str, float, float]]]:
    """Duración y muestras ``(t_rel, arista, posición en la arista, velocidad)`` cada ``alpha`` segundos.

    El tiempo es relativo a ``t0`` y las muestras caen en instantes comunes a todos los vehículos
    (múltiplos de ``alpha``), para que dos vehículos puedan coincidir en el mismo instante.
    """
    t_in = np.empty(len(edges) + 1)
    t_in[0] = depart
    for i, e in enumerate(edges):
        t_in[i + 1] = t_in[i] + length[e] / speed[e]
    arrival = t_in[-1]
    j0 = int(np.ceil((depart - t0) / alpha))
    j1 = int(np.floor((arrival - t0) / alpha))
    out = []
    for j in range(j0, j1 + 1):
        t = t0 + j * alpha
        i = min(int(np.searchsorted(t_in, t, side="right")) - 1, len(edges) - 1)
        e = edges[i]
        out.append((j * alpha, e, min((t - t_in[i]) * speed[e], length[e]), speed[e]))
    return arrival - depart, out


# ----------------------------------------------------------------------------------- pool --


@dataclass
class Pool:
    """Vehículos candidatos con sus k alternativas y todas las penalizaciones por proximidad."""

    k: int
    vehicles: pd.DataFrame  # vehiculo (0..M-1), id_sumo, depart_s, origen, destino
    rutas: pd.DataFrame  # vehiculo, ruta, duracion_s, longitud_m, aristas
    trayectorias: pd.DataFrame
    pares: pd.DataFrame  # u, v, w  (forma dispersa de Q_cost fuera de la diagonal)
    diag: np.ndarray  # diagonal de Q_cost
    t0: float
    horizon: float

    @property
    def n_vehicles(self) -> int:
        return len(self.vehicles)


def read_vehicles(rou_file: str | Path, t_begin: float, t_end: float) -> pd.DataFrame:
    """Vehículos de un fichero .rou.xml que salen en [t_begin, t_end): origen = 1ª arista, destino = última."""
    rows = []
    for v in ET.parse(rou_file).getroot().iter("vehicle"):
        dep = float(v.get("depart"))
        if t_begin <= dep < t_end:
            r = v.find("route")
            edges = (r.get("edges") if r is not None else v.get("route", "")).split()
            if len(edges) >= 2 and edges[0] != edges[-1]:
                rows.append((v.get("id"), dep, edges[0], edges[-1]))
    return pd.DataFrame(rows, columns=["id_sumo", "depart_s", "origen", "destino"])


def network_tables(net, tls_delay: float = TLS_DELAY_S):
    """Tablas de la red de sumolib: coste en flujo libre, longitud, velocidad efectiva y conexiones."""
    length, speed, cost, outgoing = {}, {}, {}, {}
    for e in net.getEdges():
        if e.getFunction() == "internal":
            continue
        eid = e.getID()
        length[eid] = max(e.getLength(), 1.0)
        v = max(e.getSpeed(), 1.0)
        t = length[eid] / v + (tls_delay if e.getToNode().getType() == "traffic_light" else 0.0)
        cost[eid] = t
        speed[eid] = (
            length[eid] / t
        )  # velocidad efectiva: incluye el retardo del semáforo sin velocidad nula
        outgoing[eid] = [o.getID() for o in e.getOutgoing()]
    return length, speed, cost, outgoing


def build_pool(
    net,
    rou_file: str | Path,
    t_begin: float,
    window: float = 300.0,
    k: int = 3,
    fraction: float = 1.0,
    seed: int = 42,
    max_vehicles: int | None = None,
) -> Pool:
    """Pool de vehículos que salen en [t_begin, t_begin + window), con k alternativas y conflictos.

    ``fraction`` submuestrea la demanda (determinista con ``seed``). El horizonte de interacción es
    ``window + 300 s`` desde ``t_begin``.
    """
    length, speed, cost, outgoing = network_tables(net)
    veh = read_vehicles(rou_file, t_begin, t_begin + window)
    veh = veh[veh.origen.isin(cost) & veh.destino.isin(cost)]
    if fraction < 1.0:
        veh = veh.sample(frac=fraction, random_state=seed)
    if max_vehicles is not None:
        veh = veh.sample(n=min(max_vehicles, len(veh)), random_state=seed)

    horizon = window + 300.0
    rutas, tray, keep = [], [], []
    for r in veh.itertuples():
        alts = k_alternatives(r.origen, r.destino, k, cost, length, outgoing)
        if alts is None:
            continue
        vid = len(keep)
        keep.append(r.Index)
        for a, edges in enumerate(alts):
            dur, muestras = trajectory(edges, r.depart_s, t_begin, length, speed)
            rutas.append((vid, a, dur, sum(length[e] for e in edges), " ".join(edges)))
            tray.extend((vid, a, t, e, pos, v) for t, e, pos, v in muestras)
    veh = veh.loc[keep].reset_index(drop=True)
    veh.insert(0, "vehiculo", np.arange(len(veh)))
    df_r = pd.DataFrame(rutas, columns=["vehiculo", "ruta", "duracion_s", "longitud_m", "aristas"])
    df_t = pd.DataFrame(
        tray, columns=["vehiculo", "ruta", "tiempo_s", "tramo", "posicion_m", "velocidad_m_s"]
    )
    pares = conflict_weights(df_t, k, alpha=ALPHA, gamma=GAMMA, ventana=horizon)
    return Pool(k, veh, df_r, df_t, pares, diagonal_costs(df_r, k), t_begin, horizon)


# ------------------------------------------------------------------- selección de subconjuntos --


def vehicle_graph(pool: Pool) -> dict[int, dict[int, float]]:
    """Grafo vehículo-vehículo: peso = suma de las penalizaciones entre cualquiera de sus alternativas."""
    k = pool.k
    p = pool.pares.assign(i=pool.pares["u"] // k, j=pool.pares["v"] // k)
    agg = p.groupby(["i", "j"])["w"].sum()
    g: dict[int, dict[int, float]] = {}
    for (i, j), w in agg.items():
        g.setdefault(int(i), {})[int(j)] = float(w)
        g.setdefault(int(j), {})[int(i)] = float(w)
    return g


def select_cluster(pool: Pool, n: int) -> list[int]:
    """N vehículos con la mayor interacción mutua: parte del más conectado y añade, de uno en uno,
    el que más interactúa con los ya elegidos. Con interacción nula, el de más grado global."""
    g = vehicle_graph(pool)
    grado = {i: sum(nb.values()) for i, nb in g.items()}
    if n > pool.n_vehicles:
        raise ValueError(f"El pool solo tiene {pool.n_vehicles} vehículos")
    candidatos = sorted(range(pool.n_vehicles), key=lambda i: -grado.get(i, 0.0))
    elegidos: list[int] = []
    score = np.zeros(pool.n_vehicles)
    libre = np.ones(pool.n_vehicles, dtype=bool)
    orden = iter(candidatos)
    while len(elegidos) < n:
        if elegidos and score[libre].max() > 0:
            nxt = int(np.argmax(np.where(libre, score, -1.0)))
        else:
            nxt = next(i for i in orden if libre[i])
        elegidos.append(nxt)
        libre[nxt] = False
        for j, w in g.get(nxt, {}).items():
            score[j] += w
    return elegidos


def problem_for(pool: Pool, vehicles: Sequence[int]) -> TFOProblem:
    """``TFOProblem`` del subconjunto de vehículos (índices del pool), reindexado a 0..N-1."""
    k, n = pool.k, len(vehicles)
    pos = {v: i for i, v in enumerate(vehicles)}
    var = {v * k + r: pos[v] * k + r for v in vehicles for r in range(k)}
    Q = np.zeros((n * k, n * k))
    for v in vehicles:
        for r in range(k):
            Q[var[v * k + r], var[v * k + r]] = pool.diag[v * k + r]
    p = pool.pares
    sel = p[p["u"].isin(var) & p["v"].isin(var)]
    u = sel["u"].map(var).to_numpy()
    v = sel["v"].map(var).to_numpy()
    w = sel["w"].to_numpy()
    Q[u, v] += w
    Q[v, u] += w
    return TFOProblem(n, k, Q, build_constraint_matrix(n, k), penalty_lambda(Q))
