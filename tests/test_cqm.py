"""Tests de la formulación CQM (Bloque D): solo construcción y validación local con dimod, sin red."""

import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from quantum_traffic import build_problem
from quantum_traffic.bench import Instance
from quantum_traffic.bench.cqm import (
    build_cqm,
    constraint_label,
    cqm_stats,
    evaluate,
    objective_energies,
    x_to_assignment,
)
from quantum_traffic.bench.exact import cpsat_assignment, enumerate_costs

DATA = Path(__file__).resolve().parent / "fixtures"
CQM_SRC = Path(__file__).resolve().parents[1] / "src" / "quantum_traffic" / "bench" / "cqm.py"
# Óptimos probados (results/bench/references.json)
KNOWN_OPT = {6: 268.6595526330998, 10: 428.0728551641487}


def random_instance(n=4, k=3, seed=0, density=0.6) -> Instance:
    rng = np.random.default_rng(seed)
    nv = n * k
    Q = np.zeros((nv, nv))
    for i in range(n):
        Q[np.arange(i * k, (i + 1) * k), np.arange(i * k, (i + 1) * k)] = np.r_[
            0, rng.uniform(5, 60, k - 1)
        ]
    for u in range(nv):
        for v in range(u + 1, nv):
            if u // k != v // k and rng.random() < density:
                w = rng.uniform(0.01, 40)
                Q[u, v] = Q[v, u] = w / 2
    return Instance("rand", n, k, Q)


@pytest.fixture(scope="module")
def original():
    p = build_problem(pd.read_csv(DATA / "rutas.csv"), pd.read_csv(DATA / "trayectorias.csv"))
    return Instance.from_problem(p, "original")


def small_instances(original):
    return [original] + [random_instance(n, seed=s) for n, s in ((3, 0), (4, 1), (5, 2))]


# --- estructura -------------------------------------------------------------------------------
def test_estructura(original):
    cqm = build_cqm(original)
    s = cqm_stats(cqm)
    assert s["num_variables"] == original.n_vars
    assert s["num_constraints"] == s["num_equality_constraints"] == original.n
    assert s["constraint_linear_terms"] == original.n_vars
    assert s["constraint_quadratic_terms"] == 0
    assert s["objective_quadratic"] == np.count_nonzero(np.triu(original.S, 1))
    assert set(cqm.variables) == set(range(original.n_vars))
    assert all(cqm.vartype(v).name == "BINARY" for v in cqm.variables)
    assert set(cqm.constraints) == {constraint_label(i) for i in range(original.n)}
    assert cqm.objective.offset == 0.0  # sin λ ni offset de penalización


# --- objetivo = coste -------------------------------------------------------------------------
def test_objetivo_igual_a_coste_factible(original):
    rng = np.random.default_rng(3)
    for inst in small_instances(original):
        cqm = build_cqm(inst)
        A = rng.integers(0, inst.k, size=(40, inst.n))
        e = objective_energies(cqm, inst, inst.to_x(A))
        np.testing.assert_allclose(e, [inst.cost(a) for a in A], rtol=1e-9, atol=1e-9)
        for a in A[:5]:
            r = evaluate(cqm, inst, a)
            assert r["feasible"] and not r["violated"]
            assert r["energy"] == pytest.approx(inst.cost(a), rel=1e-9)


def test_objetivo_igual_a_xQx_en_binarias(original):
    """En muestras binarias arbitrarias (también no factibles) el objetivo es exactamente x^T Q_cost x."""
    rng = np.random.default_rng(4)
    for inst in small_instances(original):
        cqm = build_cqm(inst)
        X = rng.integers(0, 2, size=(60, inst.n_vars))
        np.testing.assert_allclose(
            objective_energies(cqm, inst, X), inst.cost_x(X), rtol=1e-9, atol=1e-9
        )


def test_original_optimo(original):
    cqm = build_cqm(original)
    A, costs = enumerate_costs(original)
    e = objective_energies(cqm, original, original.to_x(A))
    np.testing.assert_allclose(e, costs, rtol=1e-9, atol=1e-9)
    assert e.min() == pytest.approx(160.67, abs=0.01)
    assert A[e.argmin()].tolist() == [2, 1, 2, 0, 1, 0]


# --- óptimos madrid N = 6 y 10 ----------------------------------------------------------------
@pytest.mark.parametrize("n", [6, 10])
def test_minimo_factible_madrid(n):
    inst = Instance.load(n)
    cqm = build_cqm(inst)
    A, costs = enumerate_costs(inst)
    X = inst.to_x(A)
    e = objective_energies(cqm, inst, X)
    np.testing.assert_allclose(e, costs, rtol=1e-9, atol=1e-9)
    best = A[e.argmin()]
    assert e.min() == pytest.approx(KNOWN_OPT[n], rel=1e-6, abs=0.01)
    assert e.min() == pytest.approx(costs.min(), rel=1e-12)
    r = cpsat_assignment(inst, time_limit=10.0, workers=1, seed=0)
    assert r["status"] == "OPTIMAL"
    assert r["cost"] == pytest.approx(e.min(), rel=1e-6, abs=0.01)
    ev = evaluate(cqm, inst, best)
    assert ev["feasible"] and ev["energy"] == pytest.approx(KNOWN_OPT[n], rel=1e-6, abs=0.01)
    # todas las enumeradas son factibles según dimod (muestra aleatoria para no tardar)
    idx = np.random.default_rng(0).choice(len(A), 50, replace=False)
    assert all(evaluate(cqm, inst, A[i])["feasible"] for i in idx)


# --- N grandes: factibles y no factibles ------------------------------------------------------
@pytest.mark.parametrize("n", [20, 50, 100, 200, 500, 1000])
def test_madrid_grandes(n):
    inst = Instance.load(n)
    cqm = build_cqm(inst)
    s = cqm_stats(cqm)
    assert (s["num_variables"], s["num_constraints"]) == (inst.n_vars, n)
    rng = np.random.default_rng(n)
    for a in (inst.selfish(), rng.integers(0, inst.k, size=n)):
        r = evaluate(cqm, inst, a)
        assert r["feasible"] and not r["violated"]
        assert r["energy"] == pytest.approx(inst.cost(a), rel=1e-9)
        X = inst.to_x(a)
        assert objective_energies(cqm, inst, X)[0] == pytest.approx(inst.cost_x(X)[0], rel=1e-9)

    a = rng.integers(0, inst.k, size=n)
    X = inst.to_x(a)
    i0, i1 = 0, n // 2
    X[0, i0 * inst.k : (i0 + 1) * inst.k] = 0  # vehículo i0 sin ruta
    X[0, i1 * inst.k : (i1 + 1) * inst.k] = 0
    X[0, i1 * inst.k : i1 * inst.k + 2] = 1  # vehículo i1 con dos rutas
    r = evaluate(cqm, inst, X)
    assert not r["feasible"]
    assert r["violated"] == {constraint_label(i0): -1.0, constraint_label(i1): 1.0}
    assert r["energy"] == pytest.approx(inst.cost_x(X)[0], rel=1e-9)
    _, feas = x_to_assignment(inst, np.vstack([inst.to_x(a), X]))
    assert feas.tolist() == [True, False]


def test_x_to_assignment_ida_y_vuelta(original):
    A = np.random.default_rng(5).integers(0, original.k, size=(20, original.n))
    back, feas = x_to_assignment(original, original.to_x(A))
    assert (back == A).all() and feas.all()


# --- sin red ----------------------------------------------------------------------------------
def test_no_importa_dwave_system_ni_cloud():
    src = CQM_SRC.read_text()
    for mod in ("dwave.system", "dwave.cloud", "LeapHybrid", "DWaveSampler", "Client"):
        assert mod not in src.split('"""', 2)[-1], mod  # fuera del docstring del módulo
    code = (
        "import sys; import quantum_traffic.bench.cqm as m;"
        "from quantum_traffic.bench.problem import Instance;"
        "m.cqm_stats(m.build_cqm(Instance.load(6)));"
        "bad=[k for k in sys.modules if k.startswith(('dwave.system','dwave.cloud'))];"
        "print(','.join(bad)); sys.exit(1 if bad else 0)"
    )
    res = subprocess.run(
        [sys.executable, "-c", code], check=False, capture_output=True, text=True, timeout=120
    )
    assert res.returncode == 0, res.stdout + res.stderr
