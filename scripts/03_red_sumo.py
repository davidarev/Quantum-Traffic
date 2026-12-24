"""Descarga OSM de la zona A (con margen) y la convierte en red de SUMO.

Datos © colaboradores de OpenStreetMap, licencia ODbL.
Salidas (ignoradas por git): data/osm/zonaA.osm, data/sumo/zonaA.net.xml.gz
"""

import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OSM = ROOT / "data" / "osm" / "zonaA.osm"
NET = ROOT / "data" / "sumo" / "zonaA.net.xml.gz"

# Zona A (40.415–40.445, −3.705 a −3.665) + margen de 0.003° (~300 m) para no cortar rutas en el borde.
BBOX = (40.412, -3.708, 40.448, -3.662)
QUERY = (
    "[out:xml][timeout:120];"
    f'(way["highway"]{BBOX};relation["type"="restriction"]{BBOX};);'
    "(._;>;);out body;"
).replace(" ", "")
ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]


def download() -> None:
    OSM.parent.mkdir(parents=True, exist_ok=True)
    data = urllib.parse.urlencode({"data": QUERY}).encode()
    for ep in ENDPOINTS:
        try:
            req = urllib.request.Request(
                ep, data=data, headers={"User-Agent": "quantum-traffic/0.1"}
            )
            body = urllib.request.urlopen(req, timeout=180).read()
        except Exception as e:  # noqa: BLE001
            print(f"{ep}: {e}")
            continue
        if b"<osm" in body[:300] and b"<way" in body:
            OSM.write_bytes(body)
            print(f"OSM descargado de {ep}: {len(body) / 1e6:.1f} MB")
            return
        print(f"{ep}: respuesta no válida")
    sys.exit("No se pudo descargar OSM de ningún servidor Overpass")


def convert() -> None:
    NET.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "netconvert",
        "--osm-files",
        str(OSM),
        "--output-file",
        str(NET),
        "--keep-edges.by-vclass",
        "passenger",  # solo lo que puede usar un coche
        "--remove-edges.isolated",
        "--geometry.remove",
        "--roundabouts.guess",
        "--ramps.guess",
        "--junctions.join",
        "--tls.guess-signals",
        "--tls.discard-simple",
        "--tls.join",
        "--output.street-names",  # necesario para emparejar puntos de medida por nombre de calle
        "--output.original-names",
        "--no-warnings",
    ]
    subprocess.run(cmd, check=True)
    print(f"Red escrita en {NET.relative_to(ROOT)}")


if __name__ == "__main__":
    if not OSM.exists():
        download()
    convert()
