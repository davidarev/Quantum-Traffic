"""Tests del banco de pruebas (Fase 2): cotas de λ, QUBO penalizada, Ising, solvers clásicos y exactos."""

from pathlib import Path

import dimod
import numpy as np
import pandas as pd
import pytest

from quantum_traffic import build_problem
from quantum_traffic.bench import Instance, lambda_bounds, penalized_bqm, penalized_terms
from quantum_traffic.bench.classical import AssignmentSA, greedy, local_search, run_sa, run_tabu
from quantum_traffic.bench.ising import all_spins, hardware_ising, ising_energy, qubo_to_ising
from quantum_traffic.bench.metrics import summarize, tts
from quantum_traffic.bench.problem import samples_to_x

DATA = Path(__file__).resolve().parent / "fixtures"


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


def brute_force_assignments(inst):
    from itertools import product

    best = min(product(range(inst.k), repeat=inst.n), key=lambda a: inst.cost(np.array(a)))
    return np.array(best), inst.cost(np.array(best))


def ground_states(bqm):
    res = dimod.ExactSolver().sample(bqm)
    e = res.record.energy
    return res, e.min()


# --- problema y λ ------------------------------------------------------------------------------
def test_penalized_coincide_con_tfo(original):
    """Con λ uniforme, la QUBO penalizada es la de quantum_traffic.qubo (energía = x^T Q x + n·λ)."""
    lam = lambda_bounds(original)["current"]
    assert lam == pytest.approx(415.85, abs=0.01)
    bqm = penalized_bqm(original, lam)
    rng = np.random.default_rng(1)
    X = rng.integers(0, 2, size=(50, original.n_vars))
    Q = original.Q_cost + lam * build_qcon(original)
    e_ref = ((X @ Q) * X).sum(axis=1) + original.n * lam
    e = bqm.energies((X, range(original.n_vars)))
    np.testing.assert_allclose(e, e_ref, rtol=1e-9)


def build_qcon(inst):
    from quantum_traffic.qubo import build_constraint_matrix

    return build_constraint_matrix(inst.n, inst.k)


def test_coste_y_violaciones(original):
    a = np.array([2, 1, 2, 0, 1, 0])
    assert original.cost(a) == pytest.approx(160.67, abs=0.01)
    assert original.cost(original.selfish()) == pytest.approx(690.78, abs=0.01)
    X = original.to_x(a)
    assert original.cost_x(X)[0] == pytest.approx(original.cost(a))
    assert original.violations(X)[0] == 0
    X[0, 0] = 1  # vehículo 0 con dos rutas
    X[0, 3:6] = 0  # vehículo 1 sin ruta
    assert original.violations(X)[0] == 2


def test_energia_penalizada_por_vehiculo():
    inst = random_instance(seed=3)
    lam = np.array([10.0, 50.0, 5.0, 100.0])
    bqm = penalized_bqm(inst, lam)
    rng = np.random.default_rng(0)
    X = rng.integers(0, 2, size=(40, inst.n_vars))
    per_veh = (X.reshape(40, inst.n, inst.k).sum(axis=2) - 1) ** 2
    np.testing.assert_allclose(
        bqm.energies((X, range(inst.n_vars))), inst.cost_x(X) + per_veh @ lam
    )


@pytest.mark.parametrize("seed", range(5))
def test_cotas_de_lambda_garantizan_factibilidad(seed):
    inst = random_instance(seed=seed)
    lb = lambda_bounds(inst)
    assert lb["maxmin"] <= lb["current"] + 1e-9
    assert np.all(lb["per_vehicle"] <= lb["maxmin"] + 1e-9)
    _, opt = brute_force_assignments(inst)
    for lam in (lb["maxmin"] * (1 + 1e-6) + 1e-6, lb["per_vehicle"] * (1 + 1e-6) + 1e-6):
        res, emin = ground_states(penalized_bqm(inst, lam))
        X = res.record.sample[res.record.energy <= emin + 1e-9]
        assert (inst.violations(X) == 0).all()
        assert emin == pytest.approx(opt)


# --- Ising ---------------------------------------------------------------------------------------
def test_ising_misma_energia():
    inst = random_instance(n=3, seed=2)
    lin, quad, off = penalized_terms(inst, 30.0)
    h, coup, ioff = qubo_to_ising(lin, quad, off)
    S = all_spins(inst.n_vars)
    X = (S + 1) // 2
    bqm = penalized_bqm(inst, 30.0)
    np.testing.assert_allclose(
        ising_energy(S, h, coup, ioff), bqm.energies((X, range(inst.n_vars)))
    )
    hh, (r, c, Jh), factor, _ = hardware_ising(lin, quad, off)
    assert np.abs(Jh).max() <= 1 + 1e-12 and np.abs(hh).max() <= 6 + 1e-12
    np.testing.assert_allclose(
        factor * ising_energy(S, hh, (r, c, Jh)) + ioff, ising_energy(S, h, coup, ioff)
    )


# --- clásicos -------------------------------------------------------------------------------------
def test_voraz_y_busqueda_local():
    inst = random_instance(n=6, seed=7)
    a = local_search(inst, greedy(inst))
    c = inst.cost(a)
    assert inst.cost(a) <= inst.cost(greedy(inst)) + 1e-9
    for i in range(inst.n):  # mínimo local 1-opt
        for b in range(inst.k):
            a2 = a.copy()
            a2[i] = b
            assert inst.cost(a2) >= c - 1e-9


def test_sa_asignacion_encuentra_optimo():
    inst = random_instance(n=6, seed=11)
    _, opt = brute_force_assignments(inst)
    A, _ = AssignmentSA(inst).sample(num_reads=20, num_sweeps=200, seed=0)
    costs = [inst.cost(a) for a in A]
    assert min(costs) == pytest.approx(opt)
    A2, _ = AssignmentSA(inst).sample(num_reads=20, num_sweeps=200, seed=0)
    np.testing.assert_array_equal(A, A2)  # reproducible con semilla


def test_sa_y_tabu_de_dwave(original):
    lam = lambda_bounds(original)["maxmin"] * 1.0001
    X, _ = run_sa(original, lam, num_reads=200, num_sweeps=1000, seed=5)
    assert X.shape == (200, 18)
    feas = original.violations(X) == 0
    assert feas.mean() > 0.9
    assert original.cost_x(X[feas]).min() == pytest.approx(160.67, abs=0.01)
    Xt, _ = run_tabu(original, lam, num_reads=5, timeout_ms=20, seed=5)
    assert Xt.shape == (5, 18)


def test_samples_to_x_respeta_el_orden():
    bqm = dimod.BQM({2: 1.0, 0: -1.0, 1: 0.5}, {}, 0.0, "BINARY")
    ss = dimod.ExactSolver().sample(bqm)
    X = samples_to_x(ss, 3)
    np.testing.assert_allclose(bqm.energies((X, [0, 1, 2])), ss.record.energy)


# --- exactos -----------------------------------------------------------------------------------
def test_enumeracion_original(original):
    from quantum_traffic.bench.exact import enumerate_costs

    A, costs = enumerate_costs(original)
    assert len(costs) == 3**6
    assert costs.min() == pytest.approx(160.67, abs=0.01)
    assert A[costs.argmin()].tolist() == [2, 1, 2, 0, 1, 0]


def test_cpsat_asignacion(original):
    pytest.importorskip("ortools")
    from quantum_traffic.bench.exact import cpsat_assignment

    r = cpsat_assignment(original, time_limit=10, workers=1)
    assert r["status"] == "OPTIMAL"
    assert r["cost"] == pytest.approx(160.67, abs=0.01)
    assert r["lower_bound"] <= r["cost"] + 1e-9
    assert r["gap"] < 1e-3


@pytest.mark.parametrize("seed", range(3))
def test_lambda_critico(seed):
    pytest.importorskip("ortools")
    from quantum_traffic.bench.exact import critical_lambda

    inst = random_instance(seed=seed)
    _, opt = brute_force_assignments(inst)
    r = critical_lambda(inst, opt, time_limit=10, workers=1)
    lc = r["lam_critical"]
    assert r["certified"]
    assert lc <= lambda_bounds(inst)["maxmin"] + 1e-6
    _, e_above = ground_states(penalized_bqm(inst, lc * 1.01 + 1e-3))
    assert e_above == pytest.approx(opt, rel=1e-6)
    if lc > 1e-3:
        _, e_below = ground_states(penalized_bqm(inst, lc * 0.99))
        assert e_below < opt - 1e-9


# --- métricas -----------------------------------------------------------------------------------
def test_tts():
    assert tts(1.0, 0.0) == float("inf")
    assert tts(1.0, 0.995) == 1.0
    assert tts(2.0, 0.5) == pytest.approx(2.0 * np.log(0.01) / np.log(0.5))


def test_summarize():
    s = summarize([10, 10.05, 12, 5], [0, 0, 0, 1], best_known=10, t_per_read=0.1)
    assert s["frac_feasible"] == 0.75
    assert s["p_opt"] == 0.25
    assert s["p_1pct"] == 0.5
    assert s["best_ratio"] == 1.0


# --- ejecuciones cacheadas -----------------------------------------------------------------------
def test_cached_run_y_best_known(tmp_path, monkeypatch, original):
    from quantum_traffic.bench import runs

    monkeypatch.setattr(runs, "BENCH", tmp_path)
    calls = []

    def fn(seed):
        calls.append(seed)
        return {"wall_s": 0.0, "reads": 1} | runs.record(original, A=np.array([2, 1, 2, 0, 1, 0]))

    r1 = runs.cached_run(original, "fake", {"p": 1}, fn, verbose=False)
    r2 = runs.cached_run(original, "fake", {"p": 1}, fn, verbose=False)
    assert len(calls) == 1 and r1 == r2  # la segunda vez sale de la caché
    assert 0 <= r1["seed"] < 2**31
    runs.cached_run(
        original,
        "lb",
        {},
        lambda s: (
            {"wall_s": 0, "reads": 1, "lower_bound": 160.0}
            | runs.record(original, A=original.selfish())
        ),
        verbose=False,
    )
    bk = runs.best_known(original)
    assert bk["best_cost"] == pytest.approx(160.67, abs=0.01) and bk["source"] == "fake"
    assert bk["lower_bound"] == 160.0 and not bk["proven"]


def test_record_muestras_binarias(original):
    from quantum_traffic.bench.runs import record

    X = original.to_x(np.array([[2, 1, 2, 0, 1, 0], [0] * 6]))
    X = np.vstack([X, np.zeros((1, 18), dtype=np.int8)])  # una lectura no factible
    r = record(original, X=X)
    assert list(r["violations"]) == [0, 0, 6]
    assert r["best_assignment"].tolist() == [2, 1, 2, 0, 1, 0]


def test_lam_for(original):
    from quantum_traffic.bench.problem import LAMBDA_MARGIN
    from quantum_traffic.bench.runs import lam_for

    lb = lambda_bounds(original)
    assert lam_for(original, "current") == lb["current"]
    assert lam_for(original, "maxmin") == pytest.approx(lb["maxmin"] + LAMBDA_MARGIN)
    np.testing.assert_allclose(lam_for(original, "per_vehicle"), lb["per_vehicle"] + LAMBDA_MARGIN)
    assert lam_for(original, "maxmin_x0.5") == pytest.approx(0.5 * lb["maxmin"])
    with pytest.raises(ValueError):
        lam_for(original, "critical")


# --- preparación de la QPU (sin conexión) --------------------------------------------------------
def test_aristas_logicas_y_embedding(original):
    pytest.importorskip("minorminer")
    graphs = pytest.importorskip("dwave.graphs")
    from quantum_traffic.bench.qpu import find_embedding, source_edges

    edges = source_edges(original)
    n_cost = np.count_nonzero(np.triu(original.S, 1))
    assert len(edges) == n_cost + original.n * 3  # 3 pares intra-vehículo con k = 3
    target = graphs.zephyr_graph(2, 4)
    res = find_embedding(original, target, seeds=[1, 2], timeout=10)
    assert res["found"] and len(res["embedding"]) == 18
    assert res["max_chain"] >= 1 and res["n_qubits"] >= 18
    used = [q for chain in res["embedding"].values() for q in chain]
    assert len(used) == len(set(used))  # cadenas disjuntas


def test_estimacion_offline_si_hay_propiedades():
    pytest.importorskip("dwave.cloud")
    from quantum_traffic.bench.qpu import QPU_DIR, load_solver_data, offline_solver, target_graph

    if not list(QPU_DIR.glob("solver_*.json")):
        pytest.skip("sin propiedades descargadas")
    saved = load_solver_data()
    g = target_graph(saved)
    assert g.number_of_nodes() == len(saved["data"]["properties"]["qubits"])
    s = offline_solver(saved)
    t100, t1000 = (s.estimate_qpu_access_time(50, num_reads=r) for r in (100, 1000))
    assert 0 < t100 < t1000  # µs
