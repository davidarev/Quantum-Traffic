"""Fase 2, B5: campaña de QPU con backend intercambiable (ver src/quantum_traffic/bench/qpu_run.py).

Modos (por defecto, --plan: dry-run, sin conexión y sin ejecutar nada):
  --plan              escribe results/qpu/campaign_plan.json y results/qpu/CAMPAIGN.md (prueba de humo,
                      campaña C1 con su hash y estimación de la etapa C2). Determinista.
  --backend sa_sim    ejecuta la prueba de humo (--stage smoke) o C1 (--stage C1) con el SUSTITUTO (SA sobre
                      el problema incrustado + ruido σ). Salida en results/qpu/sim/... (nunca en runs/).
  --predict           bloque B: predicciones del sustituto para C1 y la prueba de humo con varios σ, réplicas
                      y barridos → results/qpu/predictions.json.
  --smoke-test        **QPU real**: SOLO el plan exacto de la prueba de humo (1 llamada, tope 0,5 s).
  --predict-c3        predicciones del sustituto para la etapa C3 (λ intermedia) → predictions_c3.json.
  --backend qpu       **QPU real**: campaña C1 o C3 (--stage). Exige terminal interactivo y teclear el hash.

Uso:
  uv run --extra qpu --extra bench python scripts/10_campana_qpu.py --plan
  uv run --extra qpu --extra bench python scripts/10_campana_qpu.py --backend sa_sim --stage C1 --sigma 0.01
  uv run --extra qpu --extra bench python scripts/10_campana_qpu.py --backend qpu --stage C1   # en un terminal
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from quantum_traffic.bench.cache import write_json
from quantum_traffic.bench.qpu import QPU_DIR, load_solver_data
from quantum_traffic.bench.qpu_run import (
    C1_CAP_S,
    HARD_CAP_S,
    SMOKE_CAP_S,
    SOLVER_NAME,
    RunStore,
    SASimBackend,
    build_c1_plan,
    build_c3_plan,
    build_smoke_plan,
    calls_of,
    config_summary,
    estimate_c2,
    has_credentials,
    run_calls,
    run_campaign_real,
    run_smoke_test,
)

SIM_DIR = QPU_DIR / "sim"
PLAN_JSON = QPU_DIR / "campaign_plan.json"
CAMPAIGN_MD = QPU_DIR / "CAMPAIGN.md"
PREDICTIONS = QPU_DIR / "predictions.json"
C3_JSON = QPU_DIR / "c3_plan.json"
PREDICTIONS_C3 = QPU_DIR / "predictions_c3.json"
# Bloque B: σ (unidades de hardware), réplicas (semillas de ruido + SA) y barridos del sustituto.
# σ = 0 es una referencia sin ruido (solo SA + cadenas + escalado). 3 réplicas: dispersión de semillas de
# ruido y de SA con un coste asumible (C1 completa ≈ 40 s por réplica con 1000 barridos).
PRED_SIGMAS = (0.0, 0.005, 0.01, 0.02)
PRED_REPLICAS = 3
PRED_SWEEPS = (1000,)
PRED_SWEEPS_CENTRAL = (1000, 10000)  # sensibilidad al número de barridos solo con σ = 0,01
# C3: predicción central con 10⁴ barridos, porque en C1 se acercó más a la QPU que la de 1000 (error medio en
# factibilidad 3,6 frente a 9,7 puntos). La de 1000 se conserva como sensibilidad.
PRED_C3 = [(0.01, sweeps, rep) for sweeps in (10000, 1000) for rep in range(PRED_REPLICAS)]


# --- plan ---------------------------------------------------------------------------------------
def make_plans(saved: dict) -> dict:
    return {
        "solver": SOLVER_NAME,
        "smoke": build_smoke_plan(saved),
        "C1": build_c1_plan(saved),
        "C2_estimate": estimate_c2(saved),
        "cap_s": C1_CAP_S,
        "smoke_cap_s": SMOKE_CAP_S,
    }


def campaign_md(plans: dict) -> str:
    s, c1, c2 = plans["smoke"], plans["C1"], plans["C2_estimate"]
    sc = s["calls"][0]
    L = [
        "# Plan de la campaña de QPU (B5)",
        "",
        "Generado por `scripts/10_campana_qpu.py --plan` (sin conexión; determinista). Tiempos estimados",
        (
            "con el estimador offline de dwave-cloud-client y las propiedades guardadas de "
            f"{plans['solver']}. Cada llamada = 1 lote de 100 lecturas con su propio spin-reversal (gauge)."
        ),
        (
            "chain strength en unidades Ising del problema lógico, antes del escalado al hardware; "
            "`factor` = divisor al hardware (unidades lógicas por unidad de hardware)."
        ),
        "",
        "## 0. Prueba de humo (aprobación separada)",
        "",
        f"Hash: `{s['hash']}` · tope {plans['smoke_cap_s']} s · 1 llamada",
        "",
        (
            "| instancia | λ | valor λ | chain strength | valor | anneal (µs) | lecturas | qubits | cadena máx. "
            "| factor | QPU est. (s) |"
        ),
        "|---|---|---|---|---|---|---|---|---|---|---|",
        (
            f"| {sc['instance']} | {sc['lam_spec']} | {sc['lam_value']:.2f} | {sc['cs_spec']} | "
            f"{sc['cs_value']:.2f} | {sc['anneal_us']:g} | {sc['reads']} | {sc['n_qubits']} | {sc['max_chain']} "
            f"| {sc['scale_factor']:.1f} | {sc['est_qpu_s']:.4f} |"
        ),
        "",
        "## 1. Campaña C1",
        "",
        (
            f"Hash: `{c1['hash']}` · {c1['n_calls']} llamadas · **{c1['est_qpu_total_s']:.2f} s de QPU "
            f"estimados** · tope duro {plans['cap_s']:.0f} s (acumulando `qpu_access_time` real)"
        ),
        "",
        (
            "| # | configuración | instancia | λ | valor λ | chain strength | valor | anneal (µs) | lecturas "
            "| lotes | qubits | cadena máx. | factor | QPU est. (s) | llamadas |"
        ),
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    by_cfg = defaultdict(list)
    for c in c1["calls"]:
        by_cfg[c["config_id"]].append(c)
    first = 1
    for i, (cfg, cs) in enumerate(by_cfg.items(), 1):
        c = cs[0]
        L.append(
            f"| {i} | {cfg} | {c['instance']} | {c['lam_spec']} | {c['lam_value']:.2f} | {c['cs_spec']} "
            f"| {c['cs_value']:.2f} | {c['anneal_us']:g} | {c['reads'] * len(cs)} | {len(cs)} | "
            f"{c['n_qubits']} | {c['max_chain']} | {c['scale_factor']:.1f} | "
            f"{sum(x['est_qpu_s'] for x in cs):.3f} | {first}–{first + len(cs) - 1} |"
        )
        first += len(cs)
    L += [
        "",
        f"Total C1: {c1['est_qpu_total_s']:.2f} s estimados.",
        "",
        "## 2. Etapa C2 (opcional, aparte; sin hash hasta tener C1)",
        "",
        c2["note"],
        "",
        "| N | anneal (µs) | qubits | llamadas | QPU est. (s) |",
        "|---|---|---|---|---|",
    ]
    for r in c2["rows"]:
        L.append(
            f"| {r['n']} | {r['anneal_us']:g} | {r['n_qubits']} | {r['calls']} | {r['est_qpu_s']:.3f} |"
        )
    L += [
        "",
        f"Total C2: {c2['est_qpu_total_s']:.2f} s estimados.",
        "",
        "## Cómo se lanza (solo el usuario, en su terminal)",
        "",
        "```",
        "uv run --extra qpu --extra bench python scripts/10_campana_qpu.py --backend qpu --stage C1",
        "```",
        "",
        (
            f"El script muestra el hash y pide teclearlo (`{c1['hash']}`). Sin terminal interactivo, "
            "o con otro hash, no ejecuta nada. Es reanudable: las llamadas ya guardadas en "
            "`results/qpu/runs/` no se repiten. `--max-calls` limita las llamadas nuevas de esa ejecución."
        ),
        "",
    ]
    return "\n".join(L)


def do_plan(saved: dict) -> dict:
    plans = make_plans(saved)
    write_json(PLAN_JSON, plans)
    CAMPAIGN_MD.write_text(campaign_md(plans))
    s, c1, c2 = plans["smoke"], plans["C1"], plans["C2_estimate"]
    print(f"prueba de humo: hash {s['hash']}, 1 llamada, {s['est_qpu_total_s']:.4f} s estimados")
    print(
        f"C1: hash {c1['hash']}, {c1['n_calls']} llamadas, {c1['est_qpu_total_s']:.2f} s estimados "
        f"(tope {C1_CAP_S:.0f} s)"
    )
    print(f"C2 (opcional): {c2['est_qpu_total_s']:.2f} s estimados")
    c3 = build_c3_plan(saved)  # en su propio fichero: campaign_plan.json (C1) no cambia
    write_json(C3_JSON, c3)
    print(
        f"C3 (λ intermedia): hash {c3['hash']}, {c3['n_calls']} llamadas, {c3['est_qpu_total_s']:.2f} s "
        "estimados"
    )
    print(
        f"→ {PLAN_JSON.relative_to(QPU_DIR.parents[1])}, {CAMPAIGN_MD.relative_to(QPU_DIR.parents[1])}, "
        f"{C3_JSON.relative_to(QPU_DIR.parents[1])}"
    )
    return plans | {"C3": c3}


# --- sustituto ----------------------------------------------------------------------------------
def sim_store(stage: str, sigma: float, sweeps: int, replica: int) -> RunStore:
    return RunStore(SIM_DIR / f"{stage.lower()}_s{sigma:g}_w{sweeps}_r{replica}")


def run_sim(
    plan: dict,
    sigma: float,
    sweeps: int,
    replica: int,
    saved: dict,
    cap_s: float,
    max_calls: int | None,
    quiet: bool = False,
) -> dict:
    store = sim_store(plan["stage"], sigma, sweeps, replica)
    backend = SASimBackend(sigma=sigma, num_sweeps=sweeps, replica=replica, saved=saved)
    out = run_calls(
        calls_of(plan),
        backend,
        store,
        saved=saved,
        cap_s=cap_s,
        max_calls=max_calls,
        store_physical=False,
        log=(lambda m: None) if quiet else print,
    )
    by_cfg = defaultdict(list)
    for r in out["results"]:
        by_cfg[r["call"]["config_id"]].append(r)
    summ = {cfg: config_summary(rs) for cfg, rs in by_cfg.items()}
    if not quiet:
        print(
            f"  {plan['stage']} σ={sigma} barridos={sweeps} réplica={replica}: {out['new_calls']} llamadas "
            f"nuevas, «QPU» simulada acumulada {out['spent_s']:.3f} s"
        )
        for cfg, m in summ.items():
            print(
                f"   {cfg:28s} fact {m['frac_feasible']:.3f} p_opt {m['p_opt']:.3f} p_1% {m['p_1pct']:.3f}"
                f" media {m['mean_ratio_feasible'] or float('nan'):.4f} cadenas rotas "
                f"{m['mean_chain_break_frac']:.4f}"
            )
    return summ


def aggregate(runs: list[dict]) -> list[dict]:
    """Media, mínimo y máximo entre réplicas por (etapa, configuración, σ, barridos)."""
    keys = (
        "frac_feasible",
        "p_opt",
        "p_1pct",
        "mean_ratio_feasible",
        "best_ratio",
        "mean_chain_break_frac",
    )
    groups = defaultdict(list)
    for r in runs:
        groups[(r["stage"], r["config_id"], r["sigma"], r["num_sweeps"])].append(r)
    agg = []
    for (stage, cfg, sigma, sweeps), rs in groups.items():
        row = {
            "stage": stage,
            "config_id": cfg,
            "sigma": sigma,
            "num_sweeps": sweeps,
            "replicas": len(rs),
            "reads_per_replica": rs[0]["reads"],
            "scale_factor": rs[0]["scale_factor"],
        }
        for k in keys:
            v = [r[k] for r in rs if r[k] is not None]
            row[k] = {
                "mean": float(np.mean(v)) if v else None,
                "min": float(np.min(v)) if v else None,
                "max": float(np.max(v)) if v else None,
            }
        agg.append(row)
    return agg


def do_predict_c3(plan: dict, saved: dict) -> None:
    """Predicciones del sustituto para C3, ANTES de usar la QPU. Una réplica por proceso."""
    with ProcessPoolExecutor(max_workers=6) as ex:
        futs = [
            ex.submit(run_sim, plan, s, w, r, saved, HARD_CAP_S, None, True) for s, w, r in PRED_C3
        ]
        runs = [
            {"stage": "C3", "config_id": cfg, "sigma": s, "num_sweeps": w, "replica": r} | m
            for (s, w, r), f in zip(PRED_C3, futs, strict=True)
            for cfg, m in f.result().items()
        ]
    write_json(
        PREDICTIONS_C3,
        {
            "warning": "SUSTITUTO (SA sobre el Ising incrustado + ruido σ), NO la QPU. Ver predictions.json.",
            "c3_hash": plan["hash"],
            "central": {"sigma": 0.01, "num_sweeps": 10000},
            "aggregated": aggregate(runs),
            "runs": runs,
        },
    )
    print(f"→ {PREDICTIONS_C3.name}: {len(runs)} ejecuciones")


def do_predict(plans: dict, saved: dict) -> None:
    """Bloque B: predicciones del sustituto (SA + ruido de coeficientes), ANTES de usar la QPU."""
    runs = []
    for sigma in PRED_SIGMAS:
        for sweeps in PRED_SWEEPS_CENTRAL if sigma == 0.01 else PRED_SWEEPS:
            for rep in range(PRED_REPLICAS):
                for stage in ("smoke", "C1"):
                    summ = run_sim(
                        plans[stage], sigma, sweeps, rep, saved, HARD_CAP_S, None, quiet=True
                    )
                    runs += [
                        {
                            "stage": stage,
                            "config_id": cfg,
                            "sigma": sigma,
                            "num_sweeps": sweeps,
                            "replica": rep,
                        }
                        | m
                        for cfg, m in summ.items()
                    ]
                print(f"  σ={sigma} barridos={sweeps} réplica={rep}: hecho", flush=True)
    agg = aggregate(runs)
    write_json(
        PREDICTIONS,
        {
            "warning": "SUSTITUTO: SA de dwave-samplers sobre el Ising incrustado y escalado, con ruido gaussiano "
            "independiente σ en h y J (unidades de hardware, tras el gauge) y recorte al rango. NO es "
            "la dinámica de la QPU (sin efectos cuánticos, temperatura efectiva ni ruido 1/f).",
            "smoke_hash": plans["smoke"]["hash"],
            "c1_hash": plans["C1"]["hash"],
            "sigmas": PRED_SIGMAS,
            "replicas": PRED_REPLICAS,
            "sweeps": PRED_SWEEPS,
            "sweeps_central": PRED_SWEEPS_CENTRAL,
            "aggregated": agg,
            "runs": runs,
        },
    )
    print(f"→ {PREDICTIONS.name}: {len(agg)} filas agregadas")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true", help="dry-run (por defecto)")
    ap.add_argument("--backend", choices=["sa_sim", "qpu"])
    ap.add_argument("--stage", choices=["smoke", "C1", "C3"], default="C1")
    ap.add_argument("--sigma", type=float, default=0.01)
    ap.add_argument("--sweeps", type=int, default=1000)
    ap.add_argument("--replica", type=int, default=0)
    ap.add_argument("--cap-s", type=float, default=HARD_CAP_S)
    ap.add_argument("--max-calls", type=int)
    ap.add_argument("--predict", action="store_true")
    ap.add_argument("--predict-c3", action="store_true")
    ap.add_argument("--smoke-test", action="store_true", help="QPU real: solo la prueba de humo")
    a = ap.parse_args()
    if a.cap_s > HARD_CAP_S:
        ap.error(f"--cap-s no puede superar {HARD_CAP_S} s")
    saved = load_solver_data(SOLVER_NAME)
    plans = do_plan(saved)
    if a.predict_c3:
        do_predict_c3(plans["C3"], saved)
    if a.predict:
        do_predict(plans, saved)
    if a.backend == "sa_sim":
        run_sim(plans[a.stage], a.sigma, a.sweeps, a.replica, saved, a.cap_s, a.max_calls)
    if a.smoke_test:
        print(f"credenciales disponibles: {has_credentials()}")
        r = run_smoke_test(plans["smoke"], cap_s=min(a.cap_s, SMOKE_CAP_S), saved=saved)
        print(
            json.dumps(
                {"timing_us": r["timing_us"], "wall_s": r["wall_s"], "summary": r["summary"]},
                indent=1,
            )
        )
    if a.backend == "qpu":
        if a.stage == "smoke":
            ap.error("la prueba de humo real va con --smoke-test")
        run_campaign_real(plans[a.stage], cap_s=a.cap_s, max_calls=a.max_calls, saved=saved)


if __name__ == "__main__":
    main()
