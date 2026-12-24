"""Fase 2, bloque B4: preparación de la QPU sin gastar tiempo de QPU.

Etapas:
  properties  **con conexión** (usa el token de `dwave config`; no envía problemas, 0 s de QPU): descarga una
              vez las propiedades públicas del QPU Advantage2 → results/qpu/solver_<nombre>.json.
  embed       sin conexión: embeddings fijos con minorminer contra el grafo real de qubits operativos
              → results/embeddings/<instancia>__<solver>.json (se reutilizan para todos los λ).
  plan        sin conexión: estimación del tiempo de acceso a la QPU de la campaña propuesta para B5
              (estimador oficial de dwave-cloud-client con problem_timing_data). No ejecuta nada.

Uso:  uv run --extra qpu --extra bench python scripts/09_qpu.py --stages properties embed plan
"""

from __future__ import annotations

import argparse
import os

from quantum_traffic.bench.cache import write_json
from quantum_traffic.bench.problem import Instance
from quantum_traffic.bench.qpu import (
    EMBED_DIR,
    QPU_DIR,
    fetch_solver_data,
    find_embedding,
    load_embedding,
    load_solver_data,
    offline_solver,
    target_graph,
)

# intentos de minorminer por tamaño: (semillas, timeout por intento en s)
EMBED_TRIES = {
    6: (10, 30),
    10: (10, 30),
    20: (10, 60),
    50: (10, 120),
    100: (5, 300),
    200: (3, 600),
    500: (1, 900),
}
QPU_CAP_S = 60.0  # tope duro propuesto para toda la campaña de B5


def stage_properties() -> dict:
    existing = sorted(QPU_DIR.glob("solver_*.json"))
    if existing:
        print(f"propiedades ya descargadas: {existing[-1].name} (no se vuelve a conectar)")
        return load_solver_data()
    # Comprobación sin revelar nada: solo si hay token en la variable de entorno o en la configuración.
    from dwave.cloud.config import load_config

    has_token = bool(os.environ.get("DWAVE_API_TOKEN") or load_config().get("token"))
    print(f"token disponible: {has_token}")
    if not has_token:
        raise SystemExit("sin token: configura `dwave config` o DWAVE_API_TOKEN")
    saved = fetch_solver_data()
    write_json(QPU_DIR / f"solver_{saved['name']}.json", saved)
    return saved


def describe(saved: dict) -> None:
    p = saved["data"]["properties"]
    keys = [
        "chip_id",
        "topology",
        "h_range",
        "j_range",
        "extended_j_range",
        "per_qubit_coupling_range",
        "annealing_time_range",
        "default_annealing_time",
        "default_programming_thermalization",
        "default_readout_thermalization",
        "num_reads_range",
        "problem_run_duration_range",
    ]
    print(
        f"QPU: {saved['name']}  (en línea: {', '.join(saved['online_qpus'])}; descargado "
        f"{saved['downloaded_utc']})"
    )
    print(
        f"  qubits operativos: {len(p['qubits'])} de {p.get('num_qubits')}; acopladores: {len(p['couplers'])}"
    )
    for k in keys:
        if k in p:
            print(f"  {k}: {p[k]}")


def stage_embed(saved: dict, sizes: list[int]) -> None:
    g = target_graph(saved)
    name = saved["name"]
    for n in sizes:
        inst = Instance.load(n)
        if load_embedding(inst, name):
            continue
        k, timeout = EMBED_TRIES[n]
        print(f"  · {inst.name}: minorminer, {k} intentos × ≤ {timeout} s ...", flush=True)
        res = find_embedding(inst, g, seeds=list(range(1, k + 1)), timeout=timeout)
        write_json(EMBED_DIR / f"{inst.name}__{name}.json", res | {"solver": name})
    print(
        f"\n  {'instancia':16s} {'vars':>5s} {'aristas':>7s} {'qubits':>6s} {'cad.máx':>7s} {'cad.media':>9s}"
        f" {'éxitos':>7s}"
    )
    for n in sizes:
        e = load_embedding(Instance.load(n), name)
        if e is None:
            continue
        ok = sum(a["found"] for a in e["attempts"])
        if e["found"]:
            print(
                f"  {e['instance']:16s} {e['n_vars']:5d} {e['n_edges']:7d} {e['n_qubits']:6d} "
                f"{e['max_chain']:7d} {e['mean_chain']:9.2f} {ok:3d}/{len(e['attempts'])}"
            )
        else:
            print(
                f"  {e['instance']:16s} {e['n_vars']:5d} {e['n_edges']:7d}  sin embedding "
                f"({ok}/{len(e['attempts'])})"
            )


def stage_plan(saved: dict, sizes: list[int]) -> None:
    """Campaña propuesta para B5: por instancia, 3 λ (actual, max-min, crítico si existe) × 2 chain
    strengths × 1000 lecturas, en lotes de 100 (spin-reversal distinto por lote)."""
    solver = offline_solver(saved)
    ta = saved["data"]["properties"].get("default_annealing_time")
    total, rows = 0.0, []
    for n in sizes:
        inst = Instance.load(n)
        e = load_embedding(inst, saved["name"])
        if not e or not e["found"]:
            continue
        n_lam = 3 if n <= 50 else 2  # λ crítico solo certificado hasta N = 50
        n_cfg = n_lam * 2
        t_1000 = solver.estimate_qpu_access_time(e["n_qubits"], num_reads=1000)
        t_batched = 10 * solver.estimate_qpu_access_time(e["n_qubits"], num_reads=100)
        t_inst = n_cfg * t_batched / 1e6
        total += t_inst
        rows.append((inst.name, e["n_qubits"], n_cfg, t_1000 / 1e6, t_batched / 1e6, t_inst))
    print(f"\n  tiempo de anneal por defecto: {ta} µs")
    print(
        f"  {'instancia':16s} {'qubits':>6s} {'configs':>7s} {'1×1000 (s)':>11s} {'10×100 (s)':>11s} "
        f"{'total (s)':>9s}"
    )
    for r in rows:
        print(f"  {r[0]:16s} {r[1]:6d} {r[2]:7d} {r[3]:11.3f} {r[4]:11.3f} {r[5]:9.2f}")
    print(
        f"  TOTAL estimado: {total:.1f} s de QPU (tope propuesto {QPU_CAP_S:.0f} s; presupuesto 900 s)"
    )
    write_json(
        QPU_DIR / "plan_estimate.json",
        {"solver": saved["name"], "rows": rows, "total_s": total, "cap_s": QPU_CAP_S},
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stages", nargs="+", default=["properties", "embed", "plan"])
    ap.add_argument("--sizes", nargs="+", type=int, default=[6, 10, 20, 50, 100, 200])
    a = ap.parse_args()
    saved = stage_properties() if "properties" in a.stages else load_solver_data()
    describe(saved)
    if "embed" in a.stages:
        stage_embed(saved, a.sizes)
    if "plan" in a.stages:
        stage_plan(saved, a.sizes)


if __name__ == "__main__":
    main()
