"""Instancias del banco de pruebas y variantes de la penalización λ.

Notación: ``d[u]`` es la diagonal de ``Q_cost`` (retraso de la ruta) y ``S[u, v] = Q_uv + Q_vu`` el coste de
interacción simétrico (``S`` tiene diagonal nula). El coste de una asignación factible es
``Σ d[u] + Σ_{u<v} S[u, v]`` sobre las variables activas.

Penalización por vehículo: ``Σ_i λ_i (Σ_a x_ia − 1)^2``. Con ``λ_i = λ`` para todos se recupera exactamente la
QUBO de ``quantum_traffic.qubo`` (``Q_cost + λ·Q_constraint`` con offset ``n·λ``).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import dimod
import numpy as np

from quantum_traffic.qubo import TFOProblem, penalty_lambda

REPO = Path(__file__).resolve().parents[3]
INSTANCES_DIR = REPO / "data" / "instances"
SIZES = (6, 10, 20, 50, 100, 200, 500, 1000)
# Las cotas exigen λ ESTRICTAMENTE mayor: con igualdad, «ninguna ruta» puede empatar con la mejor ruta
# (pasa en vehículos con una ruta sin retraso ni conflictos, cuyo λ_i es 0). Margen absoluto, en segundos.
LAMBDA_MARGIN = 1.0


@dataclass(frozen=True)
class Instance:
    """Instancia TFO con ``n`` vehículos y ``k`` rutas por vehículo (variable ``i*k + a``)."""

    name: str
    n: int
    k: int
    Q_cost: np.ndarray
    meta: dict = field(default_factory=dict)
    d: np.ndarray = field(init=False, repr=False)
    S: np.ndarray = field(init=False, repr=False)

    def __post_init__(self) -> None:
        assert self.Q_cost.shape == (self.n_vars, self.n_vars)
        assert (self.Q_cost >= 0).all(), "las cotas de λ asumen Q_cost >= 0"
        d = np.diag(self.Q_cost).copy()
        off = self.Q_cost - np.diag(d)
        S = off + off.T
        for i in range(self.n):  # sin interacción entre rutas del mismo vehículo
            S[i * self.k : (i + 1) * self.k, i * self.k : (i + 1) * self.k] = 0.0
        object.__setattr__(self, "d", d)
        object.__setattr__(self, "S", S)

    @property
    def n_vars(self) -> int:
        return self.n * self.k

    @classmethod
    def load(cls, n: int, k: int = 3, directory: Path = INSTANCES_DIR) -> Instance:
        name = f"madrid_n{n}_k{k}"
        Q = np.load(directory / f"{name}.npz")["Q_cost"]
        meta = json.loads((directory / f"{name}.json").read_text())
        return cls(name, n, k, Q, meta)

    @classmethod
    def load_named(cls, name: str, directory: Path = INSTANCES_DIR) -> Instance:
        """Por nombre; las instancias de la campaña ampliada (``…_wTTTT``) viven en ``ext/``."""
        if not (directory / f"{name}.npz").exists():
            directory = directory / "ext"
        Q = np.load(directory / f"{name}.npz")["Q_cost"]
        meta = json.loads((directory / f"{name}.json").read_text())
        return cls(name, meta["n_vehiculos"], meta["k_rutas"], Q, meta)

    @classmethod
    def from_problem(cls, p: TFOProblem, name: str = "tfo") -> Instance:
        return cls(name, p.n_vehiculos, p.k_rutas, np.asarray(p.Q_cost, dtype=float))

    # --- conversión entre representaciones ---------------------------------------------------
    def to_x(self, assignments: np.ndarray) -> np.ndarray:
        """Asignaciones (R × n, rutas) → muestras binarias (R × n·k)."""
        A = np.atleast_2d(assignments)
        X = np.zeros((A.shape[0], self.n_vars), dtype=np.int8)
        X[np.arange(A.shape[0])[:, None], np.arange(self.n) * self.k + A] = 1
        return X

    def violations(self, X: np.ndarray) -> np.ndarray:
        """Σ_i (Σ_a x_ia − 1)^2 por muestra: 0 si y solo si la muestra es factible."""
        X = np.atleast_2d(X)
        return ((X.reshape(X.shape[0], self.n, self.k).sum(axis=2) - 1) ** 2).sum(axis=1)

    def cost_x(self, X: np.ndarray) -> np.ndarray:
        """x^T Q_cost x por muestra (vale también para muestras no factibles)."""
        X = np.atleast_2d(X).astype(float)
        return ((X @ self.Q_cost) * X).sum(axis=1)

    def cost(self, assignment: np.ndarray) -> float:
        u = np.arange(self.n) * self.k + np.asarray(assignment)
        return float(self.d[u].sum() + 0.5 * self.S[np.ix_(u, u)].sum())

    def selfish(self) -> np.ndarray:
        return np.zeros(self.n, dtype=int)


# --- penalización -----------------------------------------------------------------------------
def variable_bounds(inst: Instance) -> np.ndarray:
    """Para cada variable u = (i, a): ``d[u] + Σ_{j≠i} max_b S[u, (j, b)]``.

    Es el mayor aumento de coste posible al activar u cuando cada otro vehículo tiene como mucho una ruta.
    """
    n, k = inst.n, inst.k
    Sv = inst.S.reshape(inst.n_vars, n, k).max(axis=2)
    return inst.d + Sv.sum(axis=1)


def lambda_bounds(inst: Instance) -> dict:
    """Variantes de λ que garantizan que el estado fundamental de la QUBO es factible.

    - ``current``: la de ``quantum_traffic.qubo.penalty_lambda`` (suma sobre todas las rutas rivales).
    - ``per_vehicle[i] = min_a variable_bounds[(i, a)]``: basta ``λ_i`` estrictamente mayor. Razonamiento
      (Q_cost >= 0): en un estado no factible, quitar una ruta sobrante baja la penalización y no sube el
      coste; a un vehículo sin ruta le basta añadir su ruta más barata, que sube el coste como mucho
      ``per_vehicle[i]`` y baja la penalización ``λ_i``. Así ningún estado no factible es fundamental.
    - ``maxmin = max_i per_vehicle[i]``: la misma garantía con un único λ.
    """
    per_vehicle = variable_bounds(inst).reshape(inst.n, inst.k).min(axis=1)
    return {
        "current": penalty_lambda(inst.Q_cost),
        "maxmin": float(per_vehicle.max()),
        "per_vehicle": per_vehicle,
    }


def safe_lambda(bound, margin: float = LAMBDA_MARGIN):
    """Cota + margen absoluto: λ (o λ_i) estrictamente por encima de la cota."""
    return np.asarray(bound, dtype=float) + margin if np.ndim(bound) else float(bound) + margin


def lam_vector(inst: Instance, lam: float | np.ndarray) -> np.ndarray:
    lv = np.broadcast_to(np.asarray(lam, dtype=float), (inst.n,)).copy()
    assert (lv >= 0).all()
    return lv


def penalized_terms(inst: Instance, lam: float | np.ndarray):
    """Términos de la QUBO penalizada: ``(linear, (row, col, quad), offset)`` con ``row < col``.

    Energía = coste + Σ_i λ_i·(Σ_a x_ia − 1)^2, exactamente (el offset ya incluye Σ λ_i).
    """
    n, k = inst.n, inst.k
    lv = lam_vector(inst, lam)
    linear = inst.d - np.repeat(lv, k)
    r, c = np.nonzero(np.triu(inst.S, 1))
    q = inst.S[r, c]
    # pares de rutas del mismo vehículo: +2·λ_i
    a, b = np.triu_indices(k, 1)
    base = np.arange(n)[:, None] * k
    ri, ci = (base + a).ravel(), (base + b).ravel()
    qi = np.repeat(2.0 * lv, len(a))
    row, col, quad = np.concatenate([r, ri]), np.concatenate([c, ci]), np.concatenate([q, qi])
    return linear, (row, col, quad), float(lv.sum())


def penalized_bqm(inst: Instance, lam: float | np.ndarray) -> dimod.BinaryQuadraticModel:
    linear, quadratic, offset = penalized_terms(inst, lam)
    return dimod.BinaryQuadraticModel.from_numpy_vectors(
        linear, quadratic, offset, dimod.BINARY, variable_order=range(inst.n_vars)
    )


def samples_to_x(sampleset: dimod.SampleSet, n_vars: int) -> np.ndarray:
    """Matriz de muestras (R × n_vars) en el orden 0..n_vars-1, expandiendo ``num_occurrences``."""
    rec = sampleset.record
    X = np.empty((rec.sample.shape[0], n_vars), dtype=np.int8)
    X[:, np.asarray(sampleset.variables, dtype=int)] = rec.sample
    return np.repeat(X, rec.num_occurrences, axis=0)
