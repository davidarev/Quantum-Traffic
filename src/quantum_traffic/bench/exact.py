"""Óptimos y cotas: enumeración del espacio factible (N pequeño) y CP-SAT de OR-Tools.

CP-SAT trabaja con coeficientes enteros. Se escalan por ``scale`` y se redondean **hacia abajo**: así el
objetivo entero de cualquier solución es ≤ ``scale`` × su coste real, y la cota inferior que devuelve CP-SAT,
dividida por ``scale``, es una cota inferior válida del óptimo real. El coste de la solución encontrada se
reevalúa siempre en coma flotante.
"""

from __future__ import annotations

import math
import time

import numpy as np
from ortools.sat.python import cp_model

from quantum_traffic.bench.problem import Instance, lam_vector, penalized_terms

SCALE = 10_000


def enumerate_costs(inst: Instance, chunk: int = 50_000) -> tuple[np.ndarray, np.ndarray]:
    """Todas las asignaciones factibles (k^n × n) y su coste. Solo para n ≤ ~12."""
    n, k = inst.n, inst.k
    if k**n > 2_000_000:
        raise ValueError(f"{k}^{n} asignaciones: demasiadas para enumerar")
    A = np.indices((k,) * n).reshape(n, -1).T
    costs = np.empty(len(A))
    base = np.arange(n) * k
    for s in range(0, len(A), chunk):
        U = A[s : s + chunk] + base
        costs[s : s + chunk] = inst.d[U].sum(axis=1) + 0.5 * inst.S[
            U[:, :, None], U[:, None, :]
        ].sum(axis=(1, 2))
    return A, costs


def _solve(model: cp_model.CpModel, time_limit: float, workers: int, seed: int, hint=None):
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(time_limit)
    solver.parameters.num_workers = int(workers)
    solver.parameters.random_seed = int(seed)
    if hint is not None:
        for var, val in hint:
            model.AddHint(var, int(val))
    t0 = time.perf_counter()
    status = solver.Solve(model)
    return solver, status, time.perf_counter() - t0


def cpsat_assignment(
    inst: Instance,
    time_limit: float = 60.0,
    workers: int = 8,
    seed: int = 0,
    hint: np.ndarray | None = None,
    scale: int = SCALE,
) -> dict:
    """Formulación de asignación: una ruta por vehículo (``AddExactlyOne``) y una variable ``y_uv`` por par
    en conflicto con ``y_uv ≥ x_u + x_v − 1`` (basta porque los costes de interacción son ≥ 0)."""
    n, k = inst.n, inst.k
    m = cp_model.CpModel()
    x = [m.NewBoolVar(f"x{u}") for u in range(inst.n_vars)]
    for i in range(n):
        m.AddExactlyOne(x[i * k : (i + 1) * k])
    lin = np.floor(inst.d * scale).astype(np.int64)
    r, c = np.nonzero(np.triu(inst.S, 1))
    w = np.floor(inst.S[r, c] * scale).astype(np.int64)
    keep = w > 0  # un término que redondea a 0 se puede omitir sin invalidar la cota
    ys, ws = [], []
    for u, v, wi in zip(r[keep], c[keep], w[keep]):
        y = m.NewBoolVar("")
        m.AddBoolOr([x[u].Not(), x[v].Not(), y])
        ys.append(y)
        ws.append(int(wi))
    m.Minimize(cp_model.LinearExpr.WeightedSum(x + ys, [int(v) for v in lin] + ws))
    h = None
    if hint is not None:
        xh = inst.to_x(hint)[0]
        h = list(zip(x, xh))
    solver, status, wall = _solve(m, time_limit, workers, seed, h)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return {"status": solver.StatusName(status), "wall_s": wall}
    xv = np.array([solver.Value(v) for v in x]).reshape(n, k)
    a = xv.argmax(axis=1)
    cost = inst.cost(a)
    lb = solver.BestObjectiveBound() / scale
    return {
        "status": solver.StatusName(status),
        "assignment": a.tolist(),
        "cost": cost,
        "lower_bound": lb,
        "gap": (cost - lb) / cost if cost > 0 else 0.0,
        "wall_s": wall,
        "n_pairs": int(keep.sum()),
        "time_limit_s": time_limit,
        "workers": workers,
    }


def cpsat_penalized(
    inst: Instance,
    lam,
    time_limit: float = 60.0,
    workers: int = 8,
    seed: int = 0,
    scale: int = SCALE,
) -> dict:
    """Mínimo de la QUBO penalizada sobre **todos** los estados binarios (sin restricción de asignación).

    Todos los términos cuadráticos son ≥ 0 (conflictos y ``2λ_i`` entre rutas del mismo vehículo), así que
    basta la misma linealización ``y_uv ≥ x_u + x_v − 1``.
    """
    linear, (row, col, quad), offset = penalized_terms(inst, lam)
    m = cp_model.CpModel()
    x = [m.NewBoolVar(f"x{u}") for u in range(inst.n_vars)]
    lin = np.floor(linear * scale).astype(np.int64)
    q = np.floor(quad * scale).astype(np.int64)
    ys, ws = [], []
    for u, v, qi in zip(row, col, q):
        if qi <= 0:
            continue
        y = m.NewBoolVar("")
        m.AddBoolOr([x[u].Not(), x[v].Not(), y])
        ys.append(y)
        ws.append(int(qi))
    m.Minimize(cp_model.LinearExpr.WeightedSum(x + ys, [int(v) for v in lin] + ws))
    solver, status, wall = _solve(m, time_limit, workers, seed)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return {"status": solver.StatusName(status), "wall_s": wall}
    X = np.array([[solver.Value(v) for v in x]], dtype=np.int8)
    cost = float(inst.cost_x(X)[0])
    viol = int(inst.violations(X)[0])
    per_veh = ((X.reshape(inst.n, inst.k).sum(axis=1) - 1) ** 2).astype(float)
    energy = cost + float(lam_vector(inst, lam) @ per_veh)
    return {
        "status": solver.StatusName(status),
        "x": X[0],
        "cost": cost,
        "violations": viol,
        "energy": energy,
        "lower_bound": solver.BestObjectiveBound() / scale + offset,
        "wall_s": wall,
    }


def critical_lambda(
    inst: Instance,
    best_cost: float,
    lam0: float = 0.0,
    time_limit: float = 60.0,
    workers: int = 8,
    seed: int = 0,
    rtol: float = 1e-6,
    max_iter: int = 50,
) -> dict:
    """Menor λ uniforme con el que el estado fundamental de la QUBO es factible (``best_cost`` = óptimo
    factible conocido y probado).

    La energía mínima ``E*(λ)`` es cóncava y lineal a trozos en λ. En cada iteración se resuelve la QUBO
    con CP-SAT; si el mínimo es un estado no factible de coste ``c`` y violación ``v`` por debajo de
    ``best_cost``, se salta al λ en el que empata con él, ``(best_cost − c) / v``. Converge en un número
    finito de pasos y devuelve el λ exacto (salvo redondeo de los coeficientes). Solo es un certificado si
    CP-SAT prueba la optimalidad en cada paso (``certified``).
    """
    lam, history, certified = float(lam0), [], True
    tol = rtol * max(1.0, abs(best_cost)) + 1e-6
    for _ in range(max_iter):
        r = cpsat_penalized(inst, lam, time_limit=time_limit, workers=workers, seed=seed)
        certified &= r["status"] == "OPTIMAL"
        history.append(
            {k: r[k] for k in ("status", "cost", "violations", "energy", "wall_s")} | {"lam": lam}
        )
        if r["violations"] == 0 or r["energy"] >= best_cost - tol:
            return {"lam_critical": lam, "certified": bool(certified), "iterations": history}
        new = (best_cost - r["cost"]) / r["violations"]
        if not new > lam or math.isclose(new, lam, rel_tol=1e-12):
            new = lam * (1 + 1e-9) + 1e-9
        lam = new
    return {"lam_critical": lam, "certified": False, "iterations": history}
