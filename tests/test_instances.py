"""Tests de las instancias: rutas alternativas, trayectorias y subproblemas, sin necesitar SUMO."""

import numpy as np
import pandas as pd
import pytest

from quantum_traffic.instances import Pool, k_alternatives, problem_for, shortest_path, trajectory

# Rejilla 3x3 de aristas dirigidas «a->b»: tres caminos disjuntos de S a T.
OUT = {
    "S": ["A1", "B1", "C1"],
    "A1": ["A2"],
    "B1": ["B2"],
    "C1": ["C2"],
    "A2": ["T"],
    "B2": ["T"],
    "C2": ["T"],
    "T": [],
}
COST = {"S": 1, "A1": 10, "A2": 10, "B1": 12, "B2": 12, "C1": 15, "C2": 15, "T": 1}
LEN = {e: 100.0 for e in COST}


def test_shortest_path():
    assert shortest_path("S", "T", COST, OUT) == ["S", "A1", "A2", "T"]
    assert shortest_path("T", "S", COST, OUT) is None


def test_k_alternatives_ordenadas_y_distintas():
    rutas = k_alternatives("S", "T", 3, COST, LEN, OUT)
    assert rutas is not None and len(rutas) == 3
    assert rutas[0] == ["S", "A1", "A2", "T"]  # la primera es la más rápida
    assert len({tuple(r) for r in rutas}) == 3


def test_k_alternatives_imposible():
    solo_dos = {**OUT, "S": ["A1", "B1"]}
    assert k_alternatives("S", "T", 3, COST, LEN, solo_dos) is None


def test_trayectoria_muestreo_comun_y_posiciones():
    length = {"e1": 100.0, "e2": 200.0}
    speed = {"e1": 10.0, "e2": 20.0}
    dur, m = trajectory(["e1", "e2"], depart=3.0, t0=0.0, length=length, speed=speed, alpha=5.0)
    assert dur == pytest.approx(10 + 10)
    t = [x[0] for x in m]
    assert t == [5.0, 10.0, 15.0, 20.0]  # solo instantes múltiplos de alpha dentro de [3, 23]
    assert m[0][1:] == ("e1", pytest.approx(20.0), 10.0)  # a los 2 s de salir: 20 m
    assert m[2][1] == "e2" and m[2][2] == pytest.approx(20.0 * (15 - 13))  # entra en e2 en t = 13


def _pool_juguete() -> Pool:
    # 3 vehículos x 2 rutas. Interacción fuerte entre el 0 y el 1 (ruta 0 de ambos), débil con el 2.
    k = 2
    pares = pd.DataFrame(
        {"u": [0, 0, 2], "v": [2, 3, 4], "w": [5.0, 1.0, 0.5]}
    )  # (v0r0,v1r0),(v0r0,v1r1),(v1r0,v2r0)
    diag = np.array([0.0, 4.0, 0.0, 6.0, 0.0, 3.0])
    veh = pd.DataFrame({"vehiculo": [0, 1, 2]})
    vacio = pd.DataFrame()
    return Pool(k, veh, vacio, vacio, pares, diag, 0.0, 600.0)


def test_problem_for_extrae_el_subproblema():
    pool = _pool_juguete()
    p = problem_for(pool, [0, 1])
    assert p.n_vehiculos == 2 and p.n_vars == 4
    assert np.allclose(p.Q_cost, p.Q_cost.T)
    assert p.Q_cost[0, 0] == 0 and p.Q_cost[1, 1] == 4 and p.Q_cost[3, 3] == 6
    assert p.Q_cost[0, 2] == 5.0 and p.Q_cost[2, 0] == 5.0 and p.Q_cost[0, 3] == 1.0
    # el vehículo 2 no está en el subconjunto: su interacción con el 1 no aparece
    assert p.Q_cost.sum() == pytest.approx(0 + 4 + 0 + 6 + 2 * (5.0 + 1.0))


def test_problem_for_reordena():
    pool = _pool_juguete()
    p = problem_for(pool, [1, 0])  # el orden de los vehículos cambia los índices
    assert p.Q_cost[2, 0] == 5.0 and p.Q_cost[0, 2] == 5.0
    assert p.lam > 0


# --- Humo con datos reales (se salta si no están generados con los scripts 03–06 / no está SUMO) ---
ROOT = __import__("pathlib").Path(__file__).resolve().parent.parent
NET, ROU = ROOT / "data/sumo/zonaA.net.xml.gz", ROOT / "data/sumo/calibrada.rou.xml"


@pytest.mark.skipif(
    not (NET.exists() and ROU.exists()), reason="requiere data/sumo/ (scripts 03–06)"
)
def test_humo_pool_real():
    pytest.importorskip("sumo")
    from quantum_traffic.instances import build_pool, select_cluster
    from quantum_traffic.sumo_env import sumo_home

    sumo_home()
    import sumolib

    pool = build_pool(sumolib.net.readNet(str(NET)), ROU, 3600, 300, 3, max_vehicles=80)
    assert pool.n_vehicles > 50
    # la ruta 0 es la más rápida de cada vehículo: su retraso es 0 y el de las demás no es negativo
    assert (pool.diag[0::3] == 0).all() and (pool.diag >= 0).all()
    p = problem_for(pool, select_cluster(pool, 10))
    assert p.n_vars == 30 and np.allclose(p.Q_cost, p.Q_cost.T)
    assert p.cost(p.selfish()) >= 0 and p.is_feasible(p.selfish())
