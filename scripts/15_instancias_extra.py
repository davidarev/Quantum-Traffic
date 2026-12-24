"""Fase 2, campaña ampliada: instancias nuevas para repetir el ajuste de λ fuera de la instancia original.

10 franjas de 5 min distintas de la original (t = 3600 s). En cada una, un grupo de 6 vehículos y después otro
de 8 SIN vehículos en común con el primero. Para cada instancia: óptimo por enumeración, λ crítico
certificado (CP-SAT) y embedding fijo (minorminer contra las propiedades guardadas; sin conexión).

Regla de exclusión, fijada antes de mirar la QPU: se descarta (y se anota) una instancia si el óptimo es el
reparto egoísta o si λ crítico no está certificado o es < 1 s (la escala «crítico × k» no tendría sentido).

Uso:  uv run --extra sim --extra qpu --extra bench python scripts/15_instancias_extra.py --window 600
      ... --collect      (junta referencias y resumen de las 20)
Salida: data/instances/ext/, results/ext/, results/lambda/, results/embeddings/. No toca ficheros previos.
"""

from __future__ import annotations

import argparse
import itertools
import json
from pathlib import Path

import numpy as np

from quantum_traffic.bench.cache import RESULTS, write_json
from quantum_traffic.bench.exact import critical_lambda
from quantum_traffic.bench.problem import INSTANCES_DIR, Instance, lambda_bounds
from quantum_traffic.bench.qpu import (
    EMBED_DIR,
    find_embedding,
    load_solver_data,
    target_graph,
)

ROOT = Path(__file__).resolve().parent.parent
EXT_INST = INSTANCES_DIR / "ext"
EXT_RES = RESULTS / "ext"
WINDOWS = (600, 1200, 1800, 2400, 3000, 3300, 3900, 4200, 4500, 4800)
SOLVER = "Advantage2_system1"


def build_window(t_begin: int) -> None:
    from quantum_traffic.instances import build_pool, problem_for, select_cluster
    from quantum_traffic.sumo_env import sumo_home

    sumo_home()
    import sumolib

    net = sumolib.net.readNet(str(ROOT / "data/sumo/zonaA.net.xml.gz"))
    pool = build_pool(net, ROOT / "data/sumo/calibrada.rou.xml", t_begin, 300.0, 3)
    if t_begin == 3600:  # control: debe reproducir la instancia original
        for n in (6, 10):
            p = problem_for(pool, select_cluster(pool, n))
            old = np.load(INSTANCES_DIR / f"madrid_n{n}_k3.npz")["Q_cost"]
            print(f"control N={n}: reproduce la original = {np.allclose(p.Q_cost, old)}")
        return
    first = select_cluster(pool, 6)
    rest = _cluster_without(pool, 8, set(first))
    for veh in (first, rest):
        n = len(veh)
        name = f"madrid_n{n}_k3_w{t_begin:04d}"
        p = problem_for(pool, veh)
        EXT_INST.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(EXT_INST / f"{name}.npz", Q_cost=p.Q_cost, vehiculos=np.array(veh))
        meta = {
            "n_vehiculos": n,
            "k_rutas": 3,
            "lambda": p.lam,
            "t_begin_s": t_begin,
            "ventana_s": 300,
            "dia": "2026-10-27",
            "hora_inicio": "07:30 + t",
            "coste_egoista": p.cost(p.selfish()),
        }
        (EXT_INST / f"{name}.json").write_text(json.dumps(meta, indent=2))
        describe(name)


def _cluster_without(pool, n: int, banned: set[int]) -> list[int]:
    """Igual que ``select_cluster`` sobre el pool sin los vehículos ``banned``."""
    from dataclasses import replace

    from quantum_traffic.instances import select_cluster

    k = pool.k
    pares = pool.pares
    keep = ~(pares["u"] // k).isin(banned) & ~(pares["v"] // k).isin(banned)
    veh = select_cluster(replace(pool, pares=pares[keep]), n + len(banned))
    return [v for v in veh if v not in banned][:n]


def describe(name: str) -> None:
    inst = Instance.load_named(name)
    A = np.array(list(itertools.product(range(inst.k), repeat=inst.n)))
    costs = inst.cost_x(inst.to_x(A))
    best = float(costs.min())
    selfish = inst.cost(inst.selfish())
    crit = critical_lambda(inst, best, time_limit=60, workers=2)
    lam = crit["lam_critical"]
    reason = (
        "el óptimo es el egoísta"
        if selfish <= best + 1e-6
        else "λ crítico sin certificar"
        if not crit["certified"]
        else "λ crítico < 1 s"
        if lam < 1.0
        else None
    )
    write_json(RESULTS / "lambda" / f"critical_{name}.json", crit | {"best_cost": best})
    saved = load_solver_data(SOLVER)
    emb = find_embedding(inst, target_graph(saved), seeds=list(range(1, 11)), timeout=30)
    write_json(EMBED_DIR / f"{name}__{SOLVER}.json", emb | {"solver": SOLVER})
    write_json(
        EXT_RES / f"{name}.json",
        {
            "best_cost": best,
            "proven": True,
            "source": "enumeration",
            "assignment": A[costs.argmin()].tolist(),
            "n_optimal": int((costs <= best + 1e-6).sum()),
            "selfish_cost": selfish,
            "lam_critical": lam,
            "lam_maxmin": float(lambda_bounds(inst)["maxmin"]),
            "n_qubits": emb.get("n_qubits"),
            "max_chain": emb.get("max_chain"),
            "excluded": reason,
        },
    )
    print(
        f"{name}: óptimo {best:.1f} egoísta {selfish:.1f} λc {lam:.1f} qubits {emb.get('n_qubits')}"
        f" cadena {emb.get('max_chain')} {'EXCLUIDA: ' + reason if reason else ''}"
    )


def collect() -> None:
    refs = {p.stem: json.loads(p.read_text()) for p in sorted(EXT_RES.glob("madrid_*.json"))}
    write_json(EXT_RES / "references_ext.json", refs)
    for n in (6, 8):
        g = [r for k, r in refs.items() if f"_n{n}_" in k]
        print(f"N={n}: {len(g)} instancias, {sum(r['excluded'] is None for r in g)} válidas")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--window", type=int)
    ap.add_argument("--collect", action="store_true")
    a = ap.parse_args()
    if a.collect:
        collect()
    else:
        build_window(a.window)


if __name__ == "__main__":
    main()
