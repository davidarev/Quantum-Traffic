"""Funciones puras de los scripts 20 (validación en SUMO) y 21 (postproceso con controles)."""

import importlib
import sys
from pathlib import Path

import numpy as np
import pytest

from quantum_traffic.bench.classical import local_search
from quantum_traffic.bench.problem import Instance

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sumo = importlib.import_module("20_validacion_sumo")
post = importlib.import_module("21_postproceso_ampliado")
old = importlib.import_module("18_postproceso")


@pytest.mark.parametrize("n", [6, 10, 20])
def test_postproceso_por_lotes_igual_que_el_original(n):
    inst, rng = Instance.load(n), np.random.default_rng(1)
    X = (rng.random((200, inst.n_vars)) < 0.35).astype(np.int8)
    P = post.partial(inst, X)
    R = post.repair(inst, P)
    assert (P < 0).any() and (np.array([old.repair(inst, x) for x in X]) == R).all()
    D = post.descend(inst, R)
    assert (np.array([local_search(inst, a) for a in R]) == D).all()
    assert np.allclose(post.costs(inst, D), [inst.cost(a) for a in D])


def test_permutacion_exacta_de_signos():
    assert sumo.perm_p(np.array([1.0, 2.0, 3.0])) == 2 / 8  # solo +++ y −−−
    assert sumo.perm_p(np.array([1.0, -1.0])) == 1.0
    assert sumo.perm_p(-np.ones(12)) == 2 / 4096


def test_contraste_emparejado_por_semilla():
    base = {"n": 6, "bg_mean_travel_s": 100.0, "freeflow_s": 50.0, "unfinished": 0}
    by = {}
    for s in range(4):
        by[("x", "egoista", s)] = base | {"mean_travel_s": 200.0 + 50 * s}
        by[("x", "qubo", s)] = base | {"mean_travel_s": 190.0 + 50 * s}
    by[("x", "qubo", 9)] = base | {"mean_travel_s": 1.0}  # sin pareja: no cuenta
    c = sumo.contrast(by, "x", "qubo", "egoista")
    assert c["seeds"] == 4 and c["diff_s"] == -10 and c["seeds_better"] == 4
    assert c["sd_diff_s"] == 0 and c["p"] == 2 / 16
    assert sumo.contrast(by, "x", "azar", "egoista") is None


def test_escritura_del_grupo_ordenada_por_salida(tmp_path):
    g = {"depart": [20.0, 10.0], "routes": [["a b", "a c"], ["d", "e f"]]}
    sumo.write_group(tmp_path / "g.xml", g, np.array([1, 0]))
    text = (tmp_path / "g.xml").read_text()
    assert text.index('id="G1"') < text.index('id="G0"')
    assert 'edges="a c"' in text and 'edges="d"' in text and "a b" not in text
