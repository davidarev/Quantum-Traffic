"""Campaña ampliada: análisis con los criterios FIJADOS ANTES de lanzar nada en la QPU.

D (principal): unidad = instancia. Para cada chain strength, p_opt medio de la banda λ crítico × 1,25–1,5
    frente a λ crítico + 1 s y frente a max-min; test de permutación de signos entre instancias. 4
    comparaciones: «se confirma» si la diferencia es > 0 y p < 0,05/4 frente a LOS DOS extremos.
E: cada programa de anneal frente a 20 µs, emparejado por (instancia, lote); 7 comparaciones, p < 0,05/7.
   Solo vale para las 5 instancias medidas.
F: descriptivo (sin test).
G: mismo criterio que C3, sobre los datos de otro día, y diferencia de p_opt con C3 por configuración.

Uso:  uv run --extra bench python scripts/17_analisis_ampliada.py [--sim] [--stages D E F G]
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict

import numpy as np

from quantum_traffic.bench.metrics import at_target
from quantum_traffic.bench.qpu import QPU_DIR
from quantum_traffic.bench.qpu_run import CS_SPECS, calls_of, read_run

BAND = ("critical_x1.25", "critical_x1.5")
ENDS = ("critical", "maxmin")
FLIPS = 100_000


def perm_p(diff: np.ndarray, rng: np.random.Generator) -> float:
    """p bilateral: permutación de signos de las diferencias."""
    signs = rng.choice((-1.0, 1.0), (FLIPS, len(diff)))
    null = np.abs(signs @ diff) / len(diff)
    return float((1 + (null >= abs(diff.mean()) - 1e-12).sum()) / (FLIPS + 1))


def load(stage: str, sim: bool) -> dict:
    """{(instancia, config_id): {"call": …, p_opt/feas/ratio por lote}}"""
    plan = json.loads((QPU_DIR / f"ext_{stage.lower()}_plan.json").read_text())
    found = {}
    if sim:
        for p in (QPU_DIR / "sim" / f"ext_{stage.lower()}").glob("part*/runs/*"):
            found[p.name] = p
    out = defaultdict(list)
    for c in calls_of(plan):
        name = f"{c.file_stem}.json.gz"
        r = read_run(found[name] if sim else QPU_DIR / "runs" / name)
        assert r["status"] == "done" and r["real"] == (not sim), name
        cost, feas = np.array(r["costs"]), np.array(r["violations"]) == 0
        ratio = cost[feas] / r["best_known"]
        out[(c.instance, c.config_id)].append(
            {
                "call": c,
                "batch": c.batch,
                "p_opt": float((feas & at_target(cost, r["best_known"])).mean()),
                "feas": float(feas.mean()),
                "ratio": float(ratio.mean()) if len(ratio) else np.nan,
                "breaks": float(np.mean(r["chain_break_frac"])),
            }
        )
    return {k: sorted(v, key=lambda x: x["batch"]) for k, v in out.items()}


def rows_of(stage: str, data: dict) -> list[dict]:
    rows = []
    for (inst, cfg), v in sorted(data.items()):
        c = v[0]["call"]
        rows.append(
            {
                "stage": stage,
                "instance": inst,
                "n": c.n,
                "config_id": cfg,
                "lam": c.lam_spec,
                "cs": c.cs_spec,
                "schedule": c.config_id.rsplit("-", 1)[1],
                "reads": sum(x["call"].reads for x in v),
                "p_opt": np.mean([x["p_opt"] for x in v]),
                "frac_feasible": np.mean([x["feas"] for x in v]),
                "mean_ratio": np.nanmean([x["ratio"] for x in v])
                if any(x["ratio"] == x["ratio"] for x in v)
                else None,
                "chain_break_frac": np.mean([x["breaks"] for x in v]),
            }
        )
    return rows


def analyse_d(rows: list[dict], rng: np.random.Generator) -> None:
    p = {(r["instance"], r["cs"], r["lam"]): r["p_opt"] for r in rows}
    insts = sorted({r["instance"] for r in rows})
    for cs in CS_SPECS:
        band = np.array([np.mean([p[(i, cs, x)] for x in BAND]) for i in insts])
        results = []
        for end in ENDS:
            d = band - np.array([p[(i, cs, end)] for i in insts])
            q = perm_p(d, rng)
            results.append(d.mean() > 0 and q < 0.05 / 4)
            print(
                f"  {cs}: banda {band.mean():.4f} frente a {end}: {d.mean():+.4f} (p = {q:.5f}; mejor en "
                f"{(d > 0).sum()} de {len(insts)}; N=6 {d[['_n6_' in i for i in insts]].mean():+.4f}, "
                f"N=8 {d[['_n8_' in i for i in insts]].mean():+.4f})"
            )
        print(f"  → {cs}: {'SE CONFIRMA' if all(results) else 'no se confirma'}")


def analyse_e(data: dict, rng: np.random.Generator) -> None:
    by = defaultdict(dict)
    for (inst, cfg), v in data.items():
        by[cfg.rsplit("-", 1)[1]][inst] = np.array([x["p_opt"] for x in v])
    base = by.pop("a20")
    for sched, per in sorted(by.items()):
        d = np.concatenate([per[i] - base[i] for i in sorted(base)])
        q = perm_p(d, rng)
        ok = d.mean() > 0 and q < 0.05 / 7
        print(
            f"  {sched:6s} p_opt {np.mean([per[i].mean() for i in base]):.4f}; frente a a20 {d.mean():+.4f} "
            f"(p = {q:.5f}; mejor en {sum(per[i].mean() > base[i].mean() for i in base)} de {len(base)}) "
            f"{'MEJORA' if ok else ''}"
        )


def analyse_g(data: dict, rng: np.random.Generator) -> None:
    opt = {
        (v[0]["call"].cs_spec, v[0]["call"].lam_spec): np.array([x["p_opt"] for x in v])
        for v in data.values()
    }
    for cs in CS_SPECS:
        for lam in BAND:
            d = [opt[(cs, lam)] - opt[(cs, e)] for e in ENDS]
            q = [perm_p(x, rng) for x in d]
            ok = all(x.mean() > 0 and y < 0.05 / 8 for x, y in zip(d, q, strict=True))
            print(
                f"  {cs} {lam}: p_opt {opt[(cs, lam)].mean():.4f} (p = {q[0]:.4f}, {q[1]:.4f}) "
                f"{'MEJORA' if ok else ''}"
            )
    with open(QPU_DIR / "c3_summary.csv") as f:
        c3 = {(r["cs"], r["lam"]): float(r["p_opt"]) for r in csv.DictReader(f) if r["n"] == "6"}
    diff = [opt[k].mean() - c3[k] for k in c3]
    print(f"  frente a C3: diferencia media {np.mean(diff):+.4f}, máxima {max(diff, key=abs):+.4f}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", action="store_true")
    ap.add_argument("--stages", nargs="+", default=["D", "E", "F", "G"])
    a = ap.parse_args()
    rng = np.random.default_rng(20261224)
    print("SUSTITUTO, no la QPU" if a.sim else "QPU real")
    for stage in a.stages:
        data = load(stage, a.sim)
        rows = rows_of(stage, data)
        print(f"== {stage}: {len(rows)} configuraciones, {sum(r['reads'] for r in rows)} lecturas")
        if stage == "D":
            analyse_d(rows, rng)
        elif stage == "E":
            analyse_e(data, rng)
        elif stage == "G":
            analyse_g(data, rng)
        else:
            for r in sorted(rows, key=lambda r: (r["n"], float(r["cs"].split("_x")[1]))):
                print(
                    f"  n{r['n']:<3} {r['cs']:10s} p_opt {r['p_opt']:.4f} fact {r['frac_feasible']:.3f} "
                    f"rotas {r['chain_break_frac']:.4f}"
                )
        name = QPU_DIR / ("sim" if a.sim else ".") / f"ext_{stage.lower()}_summary.csv"
        with open(name, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    main()
