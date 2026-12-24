"""Fase 4: JSON precalculado para ``web/`` (sin backend ni llamadas a D-Wave).

Etapas:
  red       geometría de la red de la zona (© OpenStreetMap, ODbL), simplificada
  juego     instancia de 6 vehículos: rutas, conflictos con su lugar, Q, óptimo
  trazas    100 vehículos en flujo libre (portada), las 18 rutas del juego y nombres de calles
  chip      incrustado de N = 6 en el Advantage2 (segmentos de los qubits y acopladores usados)
  lecturas  histogramas de las lecturas de C3 (N = 6) por λ y chain strength
  escala    calidad, factibilidad y tiempos por tamaño, QPU frente a clásicos
  ampliada  etapas D–G, si ya están analizadas
  sumo      resumen de la validación y las dos simulaciones de N = 100, con una posición cada 2 s

Las trazas son ``[t, x, y, …]`` siguiendo las calles: la página dibuja el tiempo como altura.

Uso:  uv run --extra sim --extra qpu --extra bench python scripts/22_datos_web.py [etapas]
"""

from __future__ import annotations

import argparse
import csv
import importlib
import json
import math
import xml.etree.ElementTree as ET
from itertools import pairwise
from pathlib import Path

import numpy as np

from quantum_traffic.bench.cache import RESULTS
from quantum_traffic.bench.problem import Instance, lambda_bounds
from quantum_traffic.bench.qpu import QPU_DIR, load_solver_data

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "web" / "data"
S = ROOT / "data" / "sumo"
SOLVER = "Advantage2_system1"
STREETS = (
    "Paseo de la Castellana",
    "Calle de Alcalá",
    "Calle de Serrano",
    "Calle de María de Molina",
    "Calle de O'Donnell",
    "Calle de Bravo Murillo",
)
TIME_M = 6.0  # metros por segundo al medir la distancia espacio-tiempo de la simplificación


def write(name: str, data) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    (OUT / f"{name}.json").write_text(text)
    print(f"{name}.json: {len(text) / 1024:.0f} kB")


def rows(path: Path) -> list[dict]:
    with open(path) as f:
        return list(csv.DictReader(f))


def num(x: str | None):
    return None if x in (None, "", "None") else float(x)


# --- geometría -----------------------------------------------------------------------------------
class Net:
    def __init__(self):
        from quantum_traffic.sumo_env import sumo_home

        sumo_home()
        import sumolib

        self.lib = sumolib
        self.net = sumolib.net.readNet(str(S / "zonaA.net.xml.gz"))
        self.x0, self.y0, self.x1, self.y1 = self.net.getBoundary()

    def pt(self, x: float, y: float) -> list[int]:
        """Metros desde la esquina superior izquierda (y hacia abajo, como en pantalla)."""
        return [round(x - self.x0), round(self.y1 - y)]

    def edge(self, eid: str) -> list[list[int]]:
        return [self.pt(*p) for p in simplify(self.net.getEdge(eid).getShape())]

    def path(self, edges: str) -> list[list[int]]:
        out = []
        for e in edges.split():
            for p in self.edge(e):
                if not out or out[-1] != p:
                    out.append(p)
        return out

    def at(self, eid: str, pos: float) -> list[int]:
        e = self.net.getEdge(eid)
        f = self.lib.geomhelper.polyLength(e.getShape()) / max(e.getLength(), 1.0)
        return self.pt(*self.lib.geomhelper.positionAtShapeOffset(e.getShape(), pos * f))


def simplify(pts, tol: float = 3.0):
    """Douglas-Peucker."""
    if len(pts) < 3:
        return list(pts)
    (ax, ay), (bx, by) = pts[0], pts[-1]
    den = math.hypot(bx - ax, by - ay) or 1e-9
    dist = [abs((bx - ax) * (ay - y) - (ax - x) * (by - ay)) / den for x, y in pts[1:-1]]
    i = int(np.argmax(dist)) + 1
    if dist[i - 1] <= tol:
        return [pts[0], pts[-1]]
    return simplify(pts[: i + 1], tol)[:-1] + simplify(pts[i:], tol)


def red(net: Net) -> None:
    edges = []
    for e in net.net.getEdges():
        if e.getFunction() == "internal":
            continue
        kind = e.getType().split(".")[-1].split("_")[0] if e.getType() else ""
        rank = {"motorway": 2, "trunk": 2, "primary": 2, "secondary": 1, "tertiary": 1}.get(kind, 0)
        edges.append([rank, [c for p in net.edge(e.getID()) for c in p]])
    write(
        "red",
        {"w": round(net.x1 - net.x0), "h": round(net.y1 - net.y0), "edges": edges},
    )


def _pool():
    from quantum_traffic.instances import build_pool

    return build_pool(NET.net, S / "calibrada.rou.xml", 3600.0, 300.0, 3)


def juego(net: Net, pool) -> None:
    name = "madrid_n6_k3"
    inst = Instance.load(6)
    veh = np.load(ROOT / f"data/instances/{name}.npz")["vehiculos"].tolist()
    rt = pool.rutas.set_index(["vehiculo", "ruta"])
    cars = []
    for v in veh:
        cars.append(
            {
                "routes": [
                    {
                        "path": net.path(rt.loc[(v, a), "aristas"]),
                        "s": round(float(rt.loc[(v, a), "duracion_s"]), 1),
                        "m": round(float(rt.loc[(v, a), "longitud_m"])),
                    }
                    for a in range(3)
                ],
                "from": street(net, rt.loc[(v, 0), "aristas"].split()[0]),
                "to": street(net, rt.loc[(v, 0), "aristas"].split()[-1]),
            }
        )
    # dónde y cuándo se produce cada conflicto (misma definición que ``qubo.conflict_weights``)
    pos = {v: i for i, v in enumerate(veh)}
    t = pool.trayectorias[pool.trayectorias["vehiculo"].isin(veh)]
    t = t[t["tiempo_s"] <= pool.horizon]
    m = t.merge(t, on=["tramo", "tiempo_s"], suffixes=("_1", "_2"))
    m = m[m["vehiculo_1"].map(pos) < m["vehiculo_2"].map(pos)]
    conflicts, total = [], np.zeros((18, 18))
    for r in m.itertuples():
        d = abs(r.posicion_m_1 - r.posicion_m_2)
        score = 10 * max(1 - d / (4 * 0.5 * (r.velocidad_m_s_1 + r.velocidad_m_s_2)), 0)
        if d > 0 and score > 0:
            u, v = pos[r.vehiculo_1] * 3 + r.ruta_1, pos[r.vehiculo_2] * 3 + r.ruta_2
            total[u, v] += score
            at = net.at(r.tramo, (r.posicion_m_1 + r.posicion_m_2) / 2)
            conflicts.append([int(u), int(v), *at, round(score, 2), int(r.tiempo_s)])
    assert np.allclose(total + total.T, inst.S, atol=1e-6)
    crit = json.loads((RESULTS / "lambda" / f"critical_{name}.json").read_text())
    refs = json.loads((RESULTS / "bench" / "references.json").read_text())[name]
    write(
        "juego",
        {
            "cars": cars,
            "d": np.round(inst.d, 3).tolist(),
            "S": np.round(inst.S, 3).tolist(),
            "conflicts": conflicts,
            "best": refs["assignment"],
            "best_cost": refs["best_cost"],
            "selfish_cost": refs["selfish_cost"],
            "lam": {
                "critical": crit["lam_critical"],
                "maxmin": float(lambda_bounds(inst)["maxmin"]),
                "current": refs["lam_current"],
            },
        },
    )


def street(net: Net, eid: str) -> str:
    return net.net.getEdge(eid).getName() or "calle sin nombre"


def simplify_trace(pts: list[tuple], tol: float) -> list[tuple]:
    """Douglas-Peucker en (t, x, y): quita puntos que no cambian ni el sitio ni el ritmo."""
    p = np.array(pts, float)
    q = p * [TIME_M, 1, 1]
    keep, stack = {0, len(p) - 1}, [(0, len(p) - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        d = q[b] - q[a]
        f = np.clip((q[a + 1 : b] - q[a]) @ d / max(d @ d, 1e-9), 0, 1)
        dist = np.linalg.norm(q[a + 1 : b] - q[a] - f[:, None] * d, axis=1)
        i = int(dist.argmax())
        if dist[i] > tol:
            keep.add(a + 1 + i)
            stack += [(a, a + 1 + i), (a + 1 + i, b)]
    return [pts[i] for i in sorted(keep)]


def flat(pts: list[tuple], tol: float) -> list[int]:
    return [round(c) for p in simplify_trace(pts, tol) for c in p]


def trace(net, edges: list[str], samples: list[tuple[float, str, float]]) -> list[tuple]:
    """Pasa muestras (t, tramo, posición) a puntos (t, x, y) sobre la geometría de la ruta."""
    start, total, vert = {}, 0.0, []
    for eid in edges:
        e = net.net.getEdge(eid)
        shape, size = e.getShape(), e.getLength()
        cum = np.concatenate([[0], np.cumsum([math.dist(a, b) for a, b in pairwise(shape)])])
        start.setdefault(eid, total)
        vert += [(total + c * size / max(cum[-1], 1e-9), *p) for c, p in zip(cum, shape)]
        total += size
    d = np.array([start[eid] + pos for _, eid, pos in samples])
    t = np.array([s[0] for s in samples], float)
    ok = np.concatenate([[True], np.diff(np.maximum.accumulate(d)) > 0])
    d, t, v = d[ok], t[ok], np.array(vert)
    at = np.unique(np.concatenate([d, v[(v[:, 0] > d[0]) & (v[:, 0] < d[-1]), 0]]))
    x, y = np.interp(at, v[:, 0], v[:, 1]), np.interp(at, v[:, 0], v[:, 2])
    return [
        (float(tt), float(a - net.x0), float(net.y1 - b))
        for tt, a, b in zip(np.interp(at, d, t), x, y)
    ]


def trazas(net: Net, pool) -> None:
    routes = pool.rutas.set_index(["vehiculo", "ruta"])["aristas"]
    tr = pool.trayectorias[pool.trayectorias["tiempo_s"] <= pool.horizon].sort_values("tiempo_s")
    by = {k: g for k, g in tr.groupby(["vehiculo", "ruta"])}

    def one(v, r):
        g = by.get((v, r))
        if g is None:
            return []
        s = list(zip(g["tiempo_s"], g["tramo"], g["posicion_m"]))
        return flat(trace(net, routes[(v, r)].split(), s), 5)

    ids = lambda n: np.load(ROOT / f"data/instances/madrid_n{n}_k3.npz")["vehiculos"].tolist()
    labels = []
    for name in STREETS:
        pts = [p for e in net.net.getEdges() if e.getName() == name for p in e.getShape()]
        if pts:
            c = np.median(np.array(pts), axis=0)
            labels.append([name, *net.pt(*min(pts, key=lambda p: math.dist(p, c)))])
    write(
        "trazas",
        {
            "flujo": [one(v, 0) for v in ids(100)],
            "juego": [[one(v, r) for r in range(3)] for v in ids(6)],
            "calles": labels,
        },
    )


# --- QPU -----------------------------------------------------------------------------------------
def zephyr(q: int, m: int = 12, t: int = 4) -> tuple[int, ...]:
    q, z = divmod(q, m)
    q, j = divmod(q, 2)
    q, k = divmod(q, t)
    u, w = divmod(q, 2 * m + 1)
    return u, w, k, j, z


def segment(q: int) -> list[float]:
    """Cada qubit es un segmento: vertical (u = 0) u horizontal, de longitud 2 en unidades de celda."""
    u, w, k, j, z = zephyr(q)
    c = w + (2 * k + j + 0.5) / 8 * 0.86
    a, b = 2 * z + j + 0.02, 2 * z + j + 1.9
    return [round(v, 3) for v in ((c, a, c, b) if u == 0 else (a, c, b, c))]


def chip() -> None:
    saved = load_solver_data(SOLVER)
    props = saved["data"]["properties"]
    emb = json.loads((RESULTS / "embeddings" / f"madrid_n6_k3__{SOLVER}.json").read_text())
    chains = {int(v): [int(q) for q in c] for v, c in emb["embedding"].items()}
    owner = {q: v for v, c in chains.items() for q in c}
    couplers = []
    for a, b in props["couplers"]:
        if a in owner and b in owner:
            (ua, *_), (ub, *_) = zephyr(a), zephyr(b)
            if ua != ub:  # interno: los segmentos se cruzan de verdad
                (h, v) = (a, b) if ua == 1 else (b, a)
                sh, sv = segment(h), segment(v)
                assert sh[0] - 0.2 <= sv[0] <= sh[2] + 0.2, (a, b)
                assert sv[1] - 0.2 <= sh[1] <= sv[3] + 0.2, (a, b)
            couplers.append([a, b, int(owner[a] == owner[b])])
    write(
        "chip",
        {
            "size": 25,
            "n_qubits": len(props["qubits"]),
            "n_couplers": len(props["couplers"]),
            "qubits": [segment(q) for q in props["qubits"]],
            "index": {str(q): i for i, q in enumerate(props["qubits"]) if q in owner},
            "chains": [chains[v] for v in range(18)],
            "couplers": couplers,
        },
    )


def lecturas() -> None:
    plan = json.loads((QPU_DIR / "c3_plan.json").read_text())
    best = json.loads((RESULTS / "bench" / "references.json").read_text())["madrid_n6_k3"][
        "best_cost"
    ]
    lam, edges = {}, np.round(np.arange(1.0, 3.51, 0.1), 2)
    for c in plan["calls"]:
        if c["n"] == 6:
            r = json.loads((QPU_DIR / "runs" / f"c3_{c['call_id']}.json").read_text())
            cost, ok = np.array(r["costs"]) / best, np.array(r["violations"]) == 0
            e = lam.setdefault(
                (c["cs_spec"], c["lam_spec"]), {"reads": 0, "opt": 0, "hist": np.zeros(len(edges))}
            )
            e["reads"] += len(cost)
            e["opt"] += int((ok & (cost <= 1 + 1e-6)).sum())
            e["hist"] += np.histogram(cost[ok] + 1e-9, np.append(edges, np.inf))[0]
    write(
        "lecturas",
        {
            "bins": edges.tolist(),
            "rows": [
                {"cs": k[0], "lam": k[1], "reads": v["reads"], "opt": v["opt"]}
                | {"hist": v["hist"].astype(int).tolist()}
                for k, v in lam.items()
            ],
        },
    )


def escala() -> None:
    c1 = rows(QPU_DIR / "c1_summary.csv")
    eq = rows(RESULTS / "bench" / "equal_time_summary.csv")
    keep = (
        "n",
        "lam",
        "cs",
        "frac_feasible",
        "p_opt",
        "mean_ratio",
        "best_ratio",
        "random_best_ratio",
    )
    write(
        "escala",
        {
            "qpu": [{k: (r[k] if k in ("lam", "cs") else num(r[k])) for k in keep} for r in c1],
            "clasicos": [
                {
                    "n": int(r["n"]),
                    "s": float(r["budget_s"]),
                    "m": r["method"],
                    "r": num(r["ratio_median"]),
                }
                for r in eq
            ],
        },
    )


def ampliada() -> None:
    out = {}
    for stage in "defg":
        p = QPU_DIR / f"ext_{stage}_summary.csv"
        if p.exists():
            keys = (
                "instance",
                "n",
                "lam",
                "cs",
                "schedule",
                "p_opt",
                "frac_feasible",
                "mean_ratio",
            )
            text = ("instance", "lam", "cs", "schedule")
            out[stage.upper()] = [
                {k: r[k] if k in text else num(r[k]) for k in keys} for r in rows(p)
            ]
    write("ampliada", out)


# --- SUMO ----------------------------------------------------------------------------------------
def sumo(net: Net) -> None:
    v = importlib.import_module("20_validacion_sumo")
    seed, scale, name = 1, v.SCALE, "madrid_n100_k3"
    g = json.loads((v.VAL / "grupos.json").read_text())[name]
    d, t0, arms = v._dir(seed, scale), g["t0"], {}
    for arm in ("egoista", "qubo"):
        rou, fcd, trips = (d / f"web_{arm}.{x}.xml" for x in ("rou", "fcd", "trips"))
        v.write_group(rou, g, v.assignment(g, arm, seed, scale))
        args = ["-r", f"{d / 'fondo.rou.xml'},{rou}"]
        args += ["--load-state", str(d / f"estado_{t0 - v.LEAD}.xml.gz")]
        args += ["-b", str(t0 - v.LEAD), "-e", str(t0 + v.HORIZON), "--tripinfo-output", str(trips)]
        args += ["--fcd-output", str(fcd), "--device.fcd.period", "2"]
        args += ["--device.fcd.explicit", ",".join(f"G{i}" for i in range(g["n"]))]
        v._sumo(args, seed)
        trip = {t.get("id"): t for t in ET.parse(trips).getroot().iter("tripinfo")}
        mean = sum(
            float(trip[f"G{i}"].get(k)) for i in range(g["n"]) for k in ("duration", "departDelay")
        )
        ref = json.loads(v.result_path(name, arm, seed, scale).read_text())["mean_travel_s"]
        assert abs(mean / g["n"] - ref) < 0.5, (arm, mean / g["n"], ref)  # la del análisis
        cars = {}
        for ts in ET.parse(fcd).getroot().iter("timestep"):
            for e in ts:
                x, y = float(e.get("x")) - net.x0, net.y1 - float(e.get("y"))
                cars.setdefault(e.get("id"), []).append((float(ts.get("time")) - t0, x, y))
        arms[arm] = {"mean_s": ref, "cars": [flat(c, 9) for c in cars.values()]}
        for f in (rou, fcd, trips):
            f.unlink()
    hot = net.pt(*net.net.getEdge(v.HOT_EDGE).getShape()[-1])
    summary = [
        {k: r[k] if k in ("instance", "arm", "ref") else num(r[k]) for k in r}
        for r in rows(RESULTS / "sumo" / f"summary_s{scale:g}.csv")
    ]
    write("sumo", {"seed": seed, "cruce": hot, "arms": arms, "summary": summary})


STAGES = ("red", "juego", "trazas", "chip", "lecturas", "escala", "ampliada", "sumo")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("steps", nargs="*", default=list(STAGES))
    steps = ap.parse_args().steps
    NET = Net() if {"red", "juego", "trazas", "sumo"} & set(steps) else None
    POOL = _pool() if {"juego", "trazas"} & set(steps) else None
    for step in steps:
        args = {"juego": (NET, POOL), "trazas": (NET, POOL), "red": (NET,), "sumo": (NET,)}
        globals()[step](*args.get(step, ()))
