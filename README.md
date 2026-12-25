# quantum-traffic

Optimización del flujo de tráfico (Traffic Flow Optimization) formulada como QUBO y resuelta con
solvers clásicos y *quantum annealing* (D-Wave), sobre datos realistas de Madrid.

**Demo interactiva: <https://quantum.davidarevalo.com/traffic/>**

Proyecto de [David Arévalo](https://github.com/davidarev), con la colaboración de Miguel Moscardó Marichalar
([LinkedIn](https://www.linkedin.com/in/miguel-moscardo-marichalar/) · [GitHub](https://github.com/miguelmoscardom)).

Basado en: R. Rusnáková, M. Chovanec y J. Gazda, *Quantum Annealing for Realistic Traffic Flow
Optimization: Clustering and Data-Driven QUBO*, [arXiv:2510.06053](https://arxiv.org/abs/2510.06053).

## Resultados

1. **La QPU no gana a los métodos clásicos en ningún tamaño.** Encuentra el óptimo con facilidad en N = 6, pocas veces en
   N = 10 y en 1 de 42.000 lecturas en N = 20. Una heurística específica (voraz + búsqueda local iterada) da el
   óptimo probado en milisegundos en N = 20 y 50.
2. **El cuello de botella es, probablemente, la penalización.** Obligar a que cada coche tenga una sola ruta ocupa casi todo el
   rango del hardware. Los métodos que tratan la regla de forma nativa no pagan ese precio.
3. **Un ajuste que parecía bueno no se generaliza.** Subir λ un 25–50 % sobre el valor crítico mejoraba los aciertos en
   la primera instancia, y al repetirlo horas después volvió a hacerlo. En 20 instancias nuevas, con el criterio
   fijado antes de medir, no se confirma.
4. **Repartir los coches sí ahorra tiempo en el simulador, si son muchos.** En SUMO, el reparto óptimo de la QUBO
   baja el tiempo medio de viaje un 23–33 % con grupos de 50 a 500 coches, en una única familia de grupos anidados. El
   60–77 % de esa ganancia se logra con solo esquivar un cruce; la optimización añade un 8–11 %. Con 6–8 coches no hay
   efecto detectable, y con la red saturada gana un navegador sencillo que mira el tráfico. Las rutas las calcula un
   solver clásico.

| informe | contenido |
|---|---|
| [C1](results/qpu/C1_REPORT.md) | campaña inicial en Advantage2: N = 6 … 100, 28.000 lecturas |
| [C3](results/qpu/C3_REPORT.md) | ajuste de λ en una instancia, 72.000 lecturas |
| [Campaña ampliada](results/qpu/AMPLIADA_REPORT.md) | instancias nuevas, tiempo de anneal, fuerza de cadena y repetición de C3 |
| [Validación en SUMO](results/sumo/REPORT.md) | tiempos de viaje simulados, 900 simulaciones |
| `results/bench/` | banco clásico: igual tiempo de reloj, intervalos con 5 semillas, óptimos probados |

Los criterios se escribieron antes de medir (`results/qpu/*PLAN.md`, `results/sumo/PLAN.md`). Los planes con esos
criterios se publican junto con los resultados; el repo no conserva el historial, así que sus fechas no se pueden
comprobar aquí. El solver híbrido (CQM) solo está formulado y validado en local. 

La explicación del proyecto, sin tecnicismos, está en [MEMORY.md](MEMORY.md).

## Cómo funciona

El orden del trabajo, desde los datos de tráfico hasta las conclusiones:

![Proceso en doce pasos: del tráfico real a un problema, su resolución en clásico y en cuántico, y la comprobación](docs/proceso.png)

Las piezas y lo que pasa de una a otra:

![Arquitectura: datos abiertos, simulación y QUBO en local, procesador cuántico de D-Wave y demo web estática](docs/arquitectura.png)

## Uso

```bash
uv sync --all-groups
uv run pytest
```

Extras: `bench` (solvers clásicos y análisis), `qpu` (D-Wave) y `sim` (SUMO). Los análisis se reproducen sin conexión a
partir de las lecturas guardadas, por ejemplo:

```bash
uv run --extra bench python scripts/17_analisis_ampliada.py --stages D
```

La demo web es estática y no llama a D-Wave. Para verla en local:

```bash
python3 -m http.server 8765 --bind 127.0.0.1 --directory web    # http://127.0.0.1:8765/
```

## Estructura

```text
.
├── src/quantum_traffic/   el paquete Python (la lógica reutilizable)
├── scripts/               el proceso completo, numerado en orden
├── tests/                 pruebas automáticas
├── data/instances/        los problemas QUBO de Madrid
├── results/               todo lo medido y sus informes
├── web/                   la demo interactiva
├── docs/                  diagramas del proceso y de la arquitectura
├── README.md              este documento
├── MEMORY.md              el proyecto explicado para cualquiera
├── LICENSE                licencia MIT
├── pyproject.toml         dependencias y configuración del proyecto
├── uv.lock                versiones exactas de las dependencias
├── .pre-commit-config.yaml   comprobaciones antes de cada commit (secretos, formato, ficheros grandes)
└── .gitignore             lo que no se sube
```

### `src/quantum_traffic/`: el paquete

| fichero | qué hace |
|---|---|
| `qubo.py` | construye la QUBO: coste de cada ruta, de las interacciones entre coches y la penalización λ |
| `instances.py` | pasa de la demanda de tráfico a una instancia: vehículos, rutas alternativas, trayectorias y conflictos |
| `madrid.py` | lee los ficheros de datos abiertos del Ayuntamiento |
| `matching.py` | asocia cada sensor de tráfico con su calle en la red simulada |
| `sumo_env.py` | localiza la instalación del simulador SUMO |
| `bench/problem.py` | carga las instancias y define las variantes de la penalización |
| `bench/classical.py` | métodos clásicos: egoísta, voraz, búsqueda local, *simulated annealing* y Tabu |
| `bench/exact.py` | óptimos y cotas, por enumeración y con CP-SAT |
| `bench/budget.py` | comparación de métodos a igual tiempo de reloj |
| `bench/ising.py` | paso a Ising, reescalado al rango del hardware y modelo de ruido |
| `bench/qpu.py` | prepara la QPU sin gastar tiempo: propiedades, *embeddings* y estimación |
| `bench/qpu_run.py` | ejecuta las campañas, en la QPU real o en un sustituto local |
| `bench/cqm.py` | formulación para el solver híbrido (solo local, nunca enviada) |
| `bench/runs.py`, `cache.py`, `metrics.py` | ejecutan, guardan sin recalcular y miden cada experimento |

### `scripts/`: el proceso, en orden

| scripts | paso |
|---|---|
| `01`–`02` | elegir la zona de Madrid y un día laborable típico |
| `03`–`06` | crear la red con OpenStreetMap, situar los sensores y calibrar la demanda en SUMO |
| `07` | generar las instancias QUBO |
| `08` | banco de pruebas clásico en CPU |
| `09`–`10` | preparar y lanzar la campaña inicial en la QPU |
| `11`–`12` | comparar a igual tiempo de reloj y con varias semillas |
| `13`–`14` | analizar la campaña inicial (C1) y el ajuste de λ (C3) |
| `15`–`17` | campaña ampliada (etapas D–G): instancias nuevas, ejecución y análisis |
| `18`, `21` | ¿sirven las lecturas de la QPU como punto de partida? Postproceso con controles |
| `19` | prueba de descomposición en bloques, en CPU |
| `20` | validar en SUMO si las rutas elegidas reducen el tiempo de viaje |
| `22` | generar los datos de la web |
| `23` | análisis exploratorio de la campaña ampliada |

### `data/instances/`: los problemas

Cada instancia son dos ficheros: un `.npz` con la matriz de costes y los identificadores de los vehículos, y un `.json`
con sus datos (tamaño, rutas por coche, λ, franja horaria y coste del reparto egoísta). Las hay de 6, 10, 20, 50, 100,
200, 500 y 1000 vehículos, con 3 rutas por coche. En `ext/` hay 20 más, de 6 y 8 vehículos, para la campaña ampliada.

Derivan de la red de [OpenStreetMap](https://www.openstreetmap.org/copyright) (© sus colaboradores, licencia ODbL) y
del [Portal de datos abiertos del Ayuntamiento de Madrid](https://datos.madrid.es).

### `results/`: lo medido

| carpeta | contenido |
|---|---|
| `bench/` | una carpeta por instancia con cada ejecución clásica; `equal_time/`, `seeds/` y los resúmenes en CSV |
| `qpu/` | planes, informes, resúmenes, propiedades del procesador y registro de uso (`usage_log.jsonl`) |
| `qpu/runs/` | las lecturas originales de la QPU, un fichero por lote (`.json` o `.json.gz`) |
| `embeddings/` | cómo se coloca cada instancia en los qubits del procesador |
| `lambda/` | cotas y valores críticos de la penalización |
| `ext/` | óptimos y referencias de las instancias adicionales |
| `rescale/` | efecto del rango del hardware y del ruido (modelo, sin QPU) |
| `sumo/` | plan, informe y tiempos de viaje simulados |

### `web/`: la demo

Página estática en español: `index.html`, `style.css`, la lógica en `js/`, los resultados precalculados en `data/` y
las tipografías, con sus licencias, en `fonts/`.

### `tests/`: las pruebas

`test_qubo.py` comprueba que se siguen reproduciendo los resultados del experimento original, con los datos sintéticos
de `fixtures/` (6 vehículos × 3 rutas). El resto cubre las instancias, el emparejamiento de sensores, los solvers y el
motor de la QPU, sin conectarse a D-Wave.

### Lo que no está en el repo

| no incluido | cómo obtenerlo |
|---|---|
| `data/raw/`: datos brutos del Ayuntamiento | descargarlos de datos.madrid.es |
| `data/osm/` y `data/sumo/`: mapa, red y simulaciones | se generan con los scripts `03`–`06` y `20`; OpenStreetMap cambia, así que la red puede variar algo |
| `results/qpu/sim/`: caché del sustituto de la QPU | `scripts/10_campana_qpu.py --predict` (unos 25 min) |

## Credenciales

El token de D-Wave **nunca** se guarda en el repo: usar `dwave config create` (fichero fuera del
proyecto) o la variable de entorno `DWAVE_API_TOKEN`.
