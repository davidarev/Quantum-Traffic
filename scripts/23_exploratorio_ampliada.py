"""Campaña ampliada: análisis EXPLORATORIOS y comprobaciones. No sustituye a los criterios de ``17``.

Escrito mientras se ejecutaba la etapa D y antes de mirar ningún resultado de D–G, a propuesta de la auditoría.
Cambio posterior: los aciertos por segundo de E usan el tiempo de QPU medido y no el estimado.

consumo  llamadas, tiempo de QPU y estado de los ficheros
D  permutación exacta; por franja (10 unidades); test de signos; dejar una instancia fuera; solo instancias en
   las que la banda cae de verdad entre los extremos (max-min / crítico > 1,5 y ≥ 2); potencia por tamaño
E  tabla por instancia; aciertos por segundo de QPU (un anneal largo cuesta más)
F  IC por lotes
G  las 8 combinaciones de C3 y diferencia G − C3 emparejada por lote (mismo gauge)
pred  error frente al sustituto

Uso:  uv run --extra bench python scripts/23_exploratorio_ampliada.py consumo D E F G pred
"""

from __future__ import annotations

import argparse
import csv
import importlib
import json
from collections import Counter

import numpy as np

from quantum_traffic.bench.cache import RESULTS
from quantum_traffic.bench.qpu import QPU_DIR
from quantum_traffic.bench.qpu_run import CS_SPECS, read_run

main17 = importlib.import_module("17_analisis_ampliada")
BAND, ENDS = main17.BAND, main17.ENDS
RNG = np.random.default_rng(20261223)


def exact_p(d: np.ndarray) -> float:
    n = len(d)
    signs = 1 - 2 * ((np.arange(2**n, dtype=np.int64)[:, None] >> np.arange(n)) & 1).astype(np.int8)
    return float((np.abs(signs @ d) >= abs(d.sum()) - 1e-9).mean())


def ci(x: np.ndarray) -> str:
    m = x[RNG.integers(0, len(x), (10_000, len(x)))].mean(axis=1)
    return f"[{100 * np.percentile(m, 2.5):+.2f}, {100 * np.percentile(m, 97.5):+.2f}]"


def consumo() -> None:
    log = [json.loads(x) for x in (QPU_DIR / "usage_log.jsonl").read_text().splitlines()]
    for stage in "DFEG":
        plan = json.loads((QPU_DIR / f"ext_{stage.lower()}_plan.json").read_text())
        e = [x for x in log if x["stage"] == stage]
        ids = Counter(x["call_id"] for x in e)
        files = list((QPU_DIR / "runs").glob(f"{stage.lower()}_*.json.gz"))
        ok = sum(read_run(p)["status"] == "done" for p in files)
        used = sum(x["qpu_access_time_s"] or 0 for x in e)
        same = set(ids) == {c["call_id"] for c in plan["calls"]}
        over = max((x["qpu_access_time_s"] / x["est_qpu_s"] for x in e), default=0)
        print(
            f"{stage}: {len(e)}/{plan['n_calls']} llamadas, {len(e) - len(ids)} repetidas, "
            f"{ok}/{len(files)} ficheros completos, coincide con el plan: {same}; {used:.3f} s "
            f"(estimado {plan['est_qpu_total_s']:.2f}); peor llamada × {over:.3f} de lo estimado"
        )
    print(f"acumulado {sum(x['qpu_access_time_s'] or 0 for x in log):.3f} s")


def stage_d() -> None:
    rows = main17.rows_of("D", main17.load("D", False))
    p = {(r["instance"], r["cs"], r["lam"]): r["p_opt"] for r in rows}
    feas = {(r["instance"], r["cs"], r["lam"]): r["frac_feasible"] for r in rows}
    insts = sorted({r["instance"] for r in rows})
    refs = json.loads((RESULTS / "ext" / "references_ext.json").read_text())
    ratio = np.array([refs[i]["lam_maxmin"] / refs[i]["lam_critical"] for i in insts])
    lams = ("critical", "critical_x1.25", "critical_x1.5", "critical_x2", "maxmin")
    print("p_opt % / factibles %, media de instancias")
    for n in ("_n6_", "_n8_"):
        for cs in CS_SPECS:
            s = [i for i in insts if n in i]
            print(
                f"  {n.strip('_')} {cs:5s}"
                + " ".join(
                    f"{x}: {100 * np.mean([p[(i, cs, x)] for i in s]):.2f}/"
                    f"{100 * np.mean([feas[(i, cs, x)] for i in s]):.0f}"
                    for x in lams
                )
            )
    franja = np.array([i.rsplit("_", 1)[1] for i in insts])
    for cs in CS_SPECS:
        band = np.array([np.mean([p[(i, cs, x)] for x in BAND]) for i in insts])
        for end in ENDS:
            d = band - np.array([p[(i, cs, end)] for i in insts])
            by_w = np.array([d[franja == w].mean() for w in sorted(set(franja))])
            loo = [np.delete(d, k).mean() for k in range(len(d))]
            nz = d[d != 0]
            sig = np.sign(nz)
            print(
                f"  {cs} frente a {end}: {100 * d.mean():+.2f} {ci(d)} p exacta {exact_p(d):.5f}; por franja "
                f"{exact_p(by_w):.4f}; signos {(d > 0).sum()}+/{(d < 0).sum()}− p {exact_p(sig):.4f}; sin una "
                f"instancia entre {100 * min(loo):+.2f} y {100 * max(loo):+.2f}"
            )
            for lo in (1.5, 2.0):
                m = ratio > lo if lo == 1.5 else ratio >= lo
                print(
                    f"      max-min/crítico > {lo}: n={m.sum()} {100 * d[m].mean():+.2f} p {exact_p(d[m]):.5f}"
                )
    print("por instancia (banda − crítico, banda − max-min, puntos):")
    for i, r in zip(insts, ratio, strict=True):
        cells = []
        for cs in CS_SPECS:
            b = np.mean([p[(i, cs, x)] for x in BAND])
            cells.append(
                f"{cs} {100 * b:5.2f} ({100 * (b - p[(i, cs, 'critical')]):+.2f}, "
                f"{100 * (b - p[(i, cs, 'maxmin')]):+.2f})"
            )
        print(f"  {i[7:]:14s} razón {r:.2f} | " + " | ".join(cells))


def stage_e() -> None:
    log = [json.loads(x) for x in (QPU_DIR / "usage_log.jsonl").read_text().splitlines()]
    used = {x["call_id"]: x["qpu_access_time_s"] for x in log if x["stage"] == "E"}  # medido
    data = main17.load("E", False)
    insts = sorted({k[0] for k in data})
    print(f"  p_opt % por instancia {[i[7:] for i in insts]}; aciertos por segundo de QPU")
    for sched in ("a1", "a5", "a20", "a100", "a500", "p0.25", "p0.35", "p0.45"):
        v = [
            data[(i, next(c for (j, c) in data if j == i and c.endswith("-" + sched)))]
            for i in insts
        ]
        t = np.mean([used[x["call"].call_id] / x["call"].reads for y in v for x in y])
        opt = [np.mean([x["p_opt"] for x in y]) for y in v]
        feas = np.mean([x["feas"] for y in v for x in y])
        ratio = np.nanmean([x["ratio"] for y in v for x in y])
        print(
            f"  {sched:6s}"
            + " ".join(f"{100 * o:6.2f}" for o in opt)
            + f" | media {100 * np.mean(opt):.2f} fact {100 * feas:.0f} ratio {ratio:.3f} | "
            f"{np.mean(opt) / t:.0f} aciertos/s"
        )


def stage_f() -> None:
    for (inst, cfg), v in sorted(main17.load("F", False).items()):
        o, f = (np.array([x[k] for x in v]) for k in ("p_opt", "feas"))
        r = np.nanmean([x["ratio"] for x in v]) if f.any() else np.nan
        print(
            f"  {inst[7:]:8s}{cfg.split('-')[2]:10s} p_opt {100 * o.mean():5.2f} {ci(o)} fact "
            f"{100 * f.mean():5.1f} {ci(f)} ratio {r:.3f} rotas {100 * np.mean([x['breaks'] for x in v]):.2f}"
        )


def stage_g() -> None:
    def opt(rows):
        return {
            (v[0]["call"].cs_spec, v[0]["call"].lam_spec): np.array([x["p_opt"] for x in v])
            for v in rows.values()
        }

    g = opt(main17.load("G", False))
    c3 = {}
    for c in json.loads((QPU_DIR / "c3_plan.json").read_text())["calls"]:
        if c["n"] == 6:
            r = json.loads((QPU_DIR / "runs" / f"c3_{c['call_id']}.json").read_text())
            hit = (np.array(r["violations"]) == 0) & main17.at_target(
                np.array(r["costs"]), r["best_known"]
            )
            c3.setdefault((c["cs_spec"], c["lam_spec"]), {})[c["batch"]] = hit.mean()
    print("  cadena, λ: G %, C3 %, G − C3 [IC95] p; mejora frente a los dos extremos en G")
    diffs = []
    for k in g:
        old = np.array([c3[k][b] for b in range(len(g[k]))])
        d = g[k] - old
        diffs.append(d)
        extra = ""
        if k[1] not in ENDS:
            q = [exact_p(g[k] - g[(k[0], e)]) for e in ENDS]
            up = all((g[k] - g[(k[0], e)]).mean() > 0 for e in ENDS)
            extra = f"p {q[0]:.5f} / {q[1]:.5f} {'MEJORA' if up and max(q) < 0.05 / 8 else ''}"
        print(
            f"  {k[0]:5s}{k[1]:15s}{100 * g[k].mean():6.2f} {100 * old.mean():6.2f} "
            f"{100 * d.mean():+.2f} {ci(d)} p {exact_p(d):.3f} | {extra}"
        )
    d = np.mean(diffs, axis=0)
    print(f"  media de las 12: {100 * d.mean():+.2f} {ci(d)} p {exact_p(d):.4f} (20 lotes)")


def pred() -> None:
    with open(QPU_DIR / "predictions_ext.csv") as f:
        P = {(r["stage"], r["instance"], r["config_id"]): r for r in csv.DictReader(f)}
    for stage in "DFE":
        path = QPU_DIR / f"ext_{stage.lower()}_summary.csv"
        if not path.exists():
            continue
        with open(path) as f:
            rows = [(r, P[(stage, r["instance"], r["config_id"])]) for r in csv.DictReader(f)]
        for key in ("frac_feasible", "p_opt"):
            d = np.array([float(r[key]) - float(q[key]) for r, q in rows])
            x, y = (np.array([float(z[k][key]) for z in rows]) for k in (0, 1))
            print(
                f"  {stage} {key}: medido − predicho {100 * d.mean():+.2f} puntos, error medio "
                f"{100 * np.abs(d).mean():.2f}, correlación {np.corrcoef(x, y)[0, 1]:.2f}"
            )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("steps", nargs="+", choices=["consumo", "D", "E", "F", "G", "pred"])
    for step in ap.parse_args().steps:
        print(f"== {step} (exploratorio)" if step in "DEFG" else f"== {step}")
        {
            "consumo": consumo,
            "D": stage_d,
            "E": stage_e,
            "F": stage_f,
            "G": stage_g,
            "pred": pred,
        }[step]()
