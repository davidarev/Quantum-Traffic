"""Formulación CQM (Constrained Quadratic Model) del TFO, para Leap Hybrid CQM. **Solo local: NO se envía.**

Este módulo construye y valida el modelo con ``dimod``; no importa nada de ``dwave.system`` ni de
``dwave.cloud`` y no hace ninguna llamada de red. El solver híbrido CQM de Leap **no se usa** en el
proyecto: los 15 minutos de Leap son tiempo de QPU, no de híbrido, así que el híbrido no tiene presupuesto.
El CQM se deja construido para documentar cómo sería la formulación «natural» y comparar su tamaño con la
QUBO penalizada.

Diferencia con la QUBO penalizada (``quantum_traffic.bench.problem.penalized_bqm``):

- QUBO: la restricción «una ruta por vehículo» se mete en el objetivo como ``Σ_i λ_i (Σ_a x_ia − 1)^2``.
  Hay que elegir λ (si es pequeño, el mínimo puede ser no factible; si es grande, aplasta el rango
  dinámico del coste) y añade ``k(k−1)/2`` términos cuadráticos por vehículo.
- CQM: el objetivo es **solo el coste**, sin λ: ``Σ_u d[u] x_u + Σ_{u<v} S[u, v] x_u x_v``; y cada vehículo
  lleva una restricción nativa de igualdad ``Σ_a x_ia == 1`` (etiqueta ``one_route_{i}``) que trata el
  propio solver.

Variables: binarias con etiqueta entera ``u = i·k + a`` (vehículo ``i``, ruta ``a``), la misma numeración
que ``Instance``. Como ``Instance.S`` tiene a cero los bloques intra-vehículo y en las instancias del
proyecto ``Q_cost`` no tiene términos entre rutas del mismo vehículo, la energía del objetivo coincide
exactamente con ``x^T Q_cost x`` también en estados no factibles (lo comprueban los tests).
"""

from __future__ import annotations

import dimod
import numpy as np

from quantum_traffic.bench.problem import Instance


def constraint_label(i: int) -> str:
    """Etiqueta de la restricción «una ruta» del vehículo ``i``."""
    return f"one_route_{i}"


def objective_bqm(inst: Instance) -> dimod.BinaryQuadraticModel:
    """Objetivo del CQM como BQM binario: coste puro de ``Instance`` (sin penalización ni offset)."""
    r, c = np.nonzero(np.triu(inst.S, 1))
    return dimod.BinaryQuadraticModel.from_numpy_vectors(
        inst.d, (r, c, inst.S[r, c]), 0.0, dimod.BINARY, variable_order=range(inst.n_vars)
    )


def build_cqm(inst: Instance) -> dimod.ConstrainedQuadraticModel:
    """CQM del TFO: objetivo = coste (sin λ) y una igualdad ``Σ_a x_ia == 1`` por vehículo."""
    cqm = dimod.ConstrainedQuadraticModel()
    cqm.set_objective(objective_bqm(inst))
    k = inst.k
    for i in range(inst.n):
        cqm.add_constraint_from_iterable(
            [(i * k + a, 1.0) for a in range(k)], "==", rhs=1.0, label=constraint_label(i)
        )
    return cqm


def cqm_stats(cqm: dimod.ConstrainedQuadraticModel) -> dict:
    """Tamaño del CQM: variables, restricciones y términos del objetivo y de las restricciones."""
    lhs = [c.lhs for c in cqm.constraints.values()]
    return {
        "num_variables": len(cqm.variables),
        "num_constraints": len(cqm.constraints),
        "num_equality_constraints": sum(
            c.sense is dimod.sym.Sense.Eq for c in cqm.constraints.values()
        ),
        "objective_linear": int(cqm.objective.num_variables),
        "objective_linear_nonzero": int(sum(1 for v in cqm.objective.linear.values() if v != 0)),
        "objective_quadratic": int(cqm.objective.num_interactions),
        "constraint_linear_terms": int(sum(q.num_variables for q in lhs)),
        "constraint_quadratic_terms": int(sum(q.num_interactions for q in lhs)),
    }


def _as_x(inst: Instance, assignment_or_x) -> np.ndarray:
    """Acepta asignaciones (R × n, enteros en 0..k−1) o muestras binarias (R × n·k); devuelve R × n·k."""
    arr = np.atleast_2d(np.asarray(assignment_or_x))
    if arr.shape[1] == inst.n_vars and arr.shape[1] != inst.n:
        return arr.astype(np.int8)
    if arr.shape[1] == inst.n:
        return inst.to_x(arr.astype(int))
    raise ValueError(f"forma {arr.shape} incompatible con n={inst.n}, n·k={inst.n_vars}")


def objective_energies(
    cqm: dimod.ConstrainedQuadraticModel, inst: Instance, X: np.ndarray
) -> np.ndarray:
    """Energía del objetivo para muchas muestras a la vez (vectorizado con dimod)."""
    return cqm.objective.energies((np.atleast_2d(X), list(range(inst.n_vars))))


def evaluate(cqm: dimod.ConstrainedQuadraticModel, inst: Instance, assignment_or_x) -> dict:
    """Evalúa UNA asignación o muestra binaria: energía del objetivo, factibilidad y restricciones violadas.

    La factibilidad la decide dimod (``check_feasible``); las restricciones violadas las da
    ``cqm.violations`` (que en igualdades devuelve ``|lhs − rhs|``) y ``violated`` guarda, para cada una, la
    violación con signo ``lhs − rhs``: −1 si el vehículo no tiene ruta, +1 si tiene dos, etc.
    """
    X = _as_x(inst, assignment_or_x)
    if X.shape[0] != 1:
        raise ValueError("evaluate espera una sola muestra; usa objective_energies para varias")
    sample = dict(zip(range(inst.n_vars), X[0].tolist()))
    viol = cqm.violations(sample, skip_satisfied=True)
    return {
        "energy": float(cqm.objective.energy(sample)),
        "feasible": bool(cqm.check_feasible(sample)),
        "violated": {
            str(lbl): float(cqm.constraints[lbl].lhs.energy(sample) - cqm.constraints[lbl].rhs)
            for lbl in viol
        },
    }


def x_to_assignment(inst: Instance, X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Muestras binarias (R × n·k) → (asignaciones R × n, máscara de factibles R).

    En muestras no factibles la asignación es ``argmax`` por vehículo (solo informativa).
    """
    X = np.atleast_2d(X)
    B = X.reshape(X.shape[0], inst.n, inst.k)
    feasible = (B.sum(axis=2) == 1).all(axis=1)
    return B.argmax(axis=2), feasible


def sampleset_to_assignments(
    inst: Instance, sampleset: dimod.SampleSet
) -> tuple[np.ndarray, np.ndarray]:
    """Conversión de un ``SampleSet`` (p. ej. de un solver local) a asignaciones y máscara de factibles."""
    from quantum_traffic.bench.problem import samples_to_x

    return x_to_assignment(inst, samples_to_x(sampleset, inst.n_vars))
