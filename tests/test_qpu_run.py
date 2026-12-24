"""Tests del motor de campaña de QPU (B5). Todo sin conexión: el sampler real NUNCA se importa ni se crea
(se sustituye por uno falso basado en SA y se comprueba que la fábrica real no se llama)."""

import copy
import json
from pathlib import Path

import dimod
import numpy as np
import pytest

pytest.importorskip("dwave.system")
pytest.importorskip("dwave.cloud")

from quantum_traffic.bench import qpu_run as qr
from quantum_traffic.bench.ising import H_RANGE, J_RANGE
from quantum_traffic.bench.problem import Instance
from quantum_traffic.bench.qpu import QPU_DIR

if not (QPU_DIR / f"solver_{qr.SOLVER_NAME}.json").exists():
    pytest.skip("sin propiedades del solver guardadas", allow_module_level=True)


@pytest.fixture(scope="module")
def saved():
    return qr.load_solver_data(qr.SOLVER_NAME)


@pytest.fixture(scope="module")
def smoke_plan(saved):
    return qr.build_smoke_plan(saved)


@pytest.fixture(autouse=True)
def no_real_sampler(monkeypatch):
    """Si algún camino llegara a la fábrica real, el test falla en vez de conectarse."""

    def boom():
        raise AssertionError("se intentó crear el sampler REAL")

    monkeypatch.setattr(qr, "_real_sampler_factory", boom)


class FakeSampler:
    """Imita la interfaz de DWaveSampler con SA (sin red). Cuenta las llamadas."""

    def __init__(self, qpu_us=48_000.0):
        self.calls = 0
        self.qpu_us = qpu_us
        self.kwargs = []

    def sample_ising(self, h, J, **kw):
        from dwave.samplers import SimulatedAnnealingSampler

        self.calls += 1
        self.kwargs.append(kw)
        ss = SimulatedAnnealingSampler().sample_ising(
            h, J, num_reads=kw["num_reads"], num_sweeps=200, seed=self.calls
        )
        ss.info["timing"] = {
            "qpu_access_time": self.qpu_us,
            "qpu_programming_time": 15_000.0,
            "qpu_anneal_time_per_sample": 20.0,
        }
        return ss


class CountingBackend(qr.SASimBackend):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.n = 0

    def sample(self, *a, **k):
        self.n += 1
        return super().sample(*a, **k)


# --- gauge, voto por mayoría y desincrustado ---------------------------------------------------
def test_gauge_reversible_energia_invariante():
    rng = np.random.default_rng(0)
    qubits = [3, 7, 11, 12, 20]
    h = {q: float(rng.normal()) for q in qubits}
    J = {(3, 7): 0.5, (7, 11): -0.3, (11, 12): 0.9, (3, 20): -1.0, (12, 20): 0.2}
    g = qr.make_gauge(qubits, seed=5)
    hg, Jg = qr.apply_gauge(h, J, qubits, g)
    bqm, bqm_g = dimod.BQM(h, J, 0, "SPIN"), dimod.BQM(hg, Jg, 0, "SPIN")
    S = rng.choice([-1, 1], size=(64, len(qubits)))
    e_g = bqm_g.energies((S, qubits))
    e = bqm.energies((S * g[None, :], qubits))
    np.testing.assert_allclose(e_g, e)
    np.testing.assert_array_equal(qr.make_gauge(qubits, 5), g)  # determinista
    assert not np.array_equal(qr.make_gauge(qubits, 6), g)


def test_voto_por_mayoria_y_cadenas_rotas():
    emb = {0: [10, 11, 12], 1: [20], 2: [30, 31]}
    qubits = [10, 11, 12, 20, 30, 31]
    phys = np.array(
        [
            [1, 1, 1, -1, -1, -1],  # sin roturas
            [1, -1, 1, 1, 1, 1],  # cadena 0 rota (2 a 1 → +1)
            [-1, -1, 1, -1, 1, -1],  # cadena 0 rota (→ −1) y cadena 2 empatada
        ],
        dtype=np.int8,
    )
    S, cbf = qr.unembed_majority(phys, qubits, emb, 3, seed=0)
    assert S[0].tolist() == [1, -1, -1]
    assert S[1].tolist() == [1, 1, 1]
    assert S[2, :2].tolist() == [-1, -1] and S[2, 2] in (-1, 1)
    np.testing.assert_allclose(cbf, [0.0, 1 / 3, 2 / 3])


def test_desincrustado_con_cadenas_rotas_en_instancia_real(saved):
    inst = Instance.load(6)
    emb = qr.load_fixed_embedding(inst)
    qubits = sorted(q for c in emb.values() for q in c)
    col = {q: j for j, q in enumerate(qubits)}
    x = inst.to_x(np.array([0, 1, 2, 0, 1, 2]))[0]
    s = 2 * x.astype(int) - 1
    phys = np.empty((1, len(qubits)), dtype=np.int8)
    for v, ch in emb.items():
        phys[0, [col[q] for q in ch]] = s[v]
    long = [v for v, ch in emb.items() if len(ch) == 3][:2]
    for v in long:  # rompe un qubit de dos cadenas de 3: la mayoría sigue dando el valor lógico
        phys[0, col[emb[v][0]]] *= -1
    S, cbf = qr.unembed_majority(phys, qubits, emb, inst.n_vars, seed=1)
    np.testing.assert_array_equal(S[0], s)
    assert cbf[0] == pytest.approx(len(long) / inst.n_vars)


# --- incrustado y escalado ---------------------------------------------------------------------
@pytest.mark.parametrize("cs_spec", ["utc", "maxj"])
def test_ising_incrustado_dentro_del_rango(saved, cs_spec):
    inst = Instance.load(6)
    lam = qr.lam_for(inst, "critical", qr.critical_lambda_value(inst))
    bqm = qr.logical_ising(inst, lam)
    cs = qr.chain_strength_value(bqm, cs_spec)
    e = qr.embed_and_scale(bqm, qr.load_fixed_embedding(inst), qr.target_edges_from(saved), cs)
    qr.check_ranges(e)
    hv, Jv = np.array(list(e.h.values())), np.array(list(e.J.values()))
    assert H_RANGE[0] <= hv.min() and hv.max() <= H_RANGE[1]
    assert J_RANGE[0] - 1e-12 <= Jv.min() and Jv.max() <= J_RANGE[1] + 1e-12
    for k in e.chain_couplers:
        assert e.J[k] == pytest.approx(-cs / e.scale_factor)
    assert len(e.qubits) == 32
    if cs_spec == "maxj":
        assert cs == pytest.approx(float(np.max(lam)) / 2)  # acoplo intra-vehículo λ/2


def test_rango_extendido_es_opcion_explicita(saved):
    inst = Instance.load(6)
    lam = qr.lam_for(inst, "critical", qr.critical_lambda_value(inst))
    bqm = qr.logical_ising(inst, lam)
    cs = qr.chain_strength_value(bqm, "utc")
    edges, emb = qr.target_edges_from(saved), qr.load_fixed_embedding(inst)
    normal = qr.embed_and_scale(bqm, emb, edges, cs)
    ext = qr.embed_and_scale(bqm, emb, edges, cs, extended_j=True)
    qr.check_ranges(ext)
    assert (
        ext.scale_factor < normal.scale_factor
    )  # las cadenas pueden ir hasta −2: menos compresión
    assert min(ext.J[k] for k in ext.chain_couplers) >= qr.EXTENDED_J_RANGE[0] - 1e-12
    with pytest.raises(AssertionError):
        qr.check_ranges(
            qr.Embedded(
                ext.qubits,
                ext.h,
                ext.J,
                ext.chain_couplers,
                ext.scale_factor,
                cs,
                emb,
                extended_j=False,
            )
        )


def test_energia_fisica_equivale_a_la_logica_con_cadenas_intactas(saved):
    inst = Instance.load(6)
    lam = qr.lam_for(inst, "critical", qr.critical_lambda_value(inst))
    bqm = qr.logical_ising(inst, lam)
    cs = qr.chain_strength_value(bqm, "utc")
    e = qr.embed_and_scale(bqm, qr.load_fixed_embedding(inst), qr.target_edges_from(saved), cs)
    phys_bqm = dimod.BQM(e.h, e.J, 0, "SPIN")
    rng = np.random.default_rng(3)
    S = rng.choice([-1, 1], size=(20, inst.n_vars))
    col = {q: j for j, q in enumerate(e.qubits)}
    P = np.empty((20, len(e.qubits)), dtype=np.int8)
    for v, ch in e.embedding.items():
        P[:, [col[q] for q in ch]] = S[:, [v]]
    e_log = bqm.energies((S, range(inst.n_vars))) - bqm.offset
    e_phys = phys_bqm.energies((P, e.qubits)) * e.scale_factor
    n_chain = len(e.chain_couplers)
    np.testing.assert_allclose(e_phys, e_log - cs * n_chain, rtol=1e-9, atol=1e-6)


# --- plan ----------------------------------------------------------------------------------------
def test_plan_de_humo_determinista_y_hash_fijado(saved, smoke_plan):
    assert smoke_plan["hash"] == qr.SMOKE_PLAN_HASH
    assert qr.build_smoke_plan(saved)["hash"] == smoke_plan["hash"]
    c = smoke_plan["calls"][0]
    assert (c["instance"], c["reads"], c["anneal_us"], c["n_qubits"]) == (
        "madrid_n6_k3",
        100,
        20.0,
        32,
    )
    assert c["est_qpu_s"] < qr.SMOKE_CAP_S
    qr.verify_plan(smoke_plan)


def test_plan_c1_determinista(saved):
    p1, p2 = qr.build_c1_plan(saved), qr.build_c1_plan(saved)
    assert p1["hash"] == p2["hash"] and p1["hash"] != qr.SMOKE_PLAN_HASH
    assert p1["n_calls"] == 280  # 24 configs × 10 + 4 configs × 10
    assert 10 < p1["est_qpu_total_s"] < qr.C1_CAP_S
    assert len({c["gauge_seed"] for c in p1["calls"]}) == 280  # un gauge distinto por lote


def test_plan_c1_conserva_el_hash_ejecutado(saved):
    """C1 ya se lanzó en la QPU: su plan no puede cambiar al añadir etapas."""
    assert qr.build_c1_plan(saved)["hash"] == "70b95e2f8d77b0b9"


def test_plan_c3_intercalado_gauges_emparejados_y_dentro_de_rango(saved):
    plan = qr.build_c3_plan(saved)
    assert plan["hash"] == qr.build_c3_plan(saved)["hash"]
    qr.verify_plan(plan)
    calls = qr.calls_of(plan)
    n_cfg = len(qr.C3_SIZES) * len(qr.C3_LAMS) * len(qr.CS_SPECS)
    assert len(calls) == n_cfg * qr.C3_BATCHES == len({c.call_id for c in calls})
    for b in range(
        qr.C3_BATCHES
    ):  # cada bloque contiene el mismo lote de TODAS las configuraciones
        block = calls[b * n_cfg : (b + 1) * n_cfg]
        assert {c.batch for c in block} == {b} and len({c.config_id for c in block}) == n_cfg
        assert len({(c.n, c.gauge_seed) for c in block}) == len(
            qr.C3_SIZES
        )  # un gauge por N y lote
    assert len({c.gauge_seed for c in calls}) == len(qr.C3_SIZES) * qr.C3_BATCHES
    for n in qr.C3_SIZES:  # λ estrictamente creciente entre los dos extremos
        lams = [
            next(c.lam_value for c in calls if c.n == n and c.lam_spec == s) for s in qr.C3_LAMS
        ]
        assert lams == sorted(lams) and len(set(lams)) == len(lams)
    ctx = qr.Context(saved)
    for c in calls[:n_cfg]:
        ctx.get(c)  # comprueba rangos de h y J, chain strength y número de qubits


# --- tope, reanudación y max-calls -------------------------------------------------------------
def test_tope_aborta_antes_de_enviar(tmp_path, saved, smoke_plan):
    store = qr.RunStore(tmp_path)
    be = CountingBackend(sigma=0.0, num_sweeps=50, saved=saved)
    with pytest.raises(qr.CapExceeded):
        qr.run_calls(qr.calls_of(smoke_plan), be, store, saved=saved, cap_s=0.01)
    assert be.n == 0 and not store.log.exists() and not list(tmp_path.rglob("*.json"))
    # gasto previo + estimación > tope
    store.append_log({"qpu_access_time_s": 59.98})
    with pytest.raises(qr.CapExceeded):
        qr.run_calls(qr.calls_of(smoke_plan), be, store, saved=saved, cap_s=60.0)
    assert be.n == 0
    with pytest.raises(qr.Refused):
        qr.run_calls(qr.calls_of(smoke_plan), be, store, saved=saved, cap_s=qr.HARD_CAP_S + 1)


def test_reanudacion_sin_repetir_y_max_calls(tmp_path, saved):
    plan = qr.build_c1_plan(saved, sizes={6: ("critical",)})
    calls = qr.calls_of(plan)
    assert len(calls) == 20
    store = qr.RunStore(tmp_path)
    be = CountingBackend(sigma=0.01, num_sweeps=50, saved=saved)
    r1 = qr.run_calls(
        calls, be, store, saved=saved, max_calls=7, store_physical=False, log=lambda m: None
    )
    assert r1["new_calls"] == 7 and be.n == 7 and len(store.log_entries()) == 7
    r2 = qr.run_calls(calls, be, store, saved=saved, store_physical=False, log=lambda m: None)
    assert r2["new_calls"] == 13 and be.n == 20 and len(store.log_entries()) == 20
    r3 = qr.run_calls(calls, be, store, saved=saved, store_physical=False, log=lambda m: None)
    assert r3["new_calls"] == 0 and be.n == 20  # todo de la caché
    assert r3["spent_s"] == pytest.approx(sum(c.est_qpu_s for c in calls))


def test_campana_sa_sim_completa_n6(tmp_path, saved):
    """Ejecución de punta a punta con sa_sim: las 6 configuraciones de N = 6 de C1 (60 llamadas)."""
    plan = qr.build_c1_plan(saved, sizes={6: ("current", "maxmin", "critical")})
    store = qr.RunStore(tmp_path)
    be = qr.SASimBackend(sigma=0.01, num_sweeps=200, saved=saved)
    out = qr.run_calls(
        qr.calls_of(plan), be, store, saved=saved, store_physical=False, log=lambda m: None
    )
    assert out["new_calls"] == 60
    by = {}
    for r in out["results"]:
        by.setdefault(r["call"]["config_id"], []).append(r)
    assert len(by) == 6
    for rs in by.values():
        m = qr.config_summary(rs)
        assert m["reads"] == 1000 and 0 <= m["frac_feasible"] <= 1
        assert m["scale_factor"] == pytest.approx(
            rs[0]["call"]["cs_value"]
        )  # el chain strength manda
    # con λ actual (garantía holgada) y cadenas = max|J| el sustituto da casi todo factible. Con utc
    # (cadenas 2× más fuertes) el SA se queda atascado más a menudo en estados no factibles con cadenas
    # intactas: artefacto del SA sobre problemas incrustados (mover una cadena entera es una barrera).
    cur = qr.config_summary(by["n6-current-maxj-a20"])
    assert cur["frac_feasible"] > 0.95
    assert all(e["real"] is False for e in store.log_entries())


# --- caminos protegidos ------------------------------------------------------------------------
def _replan(plan, **changes):
    p = copy.deepcopy(plan)
    for k, v in changes.items():
        p["calls"][0][k] = v
    p["hash"] = qr.plan_hash(qr.calls_of(p), p["solver"], p["embeddings_sha"])
    return p


def test_campana_real_se_niega_sin_tty(tmp_path, saved):
    plan = qr.build_c1_plan(saved, sizes={6: ("critical",)})
    with pytest.raises(qr.Refused, match="TTY"):
        qr.run_campaign_real(
            plan,
            store=qr.RunStore(tmp_path),
            saved=saved,
            isatty=lambda: False,
            ask=lambda m: plan["hash"],
        )


def test_campana_real_se_niega_con_hash_erroneo(tmp_path, saved):
    plan = qr.build_c1_plan(saved, sizes={6: ("critical",)})
    fake = FakeSampler()
    with pytest.raises(qr.Refused, match="hash"):
        qr.run_campaign_real(
            plan,
            store=qr.RunStore(tmp_path),
            saved=saved,
            isatty=lambda: True,
            ask=lambda m: "0000000000000000",
            sampler_factory=lambda: fake,
        )
    assert fake.calls == 0
    with pytest.raises(qr.Refused):  # la prueba de humo no entra por el camino de campaña
        qr.run_campaign_real(
            qr.build_smoke_plan(saved),
            store=qr.RunStore(tmp_path),
            saved=saved,
            isatty=lambda: True,
            ask=lambda m: qr.SMOKE_PLAN_HASH,
        )
    with pytest.raises(qr.Refused):  # por encima del tope duro
        qr.run_campaign_real(
            plan,
            store=qr.RunStore(tmp_path),
            saved=saved,
            cap_s=qr.HARD_CAP_S + 1,
            isatty=lambda: True,
            ask=lambda m: plan["hash"],
        )


def test_campana_real_con_tty_y_hash_correcto_usa_el_sampler_inyectado(tmp_path, saved):
    plan = qr.build_c1_plan(saved, sizes={6: ("critical",)})
    fake = FakeSampler()
    out = qr.run_campaign_real(
        plan,
        store=qr.RunStore(tmp_path),
        saved=saved,
        isatty=lambda: True,
        ask=lambda m: plan["hash"],
        sampler_factory=lambda: fake,
        max_calls=2,
        log=lambda m: None,
    )
    assert out["new_calls"] == 2 and fake.calls == 2
    assert fake.kwargs[0]["auto_scale"] is False and fake.kwargs[0]["annealing_time"] == 20.0


@pytest.mark.parametrize(
    "change",
    [
        {"instance": "madrid_n10_k3"},
        {"reads": 200},
        {"anneal_us": 100.0},
        {"lam_spec": "current"},
        {"cs_spec": "maxj"},
    ],
)
def test_humo_rechaza_otro_plan(tmp_path, saved, smoke_plan, change):
    with pytest.raises(qr.Refused):
        qr.run_smoke_test(_replan(smoke_plan, **change), store=qr.RunStore(tmp_path), saved=saved)


def test_humo_rechaza_plan_manipulado_dos_llamadas_campana_y_tope(tmp_path, saved, smoke_plan):
    store = qr.RunStore(tmp_path)
    tampered = copy.deepcopy(smoke_plan)
    tampered["calls"][0]["reads"] = 1000  # hash intacto pero contenido cambiado
    with pytest.raises(qr.Refused):
        qr.run_smoke_test(tampered, store=store, saved=saved)
    two = copy.deepcopy(smoke_plan)
    two["calls"].append(dict(two["calls"][0], batch=1, call_id="n6-critical-utc-a20-b01"))
    with pytest.raises(qr.Refused):
        qr.run_smoke_test(two, store=store, saved=saved)
    with pytest.raises(qr.Refused):
        qr.run_smoke_test(
            qr.build_c1_plan(saved, sizes={6: ("critical",)}), store=store, saved=saved
        )
    with pytest.raises(qr.Refused, match="tope"):
        qr.run_smoke_test(smoke_plan, store=store, saved=saved, cap_s=1.0)


def test_humo_con_sampler_falso_y_no_se_repite(tmp_path, saved, smoke_plan):
    store = qr.RunStore(tmp_path)
    fake = FakeSampler()
    r = qr.run_smoke_test(smoke_plan, store=store, saved=saved, sampler_factory=lambda: fake)
    assert fake.calls == 1 and r["status"] == "done"
    assert list(store.runs.glob("smoke_*.json"))
    log = store.log_entries()
    assert len(log) == 1 and log[0]["qpu_access_time_s"] == pytest.approx(0.048)
    assert r["summary"]["reads"] == 100 and len(r["physical_samples_gauged"]) == 100
    with pytest.raises(qr.Refused, match="smoke"):
        qr.run_smoke_test(smoke_plan, store=store, saved=saved, sampler_factory=lambda: fake)
    assert fake.calls == 1


def test_humo_un_solo_reintento_si_falla_la_creacion(tmp_path, saved, smoke_plan):
    tries = []

    def flaky():
        tries.append(1)
        raise ConnectionError("sin red")

    with pytest.raises(ConnectionError):
        qr.run_smoke_test(
            smoke_plan, store=qr.RunStore(tmp_path), saved=saved, sampler_factory=flaky
        )
    assert len(tries) == 2
    assert not list(Path(tmp_path).rglob("*.json"))  # nada enviado, nada registrado


def test_humo_error_al_enviar_queda_registrado_y_bloquea(tmp_path, saved, smoke_plan):
    class Broken(FakeSampler):
        def sample_ising(self, h, J, **kw):
            self.calls += 1
            raise TimeoutError("respuesta perdida")

    store, fake = qr.RunStore(tmp_path), Broken()
    with pytest.raises(TimeoutError):
        qr.run_smoke_test(smoke_plan, store=store, saved=saved, sampler_factory=lambda: fake)
    files = list(store.runs.glob("smoke_*.json"))
    assert len(files) == 1 and json.loads(files[0].read_text())["status"] == "error"
    with pytest.raises(qr.Refused):
        qr.run_smoke_test(smoke_plan, store=store, saved=saved, sampler_factory=lambda: fake)
    assert fake.calls == 1


def test_el_sampler_real_solo_aparece_en_la_fabrica_protegida():
    src = Path(qr.__file__).read_text()
    code = src.split('"""', 2)[2]  # sin el docstring del módulo
    assert code.count("DWaveSampler(") == 1
    assert code.count("from dwave.system import") == 1
    fac = code[code.index("def _real_sampler_factory") : code.index("def has_credentials")]
    assert "DWaveSampler(" in fac
    for banned in (
        "EmbeddingComposite(",
        "import EmbeddingComposite",
        "LeapHybrid",
        "Client.from_config",
        "get_solver(",
    ):
        assert banned not in code


# --- campaña ampliada --------------------------------------------------------------------------
def test_instancias_ampliadas_no_comparten_vehiculos_dentro_de_cada_franja():
    ext = Path(__file__).resolve().parents[1] / "data" / "instances" / "ext"
    names = sorted(p.stem for p in ext.glob("*.npz"))
    assert len(names) == 20
    veh = {n: set(np.load(ext / f"{n}.npz")["vehiculos"].tolist()) for n in names}
    for w in {n.rsplit("_", 1)[1] for n in names}:
        a, b = (veh[n] for n in names if n.endswith(w))
        assert not a & b
    assert Instance.load_named(names[0]).n == 6


def test_planes_ampliados_caben_en_el_tope_y_no_cambian_c3(saved):
    d = qr.build_d_plan(["madrid_n6_k3_w0600", "madrid_n8_k3_w0600"], saved)
    assert d["n_calls"] == 2 * len(qr.D_LAMS) * 2 * qr.D_BATCHES
    qr.verify_plan(d)
    g = qr.calls_of(qr.build_g_plan(saved))
    c3 = {(c.config_id, c.batch): c.gauge_seed for c in qr.calls_of(qr.build_c3_plan(saved))}
    assert len(g) == 240 and all(c3[(c.config_id, c.batch)] == c.gauge_seed for c in g)
    ctx = qr.Context(saved)
    for c in qr.calls_of(d)[:20] + g[:12]:
        ctx.get(c)
    assert qr.build_c3_plan(saved)["hash"] == "81c5dead40b6e8f5"


def test_pausa_cumple_los_limites_del_solver(saved):
    props = saved["data"]["properties"]
    lo, hi = props["annealing_time_range"]
    for s in qr.E_PAUSES:
        sched = qr.pause_schedule(s)
        t, v = zip(*sched, strict=True)
        assert len(sched) <= props["max_anneal_schedule_points"]
        assert list(t) == sorted(t) and list(v) == sorted(v) and sched[0] == [0.0, 0.0]
        assert lo <= t[-1] <= hi and v[-1] == 1.0
    for a in qr.E_ANNEALS:
        assert lo <= a <= hi


def test_pausa_llega_al_sampler_y_se_guarda_comprimido(tmp_path, saved):
    plan = qr.build_e_plan(["madrid_n6_k3"], saved)
    fake = FakeSampler()
    first_pause = next(i for i, c in enumerate(plan["calls"]) if c.get("anneal_schedule"))
    store = qr.RunStore(tmp_path)
    qr.run_campaign_real(
        plan,
        store=store,
        saved=saved,
        isatty=lambda: True,
        ask=lambda m: plan["hash"],
        sampler_factory=lambda: fake,
        max_calls=first_pause + 1,
        log=lambda m: None,
    )
    kw = fake.kwargs[-1]
    assert "annealing_time" not in kw and kw["anneal_schedule"][-1][1] == 1.0
    call = qr.calls_of(plan)[first_pause]
    assert store.path(call).suffix == ".gz" and store.load(call)["status"] == "done"
