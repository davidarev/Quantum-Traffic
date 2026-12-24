"""Descomposición en bloques, prueba en CPU ANTES de plantear gastar QPU.

Desde voraz + búsqueda local, se elige un vehículo al azar y un bloque con los que más interactúan con él,
y se resuelve EXACTAMENTE ese bloque (enumeración) con el resto fijo. El subsolver exacto es lo mejor que
podría dar una QPU por bloque: si así no gana a ``greedy_ils``, con la QPU tampoco (para este esquema).

Uso:  uv run --extra bench python scripts/19_descomposicion.py
Salida: results/bench/descomposicion.csv
"""

from __future__ import annotations

import csv
import itertools
import json
import time

import numpy as np

from quantum_traffic.bench.cache import RESULTS, seed_for
from quantum_traffic.bench.classical import greedy, local_search
from quantum_traffic.bench.problem import Instance

SIZES, BLOCK, BUDGETS, REPLICAS = (20, 50, 100, 200), 6, (0.1, 1.0, 10.0), 3
QPU_BLOCK_S = 0.0466  # qpu_access_time medido por llamada de 100 lecturas


def run(inst: Instance, budget: float, seed: int, checkpoints: list[int]) -> dict:
    n, k = inst.n, inst.k
    rng = np.random.default_rng(seed)
    t0 = time.perf_counter()
    a = local_search(inst, greedy(inst))
    W = inst.S.reshape(n, k, n, k).sum(axis=(1, 3))
    combos = np.array(list(itertools.product(range(k), repeat=BLOCK)))
    field = inst.S[np.arange(n) * k + a].sum(axis=0)
    cost, solves, at = inst.cost(a), 0, {}
    while time.perf_counter() - t0 < budget:
        i = int(rng.integers(n))
        w = W[i] * rng.uniform(0.5, 1.5, n)  # algo de azar para no repetir siempre el mismo bloque
        w[i] = np.inf
        block = np.argsort(-w)[:BLOCK]
        base = block * k
        cur = base + a[block]
        outside = field - inst.S[cur].sum(axis=0)
        U = base[None, :] + combos
        lin = (inst.d[U] + outside[U]).sum(axis=1)
        pair = sum(inst.S[U[:, p], U[:, q]] for p, q in itertools.combinations(range(BLOCK), 2))
        e = lin + pair
        best = int(e.argmin())
        now = int(np.flatnonzero((combos == a[block]).all(axis=1))[0])
        if e[best] < e[now] - 1e-9:
            a[block] = combos[best]
            field = inst.S[np.arange(n) * k + a].sum(axis=0)
            cost = inst.cost(a)
        solves += 1
        if solves in checkpoints:
            at[solves] = cost
    return {"cost": cost, "solves": solves, "at": at}


def main() -> None:
    refs = json.loads((RESULTS / "bench" / "references.json").read_text())
    with open(RESULTS / "bench" / "equal_time.csv") as f:
        eq = [r for r in csv.DictReader(f) if r["method"] == "greedy_ils"]
    marks = [21, 214]  # llamadas que caben en 1 s y 10 s de QPU
    rows = []
    for n in SIZES:
        inst = Instance.load(n)
        best = refs[inst.name]["best_cost"]
        for budget in BUDGETS:
            runs = [
                run(inst, budget, seed_for({"n": n, "b": budget, "r": r, "what": "decomp"}), marks)
                for r in range(REPLICAS)
            ]
            ils = [
                float(r["ratio"]) for r in eq if int(r["n"]) == n and float(r["budget_s"]) == budget
            ]
            row = {
                "n": n,
                "budget_s": budget,
                "block": BLOCK,
                "decomp_ratio": float(np.median([r["cost"] / best for r in runs])),
                "greedy_ils_ratio": float(np.median(ils)),
                "block_solves": int(np.median([r["solves"] for r in runs])),
                "ratio_at_qpu_1s": None,
                "ratio_at_qpu_10s": None,
            }
            for name, m in zip(("ratio_at_qpu_1s", "ratio_at_qpu_10s"), marks, strict=True):
                v = [r["at"][m] / best for r in runs if m in r["at"]]
                row[name] = float(np.median(v)) if v else None
            rows.append(row)
            print(row, flush=True)
    with open(RESULTS / "bench" / "descomposicion.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
