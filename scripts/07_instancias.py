"""Genera instancias de TFO (QUBO) de Madrid a partir de la demanda calibrada.

Uso: python scripts/07_instancias.py [--t-begin 3600] [--window 300] [--max-vehicles N] [--sizes 6 10 20 ...]
t = 0 ↔ 07:30; --t-begin 3600 ↔ 08:30. Salida: data/instances/ (pequeña, se puede publicar).
"""

import argparse
import json
import time
from pathlib import Path

import numpy as np

from quantum_traffic.instances import build_pool, problem_for, select_cluster
from quantum_traffic.sumo_env import sumo_home

sumo_home()
import sumolib

ROOT = Path(__file__).resolve().parent.parent
NET = ROOT / "data/sumo/zonaA.net.xml.gz"
ROU = ROOT / "data/sumo/calibrada.rou.xml"
OUT = ROOT / "data/instances"

ap = argparse.ArgumentParser()
ap.add_argument("--t-begin", type=float, default=3600)
ap.add_argument("--window", type=float, default=300)
ap.add_argument("--max-vehicles", type=int, default=None)
ap.add_argument("--sizes", type=int, nargs="+", default=[6, 10, 20, 50, 100, 200])
ap.add_argument("--k", type=int, default=3)
ap.add_argument("--save", action="store_true")
a = ap.parse_args()

t = time.time()
net = sumolib.net.readNet(str(NET))
pool = build_pool(net, ROU, a.t_begin, a.window, a.k, max_vehicles=a.max_vehicles)
print(
    f"pool: {pool.n_vehicles} vehículos × {a.k} rutas = {pool.n_vehicles * a.k} variables "
    f"({time.time() - t:.0f} s); {len(pool.pares)} pares de variables en conflicto"
)
dur = pool.rutas.groupby("vehiculo")["duracion_s"].agg(["min", "max"])
print(
    f"duración ruta rápida: mediana {dur['min'].median():.0f} s; retraso de las alternativas: "
    f"mediana +{(pool.diag[pool.diag > 0]).mean():.0f} s"
)

for n in a.sizes:
    if n > pool.n_vehicles:
        break
    veh = select_cluster(pool, n)
    p = problem_for(pool, veh)
    ego = p.cost(p.selfish())
    nz = np.count_nonzero(np.triu(p.Q_cost - np.diag(np.diag(p.Q_cost)), 1))
    line = (
        f"N={n:4d} vars={p.n_vars:5d} λ={p.lam:8.1f} coste egoísta={ego:9.1f} interacciones={nz:6d}"
    )
    if n <= 12:  # óptimo exacto por enumeración del espacio factible (k^N asignaciones)
        k = p.k_rutas
        idx = np.indices((k,) * n).reshape(n, -1).T
        X = np.zeros((idx.shape[0], p.n_vars))
        X[np.arange(idx.shape[0])[:, None], np.arange(n) * k + idx] = 1
        costes = np.einsum("ij,jk,ik->i", X, p.Q_cost, X)
        line += f" | óptimo exacto={costes.min():9.1f} (−{100 * (1 - costes.min() / ego):.1f} %)"
    print(line)
    if a.save:
        OUT.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            OUT / f"madrid_n{n}_k{a.k}.npz", Q_cost=p.Q_cost, vehiculos=np.array(veh)
        )
        meta = {
            "n_vehiculos": n,
            "k_rutas": a.k,
            "lambda": p.lam,
            "t_begin_s": a.t_begin,
            "ventana_s": a.window,
            "dia": "2026-10-27",
            "hora_inicio": "07:30 + t",
            "coste_egoista": ego,
        }
        (OUT / f"madrid_n{n}_k{a.k}.json").write_text(json.dumps(meta, indent=2))
