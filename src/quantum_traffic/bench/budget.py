"""Comparación justa a igual presupuesto de reloj (Bloque C).

Cada método es «anytime»: corre hasta agotar un presupuesto de reloj (``time.perf_counter``) y devuelve la
mejor solución FACTIBLE hallada dentro de él, junto con la curva «mejor coste vs tiempo».

Qué cuenta dentro del presupuesto (el reloj arranca al llamar a ``run_method``, con la instancia ya cargada):
todo el trabajo propio del método, incluido el preprocesado: construir la QUBO penalizada (SA/Tabu QUBO),
precalcular los bloques de vecinos (SA nativo, búsqueda local iterada), el voraz + búsqueda local que da la
pista a CP-SAT y la construcción del modelo CP-SAT, y la evaluación del coste de las muestras. El tiempo de
preprocesado se registra además aparte (``setup_s``). La carga de la instancia desde disco NO cuenta.

Una solución cuenta si se obtiene antes de ``presupuesto·(1 + GRACE_REL) + GRACE_ABS`` (holgura pequeña
para el grano de reloj y del sistema operativo). Las que llegan más tarde se guardan en ``late_curve`` y en
``best_cost_any``, pero no entran en la comparación (p. ej. Tabu o CP-SAT en N = 1000 con 0,1 s, cuyo
preprocesado ya supera el presupuesto).

Parada temprana: SOLO si se alcanza la mejor conocida PROBADA (``target``; N ≤ 50). Se registra
``stopped_early`` y ``time_to_best``.

Reglas de cada método para ocupar el presupuesto:

- ``greedy_ils`` (1 hilo): voraz + 1-opt; después búsqueda local iterada: perturba s ∈ [2, s_max] vehículos
  (uno al azar y vecinos suyos en el grafo de conflictos; s_max = clip(n/10, 2, 8)) a una ruta distinta al
  azar, desciende con 1-opt incremental (cola de vehículos afectados) y acepta solo si mejora. Antes de cada
  iteración comprueba que la duración media de una iteración cabe en lo que queda.
- ``sa_assign`` (1 hilo, NumPy): ``AssignmentSA`` con R = 8 lecturas vectorizadas y reinicios de longitud
  creciente: 10, 20, 40, … barridos (factor 2). El tiempo por barrido se mide en cada nivel; si el nivel
  siguiente no cabe, se usa el mayor número de barridos que cabe en el 90 % de lo que queda (≥ 10) y se
  sigue así hasta que no quepan 10. Guarda: dentro de un recocido se comprueba el reloj antes de cada
  barrido y se corta si el siguiente no cabría (las cadenas siempre son factibles).
- ``sa_qubo`` (1 hilo, C++): ``SimulatedAnnealingSampler`` sobre la QUBO con λ_i por vehículo (la mejor
  variante del banco), programa geométrico y rango β por defecto. Misma regla de reinicios crecientes con
  100, 200, 400, … barridos y R = 8 lecturas por llamada; la duración se extrapola de la llamada anterior
  (proporcional a los barridos, conservador porque incluye la conversión de la BQM). Guarda:
  ``interrupt_function`` corta entre lecturas si la siguiente no cabría.
- ``tabu_qubo`` (1 hilo, C++): ``TabuSampler`` sobre la misma QUBO, una lectura (el algoritmo ya reinicia
  internamente, MST2) con ``timeout`` = lo que queda del presupuesto tras construir la BQM. Con una
  referencia probada se pasa ``energy_threshold`` = óptimo − offset de la BQM (dwave-samplers compara sin
  el offset; con λ_i seguro, energía ≤ óptimo ⇒ estado fundamental factible). Su sobrecoste fijo inicial (≈ 0,12 s en N = 1000) no es interrumpible.
- ``cpsat8`` / ``cpsat1``: voraz + 1-opt como pista (y como primera solución de la curva), el mismo modelo
  que ``exact.cpsat_assignment`` y ``max_time_in_seconds`` = lo que queda; 8 o 1 workers. Un callback
  registra cada solución mejorada y para la búsqueda si se alcanza la referencia probada.
"""

from __future__ import annotations

import math
import os
import platform
import time
from collections import deque
from pathlib import Path

import numpy as np
from dwave.samplers import SimulatedAnnealingSampler, TabuSampler
from ortools.sat.python import cp_model

from quantum_traffic.bench.cache import cached, seed_for
from quantum_traffic.bench.classical import AssignmentSA, greedy, local_search
from quantum_traffic.bench.exact import SCALE
from quantum_traffic.bench.metrics import at_target
from quantum_traffic.bench.problem import Instance, penalized_bqm, samples_to_x
from quantum_traffic.bench.runs import lam_for

METHODS = ("greedy_ils", "sa_assign", "sa_qubo", "tabu_qubo", "cpsat8", "cpsat1")
THREADS = {"greedy_ils": 1, "sa_assign": 1, "sa_qubo": 1, "tabu_qubo": 1, "cpsat8": 8, "cpsat1": 1}
GRACE_REL, GRACE_ABS = 0.05, 0.005  # holgura para aceptar una solución: 5 % del presupuesto + 5 ms
SA_ASSIGN_READS, SA_ASSIGN_S0 = 8, 10
SA_QUBO_READS, SA_QUBO_S0 = 8, 100
FILL_SAFETY = 0.9  # el último nivel de SA usa como mucho el 90 % de lo que queda


class Anytime:
    """Reloj, curva de mejora y parada temprana de una ejecución con presupuesto."""

    def __init__(self, inst: Instance, budget: float, target: float | None = None):
        self.inst, self.budget, self.target = inst, float(budget), target
        self.grace = GRACE_REL * self.budget + GRACE_ABS
        self.t0 = time.perf_counter()
        self.limit = self.t0 + self.budget + self.grace  # instante absoluto tras el que nada cuenta
        self.best_cost, self.best = math.inf, None
        self.best_any = math.inf
        self.curve: list[list[float]] = []
        self.late: list[list[float]] = []
        self.time_to_target: float | None = None

    def elapsed(self) -> float:
        return time.perf_counter() - self.t0

    def remaining(self) -> float:
        """Presupuesto que queda (sin la holgura)."""
        return self.budget - self.elapsed()

    @property
    def done(self) -> bool:
        """Parada temprana: se ha alcanzado la referencia probada dentro del presupuesto."""
        return self.time_to_target is not None

    def offer(self, assignment: np.ndarray, cost: float | None = None) -> bool:
        """Registra una solución factible; devuelve True si mejora la mejor válida (dentro de plazo)."""
        t = self.elapsed()
        c = self.inst.cost(assignment) if cost is None else float(cost)
        if c < self.best_any - 1e-9:
            self.best_any = c
        if t > self.budget + self.grace:
            if not self.late or c < self.late[-1][1] - 1e-9:
                self.late.append([t, c])
            return False
        if c >= self.best_cost - 1e-9:
            return False
        self.best_cost, self.best = c, np.asarray(assignment).copy()
        self.curve.append([t, c])
        if (
            self.target is not None
            and self.time_to_target is None
            and at_target(np.array([c]), self.target)[0]
        ):
            self.time_to_target = t
        return True

    def result(self) -> dict:
        wall = self.elapsed()
        found = self.best is not None
        return {
            "found": found,
            "best_cost": self.best_cost if found else None,
            "best_assignment": self.best.tolist() if found else None,
            "curve": self.curve,
            "late_curve": self.late,
            "best_cost_any": self.best_any if math.isfinite(self.best_any) else None,
            "wall_s": wall,
            "overrun_s": max(0.0, wall - self.budget),
            "grace_s": self.grace,
            "stopped_early": self.done,
        }


# --- búsqueda local iterada ---------------------------------------------------------------------
class _IncrementalLS:
    """1-opt incremental: tras cambiar unos pocos vehículos solo se revisan ellos y sus vecinos."""

    def __init__(self, inst: Instance):
        n, k = inst.n, inst.k
        nz = (inst.S.reshape(n, k, n, k) != 0).any(axis=(1, 3))
        self.nbrs = [np.flatnonzero(nz[i]) for i in range(n)]
        self.inst = inst

    def field(self, a: np.ndarray) -> np.ndarray:
        inst = self.inst
        return inst.S[np.arange(inst.n) * inst.k + a].sum(axis=0)

    def move(self, a, field, i, new) -> float:
        """Cambia el vehículo i a la ruta ``new`` (in situ) y devuelve el cambio de coste."""
        inst, k = self.inst, self.inst.k
        u, v = i * k + a[i], i * k + new
        delta = inst.d[v] - inst.d[u] + field[v] - field[u]
        field += inst.S[v] - inst.S[u]
        a[i] = new
        return float(delta)

    def descend(self, a, field, cost, queue) -> float:
        inst, k = self.inst, self.inst.k
        inq = np.zeros(inst.n, dtype=bool)
        dq = deque()
        for i in queue:
            if not inq[i]:
                inq[i] = True
                dq.append(int(i))
        while dq:
            i = dq.popleft()
            inq[i] = False
            u0 = i * k
            e = inst.d[u0 : u0 + k] + field[u0 : u0 + k]
            b = int(np.argmin(e))
            if e[b] < e[a[i]] - 1e-9:
                cost += self.move(a, field, i, b)
                for j in self.nbrs[i]:
                    if not inq[j]:
                        inq[j] = True
                        dq.append(int(j))
        return cost


def greedy_ils(
    inst: Instance,
    budget: float,
    seed: int,
    target: float | None = None,
    max_iters: int | None = None,
) -> dict:
    """Voraz + búsqueda local y, con el tiempo restante, búsqueda local iterada.

    ``max_iters`` fija el número de iteraciones (modo determinista para tests: no se mira el reloj, salvo
    la parada temprana)."""
    tr = Anytime(inst, budget, target)
    rng = np.random.default_rng(seed)
    n, k = inst.n, inst.k
    a = local_search(inst, greedy(inst))
    cur = inst.cost(a)
    tr.offer(a, cur)
    ls = _IncrementalLS(inst)
    field = ls.field(a)
    setup = tr.elapsed()
    s_max = int(np.clip(n // 10, 2, 8))
    it, accepted, t_iter = 0, 0, 0.0
    while not tr.done and n >= 2:
        if max_iters is not None:
            if it >= max_iters:
                break
        elif tr.elapsed() + t_iter > budget:
            break
        t_start = time.perf_counter()
        b, f, c = a.copy(), field.copy(), cur
        s = int(rng.integers(2, s_max + 1))
        i0 = int(rng.integers(n))
        pool = ls.nbrs[i0]
        if len(pool) >= s - 1:
            chosen = np.r_[i0, rng.choice(pool, s - 1, replace=False)]
        else:
            others = np.setdiff1d(np.arange(n), np.r_[i0, pool])
            extra = rng.choice(others, min(len(others), s - 1 - len(pool)), replace=False)
            chosen = np.r_[i0, pool, extra].astype(int)
        for i in chosen:
            c += ls.move(b, f, int(i), int((b[i] + rng.integers(1, k)) % k))
        queue = np.unique(np.concatenate([chosen] + [ls.nbrs[int(i)] for i in chosen]))
        c = ls.descend(b, f, c, queue)
        if c < cur - 1e-9:
            a, cur = b, inst.cost(b)  # coste exacto (sin deriva numérica)
            field = ls.field(a)
            accepted += 1
            tr.offer(a, cur)
        it += 1
        dt = time.perf_counter() - t_start
        t_iter = dt if it == 1 else 0.9 * t_iter + 0.1 * dt
    return tr.result() | {"setup_s": setup, "iterations": it, "accepted": accepted, "s_max": s_max}


# --- SA nativo con reinicios crecientes -----------------------------------------------------------
def _anneal(
    asa: AssignmentSA, R: int, sweeps: int, rng: np.random.Generator, limit: float
) -> tuple[np.ndarray, int]:
    """Mismo bucle que ``AssignmentSA.sample`` (con un generador compartido) y guarda de reloj: antes de
    cada barrido se comprueba que cabe antes de ``limit``. Devuelve (asignaciones, barridos hechos)."""
    inst = asa.inst
    n, k = inst.n, inst.k
    b0, b1 = asa.beta_range
    betas = np.geomspace(b0, b1, sweeps)
    A = rng.integers(0, k, size=(R, n))
    t_sweep, done = 0.0, 0
    for beta in betas:
        t_s = time.perf_counter()
        if t_s + t_sweep > limit:
            break
        for i in rng.permutation(n):
            nb = asa.nbrs[i]
            if len(nb):
                e = asa.B[i][np.arange(len(nb))[None, :], :, A[:, nb]].sum(axis=1)
                e += asa.d[i]
            else:
                e = np.broadcast_to(asa.d[i], (R, k))
            g = rng.gumbel(size=(R, k))
            A[:, i] = np.argmax(-beta * (e - e.min(axis=1, keepdims=True)) + g, axis=1)
        t_sweep = max(t_sweep, time.perf_counter() - t_s)
        done += 1
    return A, done


def _next_sweeps(
    proposed: int, last_sweeps: int, last_wall: float, remaining: float, minimum: int
) -> int:
    """Barridos del siguiente nivel: el doble del anterior si cabe; si no, los que caben en el 90 % de lo
    que queda (extrapolando la duración del nivel anterior); 0 si no caben ni ``minimum``."""
    if last_wall <= 0:
        return proposed
    fit = int(FILL_SAFETY * remaining * last_sweeps / last_wall)
    s = min(proposed, fit)
    return s if s >= minimum else 0


def sa_assign(inst: Instance, budget: float, seed: int, target: float | None = None) -> dict:
    tr = Anytime(inst, budget, target)
    rng = np.random.default_rng(seed)
    asa = AssignmentSA(inst)
    setup = tr.elapsed()
    R, s0 = SA_ASSIGN_READS, SA_ASSIGN_S0
    levels, proposed, last = [], s0, (0, 0.0)
    while not tr.done and tr.remaining() > 0:
        sweeps = _next_sweeps(proposed, last[0], last[1], tr.remaining(), s0)
        if sweeps == 0:
            break
        t = time.perf_counter()
        A, done = _anneal(asa, R, sweeps, rng, tr.limit)
        costs = [inst.cost(a) for a in A]
        j = int(np.argmin(costs))
        tr.offer(A[j], costs[j])
        wall = time.perf_counter() - t
        levels.append({"sweeps": sweeps, "sweeps_done": done, "reads": R, "wall_s": wall})
        if done < sweeps:  # cortado por la guarda: no queda tiempo
            break
        last, proposed = (sweeps, wall), 2 * sweeps
    return tr.result() | {"setup_s": setup, "levels": levels}


# --- dwave-samplers sobre la QUBO penalizada ------------------------------------------------------
def _feasible_assignments(inst: Instance, X: np.ndarray) -> np.ndarray:
    feas = inst.violations(X) == 0
    return X[feas].reshape(-1, inst.n, inst.k).argmax(axis=2)


def sa_qubo(inst: Instance, budget: float, seed: int, target: float | None = None) -> dict:
    tr = Anytime(inst, budget, target)
    rng = np.random.default_rng(seed)
    bqm = penalized_bqm(inst, lam_for(inst, "per_vehicle"))
    sampler = SimulatedAnnealingSampler()
    setup = tr.elapsed()
    R, s0 = SA_QUBO_READS, SA_QUBO_S0
    levels, proposed, last = [], s0, (0, 0.0)
    t_read = 0.0

    def interrupt() -> bool:
        return time.perf_counter() + t_read > tr.limit

    while not tr.done and tr.remaining() > 0:
        sweeps = _next_sweeps(proposed, last[0], last[1], tr.remaining(), s0)
        if sweeps == 0:
            break
        t_read = (last[1] / R) * sweeps / last[0] if last[0] else 0.0
        t = time.perf_counter()
        ss = sampler.sample(
            bqm,
            num_reads=R,
            num_sweeps=sweeps,
            beta_schedule_type="geometric",
            seed=int(rng.integers(2**31)),
            interrupt_function=interrupt,
        )
        X = samples_to_x(ss, inst.n_vars)
        A = _feasible_assignments(inst, X)
        if len(A):
            costs = [inst.cost(a) for a in A]
            j = int(np.argmin(costs))
            tr.offer(A[j], costs[j])
        wall = time.perf_counter() - t
        levels.append(
            {"sweeps": sweeps, "reads": R, "reads_done": len(X), "feasible": len(A), "wall_s": wall}
        )
        if len(X) < R:  # interrumpido: no queda tiempo
            break
        last, proposed = (sweeps, wall), 2 * sweeps
    return tr.result() | {"setup_s": setup, "levels": levels, "lam": "per_vehicle"}


def tabu_qubo(inst: Instance, budget: float, seed: int, target: float | None = None) -> dict:
    tr = Anytime(inst, budget, target)
    bqm = penalized_bqm(inst, lam_for(inst, "per_vehicle"))
    setup = tr.elapsed()
    timeout_ms = max(1, int(tr.remaining() * 1000))
    kw = {}
    if target is not None:  # el umbral de dwave-samplers se compara con la energía SIN el offset
        kw["energy_threshold"] = float(target) + 1e-6 * max(1.0, abs(target)) - bqm.offset
    ss = TabuSampler().sample(bqm, num_reads=1, timeout=timeout_ms, seed=seed, **kw)
    X = samples_to_x(ss, inst.n_vars)
    A = _feasible_assignments(inst, X)
    for a in A:
        tr.offer(a)
    return tr.result() | {
        "setup_s": setup,
        "timeout_ms": timeout_ms,
        "reads": 1,
        "feasible": len(A),
        "lam": "per_vehicle",
        "energy": float(ss.first.energy),
    }


# --- CP-SAT -------------------------------------------------------------------------------------
class _Callback(cp_model.CpSolverSolutionCallback):
    def __init__(self, inst: Instance, x, tr: Anytime):
        super().__init__()
        self.inst, self.x, self.tr = inst, x, tr

    def on_solution_callback(self) -> None:
        xv = np.array([self.Value(v) for v in self.x]).reshape(self.inst.n, self.inst.k)
        self.tr.offer(xv.argmax(axis=1))
        if self.tr.done:
            self.StopSearch()


def build_cpsat_model(inst: Instance, scale: int = SCALE):
    """El mismo modelo que ``exact.cpsat_assignment`` (copiado para poder añadir un callback)."""
    n, k = inst.n, inst.k
    m = cp_model.CpModel()
    x = [m.NewBoolVar(f"x{u}") for u in range(inst.n_vars)]
    for i in range(n):
        m.AddExactlyOne(x[i * k : (i + 1) * k])
    lin = np.floor(inst.d * scale).astype(np.int64)
    r, c = np.nonzero(np.triu(inst.S, 1))
    w = np.floor(inst.S[r, c] * scale).astype(np.int64)
    keep = w > 0
    ys, ws = [], []
    for u, v, wi in zip(r[keep], c[keep], w[keep]):
        y = m.NewBoolVar("")
        m.AddBoolOr([x[u].Not(), x[v].Not(), y])
        ys.append(y)
        ws.append(int(wi))
    m.Minimize(cp_model.LinearExpr.WeightedSum(x + ys, [int(v) for v in lin] + ws))
    return m, x


def cpsat(
    inst: Instance, budget: float, seed: int, target: float | None = None, workers: int = 8
) -> dict:
    tr = Anytime(inst, budget, target)
    hint = local_search(inst, greedy(inst))
    tr.offer(hint)
    t_hint = tr.elapsed()
    out = {"workers": workers, "hint": "greedy_ls", "hint_s": t_hint}
    if tr.done:
        return tr.result() | out | {"setup_s": t_hint, "status": "HINT_AT_TARGET"}
    m, x = build_cpsat_model(inst)
    for var, val in zip(x, inst.to_x(hint)[0]):
        m.AddHint(var, int(val))
    setup = tr.elapsed()
    rem = tr.remaining()
    out |= {"setup_s": setup}
    if rem <= 1e-3:
        return tr.result() | out | {"status": "NO_TIME_LEFT"}
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(rem)
    solver.parameters.num_workers = int(workers)
    solver.parameters.random_seed = int(seed)
    status = solver.Solve(m, _Callback(inst, x, tr))
    out |= {"status": solver.StatusName(status), "time_limit_s": rem}
    if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        out["lower_bound"] = solver.BestObjectiveBound() / SCALE
    return tr.result() | out


# --- celdas -----------------------------------------------------------------------------------
def run_method(
    inst: Instance, method: str, budget: float, seed: int, target: float | None = None
) -> dict:
    if method == "greedy_ils":
        return greedy_ils(inst, budget, seed, target)
    if method == "sa_assign":
        return sa_assign(inst, budget, seed, target)
    if method == "sa_qubo":
        return sa_qubo(inst, budget, seed, target)
    if method == "tabu_qubo":
        return tabu_qubo(inst, budget, seed, target)
    if method in ("cpsat8", "cpsat1"):
        return cpsat(inst, budget, seed, target, workers=THREADS[method])
    raise ValueError(method)


def budget_tag(budget: float) -> str:
    return f"{budget:g}"


def cell_path(out: Path, inst_name: str, method: str, budget: float, replica: int) -> Path:
    return out / "equal_time" / inst_name / f"{method}-b{budget_tag(budget)}-s{replica}.json"


def cell_seed(inst_name: str, method: str, budget: float, replica: int) -> int:
    return seed_for(
        {
            "instance": inst_name,
            "method": method,
            "budget_s": float(budget),
            "replica": int(replica),
        }
    )


def run_cell(
    inst: Instance,
    method: str,
    budget: float,
    replica: int,
    ref: dict,
    out: Path,
    verbose: bool = False,
) -> dict:
    """Ejecuta (o lee de la caché) una celda (instancia, método, presupuesto, réplica).

    ``ref`` es la entrada de ``references.json`` (``best_cost``, ``proven``); la parada temprana solo se
    activa si ``proven``."""
    path = cell_path(out, inst.name, method, budget, replica)
    seed = cell_seed(inst.name, method, budget, replica)
    bk, proven = float(ref["best_cost"]), bool(ref.get("proven", False))

    def compute() -> dict:
        if verbose:
            print(
                f"  · {inst.name} {method} {budget_tag(budget)} s réplica {replica} ...", flush=True
            )
        res = run_method(inst, method, budget, seed, bk if proven else None)
        reach = [t for t, c in res["curve"] if at_target(np.array([c]), bk)[0]]
        found = res["found"]
        return {
            "instance": inst.name,
            "n": inst.n,
            "method": method,
            "budget_s": float(budget),
            "replica": replica,
            "seed": seed,
            "threads": THREADS[method],
            "best_known": bk,
            "best_known_proven": proven,
            "ratio": res["best_cost"] / bk if found else None,
            "reached_best_known": bool(reach),
            "time_to_best": reach[0] if reach else None,
            "improves_best_known": bool(found and res["best_cost"] < bk - 1e-6 * max(1.0, bk)),
            "budget_includes": "preprocesado (QUBO/modelo/vecinos/pista) y evaluación del coste",
            "machine": platform.machine(),
            "cpu_count": os.cpu_count(),
        } | res

    return cached(path, compute)


CSV_FIELDS = (
    "instance",
    "n",
    "method",
    "budget_s",
    "replica",
    "seed",
    "threads",
    "found",
    "best_cost",
    "ratio",
    "best_known",
    "best_known_proven",
    "reached_best_known",
    "time_to_best",
    "stopped_early",
    "improves_best_known",
    "wall_s",
    "setup_s",
    "overrun_s",
    "best_cost_any",
    "n_improvements",
    "status",
)


def csv_row(cell: dict) -> dict:
    return {f: cell.get(f) for f in CSV_FIELDS} | {"n_improvements": len(cell["curve"])}


def summarize_cells(cells: list[dict]) -> list[dict]:
    """Agregado por N × presupuesto × método (ratios solo de las semillas con solución en plazo)."""
    groups: dict[tuple, list[dict]] = {}
    for c in cells:
        groups.setdefault((c["n"], c["budget_s"], c["method"]), []).append(c)
    rows = []
    for (n, b, m), cs in sorted(
        groups.items(), key=lambda g: (g[0][1], g[0][0], METHODS.index(g[0][2]))
    ):
        r = np.array([c["ratio"] for c in cs if c["ratio"] is not None], dtype=float)
        ttb = [c["time_to_best"] for c in cs if c["time_to_best"] is not None]
        rows.append(
            {
                "n": n,
                "budget_s": b,
                "method": m,
                "seeds": len(cs),
                "found": len(r),
                "ratio_median": float(np.median(r)) if len(r) else None,
                "ratio_min": float(r.min()) if len(r) else None,
                "ratio_max": float(r.max()) if len(r) else None,
                "frac_best_known": float(np.mean([c["reached_best_known"] for c in cs])),
                "time_to_best_median": float(np.median(ttb)) if ttb else None,
                "wall_median": float(np.median([c["wall_s"] for c in cs])),
                "overrun_max": float(max(c["overrun_s"] for c in cs)),
                "improves_best_known": int(sum(c["improves_best_known"] for c in cs)),
            }
        )
    return rows
