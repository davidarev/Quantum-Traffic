"""Compara zonas candidatas de Madrid por densidad de puntos de medida de tráfico."""

from pathlib import Path

from quantum_traffic.madrid import read_locations

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"
LOC = RAW / "ubicacion-puntos-medida-trafico" / "202468-305-intensidad-trafico.xlsx"  # octubre 2026

# (lat_min, lat_max, lon_min, lon_max)
ZONAS = {
    "A Salamanca-Chamberí-Retiro": (40.415, 40.445, -3.705, -3.665),
    "B Centro-Atocha": (40.400, 40.430, -3.715, -3.675),
    "C Moncloa-Chamberí oeste": (40.425, 40.455, -3.730, -3.690),
    "D Chamartín-Tetuán": (40.445, 40.475, -3.705, -3.665),
    "E Castellana (Colón-Nuevos Min.)": (40.420, 40.460, -3.700, -3.675),
}

df = read_locations(LOC)
print(f"{len(df)} puntos en total; tipos: {df['tipo_elem'].value_counts().to_dict()}\n")
for nombre, (la0, la1, lo0, lo1) in ZONAS.items():
    z = df[df.latitud.between(la0, la1) & df.longitud.between(lo0, lo1)]
    km2 = (la1 - la0) * 111.0 * (lo1 - lo0) * 111.0 * 0.7585  # cos(40.4°)
    print(
        f"{nombre:34} {len(z):4d} puntos  {len(z) / km2:5.1f}/km²  {z['tipo_elem'].value_counts().to_dict()}"
    )
