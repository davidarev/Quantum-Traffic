"""Tests de la comparación a igual presupuesto de reloj (Bloque C)."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from quantum_traffic import build_problem
from quantum_traffic.bench import Instance
from quantum_traffic.bench import budget as bud
from quantum_traffic.bench.exact import cpsat_assignment

DATA = Path(__file__).resolve().parent / "fixtures"
OPT_ORIGINAL = 160.67
OPT_ASSIGNMENT = np.array([2, 1, 2, 0, 1, 0])


def random_instance(n=40, k=3, seed=0, density=0.15) -> Instance:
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


@pytest.fixture(scope="module")
def rand40():
    return random_instance()


def check_result(inst, res, budget):
    assert res["found"]
    a = np.array(res["best_assignment"])
    assert a.shape == (inst.n,) and a.min() >= 0 and a.max() < inst.k
    assert inst.cost(a) == pytest.approx(res["best_cost"], rel=1e-9)
    curve = np.array(res["curve"])
    assert curve[-1, 1] == pytest.approx(res["best_cost"])
    assert (np.diff(curve[:, 0]) >= 0).all() and (np.diff(curve[:, 1]) < 0).all()
    assert curve[-1, 0] <= budget + res["grace_s"]
    assert 0 <= res["setup_s"] <= res["wall_s"]


@pytest.mark.parametrize("method", bud.METHODS)
def test_respeta_presupuesto(rand40, method):
    budget = 0.1
    res = bud.run_method(rand40, method, budget, seed=3)
    check_result(rand40, res, budget)
    assert res["wall_s"] < 0.5
    assert not res["stopped_early"]


@pytest.mark.parametrize("method", bud.METHODS)
def test_parada_temprana(original, method):
    """Con la referencia probada como objetivo, todos llegan al óptimo y paran mucho antes de 5 s."""
    target = original.cost(OPT_ASSIGNMENT)  # 160.665…, probado por fuerza bruta en test_bench
    res = bud.run_method(original, method, 5.0, seed=1, target=target)
    check_result(original, res, 5.0)
    assert res["best_cost"] == pytest.approx(OPT_ORIGINAL, abs=0.01)
    assert res["stopped_early"] and res["wall_s"] < 2.0


def test_ils_reproducible_y_mejora(rand40):
    r1 = bud.greedy_ils(rand40, 60.0, seed=7, max_iters=300)
    r2 = bud.greedy_ils(rand40, 60.0, seed=7, max_iters=300)
    assert r1["iterations"] == r2["iterations"] == 300
    assert r1["best_assignment"] == r2["best_assignment"]
    assert [c for _, c in r1["curve"]] == [c for _, c in r2["curve"]]
    assert r1["curve"][0][1] >= r1["best_cost"]  # el primer punto es voraz + BL


def test_busqueda_incremental_coherente(rand40):
    """El 1-opt incremental lleva bien el coste y el campo, y acaba en un mínimo local."""
    ls = bud._IncrementalLS(rand40)
    rng = np.random.default_rng(0)
    a = rng.integers(0, rand40.k, rand40.n)
    f = ls.field(a)
    c = ls.descend(a, f, rand40.cost(a), range(rand40.n))
    assert c == pytest.approx(rand40.cost(a))
    np.testing.assert_allclose(f, ls.field(a))
    np.testing.assert_array_equal(bud.local_search(rand40, a), a)


def test_modelo_cpsat_igual_que_exact(original):
    m, x = bud.build_cpsat_model(original)
    from ortools.sat.python import cp_model

    s = cp_model.CpSolver()
    s.parameters.num_workers = 1
    assert s.Solve(m) == cp_model.OPTIMAL
    a = np.array([s.Value(v) for v in x]).reshape(original.n, original.k).argmax(axis=1)
    ref = cpsat_assignment(original, time_limit=10, workers=1)
    assert original.cost(a) == pytest.approx(ref["cost"]) == pytest.approx(OPT_ORIGINAL, abs=0.01)


def test_next_sweeps():
    assert bud._next_sweeps(20, 0, 0.0, 1.0, 10) == 20  # sin medida: el propuesto
    assert bud._next_sweeps(20, 10, 0.1, 1.0, 10) == 20  # cabe el doble
    assert bud._next_sweeps(200, 100, 1.0, 1.0, 10) == 90  # rellena el 90 % de lo que queda
    assert bud._next_sweeps(200, 100, 1.0, 0.05, 10) == 0  # no cabe ni el mínimo


def test_cache_no_recalcula(tmp_path, monkeypatch, original):
    opt = original.cost(OPT_ASSIGNMENT)
    ref = {"best_cost": opt, "proven": False}
    c1 = bud.run_cell(original, "greedy_ils", 0.05, 0, ref, tmp_path)
    path = bud.cell_path(tmp_path, "original", "greedy_ils", 0.05, 0)
    assert path.exists() and path.name == "greedy_ils-b0.05-s0.json"
    assert c1["seed"] == bud.cell_seed("original", "greedy_ils", 0.05, 0)
    assert c1["ratio"] == pytest.approx(c1["best_cost"] / opt)
    assert c1["reached_best_known"] and not c1["improves_best_known"]

    def boom(*args, **kwargs):
        raise AssertionError("no debería recalcular")

    monkeypatch.setattr(bud, "run_method", boom)
    c2 = bud.run_cell(original, "greedy_ils", 0.05, 0, ref, tmp_path)
    assert c2 == c1 == json.loads(path.read_text())
    rows = bud.summarize_cells([c2])
    assert rows[0]["seeds"] == 1 and rows[0]["frac_best_known"] == 1.0
    assert set(bud.csv_row(c2)) == set(bud.CSV_FIELDS)


def test_mejora_de_la_referencia_se_registra(tmp_path, original):
    ref = {"best_cost": OPT_ORIGINAL + 10, "proven": False}
    c = bud.run_cell(original, "greedy_ils", 0.05, 1, ref, tmp_path)
    assert c["improves_best_known"] and c["ratio"] < 1
