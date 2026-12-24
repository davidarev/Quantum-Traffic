# Campaña C1 en la QPU real: resultados

Plan `70b95e2f8d77b0b9`, Advantage2_system1, 2026-12-22 (17:31–17:38 UTC). 28 configuraciones × 10 lotes × 100 lecturas = 28.000 lecturas, anneal de 20 µs, un spin-reversal por lote, sin posproceso clásico (solo voto por mayoría). La lancé yo.

Reproducir el análisis sin conexión: `uv run --extra bench python scripts/13_analisis_c1.py` → `results/qpu/c1_summary.csv`.

## Resumen

1. **La QPU no compite con los métodos clásicos en estas instancias.** Encuentra el óptimo en N = 6 y N = 10; en N = 20 no lo encuentra ninguna de las 6.000 lecturas, y en N = 100 su mejor lectura (ratio 1,80) apenas mejora la mejor de 1.000 asignaciones al azar (1,83).
2. **λ manda.** Bajar λ del valor actual al crítico (N = 6, `utc`) multiplica p_opt por ≈ 9 (0,8 % → 7,6 %) y baja las factibles del 98 % al 27 %.
3. **La factibilidad se hunde con N**: 98 % (N = 6 y 10), 92 % (20), 42 % (50) y 0,7 % (100) con λ actual y `utc`.
4. **La predicción registrada acertó las tendencias y se quedó corta en factibilidad**, sobre todo en N = 50 (predicho 1,7 %, medido 42 %).

## Consumo

- 280 de 280 llamadas, sin errores ni repeticiones. qpu_access_time medido **13,816 s** (estimado 14,14 s; tope 60 s).
- Reloj: 6,5 min (≈ 1,35 s por llamada, con red).
- De cada llamada de N = 6 (46,6 ms), 34,6 ms son programación y 12,0 ms muestreo.

## Resultados

Ratio = coste / mejor conocida (óptimo probado en N ≤ 50), solo lecturas factibles. IC por bootstrap de lotes y lecturas; con 0 aciertos, cota de Wilson. «Al azar» = mejor de 1.000 asignaciones factibles uniformes (mediana de 500 repeticiones). Predicción: sustituto con σ = 0,01 y 1.000 barridos, registrada antes de usar la QPU y sin retocar.

| N | λ | cadena | factibles % [IC95] | p_opt % [IC95] | ratio medio | mejor ratio | mejor de 1000 al azar | cadenas rotas % | predicho: factibles % / p_opt % |
|---|---|---|---|---|---|---|---|---|---|
| 6 | actual | utc | 97,9 [96,7–99,0] | 0,8 [0,1–1,7] | 1,96 | 1,000 | 1,000 | 0,0 | 91,5 / 0,4 |
| 6 | actual | maxj | 99,7 [99,1–100,0] | 1,2 [0,3–2,3] | 1,73 | 1,000 | 1,000 | 0,0 | 100,0 / 0,4 |
| 6 | max-min | utc | 96,7 [94,3–98,6] | 1,7 [0,6–3,0] | 1,74 | 1,000 | 1,000 | 0,0 | 90,2 / 0,4 |
| 6 | max-min | maxj | 98,9 [98,0–99,6] | 3,5 [1,8–5,4] | 1,50 | 1,000 | 1,000 | 0,1 | 99,9 / 1,2 |
| 6 | crítico | utc | 27,3 [23,3–31,1] | 7,6 [4,4–11,5] | 1,13 | 1,000 | 1,000 | 0,0 | 17,5 / 2,4 |
| 6 | crítico | maxj | 48,5 [42,1–54,0] | 6,0 [4,0–8,1] | 1,20 | 1,000 | 1,000 | 6,5 | 30,9 / 4,6 |
| 10 | actual | utc | 97,9 [96,5–99,0] | 0,1 [0,0–0,4] | 1,95 | 1,000 | 1,099 | 0,0 | 91,0 / 0,0 |
| 10 | actual | maxj | 97,6 [96,3–98,7] | 0,0 [0,0–0,4] | 1,71 | 1,006 | 1,103 | 0,1 | 92,3 / 0,0 |
| 10 | max-min | utc | 95,3 [93,4–97,2] | 0,0 [0,0–0,4] | 1,62 | 1,043 | 1,103 | 0,0 | 83,2 / 0,0 |
| 10 | max-min | maxj | 88,0 [83,9–91,3] | 0,3 [0,0–0,9] | 1,41 | 1,000 | 1,103 | 0,6 | 77,7 / 0,0 |
| 10 | crítico | utc | 22,3 [18,2–27,1] | 0,6 [0,0–1,4] | 1,18 | 1,000 | 1,105 | 0,0 | 15,4 / 0,2 |
| 10 | crítico | maxj | 0,0 [0,0–0,4] | 0,0 [0,0–0,4] | — | — | 1,105 | 10,4 | 1,3 / 0,0 |
| 20 | actual | utc | 91,6 [89,8–93,4] | 0,0 [0,0–0,4] | 2,06 | 1,249 | 1,380 | 0,0 | 68,4 / 0,0 |
| 20 | actual | maxj | 91,9 [89,1–94,4] | 0,0 [0,0–0,4] | 1,79 | 1,132 | 1,380 | 0,2 | 78,7 / 0,0 |
| 20 | max-min | utc | 90,0 [87,4–92,3] | 0,0 [0,0–0,4] | 1,69 | 1,123 | 1,377 | 0,0 | 66,8 / 0,0 |
| 20 | max-min | maxj | 88,1 [85,5–90,6] | 0,0 [0,0–0,4] | 1,42 | 1,077 | 1,366 | 0,2 | 71,1 / 0,0 |
| 20 | crítico | utc | 16,6 [12,9–20,6] | 0,0 [0,0–0,4] | 1,23 | 1,027 | 1,376 | 0,0 | 7,4 / 0,0 |
| 20 | crítico | maxj | 10,3 [7,6–13,2] | 0,0 [0,0–0,4] | 1,21 | 1,044 | 1,376 | 3,2 | 6,7 / 0,0 |
| 50 | actual | utc | 42,3 [38,9–45,8] | 0,0 [0,0–0,4] | 2,42 | 1,710 | 1,968 | 0,1 | 1,7 / 0,0 |
| 50 | actual | maxj | 11,8 [9,3–14,4] | 0,0 [0,0–0,4] | 2,18 | 1,741 | 1,967 | 1,6 | 1,0 / 0,0 |
| 50 | max-min | utc | 41,8 [38,2–45,5] | 0,0 [0,0–0,4] | 2,33 | 1,604 | 1,961 | 0,0 | 0,9 / 0,0 |
| 50 | max-min | maxj | 6,1 [4,5–7,9] | 0,0 [0,0–0,4] | 1,97 | 1,682 | 1,968 | 1,9 | 0,6 / 0,0 |
| 50 | crítico | utc | 0,5 [0,0–1,2] | 0,0 [0,0–0,4] | 1,50 | 1,462 | 1,966 | 0,1 | 0,0 / 0,0 |
| 50 | crítico | maxj | 0,0 [0,0–0,4] | 0,0 [0,0–0,4] | — | — | 1,966 | 7,9 | 0,0 / 0,0 |
| 100 | actual | utc | 0,7 [0,1–1,5] | 0,0 [0,0–0,4] | 2,02 | 1,802 | 1,832 | 0,4 | 0,0 / 0,0 |
| 100 | actual | maxj | 0,0 [0,0–0,4] | 0,0 [0,0–0,4] | — | — | 1,832 | 6,1 | 0,0 / 0,0 |
| 100 | max-min | utc | 0,3 [0,0–0,8] | 0,0 [0,0–0,4] | 1,89 | 1,826 | 1,835 | 0,5 | 0,0 / 0,0 |
| 100 | max-min | maxj | 0,0 [0,0–0,4] | 0,0 [0,0–0,4] | — | — | 1,833 | 6,7 | 0,0 / 0,0 |

## Qué significan

**Encontrar el óptimo en N = 6 no es mérito por sí solo.** Hay 3⁶ = 729 asignaciones: el azar acierta el 0,14 % de las veces y 1.000 intentos suelen bastar (75 %). Lo informativo es p_opt: 7,6 % con λ crítico, unas 55 veces el azar. Con λ actual es 0,8 % [0,1–1,7], solo unas 6 veces el azar.

**Con λ grande la QPU cumple las restricciones pero casi no optimiza.** En N = 6–20 y λ actual el 92–100 % de las lecturas son factibles, con ratio medio de 1,7–2,1 (azar: 2,5–2,6). Explicación probable (no aislada en C1): todo se divide por el chain strength para caber en el rango del hardware, y con λ grande los costes quedan comprimidos frente al ruido.

**Cadenas (`utc` frente a `maxj`).** Con λ actual o max-min, `maxj` da mejor ratio medio siempre que hay factibles; comprime la mitad que `utc`. A cambio rompe más cadenas: en N = 50 baja las factibles del 42 % al 12 %, y con λ crítico en N = 10 las deja en 0 de 1.000. Hasta N = 20, max-min con `maxj` es el mejor compromiso medido (N = 20: 88 % factibles, ratio medio 1,42, mejor 1,077).

**Por qué cae la factibilidad.** Basta un vehículo mal asignado para invalidar la lectura. Con λ actual y `utc`, el error por vehículo es ≈ 0,2–0,4 % en N ≤ 20, 1,7 % en N = 50 y 4,6 % en N = 100, y se acumula con N. Ese error crece a la vez que la cadena máxima (3, 3, 4, 7 y 17 qubits), pero C1 no separa el efecto de la longitud de cadena del de otros factores del tamaño.

**λ crítico + 1 s.** Casi todos los fallos son vehículos sin ruta (N = 6, `utc`: 14,0 % de los vehículos, frente a 0,1 % con más de una). La excepción es N = 6 con `maxj`, donde son el 70 % (7,9 % sin ruta y 3,3 % con más de una). Confirma lo visto en la prueba de humo: con 1 s de margen, dejar un vehículo sin ruta casi empata con el óptimo.

**Los gauges importan.** En N = 6 crítico `utc`, p_opt va del 2 % al 20 % según el lote. Un solo lote de 100 lecturas (como la prueba de humo, 6 %) es poco fiable por sí solo.

## Frente a las predicciones

| predicción | medido | veredicto |
|---|---|---|
| Bajar λ (N = 6) multiplica p_opt ×5–10 y baja factibles de ≈ 90 % a ≈ 20 % | ×9,5; 98 % → 27 % | acierta |
| N = 10 crítico `utc`: p_opt ≈ 0,2 % | 0,6 % [0–1,4] | compatible |
| N ≥ 20: p_opt ≈ 0 | 0 en 16.000 lecturas | acierta |
| `maxj` con λ crítico rompe cadenas y hunde N = 10 (≈ 1 % factibles) | 10,4 % rotas; 0 % factibles | acierta |
| `maxj` da más factibles con λ actual / max-min | solo en N = 6; en N = 10–20 empata o pierde y en N = 50 pierde claramente | falla |
| N = 50: casi ninguna factible (≤ 1,7 %) | hasta 42 % | **falla** |
| N = 100: ninguna factible | 0–0,7 % | casi acierta |

El error medio en factibilidad es de 9,7 puntos. La variante con 10.000 barridos, registrada como análisis de sensibilidad y no como predicción central, se queda en 3,6 puntos. Encaja con lo que se avisó: con 1.000 barridos el sustituto se atasca moviendo cadenas enteras. No demuestra que la QPU haga algo que el SA no pueda: con más barridos el SA se le acerca.

## Frente a los clásicos

Tiempo para llegar al óptimo con un 99 % de probabilidad (TTS). Para la QPU es el de una sola llamada con las lecturas necesarias (programación + muestreo) y, en la columna más favorable, contando solo el muestreo; ninguno incluye red ni el cálculo del embedding.

| N | QPU, mejor configuración | QPU, solo muestreo | enumeración | SA sobre la QUBO | SA de asignaciones | CP-SAT (y prueba el óptimo) |
|---|---|---|---|---|---|---|
| 6 | 42 ms (59 lecturas) | 7,1 ms | **0,1 ms** | 0,7 ms | 0,5 ms | 6 ms |
| 10 | 135 ms (766 lecturas; muy incierto) | 100 ms | 20 ms | 5,5 ms | 1,6 ms | 9 ms |
| 20 | no lo encuentra | — | — | 422 ms (3 aciertos en 1.000: muy incierto) | 20 ms | 144 ms |

- En N = 6 y N = 10, con el mismo λ crítico, el SA sin incrustar acierta más por lectura (22,7 % y 1,7 %) que la QPU (7,6 % y 0,6 %).
- Excepción: en N = 6 con max-min y `maxj`, la QPU acierta más por lectura (3,5 % [1,8–5,4]) que el SA de 1.000 barridos (1,9 % [1,5–2,3], 5 semillas), y queda a la par del de 10.000 (3,9 %). No se traduce en ventaja de tiempo.
- En N = 50 y N = 100 la mejor lectura de la QPU queda un 46 % y un 80 % por encima de la mejor conocida. La heurística voraz con búsqueda local llega al óptimo en N = 50 en unos 6 ms y queda a un 0,2 % en N = 100 en 0,1 s.

## Limitaciones

- Un solo solver, un día, un embedding por instancia, una instancia por N y un solo anneal (20 µs). No permite hablar de escalado en general.
- Es la QPU en bruto: ni reparación de lecturas no factibles ni búsqueda local posterior, que mejorarían los resultados pero mezclarían el mérito clásico.
- Los TTS clásicos salen de una sola semilla y se eligió la mejor configuración de cada método después de ver los datos (también en la QPU).
- Los TTS de la QPU suponen una única llamada con justo las lecturas necesarias. Con llamadas de 100 lecturas, como las de C1, N = 10 necesitaría 8 llamadas (≈ 0,37 s). La programación (≈ 35 ms) es un mínimo que no se puede evitar.
- Algunos ratios medios salen de muy pocas lecturas factibles: 5 en N = 50 (crítico, `utc`), 7 y 3 en N = 100 (`utc`, λ actual y max-min).
- «Mejor de 1000 al azar» se sortea por separado en cada fila: las diferencias entre filas del mismo N son ruido del sorteo.

## Correcciones (auditoría del 2026-12-22)

Dos revisiones independientes recalcularon el informe desde las lecturas guardadas. Las 28 configuraciones, el consumo y los intervalos cuadran. Se ha corregido:

- **TTS de la QPU en N = 6: decía 27 ms y son 42 ms.** Se repartía la programación entre 100 lecturas cuando bastan 59, y ninguna llamada puede durar menos que su programación. El error favorecía a la QPU. En N = 10 se da ahora el de una sola llamada (135 ms en vez de 365).
- **Faltaba la enumeración** en la tabla de clásicos: resuelve N = 6 en 0,1 ms, menos que cualquier otro método.
- Se acota la frase sobre los vehículos sin ruta y se avisa de los ratios que salen de pocas lecturas.
