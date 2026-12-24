"""Test de regresión: el paquete reproduce los resultados del experimento original (6 vehículos × 3 rutas):
λ = 415.85, coste egoísta 690.78, óptimo 160.67 con rutas [2, 1, 2, 0, 1, 0]; validados con ExactSolver y en la QPU."""

from pathlib import Path

import dimod
import numpy as np
import pandas as pd
import pytest

from quantum_traffic import build_problem

DATA = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="module")
def problem():
    return build_problem(pd.read_csv(DATA / "rutas.csv"), pd.read_csv(DATA / "trayectorias.csv"))


@pytest.fixture(scope="module")
def exact(problem):
    res = dimod.ExactSolver().sample_qubo(problem.qubo)
    x = np.array([res.first.sample[i] for i in range(problem.n_vars)])
    return res, x


def test_dimensiones(problem):
    assert (problem.n_vehiculos, problem.k_rutas, problem.n_vars) == (6, 3, 18)
    off = problem.Q_cost - np.diag(np.diag(problem.Q_cost))
    assert np.allclose(off, off.T)


def test_lambda(problem):
    assert problem.lam == pytest.approx(415.8497258354412)


def test_costes_de_referencia(problem, exact):
    _, x_opt = exact
    assert problem.cost(problem.selfish()) == pytest.approx(690.7809194921913)
    assert problem.cost(x_opt) == pytest.approx(160.66538661096683)
    assert problem.decode(x_opt) == [2, 1, 2, 0, 1, 0]


def test_restriccion_caracteriza_factibilidad(problem):
    rng = np.random.default_rng(0)
    for _ in range(500):
        x = rng.integers(0, 2, problem.n_vars)
        una_por_coche = all(x[i * 3 : (i + 1) * 3].sum() == 1 for i in range(problem.n_vehiculos))
        assert problem.is_feasible(x) == una_por_coche


def test_optimo_del_qubo_es_factible_y_energia_coincide(problem, exact):
    res, x_opt = exact
    assert problem.is_feasible(x_opt)
    assert res.first.energy + problem.offset == pytest.approx(problem.cost(x_opt))
