"""Fase 2, campaña ampliada (etapas D, E, F, G). Ver results/qpu/AMPLIADA_PLAN.md.

  D  repetir el ajuste de λ en 20 instancias nuevas (N = 6 y 8)
  E  tiempo de anneal y pausas
  F  barrido de chain strength
  G  repetir las 12 configuraciones N = 6 de C3 OTRO día

Modos (por defecto, plan: sin conexión y sin enviar nada):
  uv run --extra qpu --extra bench python scripts/16_campana_ampliada.py
  ... --predict                 sustituto (σ = 0,01, 10⁴ barridos) para D, F y ensayo de E y G
  ... --run D                   **QPU real**: exige terminal interactivo y teclear el hash del plan.
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor

from quantum_traffic.bench.cache import RESULTS
from quantum_traffic.bench.qpu import QPU_DIR, load_solver_data
from quantum_traffic.bench.qpu_run import (
    E_INSTANCES,
    HARD_CAP_S,
    SOLVER_NAME,
    RunStore,
    SASimBackend,
    build_d_plan,
    build_e_plan,
    build_f_plan,
    build_g_plan,
    calls_of,
    run_calls,
    run_campaign_real,
)

STAGES = ("D", "E", "F", "G")
SIM_SIGMA, SIM_SWEEPS, WORKERS = 0.01, 10000, 6


def plan_path(stage: str):
    return QPU_DIR / f"ext_{stage.lower()}_plan.json"


def valid_instances() -> list[str]:
    refs = json.loads((RESULTS / "ext" / "references_ext.json").read_text())
    return sorted(k for k, r in refs.items() if r["excluded"] is None)


def e_instances(valid: list[str]) -> list[str]:
    """Regla fija: la original + las dos primeras válidas de N = 6 y de N = 8 (por franja)."""
    first = [[x for x in valid if f"_n{n}_" in x][:2] for n in (6, 8)]
    return list(E_INSTANCES) + first[0] + first[1]


def build(saved: dict) -> dict:
    valid = valid_instances()
    plans = {
        "D": build_d_plan(valid, saved),
        "E": build_e_plan(e_instances(valid), saved),
        "F": build_f_plan(saved=saved),
        "G": build_g_plan(saved),
    }
    for stage, plan in plans.items():
        plan_path(stage).write_text(json.dumps(plan, separators=(",", ":")) + "\n")
    return plans


def simulate(stage: str, calls: list, chunk: int, saved: dict) -> None:
    store = RunStore(QPU_DIR / "sim" / f"ext_{stage.lower()}" / f"part{chunk}")
    backend = SASimBackend(sigma=SIM_SIGMA, num_sweeps=SIM_SWEEPS, replica=0, saved=saved)
    run_calls(calls, backend, store, saved=saved, store_physical=False, log=lambda m: None)


def predict(plans: dict, saved: dict) -> None:
    jobs = []
    for stage, plan in plans.items():
        calls = calls_of(plan)
        # por configuración, para que cada proceso incruste cada problema una sola vez
        configs = sorted({(c.instance, c.config_id) for c in calls})
        for i in range(WORKERS):
            mine = set(configs[i::WORKERS])
            jobs.append((stage, [c for c in calls if (c.instance, c.config_id) in mine], i, saved))
    with ProcessPoolExecutor(max_workers=WORKERS) as ex:
        for f in [ex.submit(simulate, *j) for j in jobs]:
            f.result()
    print("sustituto: hecho")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--predict", action="store_true")
    ap.add_argument("--run", choices=STAGES)
    ap.add_argument("--max-calls", type=int)
    a = ap.parse_args()
    saved = load_solver_data(SOLVER_NAME)
    plans = build(saved)
    spent = RunStore(QPU_DIR).spent_s()
    total = sum(p["est_qpu_total_s"] for p in plans.values())
    for stage, p in plans.items():
        print(
            f"{stage}: hash {p['hash']}, {p['n_calls']} llamadas, {p['est_qpu_total_s']:.2f} s estimados"
        )
    print(
        f"total {total:.1f} s + gastado {spent:.1f} s = {total + spent:.1f} s (tope {HARD_CAP_S:.0f} s)"
    )
    if a.predict:
        predict(plans, saved)
    if a.run:
        run_campaign_real(plans[a.run], max_calls=a.max_calls, saved=saved)


if __name__ == "__main__":
    main()
