"""Recuentos reales por arista (formato edgeData de SUMO) para routeSampler.

Día 2026-10-27, de 07:30 a 09:00 en intervalos de 15 min. t = 0 de la simulación = 07:30.
07:30–08:00 es calentamiento (la red empieza vacía); la validación se hace sobre 08:00–09:00.
Solo puntos con confianza «alta» o «media»; si varios puntos caen en la misma arista, se promedian.

Salida (ignorada por git): data/sumo/recuentos_zonaA.edgedata.xml
"""

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "data/raw/_cache_oct2026_zonaA.csv.gz"  # generado por 02_dia_tipico.py
DET = ROOT / "data/sumo/detectores_zonaA.csv"  # generado por 04_emparejar.py
OUT = ROOT / "data/sumo/recuentos_zonaA.edgedata.xml"

DIA, T0 = "2026-10-27", pd.Timestamp("2026-10-27 07:30")
INTERVALOS = pd.date_range(T0, periods=6, freq="15min")  # 07:30 … 08:45

det = pd.read_csv(DET)
det = det[det.confidence.isin(["alta", "media"])][["id", "edge_id"]]

lec = pd.read_csv(CACHE, usecols=["id", "fecha", "intensidad", "error"], dtype={"error": "string"})
lec["fecha"] = pd.to_datetime(lec["fecha"])
lec = lec[lec.fecha.isin(INTERVALOS) & (lec.error == "N") & (lec.intensidad >= 0)]
lec = lec.merge(det, on="id")
lec["veh_15min"] = lec["intensidad"] / 4.0  # intensidad en veh/h

por_arista = lec.groupby(["fecha", "edge_id"])["veh_15min"].mean().round().astype(int).reset_index()

with OUT.open("w") as f:
    f.write("<data>\n")
    for t, g in por_arista.groupby("fecha"):
        b = int((t - T0).total_seconds())
        f.write(f'  <interval id="{t:%H:%M}" begin="{b}" end="{b + 900}">\n')
        for r in g.itertuples():
            f.write(f'    <edge id="{r.edge_id}" entered="{r.veh_15min}"/>\n')
        f.write("  </interval>\n")
    f.write("</data>\n")

res = por_arista.groupby("fecha").agg(aristas=("edge_id", "size"), vehiculos=("veh_15min", "sum"))
print(res.to_string())
print(
    f"\nPuntos fiables con datos: {lec.id.nunique()} de {len(det)}; escrito {OUT.relative_to(ROOT)}"
)
