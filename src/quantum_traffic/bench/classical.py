"""Solvers clásicos: referencias (egoísta, voraz), búsqueda local, SA sobre asignaciones y envoltorios de
``dwave-samplers`` (SA y Tabu sobre la QUBO penalizada).

Todas las funciones devuelven asignaciones (vector de rutas por vehículo) o muestras binarias, más el tiempo
de reloj medido con ``time.perf_counter``.
"""

from __future__ import annotations

import time

import numpy as np
from dwave.samplers import SimulatedAnnealingSampler, TabuSampler

from quantum_traffic.bench.problem import Instance, penalized_bqm, samples_to_x, variable_bounds


# --- referencias deterministas -----------------------------------------------------------------
def greedy(inst: Instance) -> np.ndarray:
    """Voraz secuencial: los vehículos con más conflicto eligen primero la ruta que menos coste añade
    (retraso propio + interacción con los ya asignados)."""
    n, k = inst.n, inst.k
    weight = inst.S.reshape(n, k, inst.n_vars).sum(axis=(1, 2))
    order = np.argsort(-weight, kind="stable")
    field = np.zeros(inst.n_vars)
    a = np.full(n, -1)
    for i in order:
        u0 = i * k
        b = int(np.argmin(inst.d[u0 : u0 + k] + field[u0 : u0 + k]))
        a[i] = b
        field += inst.S[u0 + b]
    return a


def local_search(inst: Instance, assignment: np.ndarray, max_sweeps: int = 10_000) -> np.ndarray:
    """Descenso 1-opt (cambiar la ruta de un vehículo) hasta un mínimo local."""
    n, k = inst.n, inst.k
    a = np.asarray(assignment).copy()
    field = inst.S[np.arange(n) * k + a].sum(axis=0)  # interacción de cada variable con las activas
    for _ in range(max_sweeps):
        improved = False
        for i in range(n):
            u0 = i * k
            e = inst.d[u0 : u0 + k] + field[u0 : u0 + k]
            b = int(np.argmin(e))
            if e[b] < e[a[i]] - 1e-9:
                field += inst.S[u0 + b] - inst.S[u0 + a[i]]
                a[i] = b
                improved = True
        if not improved:
            break
    return a


# --- SA con la restricción nativa (siempre factible) --------------------------------------------
class AssignmentSA:
    """Simulated annealing sobre asignaciones: el movimiento elemental reelige la ruta de un vehículo
    (baño térmico entre sus k rutas), así que toda muestra es factible y no hace falta λ.

    Vectorizado sobre las lecturas: en cada paso se actualiza el mismo vehículo en todas las cadenas y su
    campo local se calcula al vuelo con los bloques ``S[(i, ·), (j, ·)]`` de sus vecinos. Un barrido = una
    pasada por los n vehículos (en orden aleatorio). Escrito en NumPy: por movimiento es mucho más lento que
    el SA en C++ de ``dwave-samplers``, así que se compara por barridos y no por tiempo de reloj.
    """

    def __init__(self, inst: Instance):
        self.inst = inst
        n, k = inst.n, inst.k
        blocks = inst.S.reshape(n, k, n, k)
        nz = (blocks != 0).any(axis=(1, 3))
        self.nbrs = [np.flatnonzero(nz[i]) for i in range(n)]
        # B[i] tiene forma (deg, k, k): B[i][m, b, c] = S[(i, b), (nbrs[m], c)]
        self.B = [blocks[i][:, self.nbrs[i], :].transpose(1, 0, 2).copy() for i in range(n)]
        self.d = inst.d.reshape(n, k)
        vb = variable_bounds(inst)
        pos = np.concatenate([inst.d[inst.d > 0], inst.S[inst.S > 0]])
        # mismo criterio que el rango por defecto de dwave-samplers: caliente = ln2 / mayor salto de energía,
        # frío = ln100 / menor salto distinto de cero.
        self.beta_range = (float(np.log(2) / vb.max()), float(np.log(100) / pos.min()))

    def sample(
        self,
        num_reads: int,
        num_sweeps: int,
        seed: int,
        beta_range: tuple[float, float] | None = None,
    ) -> tuple[np.ndarray, float]:
        """Devuelve (asignaciones R × n, tiempo de reloj en s)."""
        t0 = time.perf_counter()
        inst, rng = self.inst, np.random.default_rng(seed)
        n, k, R = inst.n, inst.k, num_reads
        b0, b1 = beta_range or self.beta_range
        betas = np.geomspace(b0, b1, num_sweeps)
        A = rng.integers(0, k, size=(R, n))
        for beta in betas:
            for i in rng.permutation(n):
                nb = self.nbrs[i]
                if len(nb):
                    e = self.B[i][np.arange(len(nb))[None, :], :, A[:, nb]].sum(axis=1)  # (R, k)
                    e += self.d[i]
                else:
                    e = np.broadcast_to(self.d[i], (R, k))
                g = rng.gumbel(size=(R, k))  # truco Gumbel-max = muestreo de Boltzmann
                A[:, i] = np.argmax(-beta * (e - e.min(axis=1, keepdims=True)) + g, axis=1)
        return A, time.perf_counter() - t0


# --- dwave-samplers sobre la QUBO penalizada ----------------------------------------------------
def run_sa(
    inst: Instance, lam, num_reads: int, num_sweeps: int, seed: int
) -> tuple[np.ndarray, float]:
    """SA de dwave-samplers (C++, un hilo). Devuelve (muestras binarias R × n·k, tiempo de reloj)."""
    bqm = penalized_bqm(inst, lam)
    t0 = time.perf_counter()
    ss = SimulatedAnnealingSampler().sample(
        bqm, num_reads=num_reads, num_sweeps=num_sweeps, seed=seed, beta_schedule_type="geometric"
    )
    wall = time.perf_counter() - t0
    return samples_to_x(ss, inst.n_vars), wall


def run_tabu(
    inst: Instance, lam, num_reads: int, timeout_ms: int, seed: int
) -> tuple[np.ndarray, float]:
    """Tabu de dwave-samplers: cada lectura corre ``timeout_ms`` desde un estado aleatorio."""
    bqm = penalized_bqm(inst, lam)
    t0 = time.perf_counter()
    ss = TabuSampler().sample(bqm, num_reads=num_reads, timeout=timeout_ms, seed=seed)
    wall = time.perf_counter() - t0
    return samples_to_x(ss, inst.n_vars), wall
