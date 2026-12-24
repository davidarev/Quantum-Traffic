"""Construcción de la QUBO del Traffic Flow Optimization (TFO).

Formulación (Rusnáková, Chovanec y Gazda, arXiv:2510.06053), con una variable binaria
x_{i,r} = 1 si el vehículo i toma su ruta alternativa r. Variable lineal: ``i * k + r``.

    minimizar  x^T Q_cost x  +  lambda * (x^T Q_constraint x + n_vehiculos)

``Q_constraint`` codifica «exactamente una ruta por vehículo»: sobre estados factibles
``x^T Q_constraint x == -n_vehiculos``.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

# Parámetros por defecto del paper (Tabla 1) usados en el trabajo original.
ALPHA = 10.0  # intensidad de la penalización por proximidad
GAMMA = 4.0  # horizonte de seguridad (en segundos de headway)
VENTANA_TIEMPO = 600.0  # solo se comparan trayectorias en los primeros 600 s


def var_index(vehiculo: int, ruta: int, k_rutas: int) -> int:
    """Índice lineal de la variable binaria (vehículo, ruta)."""
    return int(vehiculo) * k_rutas + int(ruta)


def conflict_weights(
    df_trayectorias: pd.DataFrame,
    k_rutas: int,
    *,
    alpha: float = ALPHA,
    gamma: float = GAMMA,
    ventana: float = VENTANA_TIEMPO,
) -> pd.DataFrame:
    """Pares de variables (u < v) con penalización por proximidad, en forma dispersa.

    Dos trayectorias de vehículos distintos que coinciden en el mismo tramo e instante a distancia ``d``
    con velocidad media ``v`` aportan ``score = alpha * max(1 - d / (gamma * v), 0)``. Cada una de las
    entradas ``Q[u, v]`` y ``Q[v, u]`` recibe ``0.5 * score``; ``w`` es esa mitad, sumada sobre todos los instantes.
    Columnas: ``u``, ``v``, ``w``.
    """
    cols = ["vehiculo", "ruta", "tiempo_s", "tramo", "posicion_m", "velocidad_m_s"]
    m = df_trayectorias.loc[df_trayectorias["tiempo_s"] <= ventana, cols]
    pares = m.merge(m, on=["tramo", "tiempo_s"], suffixes=("_1", "_2"))
    pares = pares[
        pares["vehiculo_1"] < pares["vehiculo_2"]
    ]  # cada par no ordenado, vehículos distintos
    d = (pares["posicion_m_1"] - pares["posicion_m_2"]).abs()
    v_media = 0.5 * (pares["velocidad_m_s_1"] + pares["velocidad_m_s_2"])
    ok = (d > 0) & (v_media > 0)
    pares, d, v_media = pares[ok], d[ok], v_media[ok]
    score = alpha * (1.0 - d / (gamma * v_media)).clip(lower=0.0)
    out = pd.DataFrame(
        {
            "u": pares["vehiculo_1"].astype(int) * k_rutas + pares["ruta_1"].astype(int),
            "v": pares["vehiculo_2"].astype(int) * k_rutas + pares["ruta_2"].astype(int),
            "w": 0.5 * score,
        }
    )
    out = out[out["w"] > 0]
    return out.groupby(["u", "v"], as_index=False)["w"].sum()


def diagonal_costs(df_rutas: pd.DataFrame, k_rutas: int) -> np.ndarray:
    """Retraso de cada ruta respecto a la mejor del mismo vehículo (``duracion_s - min``)."""
    n_veh = df_rutas["vehiculo"].nunique()
    diag = np.zeros(n_veh * k_rutas)
    t_min = df_rutas.groupby("vehiculo")["duracion_s"].transform("min")
    u = df_rutas["vehiculo"].astype(int) * k_rutas + df_rutas["ruta"].astype(int)
    diag[u.to_numpy()] = (df_rutas["duracion_s"] - t_min).to_numpy()
    return diag


def build_cost_matrix(
    df_rutas: pd.DataFrame,
    df_trayectorias: pd.DataFrame,
    *,
    alpha: float = ALPHA,
    gamma: float = GAMMA,
    ventana: float = VENTANA_TIEMPO,
) -> np.ndarray:
    """Matriz Q_cost densa: diagonal = retraso respecto a la mejor ruta del vehículo;
    fuera de la diagonal = penalización por ir demasiado cerca en el mismo tramo e instante."""
    n_veh = df_rutas["vehiculo"].nunique()
    k = df_rutas["ruta"].nunique()
    Q = np.diag(diagonal_costs(df_rutas, k))
    w = conflict_weights(df_trayectorias, k, alpha=alpha, gamma=gamma, ventana=ventana)
    Q[w["u"].to_numpy(), w["v"].to_numpy()] += w["w"].to_numpy()
    Q[w["v"].to_numpy(), w["u"].to_numpy()] += w["w"].to_numpy()
    assert Q.shape == (n_veh * k, n_veh * k)
    return Q


def build_constraint_matrix(n_vehiculos: int, k_rutas: int) -> np.ndarray:
    """Matriz Q_constraint de «una ruta por vehículo» (forma (sum x - 1)^2 sin el término constante)."""
    n = n_vehiculos * k_rutas
    Q = np.zeros((n, n))
    for i in range(n_vehiculos):
        for a in range(k_rutas):
            u = var_index(i, a, k_rutas)
            Q[u, u] -= 2.0
            for b in range(k_rutas):
                Q[u, var_index(i, b, k_rutas)] += 1.0
    return Q


def penalty_lambda(Q_cost: np.ndarray) -> float:
    """λ mínimo seguro: el mayor impacto total que una sola variable puede tener sobre el coste."""
    n = Q_cost.shape[0]
    return float(max(Q_cost[u, :].sum() + Q_cost[:, u].sum() - Q_cost[u, u] for u in range(n)))


@dataclass(frozen=True)
class TFOProblem:
    """Instancia completa lista para resolver."""

    n_vehiculos: int
    k_rutas: int
    Q_cost: np.ndarray
    Q_constraint: np.ndarray
    lam: float

    @property
    def n_vars(self) -> int:
        return self.n_vehiculos * self.k_rutas

    @property
    def qubo(self) -> np.ndarray:
        """QUBO total a enviar al solver: Q_cost + λ · Q_constraint."""
        return self.Q_cost + self.lam * self.Q_constraint

    @property
    def offset(self) -> float:
        """Constante que devuelve la energía del QUBO a la escala del coste real."""
        return self.n_vehiculos * self.lam

    def cost(self, x: np.ndarray) -> float:
        return float(x @ self.Q_cost @ x)

    def is_feasible(self, x: np.ndarray) -> bool:
        return bool(np.isclose(x @ self.Q_constraint @ x, -self.n_vehiculos))

    def decode(self, x: np.ndarray) -> list[int]:
        """Ruta elegida por vehículo (-1 si el vehículo no tiene exactamente una ruta)."""
        k = self.k_rutas
        return [
            int(np.argmax(x[i * k : (i + 1) * k])) if x[i * k : (i + 1) * k].sum() == 1 else -1
            for i in range(self.n_vehiculos)
        ]

    def selfish(self) -> np.ndarray:
        """Caso egoísta: todos los vehículos toman su ruta 0 (la más rápida)."""
        return np.array([1 if u % self.k_rutas == 0 else 0 for u in range(self.n_vars)])


def build_problem(
    df_rutas: pd.DataFrame, df_trayectorias: pd.DataFrame, **kwargs: float
) -> TFOProblem:
    n_veh = int(df_rutas["vehiculo"].nunique())
    k = int(df_rutas["ruta"].nunique())
    Q_cost = build_cost_matrix(df_rutas, df_trayectorias, **kwargs)
    Q_con = build_constraint_matrix(n_veh, k)
    return TFOProblem(n_veh, k, Q_cost, Q_con, penalty_lambda(Q_cost))
