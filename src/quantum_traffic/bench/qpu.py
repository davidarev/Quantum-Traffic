"""Preparación de la QPU sin gastar tiempo de QPU: propiedades del solver, embeddings fijos y estimación
del tiempo de acceso.

Solo ``fetch_solver_data`` se conecta a D-Wave Leap (usa el token de ``dwave config`` o ``DWAVE_API_TOKEN``,
que nunca se lee, imprime ni guarda aquí). Descargar las propiedades no consume tiempo de QPU. El resto
trabaja sin conexión con las propiedades guardadas en ``results/qpu/``.
"""

from __future__ import annotations

import datetime as dt
import json
import time
from pathlib import Path

import networkx as nx
import numpy as np

from quantum_traffic.bench.cache import RESULTS
from quantum_traffic.bench.problem import Instance, penalized_terms

QPU_DIR = RESULTS / "qpu"
EMBED_DIR = RESULTS / "embeddings"


# --- propiedades del solver ---------------------------------------------------------------------
def fetch_solver_data(prefix: str = "Advantage2") -> dict:
    """**Con conexión.** Lista los QPU en línea y devuelve los datos públicos del de mayor número de qubits
    cuyo nombre empieza por ``prefix``. No envía ningún problema."""
    from dwave.cloud import Client

    with Client.from_config() as client:
        solvers = client.get_solvers(qpu=True, online=True)
        names = sorted(s.name for s in solvers)
        cands = [s for s in solvers if s.name.startswith(prefix)]
        if not cands:
            raise RuntimeError(f"ningún QPU en línea empieza por {prefix!r}: {names}")
        s = max(cands, key=lambda s: len(s.properties["qubits"]))
        data = s.data.model_dump(mode="json") if hasattr(s.data, "model_dump") else dict(s.data)
        return {
            "name": s.name,
            "downloaded_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            "online_qpus": names,
            "data": data,
        }


def solver_file(name: str | None = None) -> Path:
    if name:
        return QPU_DIR / f"solver_{name}.json"
    files = sorted(QPU_DIR.glob("solver_*.json"))
    if not files:
        raise FileNotFoundError("no hay propiedades guardadas: ejecuta la etapa `properties`")
    return files[-1]


def load_solver_data(name: str | None = None) -> dict:
    return json.loads(solver_file(name).read_text())


def offline_solver(saved: dict):
    """``StructuredSolver`` sin cliente (no puede enviar problemas): sirve para estimar tiempos."""
    from dwave.cloud.solver import StructuredSolver

    return StructuredSolver(client=None, data=saved["data"])


def target_graph(saved: dict) -> nx.Graph:
    p = saved["data"]["properties"]
    g = nx.Graph()
    g.add_nodes_from(p["qubits"])
    g.add_edges_from(map(tuple, p["couplers"]))
    return g


# --- embeddings ---------------------------------------------------------------------------------
def source_edges(inst: Instance) -> list[tuple[int, int]]:
    """Aristas lógicas de la QUBO penalizada (no dependen de λ: los pares intra-vehículo siempre están)."""
    _, (row, col, _), _ = penalized_terms(inst, 1.0)
    return [(int(u), int(v)) for u, v in zip(row, col)]


def chain_stats(embedding: dict) -> dict:
    lens = np.array([len(c) for c in embedding.values()])
    return {
        "n_qubits": int(lens.sum()),
        "max_chain": int(lens.max()),
        "mean_chain": float(lens.mean()),
    }


def find_embedding(inst: Instance, target: nx.Graph, seeds: list[int], timeout: float) -> dict:
    """Prueba varias semillas de minorminer y se queda con el embedding de menor cadena máxima (y, a
    igualdad, menos qubits). Devuelve también el registro de cada intento."""
    import minorminer
    from dwave.embedding import is_valid_embedding

    edges = source_edges(inst)
    src = nx.Graph(edges)
    src.add_nodes_from(range(inst.n_vars))
    best, attempts = None, []
    for seed in seeds:
        t0 = time.perf_counter()
        emb = minorminer.find_embedding(edges, target, random_seed=seed, timeout=timeout)
        wall = time.perf_counter() - t0
        ok = bool(emb) and len(emb) == inst.n_vars and is_valid_embedding(emb, src, target)
        rec = {"seed": seed, "found": ok, "wall_s": wall} | (chain_stats(emb) if ok else {})
        attempts.append(rec)
        if ok and (
            best is None
            or (rec["max_chain"], rec["n_qubits"]) < (best[0]["max_chain"], best[0]["n_qubits"])
        ):
            best = (rec, emb)
    out = {
        "instance": inst.name,
        "n_vars": inst.n_vars,
        "n_edges": len(edges),
        "attempts": attempts,
        "found": best is not None,
    }
    if best:
        out |= best[0] | {
            "embedding": {str(k): list(map(int, v)) for k, v in sorted(best[1].items())}
        }
    return out


def load_embedding(inst: Instance, solver_name: str) -> dict | None:
    p = EMBED_DIR / f"{inst.name}__{solver_name}.json"
    return json.loads(p.read_text()) if p.exists() else None
