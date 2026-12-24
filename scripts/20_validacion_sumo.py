"""Fase 3: ¿las rutas de la QUBO reducen el tiempo de viaje REAL (simulado en SUMO)? Solo CPU.

Diseño (criterio fijado antes de medir en results/sumo/PLAN.md):
- Tráfico de fondo: la demanda calibrada adelgazada a ``--scale``, sin los vehículos de los grupos. Es el
  mismo para todas las variantes con la misma semilla. Escala principal 0,075: la mayor probada en la que
  el fondo, él solo, no deja la red bloqueada.
- Calentamiento desde las 07:30 una vez por semilla; se guarda el estado y cada variante arranca de él.
- Los N vehículos de la instancia salen en su instante original por la ruta de cada variante:
    egoista    todos por la más rápida en flujo libre (ruta 0)
    qubo       mejor solución clásica conocida (óptimo probado en N <= 50)
    qpu        mejor lectura factible de la QPU en C1 y C3 (solo si difiere de la clásica)
    azar       una de las 3 rutas al azar
    navegador  de las 3, la más rápida según el tráfico simulado en los 10 minutos anteriores
- Medida: duración + espera para entrar, media de los N vehículos; una hora de simulación.
- Grupos: ``main`` (N = 6 … 1000, franja 08:30) y ``ext`` (las 20 instancias de 6 y 8, otras 10 franjas).

Uso:  uv run --extra sim --extra bench python scripts/20_validacion_sumo.py prepare warm run collect
Datos intermedios en data/sumo/val/ (ignorado por git); salidas en results/sumo/.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from quantum_traffic.bench.cache import RESULTS, seed_for, write_json
from quantum_traffic.bench.problem import INSTANCES_DIR, Instance

ROOT = Path(__file__).resolve().parent.parent
S = ROOT / "data" / "sumo"
VAL = S / "val"
OUT = RESULTS / "sumo"
SIZES = (6, 10, 20, 50, 100, 200, 500, 1000)
T0S = (3600, 600, 1200, 1800, 2400, 3000, 3300, 3900, 4200, 4500, 4800)  # 3600 = original
HORIZON = 3600
LEAD = 300  # estado guardado antes de t0: SUMO lee rutas con hasta 200 s de adelanto y descarta las demás
SEEDS = tuple(range(1, 13))
EXT_SEEDS = tuple(range(1, 7))
SCALE = 0.075
ARMS = ("egoista", "qubo", "qpu", "azar", "navegador")
HOT_EDGE = "990430648"  # final de María de Molina; lo señaló la auditoría, no estaba en el plan
PRIORITY = ["--time-to-teleport", "300", "--time-to-impatience", "30"]
COMMON = [*PRIORITY, "--ignore-junction-blocker", "20", "--ignore-route-errors", "--no-step-log"]


# --- preparación ---------------------------------------------------------------------------------
def best_qpu(n: int) -> dict | None:
    """Mejor lectura factible (menor coste) de C1 y C3 para ``madrid_nN_k3``."""
    import importlib

    from quantum_traffic.bench.qpu_run import load_fixed_embedding

    logical_x = importlib.import_module("13_analisis_c1").logical_x
    name, best = f"madrid_n{n}_k3", None
    for p in sorted((RESULTS / "qpu" / "runs").glob(f"c[13]_n{n}-*.json")):
        r = json.loads(p.read_text())
        if r["call"]["instance"] != name or r["status"] != "done" or not r["real"]:
            continue
        cost = np.where(np.array(r["violations"]) == 0, r["costs"], np.inf)
        i = int(cost.argmin())
        if np.isfinite(cost[i]) and (best is None or cost[i] < best[0] - 1e-9):
            best = (float(cost[i]), r, i)
    if best is None:
        return None
    cost, r, i = best
    inst = Instance.load(n)
    x = logical_x(r, inst, load_fixed_embedding(inst))[i]
    a = x.reshape(inst.n, inst.k).argmax(axis=1)
    assert abs(inst.cost(a) - cost) < 1e-4
    return {"cost": cost, "call_id": r["call"]["call_id"], "assignment": a.tolist()}


def _window(t0: int) -> dict:
    from quantum_traffic.instances import build_pool, problem_for
    from quantum_traffic.sumo_env import sumo_home

    sumo_home()
    import sumolib

    net = sumolib.net.readNet(str(S / "zonaA.net.xml.gz"))
    pool = build_pool(net, S / "calibrada.rou.xml", t0, 300.0, 3)
    rt = pool.rutas.set_index(["vehiculo", "ruta"])
    if t0 == T0S[0]:
        refs = json.loads((RESULTS / "bench" / "references.json").read_text())
        names = [f"madrid_n{n}_k3" for n in SIZES]
    else:
        refs = json.loads((RESULTS / "ext" / "references_ext.json").read_text())
        names = [f"madrid_n{n}_k3_w{t0:04d}" for n in (6, 8)]
    data = {}
    for name in names:
        inst = Instance.load_named(name)
        folder = INSTANCES_DIR if t0 == T0S[0] else INSTANCES_DIR / "ext"
        veh = np.load(folder / f"{name}.npz")["vehiculos"].tolist()
        assert np.allclose(problem_for(pool, veh).Q_cost, inst.Q_cost), name
        best = refs[name]
        assert abs(inst.cost(np.array(best["assignment"])) - best["best_cost"]) < 1e-6
        data[name] = {
            "n": inst.n,
            "t0": t0,
            "ids": pool.vehicles.loc[veh, "id_sumo"].tolist(),
            "depart": pool.vehicles.loc[veh, "depart_s"].tolist(),
            "routes": [[rt.loc[(v, a), "aristas"] for a in range(3)] for v in veh],
            "freeflow_s": [[float(rt.loc[(v, a), "duracion_s"]) for a in range(3)] for v in veh],
            "qubo": best["assignment"],
            "qpu": best_qpu(inst.n) if t0 == T0S[0] and inst.n <= 100 else None,
        }
    return data


def prepare(workers: int) -> None:
    data = {}
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for d in ex.map(_window, T0S):
            data |= d
    write_json(VAL / "grupos.json", data)
    print(f"{len(data)} grupos; todas las Q_cost reproducidas desde la demanda calibrada")


def _background(seed: int, scale: float) -> Path:
    """Demanda calibrada adelgazada, sin ningún vehículo de los grupos."""
    groups = json.loads((VAL / "grupos.json").read_text())
    banned = {i for g in groups.values() for i in g["ids"]}
    vehicles = list(ET.parse(S / "calibrada.rou.xml").getroot().iter("vehicle"))
    keep = np.random.default_rng(seed_for({"what": "fondo", "seed": seed})).random(len(vehicles))
    path = _dir(seed, scale) / "fondo.rou.xml"
    with open(path, "w") as f:
        f.write("<routes>\n")
        for v, u in zip(vehicles, keep, strict=True):
            if u < scale and v.get("id") not in banned:
                f.write(ET.tostring(v, encoding="unicode"))
        f.write("</routes>\n")
    return path


def _dir(seed: int, scale: float) -> Path:
    d = VAL / f"s{scale:g}" / f"seed{seed:02d}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _sumo(args: list[str], seed: int) -> str:
    add = f"{S / 'vtype_urbano.add.xml'},{S / 'semaforos_webster.add.xml'}"
    cmd = ["sumo", "-n", str(S / "zonaA.net.xml.gz"), "--seed", str(seed), *COMMON]
    if "-a" in args:
        i = args.index("-a")
        add += "," + args[i + 1]
        args = args[:i] + args[i + 2 :]
    r = subprocess.run([*cmd, "-a", add, *args], capture_output=True, text=True, check=False)
    if r.returncode:
        raise RuntimeError(r.stderr[-2000:])
    return r.stdout


def warm(seed: int, scale: float) -> None:
    d = _dir(seed, scale)
    if (d / "listo").exists():
        return
    bg = _background(seed, scale)
    add = d / "aristas.add.xml"
    items = [
        f'<edgeData id="w{t}" begin="{t - 600}" end="{t}" file="aristas_{t}.xml"/>' for t in T0S
    ]
    add.write_text(f"<additional>{''.join(items)}</additional>")
    times = [t - LEAD for t in sorted(T0S)]
    args = ["-r", str(bg), "-a", str(add), "-b", "0", "-e", str(max(T0S) + 1)]
    args += ["--save-state.times", ",".join(map(str, times)), "--save-state.rng"]
    args += ["--save-state.files", ",".join(str(d / f"estado_{t}.xml.gz") for t in times)]
    _sumo(args, seed)
    (d / "listo").touch()


# --- variantes -----------------------------------------------------------------------------------
def assignment(group: dict, arm: str, seed: int, scale: float) -> np.ndarray | None:
    n = group["n"]
    if arm == "egoista":
        return np.zeros(n, dtype=int)
    if arm == "qubo":
        return np.array(group["qubo"])
    if arm == "qpu":
        a = np.array(group["qpu"]["assignment"]) if group["qpu"] else None
        return None if a is None or (a == np.array(group["qubo"])).all() else a
    if arm == "azar":
        return np.random.default_rng(
            seed_for({"what": "azar", "n": n, "t0": group["t0"], "s": seed})
        ).integers(0, 3, n)
    if arm == "evita_cruce":  # a posteriori: sin optimizar, solo esquiva la calle más atascada
        clear = [[HOT_EDGE not in r.split() for r in rs] for rs in group["routes"]]
        return np.array([c.index(True) if any(c) else 0 for c in clear])
    times = {}  # navegador: tiempo por arista del calentamiento; sin datos, flujo libre
    for e in ET.parse(_dir(seed, scale) / f"aristas_{group['t0']}.xml").getroot().iter("edge"):
        if e.get("traveltime"):
            times[e.get("id")] = float(e.get("traveltime"))
    free = _free_times()
    cost = [[sum(times.get(e, free[e]) for e in r.split()) for r in rs] for rs in group["routes"]]
    return np.argmin(cost, axis=1)


def _free_times() -> dict[str, float]:
    if not hasattr(_free_times, "cache"):
        with gzip.open(S / "zonaA.net.xml.gz") as f:
            _free_times.cache = {
                e.get("id"): float(e[0].get("length")) / float(e[0].get("speed"))
                for _, e in ET.iterparse(f)
                if e.tag == "edge" and e.get("function") != "internal" and len(e)
            }
    return _free_times.cache


def result_path(name: str, arm: str, seed: int, scale: float) -> Path:
    return VAL / f"s{scale:g}" / "res" / f"{name}__{arm}__{seed:02d}.json"


def write_group(path: Path, group: dict, a: np.ndarray) -> None:
    """Los N vehículos del grupo, cada uno por la ruta que le toca en ``a``."""
    with open(path, "w") as f:
        f.write("<routes>\n")
        f.writelines(
            f'<vehicle id="G{i}" depart="{group["depart"][i]}" departLane="best" departSpeed="max">'
            f'<route edges="{group["routes"][i][a[i]]}"/></vehicle>\n'
            for i in np.argsort(group["depart"], kind="stable")
        )
        f.write("</routes>\n")


def simulate(name: str, arm: str, seed: int, scale: float) -> None:
    out = result_path(name, arm, seed, scale)
    if out.exists():
        return
    g = json.loads((VAL / "grupos.json").read_text())[name]
    a = assignment(g, arm, seed, scale)
    if a is None:
        return
    d, t0 = _dir(seed, scale), g["t0"]
    rou, trips = d / f"{name}_{arm}.rou.xml", d / f"{name}_{arm}.trips.xml"
    write_group(rou, g, a)
    args = [
        "-r",
        f"{d / 'fondo.rou.xml'},{rou}",
        "--load-state",
        str(d / f"estado_{t0 - LEAD}.xml.gz"),
    ]
    args += ["-b", str(t0 - LEAD), "-e", str(t0 + HORIZON), "--tripinfo-output", str(trips)]
    args += ["--tripinfo-output.write-unfinished", "--tripinfo-output.write-undeparted"]
    log = _sumo([*args, "--duration-log.statistics"], seed)
    grp, bg, bg_open, done, seen = np.full(g["n"], np.nan), [], 0, 0, 0
    for t in ET.parse(trips).getroot().iter("tripinfo"):
        dep, arr = float(t.get("depart")), float(t.get("arrival"))
        dur = float(t.get("duration"))
        total = max(dur, 0.0) + float(t.get("departDelay"))
        if t.get("id").startswith("G"):
            i = int(t.get("id")[1:])
            grp[i], seen = total, seen + 1
            done += arr >= 0
        elif t0 <= dep < min(t0 + 900, 5400):  # fondo que convive con el grupo
            bg.append(total)
            bg_open += arr < 0
    assert seen == g["n"], (name, arm, seed, seen)
    write_json(
        out,
        {
            "instance": name,
            "n": g["n"],
            "arm": arm,
            "seed": seed,
            "scale": scale,
            "mean_travel_s": float(grp.mean()),
            "freeflow_s": float(np.mean([g["freeflow_s"][i][a[i]] for i in range(g["n"])])),
            "moved": int((a > 0).sum()),
            "unfinished": int(g["n"] - done),
            "bg_n": len(bg),
            "bg_mean_travel_s": float(np.mean(bg)),
            "bg_unfinished": bg_open,
            "teleports": int(re.search(r"Teleports: (\d+)", log).group(1)),
            "cost": Instance.load_named(name).cost(a),
            "travel_s": np.round(grp, 1).tolist(),
        },
    )
    rou.unlink()
    trips.unlink()


# --- análisis ------------------------------------------------------------------------------------
def perm_p(d: np.ndarray) -> float:
    """p bilateral exacta: todos los cambios de signo de las diferencias por semilla."""
    n = len(d)
    signs = 1 - 2 * ((np.arange(2**n)[:, None] >> np.arange(n)) & 1)
    return float((np.abs(signs @ d) >= abs(d.sum()) - 1e-9).mean())


def boot_ci(d: np.ndarray) -> tuple[float, float]:
    rng = np.random.default_rng(20261223)
    m = rng.choice(d, (10_000, len(d))).mean(axis=1)
    return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def contrast(by: dict, name: str, arm: str, ref: str) -> dict | None:
    """``arm`` − ``ref`` en tiempo medio de viaje, emparejado por semilla (negativo = ``arm`` mejor)."""
    seeds = sorted(s for (n, a, s) in by if n == name and a == arm and (name, ref, s) in by)
    if not seeds:
        return None
    a, e = ([by[(name, x, s)] for s in seeds] for x in (arm, ref))

    def diff(key):
        return np.array([x[key] - y[key] for x, y in zip(a, e, strict=True)])

    d, bg = diff("mean_travel_s"), diff("bg_mean_travel_s")
    lo, hi = boot_ci(d)
    base = float(np.mean([y["mean_travel_s"] for y in e]))
    return {
        "instance": name,
        "n": a[0]["n"],
        "arm": arm,
        "ref": ref,
        "seeds": len(seeds),
        "ref_s": base,
        "arm_s": float(np.mean([x["mean_travel_s"] for x in a])),
        "diff_s": float(d.mean()),
        "ci_lo": lo,
        "ci_hi": hi,
        "diff_pct": 100 * float(d.mean()) / base,
        "p": perm_p(d),
        "seeds_better": int((d < 0).sum()),
        "sd_diff_s": float(d.std(ddof=1)),
        "diff_freeflow_s": float(diff("freeflow_s").mean()),
        "bg_diff_s": float(bg.mean()),
        "bg_p": perm_p(bg),
        "unfinished_arm": sum(x["unfinished"] for x in a),
        "unfinished_ref": sum(y["unfinished"] for y in e),
    }


def _write(path: Path, rows: list[dict]) -> None:
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


PAIRS = [(a, "egoista") for a in ARMS[1:]] + [("qubo", x) for x in ("azar", "navegador", "qpu")]
PAIRS += [("evita_cruce", "egoista"), ("qubo", "evita_cruce")]


def collect(scale: float) -> None:
    rows = [json.loads(p.read_text()) for p in sorted((VAL / f"s{scale:g}" / "res").glob("*.json"))]
    rows.sort(key=lambda r: (r["n"], r["instance"], r["arm"], r["seed"]))
    for r in rows:
        del r["travel_s"]
    OUT.mkdir(parents=True, exist_ok=True)
    _write(OUT / f"runs_s{scale:g}.csv", rows)
    by = {(r["instance"], r["arm"], r["seed"]): r for r in rows}
    names = list(dict.fromkeys(r["instance"] for r in rows))
    out = [c for n in names for a, e in PAIRS if (c := contrast(by, n, a, e))]
    _write(OUT / f"summary_s{scale:g}.csv", out)
    for r in out:
        if "_w" not in r["instance"]:
            print(
                f"N={r['n']:<5}{r['arm']:>9} − {r['ref']:<10}{r['arm_s']:6.0f} vs {r['ref_s']:6.0f} s "
                f"({r['diff_s']:+6.1f} [{r['ci_lo']:+.1f}, {r['ci_hi']:+.1f}] {r['diff_pct']:+.1f} %) "
                f"p={r['p']:.4f} {r['seeds_better']}/{r['seeds']} | libre {r['diff_freeflow_s']:+.0f} "
                f"| fondo {r['bg_diff_s']:+.1f} p={r['bg_p']:.2f} "
                f"| sin acabar {r['unfinished_arm']}/{r['unfinished_ref']}"
            )
    for a, e in PAIRS:  # instancias pequeñas: la unidad es la instancia
        d = np.array(
            [r["diff_s"] for r in out if "_w" in r["instance"] and (r["arm"], r["ref"]) == (a, e)]
        )
        if len(d):
            lo, hi = boot_ci(d)
            print(
                f"ext ({len(d)} instancias) {a} − {e}: {d.mean():+.1f} s [{lo:+.1f}, {hi:+.1f}] "
                f"mediana {np.median(d):+.1f} p={perm_p(d):.4f} mejor en {(d < 0).sum()}"
            )


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("steps", nargs="+", choices=["prepare", "warm", "run", "collect"])
    ap.add_argument("--scale", type=float, default=SCALE)
    ap.add_argument("--group", choices=["main", "ext"], default="main")
    ap.add_argument("--seeds", type=int, nargs="+")
    ap.add_argument("--sizes", type=int, nargs="+", default=list(SIZES))
    ap.add_argument("--arms", nargs="+", default=list(ARMS))
    ap.add_argument("--workers", type=int, default=5)
    a = ap.parse_args()
    if "prepare" in a.steps:
        prepare(a.workers)
    seeds = a.seeds or (SEEDS if a.group == "main" else EXT_SEEDS)
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        if "warm" in a.steps:
            list(ex.map(warm, seeds, [a.scale] * len(seeds)))
        if "run" in a.steps:
            if a.group == "main":
                names = [f"madrid_n{n}_k3" for n in a.sizes]
            else:
                names = [f"madrid_n{n}_k3_w{t:04d}" for t in T0S[1:] for n in (6, 8)]
            jobs = [(n, m, s) for s in seeds for n in names for m in a.arms]
            for f in [ex.submit(simulate, *j, a.scale) for j in jobs]:
                f.result()
    if "collect" in a.steps:
        collect(a.scale)


if __name__ == "__main__":
    main()
