"""Postproceso de TODAS las lecturas de la QPU, con los controles que le faltaban a ``18_postproceso.py``.

Exploratorio y sin conexión. A cada lectura se le aplica reparación voraz (vehículos sin ruta o con varias) y
búsqueda local 1-opt, y se cuenta cuántas acaban en el óptimo. Se compara con el mismo tratamiento sobre:
  azar         asignaciones factibles uniformes (sin reparación: no la necesitan)
  azar_huecos  al azar, con los mismos vehículos sin asignar que la lectura de la QPU y la misma reparación
  marginales   las rutas de la QPU barajadas entre lecturas, vehículo a vehículo (sin correlaciones)
  sa           SA clásico sobre la misma QUBO y la misma λ, sin incrustar, con 100 y 1.000 barridos

Uso:  uv run --extra qpu --extra bench python scripts/21_postproceso_ampliado.py --stages C1 C3 [D F E G]
Salida: results/qpu/postproceso_<etapa>.csv
"""

from __future__ import annotations

import argparse
import csv
import importlib
import json
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from quantum_traffic.bench.cache import seed_for
from quantum_traffic.bench.classical import run_sa
from quantum_traffic.bench.metrics import at_target
from quantum_traffic.bench.problem import Instance
from quantum_traffic.bench.qpu import QPU_DIR
from quantum_traffic.bench.qpu_run import (
    COMPACT_STAGES,
    best_known_cost,
    critical_lambda_value,
    load_fixed_embedding,
    read_run,
)
from quantum_traffic.bench.runs import lam_for

RANDOM = 20_000
SA_READS = 2_000


def fields(inst: Instance, A: np.ndarray) -> np.ndarray:
    """Interacción de cada variable con las rutas activas (−1 = vehículo sin ruta), por lectura."""
    F = np.zeros((len(A), inst.n_vars))
    for i in range(inst.n):
        m = A[:, i] >= 0
        F[m] += inst.S[i * inst.k + A[m, i]]
    return F


def repair(inst: Instance, A: np.ndarray) -> np.ndarray:
    """Versión por lotes de ``18_postproceso.repair``."""
    A, F, k = A.copy(), fields(inst, A), inst.k
    for i in range(inst.n):
        m = A[:, i] < 0
        if m.any():
            u = i * k
            b = (inst.d[u : u + k] + F[m, u : u + k]).argmin(axis=1)
            A[m, i] = b
            F[m] += inst.S[u + b]
    return A


def descend(inst: Instance, A: np.ndarray) -> np.ndarray:
    """Versión por lotes de ``classical.local_search`` (mismo orden de vehículos y misma tolerancia)."""
    A, F, k, r = A.copy(), fields(inst, A), inst.k, np.arange(len(A))
    changed = True
    while changed:
        changed = False
        for i in range(inst.n):
            u = i * k
            e = inst.d[u : u + k] + F[:, u : u + k]
            b = e.argmin(axis=1)
            m = e[r, b] < e[r, A[:, i]] - 1e-9
            if m.any():
                F[m] += inst.S[u + b[m]] - inst.S[u + A[m, i]]
                A[m, i] = b[m]
                changed = True
    return A


def costs(inst: Instance, A: np.ndarray) -> np.ndarray:
    F, r = fields(inst, A), np.arange(len(A))
    u = np.arange(inst.n) * inst.k + A
    return inst.d[u].sum(axis=1) + 0.5 * F[r[:, None], u].sum(axis=1)


def partial(inst: Instance, X: np.ndarray) -> np.ndarray:
    B = X.reshape(len(X), inst.n, inst.k)
    return np.where(B.sum(axis=2) == 1, B.argmax(axis=2), -1)


def one(stage: str, name: str, cfg: str, calls: list[dict]) -> dict:
    logical_x = importlib.import_module("13_analisis_c1").logical_x
    inst, best = Instance.load_named(name), best_known_cost(name)
    emb = load_fixed_embedding(inst)
    ext = ".json.gz" if stage in COMPACT_STAGES else ".json"
    X = [
        logical_x(read_run(QPU_DIR / "runs" / f"{stage.lower()}_{c['call_id']}{ext}"), inst, emb)
        for c in calls
    ]
    P = partial(inst, np.concatenate(X))
    rng = np.random.default_rng(seed_for({"what": "postproceso", "name": name, "cfg": cfg}))

    def hits(A: np.ndarray) -> np.ndarray:
        return at_target(costs(inst, descend(inst, repair(inst, A))), best)

    q = hits(P).reshape(len(calls), -1).mean(axis=1)
    boot = q[rng.integers(0, len(q), (4000, len(q)))].mean(axis=1)
    T = np.tile(P, (max(1, RANDOM // len(P)), 1))
    noise = rng.integers(0, inst.k, T.shape)
    lam = lam_for(inst, calls[0]["lam_spec"], critical_lambda_value(inst))
    sa = {
        f"sa{s}": hits(partial(inst, run_sa(inst, lam, SA_READS, s, int(rng.integers(2**31)))[0]))
        for s in ((100, 1000) if inst.n <= 20 else ())
    }
    full = (P >= 0).all(axis=1)
    raw = full & at_target(costs(inst, np.maximum(P, 0)), best)
    return {
        "stage": stage,
        "instance": name,
        "n": inst.n,
        "config_id": cfg,
        "lam": calls[0]["lam_spec"],
        "cs": calls[0]["cs_spec"],
        "reads": len(P),
        "qpu_raw": raw.mean(),
        "qpu": q.mean(),
        "qpu_lo": np.percentile(boot, 2.5),
        "qpu_hi": np.percentile(boot, 97.5),
        "azar": hits(rng.integers(0, inst.k, (RANDOM, inst.n))).mean(),
        "azar_huecos": hits(np.where(T < 0, -1, noise)).mean(),
        "marginales": hits(np.column_stack([rng.permutation(c) for c in T.T])).mean(),
        "sa100": sa["sa100"].mean() if sa else None,
        "sa1000": sa["sa1000"].mean() if sa else None,
    }


def plan_calls(stage: str) -> list[dict]:
    if stage == "C1":
        return json.loads((QPU_DIR / "campaign_plan.json").read_text())["C1"]["calls"]
    name = "c3_plan" if stage == "C3" else f"ext_{stage.lower()}_plan"
    return json.loads((QPU_DIR / f"{name}.json").read_text())["calls"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stages", nargs="+", default=["C1", "C3"])
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    for stage in a.stages:
        groups = defaultdict(list)
        for c in plan_calls(stage):
            groups[(c["instance"], c["config_id"])].append(c)
        with ProcessPoolExecutor(max_workers=a.workers) as ex:
            jobs = [
                ex.submit(one, stage, *k, sorted(v, key=lambda c: c["batch"]))
                for k, v in groups.items()
            ]
            rows = [j.result() for j in jobs]
        with open(QPU_DIR / f"postproceso_{stage.lower()}.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        print(f"== {stage}: % que acaba en el óptimo tras reparar + 1-opt (media de instancias)")
        agg = defaultdict(list)
        for r in rows:
            agg[(r["n"], r["lam"], r["cs"], r["config_id"].rsplit("-", 1)[1])].append(r)
        for k, v in agg.items():

            def m(key, v=v):
                x = [r[key] for r in v if r[key] is not None]
                return f"{100 * np.mean(x):5.1f}" if x else "    —"

            print(
                f"  n{k[0]:<4}{k[1]:15s}{k[2]:10s}{k[3]:6s} QPU {m('qpu')} | azar {m('azar')} | azar+huecos "
                f"{m('azar_huecos')} | marginales {m('marginales')} | SA 100 {m('sa100')} 1000 {m('sa1000')}"
            )


if __name__ == "__main__":
    main()
