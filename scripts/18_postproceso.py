"""¿Aporta algo la QPU como punto de partida? Reparación + búsqueda local sobre las lecturas de C1.

Sin conexión y sin gastar QPU. Para cada configuración se comparan 1.000 puntos de partida:
  qpu   lecturas de C1: se repara cada vehículo sin ruta o con varias (mejor ruta dadas las demás) y
        después búsqueda local 1-opt;
  azar  asignaciones factibles uniformes + la misma búsqueda local.
Uso:  uv run --extra qpu --extra bench python scripts/18_postproceso.py
Salida: results/qpu/c1_postproceso.csv
"""

from __future__ import annotations

import csv
import importlib
import json
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from quantum_traffic.bench.classical import local_search
from quantum_traffic.bench.metrics import at_target
from quantum_traffic.bench.problem import Instance
from quantum_traffic.bench.qpu import QPU_DIR
from quantum_traffic.bench.qpu_run import load_fixed_embedding

OUT = QPU_DIR / "c1_postproceso.csv"


def repair(inst: Instance, x: np.ndarray) -> np.ndarray:
    """Asignación factible: respeta los vehículos con exactamente una ruta; al resto, la que menos cuesta."""
    n, k = inst.n, inst.k
    block = x.reshape(n, k)
    a = np.where(block.sum(axis=1) == 1, block.argmax(axis=1), -1)
    field = np.zeros(inst.n_vars)
    for i in np.flatnonzero(a >= 0):
        field += inst.S[i * k + a[i]]
    for i in np.flatnonzero(a < 0):
        a[i] = int(np.argmin(inst.d[i * k : (i + 1) * k] + field[i * k : (i + 1) * k]))
        field += inst.S[i * k + a[i]]
    return a


def stats(inst: Instance, starts: list[np.ndarray], best: float) -> dict:
    c = np.array([inst.cost(local_search(inst, a)) for a in starts]) / best
    return {
        "p_opt": float(at_target(c, 1.0).mean()),
        "p_1pct": float(at_target(c, 1.01).mean()),
        "mean_ratio": float(c.mean()),
        "best_ratio": float(c.min()),
    }


def one(config: str, calls: list[dict]) -> dict:
    logical_x = importlib.import_module("13_analisis_c1").logical_x
    c = calls[0]
    inst = Instance.load(c["n"])
    emb = load_fixed_embedding(inst)
    runs = [json.loads((QPU_DIR / "runs" / f"c1_{x['call_id']}.json").read_text()) for x in calls]
    X = np.concatenate([logical_x(r, inst, emb) for r in runs])
    best = runs[0]["best_known"]
    rng = np.random.default_rng(20261225 + c["n"])
    q = stats(inst, [repair(inst, x) for x in X], best)
    z = stats(inst, list(rng.integers(0, inst.k, (len(X), inst.n))), best)
    return {"config_id": config, "n": c["n"], "reads": len(X)} | {
        f"{p}_{k}": v for p, d in (("qpu", q), ("azar", z)) for k, v in d.items()
    }


def main() -> None:
    plan = json.loads((QPU_DIR / "campaign_plan.json").read_text())["C1"]
    by_cfg: dict[str, list] = {}
    for c in plan["calls"]:
        by_cfg.setdefault(c["config_id"], []).append(c)
    with ProcessPoolExecutor(max_workers=4) as ex:
        rows = list(ex.map(one, by_cfg, by_cfg.values()))
    with open(OUT, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(
            f"{r['config_id'][:-4]:20s} p_opt qpu {r['qpu_p_opt']:.3f} azar {r['azar_p_opt']:.3f} | media "
            f"{r['qpu_mean_ratio']:.4f} {r['azar_mean_ratio']:.4f} | mejor {r['qpu_best_ratio']:.4f} "
            f"{r['azar_best_ratio']:.4f}"
        )


if __name__ == "__main__":
    main()
