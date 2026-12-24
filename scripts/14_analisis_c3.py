"""Fase 2, etapa C3 (λ intermedia): análisis con el criterio FIJADO ANTES de lanzar nada en la QPU.

Pregunta: ¿alguna λ entre la crítica y la max-min da más lecturas óptimas que LOS DOS extremos?
Contraste principal (solo N = 6, el único tamaño con potencia): para cada chain strength y cada λ intermedia
(4 × 2 = 8 comparaciones), diferencia de p_opt por lote emparejado (mismo gauge) frente a cada extremo, con un
test de permutación de signos. «Mejora» exige diferencia media > 0 y p < 0,05/8 frente a los dos extremos.
N = 10 (p_1 %) y N = 20 (calidad de las factibles) son descriptivos: no se decide nada con ellos.

Uso:  uv run --extra bench python scripts/14_analisis_c3.py              # QPU real → results/qpu/c3_summary.csv
      uv run --extra bench python scripts/14_analisis_c3.py --sim 0      # ensayo con una réplica del sustituto
"""

from __future__ import annotations

import argparse
import csv
import importlib
import json

import numpy as np

from quantum_traffic.bench.metrics import at_target
from quantum_traffic.bench.qpu import QPU_DIR
from quantum_traffic.bench.qpu_run import C3_LAMS, CS_SPECS

ALPHA = 0.05 / 8
FLIPS = 50_000
ENDS = (C3_LAMS[0], C3_LAMS[-1])


def paired_p(diff: np.ndarray, rng: np.random.Generator) -> float:
    """p bilateral del test de permutación de signos sobre las diferencias por lote."""
    signs = rng.choice((-1.0, 1.0), (FLIPS, len(diff)))
    null = np.abs((signs * diff).mean(axis=1))
    return float((1 + (null >= abs(diff.mean()) - 1e-12).sum()) / (FLIPS + 1))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--sim", type=int, metavar="RÉPLICA", help="usa el sustituto (σ = 0,01, 10⁴ barridos)"
    )
    a = ap.parse_args()
    rate_ci = importlib.import_module("13_analisis_c1").rate_ci
    root = QPU_DIR if a.sim is None else QPU_DIR / "sim" / f"c3_s0.01_w10000_r{a.sim}"
    plan = json.loads((QPU_DIR / "c3_plan.json").read_text())
    rng = np.random.default_rng(20261223)
    by_cfg: dict[tuple, list[dict]] = {}
    for c in plan["calls"]:
        run = json.loads((root / "runs" / f"c3_{c['call_id']}.json").read_text())
        assert run["status"] == "done"
        assert run["real"] == (a.sim is None)
        by_cfg.setdefault((c["n"], c["cs_spec"], c["lam_spec"]), []).append(run)
    rows, opt = [], {}
    for (n, cs, lam), runs in by_cfg.items():
        runs.sort(key=lambda r: r["call"]["batch"])
        cost = np.array([r["costs"] for r in runs])
        feas = np.array([r["violations"] for r in runs]) == 0
        best = runs[0]["best_known"]
        o, fc = feas & at_target(cost, best), cost[feas] / best
        opt[(n, cs, lam)] = o.mean(axis=1)
        f_m, f_lo, f_hi = rate_ci(feas, rng)
        o_m, o_lo, o_hi = rate_ci(o, rng)
        rows.append(
            {
                "n": n,
                "cs": cs,
                "lam": lam,
                "lam_value": runs[0]["call"]["lam_value"],
                "reads": cost.size,
                "frac_feasible": f_m,
                "feas_lo": f_lo,
                "feas_hi": f_hi,
                "p_opt": o_m,
                "p_opt_lo": o_lo,
                "p_opt_hi": o_hi,
                "p_1pct": (feas & at_target(cost, 1.01 * best)).mean(),
                "mean_ratio": fc.mean() if len(fc) else None,
                "best_ratio": fc.min() if len(fc) else None,
                "chain_break_frac": np.mean([r["chain_break_frac"] for r in runs]),
                "p_vs_critical": None,
                "p_vs_maxmin": None,
                "improves": None,
            }
        )
    for r in rows:
        if r["n"] == 6 and r["lam"] not in ENDS:
            d = [opt[(6, r["cs"], r["lam"])] - opt[(6, r["cs"], e)] for e in ENDS]
            p = [paired_p(x, rng) for x in d]
            r["p_vs_critical"], r["p_vs_maxmin"] = p
            r["improves"] = all(x.mean() > 0 and q < ALPHA for x, q in zip(d, p, strict=True))
    print("SUSTITUTO, no la QPU" if a.sim is not None else "QPU real")
    for r in sorted(rows, key=lambda r: (r["n"], CS_SPECS.index(r["cs"]), r["lam_value"])):
        t = (
            ""
            if r["improves"] is None
            else (
                f" | p frente a extremos {r['p_vs_critical']:.4f} "
                f"{r['p_vs_maxmin']:.4f} {'MEJORA' if r['improves'] else ''}"
            )
        )
        q = "—" if r["mean_ratio"] is None else f"{r['mean_ratio']:.3f} mejor {r['best_ratio']:.3f}"
        print(
            f"  n{r['n']:<3}{r['cs']:5s}{r['lam']:15s} fact {r['frac_feasible']:.3f} p_opt {r['p_opt']:.4f} "
            f"[{r['p_opt_lo']:.4f}–{r['p_opt_hi']:.4f}] p_1% {r['p_1pct']:.4f} media {q}{t}"
        )
    print(f"→ λ intermedia mejora a los dos extremos en N = 6: {any(r['improves'] for r in rows)}")
    if a.sim is None:
        with open(QPU_DIR / "c3_summary.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    main()
