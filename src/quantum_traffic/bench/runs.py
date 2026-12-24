"""Ejecuciones cacheadas del banco de pruebas.

Cada ejecución (instancia, solver, parámetros) se guarda en ``results/bench/<instancia>/<solver>-<huella>.json``
con el coste y la violación de cada lectura, el tiempo de reloj y la mejor asignación factible. Las métricas
se calculan después, frente a la mejor solución conocida, que se obtiene de todas las ejecuciones guardadas:
así añadir un solver no obliga a recalcular nada.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np

from quantum_traffic.bench.cache import RESULTS, cached, key, seed_for
from quantum_traffic.bench.problem import Instance, lambda_bounds, safe_lambda

BENCH = RESULTS / "bench"


def run_dir(inst: Instance) -> Path:
    return BENCH / inst.name


def lam_for(inst: Instance, spec: str, critical: float | None = None):
    """λ a partir de un nombre: ``current`` (fórmula original), ``maxmin`` y ``per_vehicle`` (cotas
    ajustadas + margen), ``critical`` (λ crítico certificado + margen), ``critical_x1.5`` (múltiplo del λ
    crítico, sin margen absoluto) o ``maxmin_x0.25`` (fracción de la cota, por debajo de la garantía a
    propósito)."""
    lb = lambda_bounds(inst)
    if spec == "current":
        return lb["current"]
    if spec == "maxmin":
        return safe_lambda(lb["maxmin"])
    if spec == "per_vehicle":
        return safe_lambda(lb["per_vehicle"])
    if spec == "critical":
        if critical is None:
            raise ValueError("λ crítico desconocido")
        return safe_lambda(critical)
    if spec.startswith("critical_x"):
        if critical is None:
            raise ValueError("λ crítico desconocido")
        return critical * float(spec.removeprefix("critical_x"))
    if spec.startswith("maxmin_x"):
        return lb["maxmin"] * float(spec.removeprefix("maxmin_x"))
    raise ValueError(spec)


def record(inst: Instance, *, X: np.ndarray | None = None, A: np.ndarray | None = None) -> dict:
    """Costes y violaciones por lectura a partir de muestras binarias ``X`` o asignaciones ``A``."""
    if A is not None:
        A = np.atleast_2d(A)
        costs = np.array([inst.cost(a) for a in A])
        viol = np.zeros(len(A), dtype=int)
        best = A[int(costs.argmin())]
    else:
        costs, viol = inst.cost_x(X), inst.violations(X)
        feas = np.flatnonzero(viol == 0)
        best = None
        if len(feas):
            j = feas[int(costs[feas].argmin())]
            best = X[j].reshape(inst.n, inst.k).argmax(axis=1)
    out = {"costs": np.round(costs, 6), "violations": viol}
    if best is not None:
        out |= {"best_cost": inst.cost(best), "best_assignment": np.asarray(best)}
    return out


def cached_run(
    inst: Instance, solver: str, params: dict, fn: Callable[[int], dict], verbose: bool = True
) -> dict:
    """Ejecuta ``fn(seed)`` solo si no hay resultado guardado. ``fn`` devuelve un dict con al menos
    ``wall_s``, ``reads`` y lo que produce ``record``."""
    full = {"instance": inst.name, "solver": solver} | params
    path = run_dir(inst) / f"{solver}-{key(full)}.json"
    seed = seed_for(full)

    def compute():
        if verbose:
            print(f"  · {inst.name} {solver} {params} ...", flush=True)
        t0 = time.perf_counter()
        res = fn(seed)
        return full | {"seed": seed, "total_s": time.perf_counter() - t0} | res

    return cached(path, compute)


def load_runs(inst: Instance) -> list[dict]:
    d = run_dir(inst)
    return [json.loads(p.read_text()) for p in sorted(d.glob("*.json"))] if d.exists() else []


def best_known(inst: Instance) -> dict:
    """Mejor coste factible entre todas las ejecuciones guardadas y mejor cota inferior (CP-SAT o
    enumeración). ``proven`` si la cota alcanza al coste (salvo el redondeo de CP-SAT)."""
    runs = [r for r in load_runs(inst) if r.get("best_cost") is not None]
    if not runs:
        raise RuntimeError(f"sin ejecuciones para {inst.name}")
    top = min(runs, key=lambda r: r["best_cost"])
    lbs = [r["lower_bound"] for r in runs if r.get("lower_bound") is not None]
    lb = max(lbs) if lbs else None
    cost = top["best_cost"]
    return {
        "best_cost": cost,
        "source": top["solver"],
        "assignment": top["best_assignment"],
        "lower_bound": lb,
        "gap": (cost - lb) / cost if lb is not None else None,
        "proven": lb is not None and (cost - lb) <= 1e-3 * inst.n + 1e-6,
    }
