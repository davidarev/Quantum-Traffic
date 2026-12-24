"""Motor de la campaña de QPU (B5) con backend intercambiable.

Flujo de cada **llamada** (un lote de 100 lecturas):

1. QUBO penalizada (``penalized_terms``) → Ising lógico (``qubo_to_ising``).
2. Incrustado con el embedding fijo de ``results/embeddings/`` (no se recalcula), con
   ``EmbeddedStructure.embed_bqm(..., smear_vartype=SPIN)``: exactamente lo que hace
   ``FixedEmbeddingComposite`` (campo lineal repartido a partes iguales en la cadena, acoplo lógico
   repartido entre los acopladores físicos disponibles, ``−chain_strength`` en cada acoplador interno).
3. **Escalado en el cliente** al rango del hardware (h ∈ [−6, 6], J ∈ [−1, 1]; opcionalmente las cadenas
   en ``extended_j_range`` [−2, 1]) y envío con ``auto_scale=False``. Es el mismo divisor que aplicaría el
   autoescalado de D-Wave, pero así se conoce y se registra: ``scale_factor`` = unidades Ising lógicas por
   unidad de hardware. Es la «compresión» que se quiere medir.
4. Spin-reversal transform (gauge) en el CLIENTE (el servidor no las admite): un gauge aleatorio distinto
   por lote, con semilla derivada de los parámetros de la llamada.
5. Envío (backend ``sa_sim`` o ``qpu``), se deshace el gauge y se desincrusta con **voto por mayoría**
   (empates con una moneda de semilla fija). Resultado en bruto: sin búsqueda local posterior.
6. Coste y violaciones con ``Instance.cost_x`` / ``violations``; resumen con ``metrics.summarize``.

**Unidades de chain_strength**: unidades Ising del problema lógico (las de ``J``), ANTES del escalado al
hardware, igual que en dwave-system. En unidades de hardware el acoplo de cadena vale
``−chain_strength / scale_factor``. (En unidades QUBO, un acoplo Ising ``J`` equivale a ``4·J``.)

**Chain strengths comparados** (ver results/qpu/AMPLIADA_REPORT.md): ``utc`` = ``uniform_torque_compensation`` (valor por
defecto de dwave-system, calculado sobre el Ising lógico como hace ``EmbeddedStructure``) y ``maxj`` = el
mayor |J| lógico (= λ/2, el acoplo intra-vehículo). En estas instancias el chain strength fija por sí solo
el factor de escala, y ``utc`` ≈ 2·``maxj``: con ``maxj`` las cadenas no añaden compresión.

**Backends**: ``SASimBackend`` (sustituto: SA de dwave-samplers sobre el problema INCRUSTADO, con ruido
gaussiano opcional en unidades de hardware; no es la dinámica de la QPU) y ``QPUBackend`` (la real). El
sampler real (``DWaveSampler``) SOLO se crea dentro de los dos caminos protegidos:

- ``run_smoke_test``: acepta únicamente el plan exacto de la prueba de humo (hash fijado en
  ``SMOKE_PLAN_HASH``), 1 llamada, tope 0,5 s; se niega si ya existe ``results/qpu/runs/smoke_*.json``.
- ``run_campaign_real``: exige stdin interactivo y que el usuario teclee el hash del plan.

**Contabilidad**: tras cada llamada se escribe de inmediato ``runs/<id>.json`` y una línea en
``usage_log.jsonl``. Antes de cada llamada: gastado + estimación de la siguiente ≤ tope (por defecto y
como máximo 60 s). Reanudable: una llamada con JSON guardado no se repite.
"""

from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
import sys
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

import dimod
import numpy as np

from quantum_traffic.bench.cache import RESULTS, _clean, seed_for, write_json
from quantum_traffic.bench.ising import H_RANGE, J_RANGE, qubo_to_ising
from quantum_traffic.bench.metrics import summarize
from quantum_traffic.bench.problem import Instance, penalized_terms
from quantum_traffic.bench.qpu import EMBED_DIR, QPU_DIR, load_solver_data, offline_solver
from quantum_traffic.bench.runs import lam_for

SOLVER_NAME = "Advantage2_system1"
EXTENDED_J_RANGE = (-2.0, 1.0)
# Tope duro, ACUMULADO en results/qpu/usage_log.jsonl (todas las etapas). C1 y C3 se lanzaron con 60 s; el
# usuario lo subió a 300 s el 2026-12-22 para la campaña ampliada. No se acepta uno mayor sin editarlo.
HARD_CAP_S = 300.0
C1_CAP_S = (
    60.0  # el que figura en el registro del plan de C1 (no cambiar: es un documento ya ejecutado)
)
SMOKE_CAP_S = (
    0.5  # tope de la prueba de humo (y de todo el gasto autorizado en la fase de preparación)
)
READS_PER_CALL = 100
DEFAULT_ANNEAL_US = 20.0
LAMBDA_DIR = RESULTS / "lambda"
REFERENCES = RESULTS / "bench" / "references.json"
REFERENCES_EXT = RESULTS / "ext" / "references_ext.json"  # instancias de la campaña ampliada

# C1: N = 6…50 con 3 λ, N = 100 (exploratorio) con 2 λ; 2 chain strengths; 10 lotes de 100 lecturas.
C1_SIZES = {
    6: ("current", "maxmin", "critical"),
    10: ("current", "maxmin", "critical"),
    20: ("current", "maxmin", "critical"),
    50: ("current", "maxmin", "critical"),
    100: ("current", "maxmin"),
}
CS_SPECS = ("utc", "maxj")
C1_BATCHES = 10
C2_SIZES = (6, 10, 20)
# C3: λ intermedia entre la crítica y la max-min (los dos extremos se repiten como control del mismo día).
C3_SIZES = (6, 10, 20)
C3_LAMS = ("critical", "critical_x1.25", "critical_x1.5", "critical_x2", "critical_x3", "maxmin")
C3_BATCHES = 20
C2_ANNEALS = (5.0, 100.0)  # el de 20 µs ya está en C1

# Campaña ampliada (ver results/qpu/AMPLIADA_PLAN.md).
D_LAMS = ("critical", "critical_x1.25", "critical_x1.5", "critical_x2", "maxmin")
D_BATCHES = 16
E_INSTANCES = ("madrid_n6_k3",)  # + 4 instancias nuevas, elegidas por el script con una regla fija
E_ANNEALS = (1.0, 5.0, 20.0, 100.0, 500.0)
E_PAUSES = (
    0.25,
    0.35,
    0.45,
)  # s de la pausa de 100 µs (rampas: 20 µs en total, proporcionales a s)
E_PAUSE_US = 100.0
E_BATCHES = 20
F_MULTS = (0.5, 0.75, 1.0, 1.25, 1.5, 2.0)  # × maxj
F_INSTANCES = ("madrid_n6_k3", "madrid_n10_k3", "madrid_n20_k3")
F_BATCHES = 20

# Hash del plan de la prueba de humo (madrid_n6_k3, λ crítico, utc, 20 µs, 1 × 100 lecturas). Fijado a mano:
# si cambia cualquier parámetro (λ, chain strength, embedding, gauge…) el test lo detecta y el camino
# `--smoke-test` se niega a ejecutar.
SMOKE_PLAN_HASH = "6567f93108c996d0"
COMPACT_STAGES = ("D", "E", "F", "G")  # sus ejecuciones se guardan como JSON comprimido


class CapExceeded(RuntimeError):
    """Gastado + estimación de la siguiente llamada superaría el tope."""


class Refused(RuntimeError):
    """Un camino protegido se niega a ejecutar (plan, hash, TTY, ficheros previos…)."""


class PreSendError(RuntimeError):
    """Error claramente anterior al envío del problema (no puede haber consumido QPU)."""


# --- datos de partida ------------------------------------------------------------------------
def critical_lambda_value(inst: Instance) -> float | None:
    p = LAMBDA_DIR / f"critical_{inst.name}.json"
    return json.loads(p.read_text())["lam_critical"] if p.exists() else None


def best_known_cost(inst_name: str, references: Path = REFERENCES) -> float:
    refs = json.loads(references.read_text())
    if inst_name not in refs:
        refs = json.loads(REFERENCES_EXT.read_text())
    return refs[inst_name]["best_cost"]


def load_fixed_embedding(
    inst: Instance, solver_name: str = SOLVER_NAME, directory: Path = EMBED_DIR
) -> dict[int, list[int]]:
    e = json.loads((directory / f"{inst.name}__{solver_name}.json").read_text())
    if not e.get("found"):
        raise RuntimeError(f"sin embedding para {inst.name}")
    return {int(k): list(map(int, v)) for k, v in e["embedding"].items()}


def embedding_sha(emb: dict) -> str:
    canon = json.dumps({str(k): list(v) for k, v in sorted(emb.items())}, sort_keys=True)
    return hashlib.sha256(canon.encode()).hexdigest()[:16]


def target_edges_from(saved: dict) -> list[tuple[int, int]]:
    return [tuple(map(int, e)) for e in saved["data"]["properties"]["couplers"]]


# --- problema lógico e incrustado --------------------------------------------------------------
def logical_ising(inst: Instance, lam) -> dimod.BinaryQuadraticModel:
    lin, quad, off = penalized_terms(inst, lam)
    h, (r, c, J), ioff = qubo_to_ising(lin, quad, off)
    return dimod.BinaryQuadraticModel(
        {int(i): float(v) for i, v in enumerate(h)},
        {(int(a), int(b)): float(j) for a, b, j in zip(r, c, J)},
        ioff,
        dimod.SPIN,
    )


def chain_strength_value(bqm: dimod.BinaryQuadraticModel, spec: str) -> float:
    """Chain strength en unidades Ising lógicas (antes del escalado)."""
    if spec.startswith("maxj_x"):
        return float(spec.removeprefix("maxj_x")) * chain_strength_value(bqm, "maxj")
    if spec == "utc":
        from dwave.embedding.chain_strength import uniform_torque_compensation

        return float(uniform_torque_compensation(bqm))
    if spec == "maxj":
        return float(max(abs(v) for v in bqm.quadratic.values()))
    if spec.startswith("x"):  # valor fijo, p. ej. "x300"
        return float(spec[1:])
    raise ValueError(spec)


@dataclass
class Embedded:
    """Ising físico ya escalado al hardware (antes del gauge)."""

    qubits: list[int]  # orden de las columnas de las muestras físicas
    h: dict[int, float]
    J: dict[tuple[int, int], float]
    chain_couplers: set[tuple[int, int]]
    scale_factor: float
    chain_strength: float
    embedding: dict[int, list[int]]
    extended_j: bool


def embed_and_scale(
    bqm: dimod.BinaryQuadraticModel,
    emb: dict,
    target_edges: list,
    chain_strength: float,
    extended_j: bool = False,
    h_range=H_RANGE,
    j_range=J_RANGE,
) -> Embedded:
    """Incrusta como ``FixedEmbeddingComposite`` y escala con el mismo criterio que el autoescalado de
    D-Wave. Con ``extended_j`` (opción explícita, no usada en C1) los acoplos de cadena pueden llegar a
    ``EXTENDED_J_RANGE[0]`` = −2."""
    from dwave.embedding.transforms import EmbeddedStructure

    es = EmbeddedStructure(target_edges, emb)
    t = es.embed_bqm(bqm, chain_strength=chain_strength, smear_vartype=dimod.SPIN)
    owner = {q: v for v, ch in emb.items() for q in ch}
    chain = {tuple(sorted(e)) for e in t.quadratic if owner[e[0]] == owner[e[1]]}
    hv = np.array(list(t.linear.values()))
    jl = np.array([b for e, b in t.quadratic.items() if tuple(sorted(e)) not in chain] or [0.0])
    jc = np.array([b for e, b in t.quadratic.items() if tuple(sorted(e)) in chain] or [0.0])
    cr = EXTENDED_J_RANGE if extended_j else j_range
    factor = float(
        max(
            hv.max() / h_range[1],
            hv.min() / h_range[0],
            jl.max() / j_range[1],
            jl.min() / j_range[0],
            jc.max() / cr[1],
            jc.min() / cr[0],
            1e-300,
        )
    )
    qubits = sorted(t.variables)
    h = {int(q): float(t.linear[q]) / factor for q in qubits}
    J = {(int(min(a, b)), int(max(a, b))): float(v) / factor for (a, b), v in t.quadratic.items()}
    return Embedded(qubits, h, J, chain, factor, chain_strength, emb, extended_j)


def check_ranges(e: Embedded, h_range=H_RANGE, j_range=J_RANGE, tol: float = 1e-9) -> None:
    hv = np.array(list(e.h.values()))
    assert h_range[0] - tol <= hv.min() and hv.max() <= h_range[1] + tol, "h fuera de rango"
    cr = EXTENDED_J_RANGE if e.extended_j else j_range
    for k, v in e.J.items():
        lo, hi = cr if k in e.chain_couplers else j_range
        assert lo - tol <= v <= hi + tol, f"J{k} = {v} fuera de rango"


# --- gauge (spin-reversal) y desincrustado ------------------------------------------------------
def make_gauge(qubits: list[int], seed: int) -> np.ndarray:
    return np.random.default_rng(seed).choice(np.array([-1, 1], dtype=np.int8), size=len(qubits))


def apply_gauge(h: dict, J: dict, qubits: list[int], g: np.ndarray):
    """h'_i = g_i h_i, J'_ij = g_i g_j J_ij: si s' es un estado del problema transformado, s = g·s' tiene la
    misma energía en el original."""
    gi = dict(zip(qubits, g.tolist()))
    return (
        {q: gi[q] * v for q, v in h.items()},
        {(a, b): gi[a] * gi[b] * v for (a, b), v in J.items()},
    )


def unembed_majority(phys: np.ndarray, qubits: list[int], emb: dict, n_vars: int, seed: int):
    """Muestras físicas (R × Q, ±1, ya sin gauge) → espines lógicos (R × n_vars) por voto por mayoría
    y fracción de cadenas rotas por lectura. Empates (cadenas pares partidas por la mitad) con moneda."""
    col = {q: j for j, q in enumerate(qubits)}
    rng = np.random.default_rng(seed)
    R = phys.shape[0]
    S = np.empty((R, n_vars), dtype=np.int8)
    broken = np.zeros((R, n_vars), dtype=bool)
    for v in range(n_vars):
        block = phys[:, [col[q] for q in emb[v]]].astype(int)
        m = block.sum(axis=1)
        tie = rng.choice(np.array([-1, 1]), size=R)
        S[:, v] = np.where(m > 0, 1, np.where(m < 0, -1, tie))
        broken[:, v] = np.abs(m) != block.shape[1]
    return S, broken.mean(axis=1)


# --- plan ---------------------------------------------------------------------------------------
@dataclass(frozen=True)
class CallSpec:
    call_id: str
    stage: str
    config_id: str
    instance: str
    n: int
    lam_spec: str
    lam_value: float
    cs_spec: str
    cs_value: float  # unidades Ising lógicas, antes del escalado
    anneal_us: float
    reads: int
    batch: int
    gauge_seed: int
    n_qubits: int
    max_chain: int
    scale_factor: float
    est_qpu_s: float
    extended_j: bool = False
    anneal_schedule: list | None = None  # [[µs, s], …]; si está, sustituye al anneal lineal

    @property
    def file_stem(self) -> str:
        return f"{self.stage.lower()}_{self.call_id}"


def _config_calls(
    stage: str,
    inst: Instance,
    lam_spec: str,
    cs_spec: str,
    anneal_us: float,
    batches: int,
    reads: int,
    saved: dict,
    edges: list,
    est,
    paired_gauge: bool = False,
    schedule: list | None = None,
    tag: str | None = None,
    gauge_stage: str | None = None,
) -> list[CallSpec]:
    """``paired_gauge``: el gauge depende solo de (etapa, N, lote), no de la configuración, para comparar
    configuraciones por pares (mismo embedding ⇒ mismos qubits ⇒ mismo gauge)."""
    lam = lam_for(inst, lam_spec, critical_lambda_value(inst))
    bqm = logical_ising(inst, lam)
    cs = chain_strength_value(bqm, cs_spec)
    emb = load_fixed_embedding(inst, saved["name"])
    e = embed_and_scale(bqm, emb, edges, cs)
    nq = len(e.qubits)
    max_chain = max(len(c) for c in emb.values())
    timing = {"anneal_schedule": schedule} if schedule else {"annealing_time": anneal_us}
    t = est.estimate_qpu_access_time(nq, num_reads=reads, **timing) / 1e6
    cfg = f"n{inst.n}-{lam_spec}-{cs_spec}-{tag or f'a{anneal_us:g}'}"
    if "_w" in inst.name:  # instancias nuevas: la franja forma parte del identificador
        cfg = f"{inst.name.rsplit('_', 1)[1]}-{cfg}"
    calls = []
    for b in range(batches):
        if paired_gauge:
            gkey = {"instance": inst.name} if "_w" in inst.name else {"n": inst.n}
        else:
            gkey = {"config": cfg}
        gseed = seed_for({"stage": gauge_stage or stage, **gkey, "batch": b, "what": "gauge"})
        calls.append(
            CallSpec(
                call_id=f"{cfg}-b{b:02d}",
                stage=stage,
                config_id=cfg,
                instance=inst.name,
                n=inst.n,
                lam_spec=lam_spec,
                lam_value=round(float(np.max(lam)), 6),
                cs_spec=cs_spec,
                cs_value=round(cs, 6),
                anneal_us=float(anneal_us),
                reads=reads,
                batch=b,
                gauge_seed=gseed,
                n_qubits=nq,
                max_chain=max_chain,
                scale_factor=round(e.scale_factor, 6),
                est_qpu_s=float(t),
                anneal_schedule=schedule,
            )
        )
    return calls


def plan_hash(calls: list[CallSpec], solver: str, emb_shas: dict) -> str:
    """Huella del plan: parámetros de cada llamada (sin las estimaciones de tiempo) + solver + embeddings."""
    keys = (
        "call_id",
        "stage",
        "instance",
        "lam_spec",
        "lam_value",
        "cs_spec",
        "cs_value",
        "anneal_us",
        "reads",
        "batch",
        "gauge_seed",
        "n_qubits",
        "extended_j",
    )
    body = {
        "solver": solver,
        "embeddings": dict(sorted(emb_shas.items())),
        "calls": [
            {k: getattr(c, k) for k in keys}
            | ({"anneal_schedule": c.anneal_schedule} if c.anneal_schedule else {})
            for c in calls
        ],
    }
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16]


def _plan(stage: str, calls: list[CallSpec], saved: dict) -> dict:
    shas = {}
    for name in sorted({c.instance for c in calls}):
        shas[name] = embedding_sha(load_fixed_embedding(Instance.load_named(name), saved["name"]))
    return {
        "stage": stage,
        "solver": saved["name"],
        "hash": plan_hash(calls, saved["name"], shas),
        "embeddings_sha": shas,
        "n_calls": len(calls),
        "est_qpu_total_s": float(sum(c.est_qpu_s for c in calls)),
        "calls": [
            {k: v for k, v in asdict(c).items() if k != "anneal_schedule" or v is not None}
            for c in calls
        ],
    }


def build_smoke_plan(saved: dict | None = None) -> dict:
    saved = saved or load_solver_data(SOLVER_NAME)
    edges, est = target_edges_from(saved), offline_solver(saved)
    calls = _config_calls(
        "smoke",
        Instance.load(6),
        "critical",
        "utc",
        DEFAULT_ANNEAL_US,
        1,
        READS_PER_CALL,
        saved,
        edges,
        est,
    )
    return _plan("smoke", calls, saved)


def build_c1_plan(saved: dict | None = None, sizes: dict = C1_SIZES) -> dict:
    saved = saved or load_solver_data(SOLVER_NAME)
    edges, est = target_edges_from(saved), offline_solver(saved)
    calls = []
    for n, lams in sizes.items():
        inst = Instance.load(n)
        for lam_spec in lams:
            for cs_spec in CS_SPECS:
                calls += _config_calls(
                    "C1",
                    inst,
                    lam_spec,
                    cs_spec,
                    DEFAULT_ANNEAL_US,
                    C1_BATCHES,
                    READS_PER_CALL,
                    saved,
                    edges,
                    est,
                )
    return _plan("C1", calls, saved)


def build_c3_plan(
    saved: dict | None = None, sizes: tuple = C3_SIZES, batches: int = C3_BATCHES
) -> dict:
    """λ intermedia. Las llamadas van INTERCALADAS (lote 0 de todas las configuraciones, luego lote 1…): así
    una deriva del hardware durante la campaña no se confunde con el efecto de λ. Gauges emparejados."""
    saved = saved or load_solver_data(SOLVER_NAME)
    edges, est = target_edges_from(saved), offline_solver(saved)
    per_config = [
        _config_calls(
            "C3",
            inst,
            lam_spec,
            cs_spec,
            DEFAULT_ANNEAL_US,
            batches,
            READS_PER_CALL,
            saved,
            edges,
            est,
            paired_gauge=True,
        )
        for inst in map(Instance.load, sizes)
        for lam_spec in C3_LAMS
        for cs_spec in CS_SPECS
    ]
    return _plan("C3", [c for lote in zip(*per_config, strict=True) for c in lote], saved)


def estimate_c2(saved: dict | None = None) -> dict:
    """C2 (opcional): annealing_time ∈ {5, 100} µs para la MEJOR configuración de C1 de cada N ≤ 20. La
    configuración concreta depende de C1, así que aquí solo se estima el tiempo (no hay hash todavía)."""
    saved = saved or load_solver_data(SOLVER_NAME)
    est = offline_solver(saved)
    rows = []
    for n in C2_SIZES:
        emb = load_fixed_embedding(Instance.load(n), saved["name"])
        nq = sum(len(c) for c in emb.values())
        for ta in C2_ANNEALS:
            t = (
                C1_BATCHES
                * est.estimate_qpu_access_time(nq, num_reads=READS_PER_CALL, annealing_time=ta)
                / 1e6
            )
            rows.append(
                {"n": n, "anneal_us": ta, "n_qubits": nq, "calls": C1_BATCHES, "est_qpu_s": t}
            )
    return {
        "stage": "C2",
        "rows": rows,
        "est_qpu_total_s": sum(r["est_qpu_s"] for r in rows),
        "note": "configuración = la mejor de C1 por N (p_opt, luego p_1%); hash tras C1",
    }


def pause_schedule(s: float, pause_us: float = E_PAUSE_US, ramp_us: float = 20.0) -> list:
    """Anneal con pausa en ``s``: rampas proporcionales (``ramp_us`` en total) y ``pause_us`` parado."""
    t1 = round(ramp_us * s, 3)
    return [[0.0, 0.0], [t1, s], [t1 + pause_us, s], [ramp_us + pause_us, 1.0]]


def _interleave(per_config: list[list[CallSpec]]) -> list[CallSpec]:
    """Lote 0 de todas las configuraciones, luego lote 1… (la deriva no se confunde con el efecto)."""
    return [c for lote in zip(*per_config, strict=True) for c in lote]


def _builder(saved: dict | None):
    saved = saved or load_solver_data(SOLVER_NAME)
    edges, est = target_edges_from(saved), offline_solver(saved)

    def configs(stage, name, lam_spec, cs_spec, batches, anneal_us=DEFAULT_ANNEAL_US, **kw):
        return _config_calls(
            stage,
            Instance.load_named(name),
            lam_spec,
            cs_spec,
            anneal_us,
            batches,
            READS_PER_CALL,
            saved,
            edges,
            est,
            paired_gauge=True,
            **kw,
        )

    return saved, configs


def build_d_plan(instances: list[str], saved: dict | None = None) -> dict:
    """Repetición del ajuste de λ en instancias nuevas."""
    saved, configs = _builder(saved)
    per = [
        configs("D", name, lam, cs, D_BATCHES)
        for name in instances
        for lam in D_LAMS
        for cs in CS_SPECS
    ]
    return _plan("D", _interleave(per), saved)


def build_e_plan(instances: list[str], saved: dict | None = None) -> dict:
    """Tiempo de anneal y pausas, con λ crítico × 1,25 y maxj."""
    saved, configs = _builder(saved)
    per = []
    for name in instances:
        args = ("E", name, "critical_x1.25", "maxj", E_BATCHES)
        per += [configs(*args, anneal_us=a) for a in E_ANNEALS]
        for s in E_PAUSES:
            sched = pause_schedule(s)
            per.append(configs(*args, anneal_us=sched[-1][0], schedule=sched, tag=f"p{s:g}"))
    return _plan("E", _interleave(per), saved)


def build_f_plan(instances: tuple = F_INSTANCES, saved: dict | None = None) -> dict:
    """Barrido de chain strength (× maxj) con λ crítico × 1,5."""
    saved, configs = _builder(saved)
    per = [
        configs("F", name, "critical_x1.5", f"maxj_x{m:g}", F_BATCHES)
        for name in instances
        for m in F_MULTS
    ]
    return _plan("F", _interleave(per), saved)


def build_g_plan(saved: dict | None = None) -> dict:
    """Las 12 configuraciones de N = 6 de C3, con sus mismos gauges, para lanzar OTRO día."""
    saved, configs = _builder(saved)
    per = [
        configs("G", "madrid_n6_k3", lam, cs, C3_BATCHES, gauge_stage="C3")
        for lam in C3_LAMS
        for cs in CS_SPECS
    ]
    return _plan("G", _interleave(per), saved)


def calls_of(plan: dict) -> list[CallSpec]:
    return [CallSpec(**c) for c in plan["calls"]]


def verify_plan(plan: dict) -> None:
    """El hash guardado coincide con el recalculado a partir de las llamadas."""
    h = plan_hash(calls_of(plan), plan["solver"], plan["embeddings_sha"])
    if h != plan["hash"]:
        raise Refused(f"el plan no coincide con su hash ({h} ≠ {plan['hash']})")


# --- almacén de ejecuciones y contabilidad ------------------------------------------------------
def read_run(path: Path) -> dict:
    raw = path.read_bytes()
    return json.loads(gzip.decompress(raw) if path.suffix == ".gz" else raw)


class RunStore:
    """``root/runs/<stage>_<id>.json`` + ``root/usage_log.jsonl``. El de la QPU real es ``results/qpu``;
    los del sustituto van en otro directorio para no mezclar nunca tiempos simulados con reales."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.runs = self.root / "runs"
        self.log = self.root / "usage_log.jsonl"

    def path(self, call: CallSpec) -> Path:
        suffix = ".json.gz" if call.stage in COMPACT_STAGES else ".json"
        return self.runs / f"{call.file_stem}{suffix}"

    def has(self, call: CallSpec) -> bool:
        return self.path(call).exists()

    def load(self, call: CallSpec) -> dict:
        return read_run(self.path(call))

    def save(self, call: CallSpec, data: dict) -> None:
        path = self.path(call)
        if path.suffix != ".gz":
            write_json(path, data)
            return
        data = {k: v for k, v in data.items() if k != "assignments_feasible"}  # reconstruible
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(_clean(data), separators=(",", ":"), ensure_ascii=False)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(gzip.compress(text.encode(), mtime=0))
        tmp.replace(path)

    def log_entries(self) -> list[dict]:
        if not self.log.exists():
            return []
        return [json.loads(x) for x in self.log.read_text().splitlines() if x.strip()]

    def spent_s(self) -> float:
        return sum(float(e.get("qpu_access_time_s") or 0.0) for e in self.log_entries())

    def append_log(self, entry: dict) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        with open(self.log, "a") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            f.flush()


# --- backends -----------------------------------------------------------------------------------
@dataclass
class BackendResult:
    samples: (
        np.ndarray
    )  # R × Q (±1) en el orden de ``qubits``, ya con el gauge aplicado (sin deshacer)
    timing: dict  # en µs, claves de D-Wave (qpu_access_time, qpu_programming_time, …)
    wall_s: float
    info: dict


class SASimBackend:
    """**Sustituto, no la QPU**: SA de dwave-samplers sobre el Ising físico incrustado (con sus cadenas),
    con ruido gaussiano σ en cada h y J en unidades de hardware (tras el escalado, sobre lo programado, es
    decir, después del gauge) y recorte al rango. El «qpu_access_time» es la estimación offline del
    estimador de dwave-cloud-client: sirve para ejercitar la contabilidad, no es una medida."""

    name = "sa_sim"
    real = False

    def __init__(
        self,
        sigma: float = 0.0,
        num_sweeps: int = 1000,
        replica: int = 0,
        saved: dict | None = None,
    ):
        self.sigma, self.num_sweeps, self.replica = float(sigma), int(num_sweeps), int(replica)
        self._est = offline_solver(saved or load_solver_data(SOLVER_NAME))

    def sample(
        self,
        h: dict,
        J: dict,
        qubits: list[int],
        call: CallSpec,
        chain_couplers: set,
        extended_j: bool,
    ) -> BackendResult:
        from dwave.samplers import SimulatedAnnealingSampler

        seed = seed_for(
            {
                "call": call.call_id,
                "stage": call.stage,
                "sigma": self.sigma,
                "sweeps": self.num_sweeps,
                "replica": self.replica,
            }
        )
        rng = np.random.default_rng(seed)
        hn, Jn = dict(h), dict(J)
        if self.sigma > 0:
            for q, v in h.items():
                hn[q] = float(np.clip(v + rng.normal(0, self.sigma), *H_RANGE))
            for k, v in J.items():
                lo, hi = EXTENDED_J_RANGE if (extended_j and k in chain_couplers) else J_RANGE
                Jn[k] = float(np.clip(v + rng.normal(0, self.sigma), lo, hi))
        t0 = time.perf_counter()
        ss = SimulatedAnnealingSampler().sample_ising(
            hn,
            Jn,
            num_reads=call.reads,
            num_sweeps=self.num_sweeps,
            seed=seed,
            beta_schedule_type="geometric",
        )
        wall = time.perf_counter() - t0
        X = _samples_in_order(ss, qubits)
        est_us = self._est.estimate_qpu_access_time(
            len(qubits), num_reads=call.reads, annealing_time=call.anneal_us
        )
        timing = {"qpu_access_time": est_us, "simulated": True}
        return BackendResult(
            X,
            timing,
            wall,
            {
                "sa_seed": seed,
                "sigma": self.sigma,
                "num_sweeps": self.num_sweeps,
                "replica": self.replica,
            },
        )


class QPUBackend:
    """La QPU real. Recibe un sampler YA creado por uno de los caminos protegidos (o uno falso en tests).
    Envía el Ising ya escalado con ``auto_scale=False``."""

    name = "qpu"
    real = True

    def __init__(self, sampler):
        self.sampler = sampler

    def sample(
        self,
        h: dict,
        J: dict,
        qubits: list[int],
        call: CallSpec,
        chain_couplers: set,
        extended_j: bool,
    ) -> BackendResult:
        t0 = time.perf_counter()
        timing_kw = (
            {"anneal_schedule": call.anneal_schedule}
            if call.anneal_schedule
            else {"annealing_time": call.anneal_us}
        )
        ss = self.sampler.sample_ising(
            h,
            J,
            num_reads=call.reads,
            **timing_kw,
            auto_scale=False,
            answer_mode="raw",
        )
        X = _samples_in_order(ss, qubits)  # bloquea hasta tener la respuesta
        wall = time.perf_counter() - t0
        timing = dict(ss.info.get("timing", {}))
        return BackendResult(X, timing, wall, {})


def _samples_in_order(ss: dimod.SampleSet, qubits: list[int]) -> np.ndarray:
    rec = ss.record
    col = {int(v): j for j, v in enumerate(ss.variables)}
    X = rec.sample[:, [col[q] for q in qubits]].astype(np.int8)
    return np.repeat(X, rec.num_occurrences, axis=0)


# --- ejecución ----------------------------------------------------------------------------------
class Context:
    """Caché por configuración del problema incrustado (se reutiliza en los 10 lotes)."""

    def __init__(self, saved: dict):
        self.saved = saved
        self.edges = target_edges_from(saved)
        self._cache: dict[str, tuple[Instance, Embedded]] = {}

    def get(self, call: CallSpec) -> tuple[Instance, Embedded]:
        if call.config_id not in self._cache:
            inst = Instance.load_named(call.instance)
            lam = lam_for(inst, call.lam_spec, critical_lambda_value(inst))
            bqm = logical_ising(inst, lam)
            cs = chain_strength_value(bqm, call.cs_spec)
            if not np.isclose(cs, call.cs_value, rtol=1e-6):
                raise Refused(f"chain strength recalculado {cs} ≠ plan {call.cs_value}")
            e = embed_and_scale(
                bqm, load_fixed_embedding(inst, self.saved["name"]), self.edges, cs, call.extended_j
            )
            check_ranges(e)
            if len(e.qubits) != call.n_qubits:
                raise Refused("el embedding no coincide con el plan")
            self._cache[call.config_id] = (inst, e)
        return self._cache[call.config_id]


def _pack(X: np.ndarray) -> list[str]:
    return ["".join("1" if s > 0 else "0" for s in row) for row in X]


def execute_call(
    call: CallSpec,
    ctx: Context,
    backend,
    store: RunStore,
    cap_s: float,
    store_physical: bool = True,
) -> dict:
    """Ejecuta (o recupera de la caché) una llamada. Aborta ANTES de enviar si se superaría el tope."""
    if store.has(call):
        return store.load(call)
    inst, e = ctx.get(call)
    spent = store.spent_s()
    if spent + call.est_qpu_s > cap_s + 1e-12:
        raise CapExceeded(
            f"gastado {spent:.4f} s + estimado {call.est_qpu_s:.4f} s > tope {cap_s} s"
        )
    g = make_gauge(e.qubits, call.gauge_seed)
    hg, Jg = apply_gauge(e.h, e.J, e.qubits, g)
    res = backend.sample(hg, Jg, e.qubits, call, e.chain_couplers, e.extended_j)
    # 1) contabilidad inmediata, antes de cualquier posproceso
    t_us = res.timing.get("qpu_access_time")
    entry = {
        "utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "backend": backend.name,
        "real": backend.real,
        "call_id": call.call_id,
        "stage": call.stage,
        "qpu_access_time_s": (float(t_us) / 1e6) if t_us is not None else None,
        "est_qpu_s": call.est_qpu_s,
        "wall_s": res.wall_s,
    }
    store.append_log(entry)
    base = {
        "call": asdict(call),
        "backend": backend.name,
        "real": backend.real,
        "timing_us": res.timing,
        "wall_s": res.wall_s,
        "gauge": "".join("1" if x > 0 else "0" for x in g),
        "qubits": e.qubits,
        "backend_info": res.info,
        "status": "sampled",
    }
    if store_physical:
        base["physical_samples_gauged"] = _pack(res.samples)
    store.save(call, base)
    # 2) deshacer gauge, desincrustar, métricas
    phys = res.samples * g[None, :]
    S, cbf = unembed_majority(
        phys,
        e.qubits,
        e.embedding,
        inst.n_vars,
        seed_for({"call": call.call_id, "what": "tiebreak"}),
    )
    X = ((S + 1) // 2).astype(np.int8)
    costs, viol = inst.cost_x(X), inst.violations(X)
    bk = best_known_cost(inst.name)
    t_read = (entry["qpu_access_time_s"] or 0.0) / call.reads
    out = base | {
        "status": "done",
        "scale_factor": e.scale_factor,
        "chain_strength_logical": e.chain_strength,
        "chain_strength_hw": -e.chain_strength / e.scale_factor,
        "costs": np.round(costs, 6),
        "violations": viol,
        "chain_break_frac": np.round(cbf, 6),
        "assignments_feasible": [
            x.reshape(inst.n, inst.k).argmax(axis=1).tolist() for x in X[viol == 0]
        ]
        if inst.n <= 20
        else None,
        "summary": summarize(costs, viol, bk, t_read)
        | {"mean_chain_break_frac": float(cbf.mean())},
        "best_known": bk,
    }
    store.save(call, out)
    return store.load(call)


def run_calls(
    calls: list[CallSpec],
    backend,
    store: RunStore,
    *,
    saved: dict,
    cap_s: float = HARD_CAP_S,
    max_calls: int | None = None,
    store_physical: bool = True,
    log: Callable[[str], None] = print,
) -> dict:
    """Ejecuta una lista de llamadas con caché, tope y número máximo de llamadas NUEVAS."""
    if cap_s > HARD_CAP_S:
        raise Refused(f"tope {cap_s} s > {HARD_CAP_S} s (edita HARD_CAP_S si de verdad hace falta)")
    ctx, new, done = Context(saved), 0, []
    for c in calls:
        if not store.has(c):
            if max_calls is not None and new >= max_calls:
                log(f"  --max-calls {max_calls} alcanzado: parada")
                break
            new += 1
        done.append(execute_call(c, ctx, backend, store, cap_s, store_physical))
    return {"new_calls": new, "results": done, "spent_s": store.spent_s()}


def config_summary(results: list[dict]) -> dict:
    """Métricas sobre todas las lecturas (todos los lotes) de una configuración."""
    costs = np.concatenate([np.asarray(r["costs"], float) for r in results])
    viol = np.concatenate([np.asarray(r["violations"]) for r in results])
    cbf = np.concatenate([np.asarray(r["chain_break_frac"], float) for r in results])
    t = sum(float(r["timing_us"].get("qpu_access_time") or 0) for r in results) / 1e6
    s = summarize(costs, viol, results[0]["best_known"], t / len(costs))
    return s | {
        "mean_chain_break_frac": float(cbf.mean()),
        "qpu_access_time_s": t,
        "scale_factor": results[0]["scale_factor"],
        "batches": len(results),
    }


# --- caminos protegidos de la QPU real ----------------------------------------------------------
def _real_sampler_factory():
    """ÚNICO punto que crea el sampler real. Solo lo llaman ``run_smoke_test`` y ``run_campaign_real``."""
    from dwave.system import DWaveSampler

    return DWaveSampler(solver=SOLVER_NAME)


def has_credentials() -> bool:
    """Booleano sin revelar nada (no se lee ni imprime el valor)."""
    import os

    from dwave.cloud.config import load_config

    return bool(os.environ.get("DWAVE_API_TOKEN") or load_config().get("token"))


def _presend_errors() -> tuple[type[BaseException], ...]:
    """Errores al CREAR el sampler (autenticación, conexión, solver no disponible): ocurren antes de
    enviar ningún problema, así que admiten un único reintento."""
    errs: list[type[BaseException]] = [ConnectionError, OSError]
    try:
        from dwave.cloud import exceptions as ex

        errs += [
            ex.SolverAuthenticationError,
            ex.SolverNotFoundError,
            ex.SolverOfflineError,
            ex.RequestTimeout,
            ex.InvalidAPIResponseError,
        ]
    except ImportError:
        pass
    return tuple(errs)


def _check_sampler(sampler, calls: list[CallSpec], ctx: Context) -> None:
    """Antes de enviar: el solver es el esperado y todos los qubits/acopladores siguen operativos."""
    name = getattr(getattr(sampler, "solver", None), "name", None)
    if name is not None and name != SOLVER_NAME:
        raise PreSendError(f"solver {name} ≠ {SOLVER_NAME}")
    nodes = set(getattr(sampler, "nodelist", []) or [])
    edges = {tuple(sorted(e)) for e in (getattr(sampler, "edgelist", []) or [])}
    for c in calls:
        _, e = ctx.get(c)
        if nodes and not set(e.qubits) <= nodes:
            raise PreSendError("hay qubits del embedding que ya no están operativos")
        if edges and not set(e.J) <= edges:
            raise PreSendError("hay acopladores del embedding que ya no están operativos")


def validate_smoke_plan(plan: dict, store: RunStore, cap_s: float) -> CallSpec:
    """Todas las condiciones del camino ``--smoke-test``. Lanza ``Refused`` si alguna falla."""
    if cap_s > SMOKE_CAP_S:
        raise Refused(f"tope {cap_s} s > {SMOKE_CAP_S} s: la prueba de humo no admite más")
    if plan.get("hash") != SMOKE_PLAN_HASH:
        raise Refused("el plan no es el de la prueba de humo (hash distinto)")
    verify_plan(plan)  # el contenido coincide con el hash guardado
    calls = calls_of(plan)
    if len(calls) != 1:
        raise Refused("la prueba de humo es UNA llamada")
    c = calls[0]
    expected = {
        "stage": "smoke",
        "instance": "madrid_n6_k3",
        "lam_spec": "critical",
        "cs_spec": "utc",
        "anneal_us": DEFAULT_ANNEAL_US,
        "reads": READS_PER_CALL,
        "extended_j": False,
    }
    for k, v in expected.items():
        if getattr(c, k) != v:
            raise Refused(f"prueba de humo: {k} = {getattr(c, k)!r} ≠ {v!r}")
    if list(store.runs.glob("smoke_*.json")):
        raise Refused("ya existe results/qpu/runs/smoke_*.json: la prueba de humo no se repite")
    if c.est_qpu_s > cap_s or store.spent_s() + c.est_qpu_s > cap_s:
        raise Refused("la estimación supera el tope de la prueba de humo")
    return c


def run_smoke_test(
    plan: dict,
    *,
    store: RunStore | None = None,
    cap_s: float = SMOKE_CAP_S,
    sampler_factory: Callable | None = None,
    saved: dict | None = None,
    log: Callable[[str], None] = print,
) -> dict:
    """Camino protegido 1: la prueba de humo. Sin TTY. Una sola llamada; un único reintento SOLO si falla
    la creación del sampler (claramente antes de enviar nada). Si falla el envío, se registra y no se
    repite."""
    store = store or RunStore(QPU_DIR)
    saved = saved or load_solver_data(SOLVER_NAME)
    call = validate_smoke_plan(plan, store, cap_s)
    ctx = Context(saved)
    ctx.get(call)  # prepara y comprueba rangos antes de crear el sampler
    factory = sampler_factory or _real_sampler_factory
    try:
        sampler = factory()
    except _presend_errors() as exc:  # autenticación/conexión: claramente antes de enviar
        log(f"  creación del sampler falló ({type(exc).__name__}); único reintento")
        sampler = factory()
    _check_sampler(sampler, [call], ctx)
    try:
        return execute_call(call, ctx, QPUBackend(sampler), store, cap_s, store_physical=True)
    except Exception as exc:
        if not store.has(call):  # no sabemos si consumió QPU: se deja constancia y bloquea repetir
            write_json(
                store.path(call),
                {
                    "call": asdict(call),
                    "status": "error",
                    "error": f"{type(exc).__name__}: {exc}"[:500],
                },
            )
            store.append_log(
                {
                    "utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
                    "backend": "qpu",
                    "real": True,
                    "call_id": call.call_id,
                    "stage": "smoke",
                    "qpu_access_time_s": None,
                    "error": True,
                }
            )
        raise


def run_campaign_real(
    plan: dict,
    *,
    store: RunStore | None = None,
    cap_s: float = HARD_CAP_S,
    max_calls: int | None = None,
    sampler_factory: Callable | None = None,
    saved: dict | None = None,
    isatty: Callable[[], bool] | None = None,
    ask: Callable[[str], str] = input,
    log: Callable[[str], None] = print,
) -> dict:
    """Camino protegido 2: campaña C1/C2. Exige stdin interactivo y que el usuario teclee el hash."""
    isatty = isatty or sys.stdin.isatty
    if plan.get("stage") == "smoke" or plan.get("hash") == SMOKE_PLAN_HASH:
        raise Refused("la prueba de humo va por --smoke-test, no por el camino de campaña")
    if not isatty():
        raise Refused("la campaña real exige un terminal interactivo (stdin no es un TTY)")
    if cap_s > HARD_CAP_S:
        raise Refused(f"tope {cap_s} s > {HARD_CAP_S} s")
    verify_plan(plan)
    store = store or RunStore(QPU_DIR)
    calls = calls_of(plan)
    pending = [c for c in calls if not store.has(c)]
    est = sum(c.est_qpu_s for c in pending)
    log(
        f"Plan {plan['stage']}: {len(calls)} llamadas ({len(pending)} pendientes), ≈ {est:.2f} s de QPU "
        f"estimados; gastado {store.spent_s():.3f} s; tope {cap_s} s."
    )
    typed = ask(f"Teclea el hash del plan ({plan['hash']}) para confirmar: ").strip()
    if typed != plan["hash"]:
        raise Refused("hash incorrecto: no se ejecuta nada")
    saved = saved or load_solver_data(SOLVER_NAME)
    sampler = (sampler_factory or _real_sampler_factory)()
    _check_sampler(sampler, pending, Context(saved))
    return run_calls(
        calls, QPUBackend(sampler), store, saved=saved, cap_s=cap_s, max_calls=max_calls, log=log
    )
