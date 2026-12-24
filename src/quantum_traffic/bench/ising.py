"""Paso a Ising, reescalado al rango del hardware y modelo de ruido analógico (solo CPU).

Sirve para estudiar, sin gastar QPU, cuánto se comprime la información de ``Q_cost`` al enviar la QUBO
penalizada a la QPU y si el óptimo sobrevive al ruido de los coeficientes.

**Modelo, no medida**: el ruido se modela como errores gaussianos independientes en cada ``h`` y ``J`` ya
reescalados (en unidades del hardware), al estilo de los *integrated control errors* (ICE) de D-Wave. No
incluye cadenas, ruido térmico ni la dinámica del annealing: es una cota optimista de lo que puede hacer
una QPU ideal con coeficientes imprecisos (si el estado fundamental del problema ruidoso no es el óptimo,
ni siquiera un annealing perfecto lo encontraría).
"""

from __future__ import annotations

import numpy as np

# Rangos de Advantage2_system1 (propiedades descargadas el 2026-12-21; extended_j_range = [-2, 1]).
H_RANGE = (-6.0, 6.0)
J_RANGE = (-1.0, 1.0)


def qubo_to_ising(linear: np.ndarray, quadratic: tuple, offset: float):
    """x = (1 + s)/2. Devuelve ``h``, ``(row, col, J)`` y offset, con la misma energía para cada estado."""
    row, col, q = quadratic
    h = linear / 2.0
    np.add.at(h, row, q / 4.0)
    np.add.at(h, col, q / 4.0)
    J = q / 4.0
    off = offset + linear.sum() / 2.0 + q.sum() / 4.0
    return h, (row, col, J), float(off)


def ising_energy(
    spins: np.ndarray, h: np.ndarray, coupling: tuple, offset: float = 0.0
) -> np.ndarray:
    """Energía Ising de cada fila de ``spins`` (±1)."""
    row, col, J = coupling
    s = np.atleast_2d(spins).astype(float)
    return s @ h + (s[:, row] * s[:, col]) @ J + offset


def autoscale_factor(h: np.ndarray, J: np.ndarray, h_range=H_RANGE, j_range=J_RANGE) -> float:
    """Divisor con el que D-Wave lleva ``h`` y ``J`` dentro de sus rangos (como ``auto_scale=True``)."""
    return float(
        max(
            h.max() / h_range[1],
            h.min() / h_range[0],
            J.max() / j_range[1],
            J.min() / j_range[0],
            1e-300,
        )
    )


def hardware_ising(linear, quadratic, offset, h_range=H_RANGE, j_range=J_RANGE):
    """Ising reescalado al hardware: ``(h_hw, (row, col, J_hw), factor)``; energía_real = factor·E_hw + offset."""
    h, (row, col, J), off = qubo_to_ising(linear, quadratic, offset)
    c = autoscale_factor(h, J, h_range, j_range)
    return h / c, (row, col, J / c), c, off


def noisy_copy(
    h: np.ndarray, coupling: tuple, sigma_h: float, sigma_j: float, rng: np.random.Generator
):
    """Copia de (h, J) con ruido gaussiano independiente (en las mismas unidades)."""
    row, col, J = coupling
    return h + rng.normal(0.0, sigma_h, h.shape), (row, col, J + rng.normal(0.0, sigma_j, J.shape))


def all_spins(n_vars: int) -> np.ndarray:
    """Los 2^n estados ±1 (solo para n ≤ ~22)."""
    if n_vars > 22:
        raise ValueError("demasiados estados")
    idx = np.arange(2**n_vars, dtype=np.int64)
    bits = (idx[:, None] >> np.arange(n_vars)) & 1
    return (2 * bits - 1).astype(np.int8)
