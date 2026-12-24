"""Calibra la demanda de la zona A contra los recuentos reales y valida con simulación microscópica.

Pasos (se pueden pedir sueltos: `python scripts/06_calibrar.py candidates sample tls simulate geh`):
  candidates  randomTrips: rutas candidatas ponderadas por carriles y velocidad (tráfico de paso, viajes ≥ 800 m).
  sample      routeSampler: elige rutas candidatas para reproducir los recuentos reales por arista e intervalo.
  tls         Webster (tlsCycleAdaptation): ciclo y reparto de verde de cada semáforo según la demanda.
  simulate    SUMO microscópico con conductor urbano, a una fracción de la demanda (`--scale`).
  geh         Ajuste 08:00–09:00 entre lo simulado y lo medido (escalado): ratio de flujo, R², GEH.

Resultado documentado en MEMORY.md: la red generada desde OSM sostiene ≈ 20–25 % del volumen medido en hora punta
sin colapsar, reproduciendo el reparto espacial (R² ≈ 0,86). Por eso la escala es un parámetro explícito.

Salidas en data/sumo/ (ignorado por git). Semilla fija.
"""

import argparse
import math
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from quantum_traffic.sumo_env import sumo_home, tool

ROOT = Path(__file__).resolve().parent.parent
S = ROOT / "data" / "sumo"
NET = S / "zonaA.net.xml.gz"
COUNTS = S / "recuentos_zonaA.edgedata.xml"
CAND = S / "candidatas.rou.xml"
CALIB = S / "calibrada.rou.xml"
VTYPE = S / "vtype_urbano.add.xml"
WEBSTER = S / "semaforos_webster.add.xml"
SEED = "42"
FIN = 5400  # 07:30–09:00; 07:30–08:00 es calentamiento
VENTANA = (1800, 5400)  # 08:00–09:00

VTYPE_XML = """<additional>
    <!-- Conductor urbano: menos aleatoriedad (sigma), huecos de parada menores, sin tendencia a ir a la derecha
         (en ciudad se usan todos los carriles) y cambios de carril más asertivos en manzanas cortas. -->
    <vType id="DEFAULT_VEHTYPE" vClass="passenger" sigma="0.2" tau="1.0" minGap="2.0" speedDev="0.1"
           lcAssertive="1.5" lcKeepRight="0" lcSpeedGain="0.5"/>
</additional>
"""


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    print("$", Path(cmd[0]).name, Path(cmd[1]).name if len(cmd) > 1 else "", "…")
    return subprocess.run(cmd, check=True, **kw)


def py(script: str, *args: str) -> None:
    run([sys.executable, str(tool(script)), *args])


def candidates() -> None:
    py(
        "randomTrips.py",
        "-n",
        str(NET),
        "-r",
        str(CAND),
        "-o",
        str(S / "candidatas.trips.xml"),
        "-b",
        "0",
        "-e",
        str(FIN),
        "-p",
        "0.1",
        # Orígenes/destinos ponderados por carriles y velocidad (menos viajes que nacen en callejones),
        # más tráfico de paso y viajes de ≥ 800 m: rutas más parecidas a las que cruzan la zona.
        "--fringe-factor",
        "10",
        "--min-distance",
        "800",
        "--lanes",
        "--speed-exponent",
        "2",
        "--vehicle-class",
        "passenger",
        "--remove-loops",
        "--validate",
        "--seed",
        SEED,
    )


def sample() -> None:
    py(
        "routeSampler.py",
        "-r",
        str(CAND),
        "--edgedata-files",
        str(COUNTS),
        "--edgedata-attribute",
        "entered",
        "-o",
        str(CALIB),
        "--seed",
        SEED,
        # Prefiere rutas que pasan por varios puntos de medida: menos vehículos para los mismos recuentos.
        "--minimize-vehicles",
        "0.5",
        "--mismatch-output",
        str(S / "mismatch.xml"),
        "--attributes",
        'departLane="best" departSpeed="max"',
    )


def tls() -> None:
    py(
        "tlsCycleAdaptation.py",
        "-n",
        str(NET),
        "-r",
        str(CALIB),
        "-b",
        str(VENTANA[0]),
        "--min-cycle",
        "60",
        "--max-cycle",
        "120",
        "-u",
        "-o",
        str(WEBSTER),
    )


def simulate(scale: float) -> Path:
    VTYPE.write_text(VTYPE_XML)
    edges = S / f"sim_edges_s{scale}.xml"
    add = S / f"medicion_s{scale}.add.xml"
    add.write_text(
        f'<additional><edgeData id="sim" freq="900" file="{edges.name}"/></additional>\n'
    )
    r = run(
        [
            "sumo",
            "-n",
            str(NET),
            "-r",
            str(CALIB),
            "-a",
            f"{VTYPE},{WEBSTER},{add}",
            "-b",
            "0",
            "-e",
            str(FIN),
            "--scale",
            str(scale),
            "--seed",
            SEED,
            "--no-step-log",
            "--ignore-route-errors",
            "--time-to-teleport",
            "300",
            "--time-to-impatience",
            "30",
            "--ignore-junction-blocker",
            "20",
            "--duration-log.statistics",
        ],
        capture_output=True,
        text=True,
    )
    (S / f"sim_stats_s{scale}.txt").write_text(r.stdout)
    return edges


def read_counts(path: Path, begin: float, end: float) -> dict[str, float]:
    tot: dict[str, float] = {}
    for iv in ET.parse(path).getroot().iter("interval"):
        if float(iv.get("begin")) >= begin and float(iv.get("end")) <= end:
            for e in iv.iter("edge"):
                tot[e.get("id")] = tot.get(e.get("id"), 0.0) + float(e.get("entered", 0))
    return tot


def geh_report(scale: float) -> dict[str, float]:
    med = read_counts(COUNTS, *VENTANA)
    sim = read_counts(S / f"sim_edges_s{scale}.xml", *VENTANA)
    m = [scale * med[e] for e in med]
    s = [sim.get(e, 0.0) for e in med]
    mm, ss = sum(m) / len(m), sum(s) / len(s)
    cov = sum((a - mm) * (c - ss) for a, c in zip(m, s, strict=True))
    r2 = cov**2 / (sum((a - mm) ** 2 for a in m) * sum((c - ss) ** 2 for c in s))
    geh = [
        math.sqrt(2 * (a - c) ** 2 / (a + c)) if a + c > 0 else 0.0
        for a, c in zip(m, s, strict=True)
    ]
    stats = (S / f"sim_stats_s{scale}.txt").read_text()
    g = lambda k: float(re.search(k + r":\s*([\d.]+)", stats).group(1))
    out = {
        "scale": scale,
        "ratio": sum(s) / sum(m),
        "r2": r2,
        "geh5": sum(x < 5 for x in geh) / len(geh),
        "insertados": g("Inserted"),
        "teleports": g("Teleports"),
        "velocidad_ms": g(" Speed"),
    }
    print(
        f"escala {scale}: flujo sim/(escala·medido) = {out['ratio']:.2f} | R² = {r2:.2f} | "
        f"GEH<5 = {out['geh5']:.1%} | insertados {out['insertados']:.0f}, teleports {out['teleports']:.0f} "
        f"({out['teleports'] / out['insertados']:.1%}), {out['velocidad_ms'] * 3.6:.0f} km/h"
    )
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("pasos", nargs="*", default=["candidates", "sample", "tls", "simulate", "geh"])
    ap.add_argument("--scale", type=float, nargs="+", default=[0.2])
    a = ap.parse_args()
    sumo_home()
    for paso in a.pasos:
        if paso in ("simulate", "geh"):
            for sc in a.scale:
                simulate(sc) if paso == "simulate" else geh_report(sc)
        else:
            {"candidates": candidates, "sample": sample, "tls": tls}[paso]()
