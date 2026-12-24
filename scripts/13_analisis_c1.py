"""Fase 2, B5: análisis de la campaña C1 en la QPU real (sin conexión; solo lee ``results/qpu/runs``).

Por configuración (10 lotes × 100 lecturas, un gauge por lote):
- factibilidad, p_opt y p_1 % con IC95 %: bootstrap jerárquico (lotes y lecturas); si no hay ningún acierto,
  cota superior de Wilson (el bootstrap daría un intervalo degenerado [0, 0]);
- calidad de las factibles frente a la mejor conocida y frente al AZAR (asignación factible uniforme);
- tipo de fallo: vehículos sin ruta o con más de una;
- predicción registrada del sustituto (σ = 0,01) y SA sobre la QUBO sin incrustar (``summary.csv``).

Las muestras lógicas se reconstruyen de las físicas y se comprueba que dan los costes guardados.

Uso:  uv run --extra bench python scripts/13_analisis_c1.py
Salida: results/qpu/c1_summary.csv
"""

from __future__ import annotations

import csv
import itertools
import json
import math

import numpy as np

from quantum_traffic.bench.cache import RESULTS, seed_for
from quantum_traffic.bench.metrics import at_target, tts
from quantum_traffic.bench.problem import Instance
from quantum_traffic.bench.qpu import QPU_DIR
from quantum_traffic.bench.qpu_run import load_fixed_embedding, unembed_majority

BOOT = 2000
RANDOM_READS = 200_000
OUT = QPU_DIR / "c1_summary.csv"


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float, float]:
    p, d = k / n, 1 + z * z / n
    c, w = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - w), min(1.0, c + w)


def rate_ci(hits: np.ndarray, rng: np.random.Generator) -> tuple[float, float, float]:
    """Media e IC95 % de ``hits`` (lotes × lecturas)."""
    B, R = hits.shape
    k = int(hits.sum())
    if k in (0, B * R):
        return k / (B * R), *wilson(k, B * R)
    b = rng.integers(0, B, (BOOT, B))
    # remuestrear R lecturas de un lote = binomial con la proporción del lote
    m = rng.binomial(R, hits.mean(axis=1)[b]).mean(axis=1) / R
    return k / (B * R), float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def random_costs(inst: Instance, rng: np.random.Generator) -> np.ndarray:
    """Costes de asignaciones factibles uniformes: enumeración completa si cabe, si no muestreo."""
    if inst.k**inst.n <= RANDOM_READS:
        A = np.array(list(itertools.product(range(inst.k), repeat=inst.n)))
    else:
        A = rng.integers(0, inst.k, (RANDOM_READS, inst.n))
    return np.concatenate([inst.cost_x(inst.to_x(a)) for a in np.array_split(A, 50)])


def logical_x(run: dict, inst: Instance, emb: dict) -> np.ndarray:
    def bits(s):
        return np.frombuffer(s.encode(), np.uint8).astype(np.int8) - 48

    phys = np.stack([bits(s) for s in run["physical_samples_gauged"]]) * 2 - 1
    phys = phys * (bits(run["gauge"]) * 2 - 1)[None, :]
    S, _ = unembed_majority(
        phys,
        run["qubits"],
        emb,
        inst.n_vars,
        seed_for({"call": run["call"]["call_id"], "what": "tiebreak"}),
    )
    X = ((S + 1) // 2).astype(np.int8)
    assert np.allclose(inst.cost_x(X), run["costs"], atol=1e-5)
    return X


def sa_unembedded() -> dict:
    """SA (1000 barridos) sobre la QUBO lógica con el mismo λ, una semilla (bloques B0–B3)."""
    with open(RESULTS / "bench" / "summary.csv") as f:
        return {
            (r["instance"], r["lam"]): r
            for r in csv.DictReader(f)
            if r["solver"] == "sa_qubo" and r["num_sweeps"] == "1000"
        }


def main() -> None:
    plan = json.loads((QPU_DIR / "campaign_plan.json").read_text())["C1"]
    pred = {
        (a["config_id"], a["num_sweeps"]): a
        for a in json.loads((QPU_DIR / "predictions.json").read_text())["aggregated"]
        if a["stage"] == "C1" and a["sigma"] == 0.01
    }
    sa = sa_unembedded()
    rng = np.random.default_rng(20261222)
    by_cfg: dict[str, list[dict]] = {}
    for c in plan["calls"]:
        run = json.loads((QPU_DIR / "runs" / f"c1_{c['call_id']}.json").read_text())
        assert run["real"], "solo lecturas de la QPU real"
        assert run["status"] == "done", f"{c['call_id']}: {run['status']}"
        by_cfg.setdefault(c["config_id"], []).append(run)
    insts, rand, embs, rows = {}, {}, {}, []
    for cfg, runs in by_cfg.items():
        c = runs[0]["call"]
        if c["n"] not in insts:
            insts[c["n"]] = Instance.load(c["n"])
            rand[c["n"]] = random_costs(insts[c["n"]], rng)
            embs[c["n"]] = load_fixed_embedding(insts[c["n"]])
        inst, rc, best = insts[c["n"]], rand[c["n"]], runs[0]["best_known"]
        X = np.concatenate([logical_x(r, inst, embs[c["n"]]) for r in runs])
        per_vehicle = X.reshape(len(X), inst.n, inst.k).sum(axis=2)
        cost = np.array([r["costs"] for r in runs])
        feas = np.array([r["violations"] for r in runs]) == 0
        opt, p1 = feas & at_target(cost, best), feas & at_target(cost, 1.01 * best)
        fc = cost[feas]
        t = sum(r["timing_us"]["qpu_access_time"] for r in runs) / 1e6
        f_m, f_lo, f_hi = rate_ci(feas, rng)
        o_m, o_lo, o_hi = rate_ci(opt, rng)
        # mejor de tantas asignaciones al azar como lecturas ha hecho la QPU (mediana de 500 repeticiones)
        rb = np.median([rng.choice(rc, cost.size).min() for _ in range(500)]) / best
        p, q = pred[(cfg, 1000)], pred[(cfg, 10000)]
        s = sa.get((inst.name, c["lam_spec"]))
        rows.append(
            {
                "config_id": cfg,
                "n": c["n"],
                "lam": c["lam_spec"],
                "cs": c["cs_spec"],
                "reads": cost.size,
                "qpu_access_time_s": t,
                "frac_feasible": f_m,
                "feas_lo": f_lo,
                "feas_hi": f_hi,
                "feas_batch_min": feas.mean(axis=1).min(),
                "feas_batch_max": feas.mean(axis=1).max(),
                "p_opt": o_m,
                "p_opt_lo": o_lo,
                "p_opt_hi": o_hi,
                "p_1pct": p1.mean(),
                "best_ratio": fc.min() / best if len(fc) else None,
                "mean_ratio": fc.mean() / best if len(fc) else None,
                "median_ratio": np.median(fc) / best if len(fc) else None,
                "chain_break_frac": np.mean([r["chain_break_frac"] for r in runs]),
                "vehicles_none": (per_vehicle == 0).mean(),
                "vehicles_multi": (per_vehicle > 1).mean(),
                "tts99_qpu_s": tts(t / cost.size, o_m),
                "random_p_opt": at_target(rc, best).mean(),
                "random_mean_ratio": rc.mean() / best,
                "random_best_ratio": rb,
                "selfish_ratio": inst.cost(inst.selfish()) / best,
                "pred_feas": p["frac_feasible"]["mean"],
                "pred_p_opt": p["p_opt"]["mean"],
                "pred_mean_ratio": p["mean_ratio_feasible"]["mean"],
                "pred_chain_break": p["mean_chain_break_frac"]["mean"],
                "pred10k_feas": q["frac_feasible"]["mean"],
                "pred10k_p_opt": q["p_opt"]["mean"],
                "sa_feas": s and s["frac_feasible"],
                "sa_p_opt": s and s["p_opt"],
                "sa_mean_ratio": s and s["mean_ratio_feasible"],
                "sa_t_per_read_s": s and s["t_per_read_s"],
            }
        )
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    def g(v, d=3):
        return "—" if v in (None, "") else f"{float(v):.{d}f}"

    print(
        f"{'config':18s} fact [IC]              p_opt [IC]               media  mejor | azar media mejor |"
        " pred fact p_opt media | SA fact p_opt media | cad.rotas sin/multi"
    )
    for r in rows:
        print(
            f"{r['config_id'][:-4]:18s} {g(r['frac_feasible'])} [{g(r['feas_lo'])},{g(r['feas_hi'])}] "
            f"{g(r['p_opt'], 4)} [{g(r['p_opt_lo'], 4)},{g(r['p_opt_hi'], 4)}] {g(r['mean_ratio'])} "
            f"{g(r['best_ratio'])} | {g(r['random_mean_ratio'])} {g(r['random_best_ratio'])} | "
            f"{g(r['pred_feas'])} {g(r['pred_p_opt'], 4)} {g(r['pred_mean_ratio'])} | "
            f"{g(r['sa_feas'])} {g(r['sa_p_opt'], 4)} {g(r['sa_mean_ratio'])} | {g(r['chain_break_frac'])}"
            f" {g(r['vehicles_none'])}/{g(r['vehicles_multi'])}"
        )
    print(
        "azar p_opt:",
        {r["n"]: r["random_p_opt"] for r in rows},
        "egoísta:",
        {r["n"]: round(r["selfish_ratio"], 3) for r in rows},
    )
    print(f"QPU C1: {sum(r['qpu_access_time_s'] for r in rows):.4f} s → {OUT.name}")


if __name__ == "__main__":
    main()
