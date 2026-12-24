"""Elige un día laborable típico: por día, intensidad total y calidad de datos en la zona A."""

from pathlib import Path

import pandas as pd

from quantum_traffic.madrid import read_locations

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
LOC = RAW / "ubicacion-puntos-medida-trafico" / "202468-305-intensidad-trafico.xlsx"
CSV = RAW / "historico-2026" / "10-2026.csv"
ZONA = (40.415, 40.445, -3.705, -3.665)  # A: Salamanca-Chamberí-Retiro

loc = read_locations(LOC)
la0, la1, lo0, lo1 = ZONA
ids = set(loc[loc.latitud.between(la0, la1) & loc.longitud.between(lo0, lo1)]["id"])
print(f"{len(ids)} puntos en la zona\n")

partes = []
for ch in pd.read_csv(
    CSV,
    sep=";",
    usecols=["id", "fecha", "intensidad", "error"],
    chunksize=2_000_000,
    dtype={"id": "int64", "fecha": "string", "intensidad": "string", "error": "string"},
):
    ch = ch[ch["id"].isin(ids)].copy()
    ch["intensidad"] = pd.to_numeric(ch["intensidad"], errors="coerce")
    partes.append(ch)
df = pd.concat(partes, ignore_index=True)
df["dia"] = df["fecha"].str[:10]
df["ok"] = (df["error"] == "N") & (df["intensidad"] >= 0)

res = (
    df.groupby("dia")
    .agg(
        lecturas=("ok", "size"),
        validas=("ok", "mean"),
        total=("intensidad", lambda s: s[s >= 0].sum()),
    )
    .reset_index()
)
res["dow"] = pd.to_datetime(res["dia"]).dt.day_name().str[:3]
res["veh_h_medio_por_punto"] = res["total"] / (len(ids) * 96)
print(
    res.to_string(
        index=False,
        formatters={
            "validas": "{:.3f}".format,
            "total": "{:,.0f}".format,
            "veh_h_medio_por_punto": "{:.1f}".format,
        },
    )
)
lab = res[res["dow"].isin(["Tue", "Wed", "Thu"])]
print("\nMediana laborables Mar-Jue (total):", f"{lab['total'].median():,.0f}")
df.to_csv(RAW / "_cache_oct2026_zonaA.csv.gz", index=False)  # data/raw/ está ignorado por git
