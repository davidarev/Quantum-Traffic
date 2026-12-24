"""Fase 2: banco de pruebas sobre las instancias de Madrid (solo CPU en esta versión).

Etapas (por defecto, todas en este orden; cada ejecución se cachea en results/ y no se repite):
  cpu      referencias (egoísta, voraz, voraz + búsqueda local), exactos (enumeración, CP-SAT) y heurísticos
           (SA y Tabu de dwave-samplers sobre la QUBO penalizada; SA nativo sobre asignaciones).
  lambda   cotas de λ, λ crítico certificado con CP-SAT y barrido de λ con SA.
  rescale  efecto del reescalado al rango del hardware y del ruido de los coeficientes (modelo, sin QPU).
  summary  métricas frente a la mejor solución conocida → results/bench/summary.csv y references.json.

Uso:  uv run --extra bench python scripts/08_banco.py [--stages cpu lambda rescale summary] [--sizes 6 10 ...]
"""

from __future__ import annotations

import argparse
import csv
import json
import time

import numpy as np
from scipy.stats import kendalltau

from quantum_traffic.bench.cache import RESULTS, cached, write_json
from quantum_traffic.bench.classical import AssignmentSA, greedy, local_search, run_sa, run_tabu
from quantum_traffic.bench.exact import cpsat_assignment, critical_lambda, enumerate_costs
from quantum_traffic.bench.ising import H_RANGE, J_RANGE, all_spins, hardware_ising
from quantum_traffic.bench.metrics import summarize
from quantum_traffic.bench.problem import SIZES, Instance, lambda_bounds, penalized_terms
from quantum_traffic.bench.runs import BENCH, best_known, cached_run, lam_for, load_runs, record

WORKERS = 8
CPSAT_LIMIT = {6: 30, 10: 30, 20: 60, 50: 120, 100: 300, 200: 300, 500: 600, 1000: 600}
LAMBDA_DIR = RESULTS / "lambda"
RESCALE_DIR = RESULTS / "rescale"


def reads_for(n: int, small: int, large: int) -> int:
    return small if n <= 100 else large


# --- etapa cpu --------------------------------------------------------------------------------
def stage_cpu(inst: Instance) -> None:
    n = inst.n
    cached_run(
        inst, "selfish", {}, lambda s: {"wall_s": 0.0, "reads": 1} | record(inst, A=inst.selfish())
    )

    def _greedy(seed, ls):
        t0 = time.perf_counter()
        a = greedy(inst)
        if ls:
            a = local_search(inst, a)
        return {"wall_s": time.perf_counter() - t0, "reads": 1} | record(inst, A=a)

    cached_run(inst, "greedy", {}, lambda s: _greedy(s, False))
    gls = cached_run(inst, "greedy_ls", {}, lambda s: _greedy(s, True))

    if inst.k**n <= 2_000_000:

        def _enum(seed):
            t0 = time.perf_counter()
            A, costs = enumerate_costs(inst)
            j = int(costs.argmin())
            return {
                "wall_s": time.perf_counter() - t0,
                "reads": 1,
                "lower_bound": float(costs[j]),
                "n_feasible_states": len(costs),
                "second_best": float(np.partition(costs, 1)[1]),
            } | record(inst, A=A[j])

        cached_run(inst, "enumeration", {}, _enum)

    tl = CPSAT_LIMIT[n]

    def _cpsat(seed):
        r = cpsat_assignment(
            inst,
            time_limit=tl,
            workers=WORKERS,
            seed=seed % 2**31,
            hint=np.array(gls["best_assignment"]),
        )
        return {"reads": 1, **{k: v for k, v in r.items() if k != "assignment"}} | record(
            inst, A=np.array(r["assignment"])
        )

    cached_run(inst, "cpsat", {"time_limit_s": tl, "workers": WORKERS, "hint": "greedy_ls"}, _cpsat)

    # SA de dwave-samplers sobre la QUBO penalizada
    R = reads_for(n, 1000, 100)
    for lam in ("current", "maxmin", "per_vehicle"):
        for sweeps in (100, 1000, 10000):
            sa_qubo(inst, lam, sweeps, R)

    # Tabu de dwave-samplers
    for lam in ("maxmin", "per_vehicle"):
        for t_ms in (10, 100, 1000):
            Rt = 30 if t_ms == 1000 else 100
            Rt = Rt if n <= 100 else min(Rt, 30)

            def _tabu(seed, lam=lam, t_ms=t_ms, Rt=Rt):
                X, wall = run_tabu(inst, lam_for(inst, lam), Rt, t_ms, seed)
                return {"wall_s": wall, "reads": Rt} | record(inst, X=X)

            cached_run(inst, "tabu_qubo", {"lam": lam, "timeout_ms": t_ms, "num_reads": Rt}, _tabu)

    # SA nativo (restricción «una ruta por vehículo» siempre satisfecha)
    asa = None
    for sweeps in (10, 100, 1000):

        def _asa(seed, sweeps=sweeps):
            nonlocal asa
            asa = asa or AssignmentSA(inst)
            A, wall = asa.sample(100, sweeps, seed)
            return {"wall_s": wall, "reads": 100} | record(inst, A=A)

        cached_run(inst, "sa_assign", {"num_sweeps": sweeps, "num_reads": 100}, _asa)


def sa_qubo(inst: Instance, lam: str, sweeps: int, R: int, critical: float | None = None) -> dict:
    def _sa(seed):
        X, wall = run_sa(inst, lam_for(inst, lam, critical), R, sweeps, seed)
        return {"wall_s": wall, "reads": R} | record(inst, X=X)

    return cached_run(inst, "sa_qubo", {"lam": lam, "num_sweeps": sweeps, "num_reads": R}, _sa)


# --- etapa lambda ------------------------------------------------------------------------------
def critical_for(inst: Instance) -> dict | None:
    """λ crítico certificado (solo si el óptimo está probado y la instancia es pequeña)."""
    path = LAMBDA_DIR / f"critical_{inst.name}.json"
    if path.exists():
        return json.loads(path.read_text())
    bk = best_known(inst)
    if not bk["proven"] or inst.n > 50:
        return None
    print(f"  · {inst.name}: λ crítico con CP-SAT ...", flush=True)
    r = critical_lambda(inst, bk["best_cost"], time_limit=120, workers=WORKERS)
    return cached(path, lambda: r | {"best_cost": bk["best_cost"]})


def stage_lambda(inst: Instance) -> dict:
    lb = lambda_bounds(inst)
    crit = critical_for(inst)
    pv = lb["per_vehicle"]
    info = {
        "instance": inst.name,
        "n": inst.n,
        "lam_current": lb["current"],
        "lam_maxmin": lb["maxmin"],
        "lam_per_vehicle_median": float(np.median(pv)),
        "lam_per_vehicle_max": float(pv.max()),
        "n_vehicles_lam_zero": int((pv < 1e-9).sum()),
        "lam_critical": crit["lam_critical"] if crit else None,
        "lam_critical_certified": crit["certified"] if crit else None,
    }
    # compresión de los acoplos de coste en unidades del hardware para cada λ
    s = inst.S[np.triu_indices(inst.n_vars, 1)]
    s = s[s > 0]
    specs = ["current", "maxmin", "per_vehicle"] + (["critical"] if crit else [])
    for spec in specs:
        lam = lam_for(inst, spec, crit["lam_critical"] if crit else None)
        lin, quad, off = penalized_terms(inst, lam)
        h, _, factor, _ = hardware_ising(lin, quad, off)
        info[f"hw_factor_{spec}"] = factor
        info[f"hw_Jcost_median_{spec}"] = float(np.median(s / 4 / factor))
        info[f"hw_Jcost_frac_below_0.01_{spec}"] = float(np.mean(s / 4 / factor < 0.01))
        info[f"hw_h_max_{spec}"] = float(np.abs(h).max())
    # barrido de λ con SA (mismo cacheo que la etapa cpu)
    if inst.n <= 100:
        extra = ["maxmin_x0.5", "maxmin_x0.25", "maxmin_x0.1"]
        for spec in specs + extra:
            sa_qubo(inst, spec, 1000, 1000, crit["lam_critical"] if crit else None)
    write_json(LAMBDA_DIR / f"bounds_{inst.name}.json", info)
    return info


# --- etapa rescale -----------------------------------------------------------------------------
SIGMAS = (0.0, 0.005, 0.01, 0.02, 0.03, 0.05)


def _energies(S: np.ndarray, h: np.ndarray, Jsym: np.ndarray) -> np.ndarray:
    Sf = S.astype(float)
    return Sf @ h + 0.5 * ((Sf @ Jsym) * Sf).sum(axis=1)


def stage_rescale(inst: Instance, trials: int = 100, top_k: int = 20) -> list[dict]:
    """Modelo de ruido gaussiano sobre (h, J) ya reescalados: ¿sigue siendo el óptimo el estado de menor
    energía? Exacto sobre todo el espacio factible (N ≤ 10) y sobre todo el espacio binario (N = 6)."""
    path = RESCALE_DIR / f"rescale_{inst.name}.json"
    if path.exists():
        return json.loads(path.read_text())
    print(f"  · {inst.name}: reescalado y ruido ...", flush=True)
    A, costs = enumerate_costs(inst)
    order = np.argsort(costs)
    opt, top = order[0], order[:top_k]
    Sfeas = 2 * inst.to_x(A).astype(np.int8) - 1
    Sall = all_spins(inst.n_vars) if inst.n_vars <= 20 else None
    crit = critical_for(inst)
    rows = []
    rng = np.random.default_rng(20261221 + inst.n)
    for spec in ["current", "maxmin", "per_vehicle"] + (["critical"] if crit else []):
        lam = lam_for(inst, spec, crit["lam_critical"] if crit else None)
        lin, quad, off = penalized_terms(inst, lam)
        h, (r, c, J), factor, _ = hardware_ising(lin, quad, off)
        Jsym = np.zeros((inst.n_vars,) * 2)
        Jsym[r, c] = J
        Jsym[c, r] = J
        gap_hw = (costs[order[1]] - costs[order[0]]) / factor
        for sigma in SIGMAS:
            hits, ranks, taus, ratios, gs_feas, gs_opt = [], [], [], [], [], []
            for _ in range(trials if sigma > 0 else 1):
                hn = h + rng.normal(0, sigma, h.shape)
                Jn = J + rng.normal(0, sigma, J.shape)
                Jns = np.zeros_like(Jsym)
                Jns[r, c] = Jn
                Jns[c, r] = Jn
                E = _energies(Sfeas, hn, Jns)
                j = int(E.argmin())
                hits.append(j == opt)
                ranks.append(int((E < E[opt]).sum()))
                taus.append(kendalltau(costs[top], E[top]).statistic)
                ratios.append(costs[j] / costs[opt])
                if Sall is not None:
                    Ea = _energies(Sall, hn, Jns)
                    g = Sall[int(Ea.argmin())]
                    x = ((g + 1) // 2)[None, :]
                    gs_feas.append(inst.violations(x)[0] == 0)
                    gs_opt.append(gs_feas[-1] and inst.cost_x(x)[0] <= costs[opt] + 1e-6)
            rows.append(
                {
                    "instance": inst.name,
                    "n": inst.n,
                    "lam": spec,
                    "lam_value": float(np.max(lam)),
                    "hw_factor": factor,
                    "gap_1_2_hw": gap_hw,
                    "sigma": sigma,
                    "trials": len(hits),
                    "p_opt_lowest_feasible": float(np.mean(hits)),
                    "mean_rank_opt": float(np.mean(ranks)),
                    "kendall_tau_top": float(np.nanmean(taus)),
                    "mean_ratio_lowest_feasible": float(np.mean(ratios)),
                    "p_ground_feasible": float(np.mean(gs_feas)) if gs_feas else None,
                    "p_ground_opt": float(np.mean(gs_opt)) if gs_opt else None,
                }
            )
    write_json(path, rows)
    return rows


# --- etapa summary -----------------------------------------------------------------------------
def label(r: dict) -> str:
    skip = {
        "instance",
        "solver",
        "seed",
        "total_s",
        "costs",
        "violations",
        "best_cost",
        "best_assignment",
        "wall_s",
        "reads",
        "status",
        "lower_bound",
        "gap",
        "n_pairs",
        "time_limit_s",
        "workers",
        "n_feasible_states",
        "second_best",
        "hint",
        "cost",
    }
    p = {k: v for k, v in r.items() if k not in skip}
    return r["solver"] + ("(" + ", ".join(f"{k}={v}" for k, v in p.items()) + ")" if p else "")


def stage_summary(insts: list[Instance]) -> None:
    rows, refs = [], {}
    for inst in insts:
        if not load_runs(inst):
            continue
        bk = best_known(inst)
        refs[inst.name] = bk | {
            "n": inst.n,
            "n_vars": inst.n_vars,
            "selfish_cost": inst.cost(inst.selfish()),
            "lam_current": lambda_bounds(inst)["current"],
        }
        for r in load_runs(inst):
            reads = r["reads"]
            m = summarize(r["costs"], r["violations"], bk["best_cost"], r["wall_s"] / reads)
            rows.append(
                {
                    "instance": inst.name,
                    "n": inst.n,
                    "n_vars": inst.n_vars,
                    "solver": r["solver"],
                    "config": label(r),
                    "lam": r.get("lam"),
                    "num_sweeps": r.get("num_sweeps"),
                    "timeout_ms": r.get("timeout_ms"),
                    "wall_s": r["wall_s"],
                    "status": r.get("status"),
                    "lower_bound": r.get("lower_bound"),
                    "best_known": bk["best_cost"],
                    "best_known_proven": bk["proven"],
                }
                | m
            )
    write_json(BENCH / "references.json", refs)
    with open(BENCH / "summary.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"\nresults/bench/summary.csv: {len(rows)} filas")
    for name, bk in refs.items():
        print(
            f"\n== {name}: mejor conocida {bk['best_cost']:.1f} ({bk['source']}), cota {bk['lower_bound']}, "
            f"probada={bk['proven']}, egoísta {bk['selfish_cost']:.1f}"
        )
        print(
            f"   {'config':55s} {'fact':>5s} {'p_opt':>6s} {'p_1%':>6s} {'mejor':>7s} {'media':>7s} "
            f"{'s/lect':>8s} {'TTS99':>8s}"
        )
        for r in [r for r in rows if r["instance"] == name]:

            def f(x, fmt):
                return "—" if x in (None, float("inf")) else format(x, fmt)

            print(
                f"   {r['config'][:55]:55s} {r['frac_feasible']:5.2f} {r['p_opt']:6.3f} {r['p_1pct']:6.3f} "
                f"{f(r['best_ratio'], '7.4f')} {f(r['mean_ratio_feasible'], '7.4f')} "
                f"{r['t_per_read_s']:8.4f} {f(r['tts99_opt_s'], '8.3f')}"
            )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stages", nargs="+", default=["cpu", "lambda", "rescale", "summary"])
    ap.add_argument("--sizes", nargs="+", type=int, default=list(SIZES))
    a = ap.parse_args()
    insts = [Instance.load(n) for n in a.sizes]
    print(f"rangos de hardware supuestos: h {H_RANGE}, J {J_RANGE}")
    if "cpu" in a.stages:
        for inst in insts:
            print(f"[cpu] {inst.name}", flush=True)
            stage_cpu(inst)
    if "lambda" in a.stages:
        for inst in insts:
            print(f"[lambda] {inst.name}", flush=True)
            info = stage_lambda(inst)
            print(
                "   "
                + ", ".join(
                    f"{k}={v:.4g}" if isinstance(v, float) else f"{k}={v}"
                    for k, v in info.items()
                    if k.startswith(("lam_", "n_vehicles"))
                )
            )
    if "rescale" in a.stages:
        for inst in [i for i in insts if i.n <= 10]:
            stage_rescale(inst)
    if "summary" in a.stages:
        stage_summary(insts)


if __name__ == "__main__":
    main()
