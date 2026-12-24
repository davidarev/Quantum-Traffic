"""Fase 2, bloque E: intervalos de confianza para p_opt en las celdas pequeñas del banco (N ≤ 50).

Repite con 5 semillas (réplicas) SA-QUBO y Tabu-QUBO de dwave-samplers y estima p_opt (fracción de lecturas
con el óptimo probado) con un bootstrap jerárquico: se remuestrean las réplicas y, dentro de cada una, las
lecturas. Así el intervalo recoge la variación entre semillas y no solo la binomial de las lecturas.

Salidas: results/bench/seeds/<instancia>/<solver>-<huella>.json (caché, no se recalcula) y
results/bench/summary_seeds.csv. No toca results/bench/<instancia>/ ni summary.csv (bloques B0–B3).

Uso:  uv run --extra bench python scripts/12_semillas.py
"""

from __future__ import annotations

import csv
import json

import numpy as np

from quantum_traffic.bench.cache import RESULTS, cached, key, seed_for
from quantum_traffic.bench.classical import run_sa, run_tabu
from quantum_traffic.bench.metrics import at_target
from quantum_traffic.bench.problem import Instance
from quantum_traffic.bench.runs import lam_for

SIZES = (6, 10, 20, 50)
REPLICAS = 5
SA_CONFIGS = [(lam, sweeps) for lam in ("maxmin", "per_vehicle") for sweeps in (1000, 10000)]
SA_READS = 1000
TABU_CONFIGS = [("maxmin", 100), ("per_vehicle", 100)]
TABU_READS = 100
BOOT = 2000
OUT = RESULTS / "bench" / "seeds"
REFS = RESULTS / "bench" / "references.json"


def run_one(inst: Instance, solver: str, params: dict) -> dict:
    full = {"instance": inst.name, "solver": solver, "block": "E"} | params
    path = OUT / inst.name / f"{solver}-{key(full)}.json"
    seed = seed_for(full)

    def compute():
        print(f"  · {inst.name} {solver} {params}", flush=True)
        lam = lam_for(inst, params["lam"])
        if solver == "sa_qubo":
            X, wall = run_sa(inst, lam, params["num_reads"], params["num_sweeps"], seed)
        else:
            X, wall = run_tabu(inst, lam, params["num_reads"], params["timeout_ms"], seed)
        return full | {
            "seed": seed,
            "wall_s": wall,
            "costs": np.round(inst.cost_x(X), 6),
            "violations": inst.violations(X),
        }

    return cached(path, compute)


def hits(run: dict, best: float) -> np.ndarray:
    c, v = np.asarray(run["costs"], float), np.asarray(run["violations"])
    return (v == 0) & at_target(c, best)


def bootstrap_ci(per_rep: list[np.ndarray], rng: np.random.Generator) -> tuple[float, float]:
    """Bootstrap jerárquico (réplicas y, dentro, lecturas) del p_opt agrupado; IC percentil al 95 %."""
    R = len(per_rep)
    stats = np.empty(BOOT)
    for b in range(BOOT):
        reps = rng.integers(0, R, R)
        tot = 0.0
        for r in reps:
            h = per_rep[r]
            tot += h[rng.integers(0, len(h), len(h))].mean()
        stats[b] = tot / R
    return float(np.percentile(stats, 2.5)), float(np.percentile(stats, 97.5))


def main() -> None:
    refs = json.loads(REFS.read_text())
    rows = []
    rng = np.random.default_rng(20261221)
    for n in SIZES:
        inst = Instance.load(n)
        best = refs[inst.name]["best_cost"]
        assert refs[inst.name]["proven"], "p_opt solo tiene sentido con óptimo probado"
        configs = [
            ("sa_qubo", {"lam": lam, "num_sweeps": sw, "num_reads": SA_READS})
            for lam, sw in SA_CONFIGS
        ]
        configs += [
            ("tabu_qubo", {"lam": lam, "timeout_ms": t, "num_reads": TABU_READS})
            for lam, t in TABU_CONFIGS
        ]
        for solver, params in configs:
            runs = [run_one(inst, solver, params | {"replica": r}) for r in range(REPLICAS)]
            per = [hits(r, best) for r in runs]
            p_rep = np.array([h.mean() for h in per])
            feas = np.array([np.mean(np.asarray(r["violations"]) == 0) for r in runs])
            lo, hi = bootstrap_ci(per, rng)
            rows.append(
                {
                    "instance": inst.name,
                    "n": n,
                    "solver": solver,
                    "lam": params["lam"],
                    "num_sweeps": params.get("num_sweeps"),
                    "timeout_ms": params.get("timeout_ms"),
                    "reads_per_replica": params["num_reads"],
                    "replicas": REPLICAS,
                    "p_opt_mean": float(p_rep.mean()),
                    "p_opt_ci95_lo": lo,
                    "p_opt_ci95_hi": hi,
                    "p_opt_min_replica": float(p_rep.min()),
                    "p_opt_max_replica": float(p_rep.max()),
                    "frac_feasible_mean": float(feas.mean()),
                    "wall_s_per_read": float(np.mean([r["wall_s"] / r["num_reads"] for r in runs])),
                    "best_known": best,
                }
            )
    path = RESULTS / "bench" / "summary_seeds.csv"
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"\nresults/bench/summary_seeds.csv: {len(rows)} filas")
    for r in rows:
        cfg = f"{r['solver']} λ={r['lam']} " + (
            f"{r['num_sweeps']} barr." if r["num_sweeps"] else f"{r['timeout_ms']} ms"
        )
        print(
            f"  N={r['n']:3d} {cfg:34s} p_opt {r['p_opt_mean']:.3f} [{r['p_opt_ci95_lo']:.3f}, "
            f"{r['p_opt_ci95_hi']:.3f}] réplicas {r['p_opt_min_replica']:.3f}–{r['p_opt_max_replica']:.3f}"
            f" fact {r['frac_feasible_mean']:.2f}"
        )


if __name__ == "__main__":
    main()
