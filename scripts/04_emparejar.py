"""Empareja los puntos de medida de la zona A con aristas de la red de SUMO.

Salida (ignorada por git): data/sumo/detectores_zonaA.csv
"""

from pathlib import Path

import pandas as pd

from quantum_traffic.madrid import read_locations
from quantum_traffic.matching import match_point, utm_to_net
from quantum_traffic.sumo_env import sumo_home

sumo_home()
import sumolib

ROOT = Path(__file__).resolve().parent.parent
LOC = ROOT / "data/raw/ubicacion-puntos-medida-trafico/202468-305-intensidad-trafico.xlsx"
NET = ROOT / "data/sumo/zonaA.net.xml.gz"
OUT = ROOT / "data/sumo/detectores_zonaA.csv"
ZONA = (40.415, 40.445, -3.705, -3.665)

loc = read_locations(LOC)
la0, la1, lo0, lo1 = ZONA
pts = loc[loc.latitud.between(la0, la1) & loc.longitud.between(lo0, lo1)].reset_index(drop=True)
net = sumolib.net.readNet(str(NET))

rows = []
for r in pts.itertuples():
    m = match_point(net, *utm_to_net(net, r.utm_x, r.utm_y), r.nombre)
    rows.append({"id": r.id, "nombre": r.nombre, "lon": r.longitud, "lat": r.latitud, **m.__dict__})
df = pd.DataFrame(rows)
df.to_csv(OUT, index=False)

print(f"{len(df)} puntos\n", df["confidence"].value_counts().to_string(), "\n")
ok = df[df.confidence.isin(["alta", "media"])]
dup = ok.groupby("edge_id").size()
print(
    f"Aristas distintas con al menos un punto fiable: {dup.size}; con más de uno: {(dup > 1).sum()}"
)
print(
    "\nDistancia (m) de los fiables:", ok.distance_m.describe()[["50%", "max"]].round(1).to_dict()
)
pd.set_option("display.width", 200, "display.max_colwidth", 55)
print("\nMuestra de 'baja' y 'sin':")
print(
    df[df.confidence.isin(["baja", "sin"])][
        ["nombre", "edge_name", "distance_m", "name_score", "dir_cos"]
    ]
    .head(30)
    .to_string(index=False)
)
