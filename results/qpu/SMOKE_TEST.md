# Prueba de humo en la QPU real (B5)

Fecha: 2026-12-21 · Solver: Advantage2_system1 (D-Wave Leap) · **Una sola llamada**, sin errores ni
reintentos. Datos crudos: `results/qpu/runs/smoke_n6-critical-utc-a20-b00.json` y
`results/qpu/usage_log.jsonl`. Plan: `results/qpu/campaign_plan.json` (hash de la prueba de humo
`6567f93108c996d0`). Código: `src/quantum_traffic/bench/qpu_run.py`, `scripts/10_campana_qpu.py --smoke-test`.

## (a) Qué se lanzó

| parámetro | valor |
|---|---|
| instancia | `madrid_n6_k3` (6 vehículos × 3 rutas = 18 variables lógicas; óptimo probado 268,66 s) |
| λ | crítico certificado + margen: 116,62 + 1 = **117,62** (λ actual de la fórmula original: 992,87) |
| chain strength | `uniform_torque_compensation` (el valor por defecto de dwave-system) = **146,61**, en unidades Ising del problema lógico antes del escalado; en el hardware cada acoplador de cadena vale **−1,0** |
| embedding | fijo, el guardado en `results/embeddings/` (minorminer): **32 qubits físicos**, cadena máxima **3**, 14 acopladores de cadena |
| factor de escala al hardware | **146,61** unidades lógicas por unidad de hardware (lo fija el propio chain strength). Rango programado: h ∈ [0,41, 2,13], acoplos lógicos J ≤ 0,40, cadenas −1,0. Acoplo de coste mediano: 0,059 en unidades de hardware (19 % de los acoplos de coste por debajo de 0,01) |
| escalado | en el cliente, con el mismo criterio que el autoescalado de D-Wave; enviado con `auto_scale=False` |
| annealing_time | 20 µs |
| lecturas | 100 (1 lote) |
| spin-reversal | 1 gauge aplicado en el cliente, semilla 197908832 (derivada de los parámetros), patrón `00101011100110010100101001001010` |
| desincrustado | voto por mayoría; resultado en bruto, sin búsqueda local |

## (b) Tiempos medidos

| concepto | medido | estimación previa |
|---|---|---|
| **qpu_access_time** | **46,64 ms (0,0466 s)** | 48,52 ms (estimador offline de dwave-cloud-client) |
| qpu_programming_time | 34,61 ms | ≈ 33,6 ms (programación típica de las propiedades) |
| qpu_sampling_time | 12,03 ms | — |
| qpu_access_overhead_time | 6,85 ms | — |
| anneal por lectura | 20 µs | 20 µs |
| lectura (readout) por lectura | 39,71 µs | — |
| espera (delay) por lectura | 60,57 µs | — |
| reloj de la llamada (incluye red, cola y respuesta) | 2,45 s | — |

Consumo dentro de lo previsto (< 0,2 s: sin anomalía). Gasto total de QPU en B5 hasta ahora: **0,0466 s**.

## (c) Resultados en bruto (100 lecturas)

| métrica | valor |
|---|---|
| lecturas factibles | **24 / 100** |
| lecturas con alguna cadena rota | 0 / 100 (fracción media de cadenas rotas: 0,000) |
| p_opt (factible con el coste óptimo 268,66) | **6 / 100** |
| p_1 % (a menos del 1 % del óptimo) | 6 / 100 (no hay ninguna solución entre el óptimo y +1 %) |
| mejor coste | **268,66 = óptimo probado** (ratio 1,000 frente a la mejor conocida, 268,7) |
| ratio medio de las factibles | 1,164 (mediana 1,113) |
| TTS99 hasta el óptimo (una llamada con las lecturas necesarias) | ≈ 0,044 s (75 lecturas con p = 0,06; orientativo). Corregido el 2026-12-22: decía 0,035 s |

Costes factibles más frecuentes (24 lecturas factibles):

| coste (s) | ratio | lecturas |
|---|---|---|
| 268,66 | 1,000 | 6 |
| 280,90 | 1,046 | 4 |
| 298,90 | 1,113 | 3 |
| 326,34 | 1,215 | 3 |
| 331,55 | 1,234 | 2 |
| 372,20 | 1,385 | 2 |
| 379,25 / 417,15 / … | ≥ 1,41 | 1 cada uno |

**Lecturas no factibles (76)**: en todas falta la ruta de algún vehículo; ninguna tiene vehículos con dos
rutas. Hay 63 lecturas con un vehículo sin ruta, 11 con dos y 2 con tres. Es la consecuencia esperada de
usar λ crítico. Con λ = λ_crítico + 1 s, el estado no factible de menor energía queda **solo 1 s por
encima del óptimo**. Medido en esta llamada: la energía penalizada mínima entre las no factibles es
269,66, frente a 268,66 del óptimo. En unidades de hardware esa diferencia es 1/146,6 ≈ 0,007, del orden
del ruido analógico supuesto. Con 1 s de margen, el óptimo y «quitar un vehículo» están casi
degenerados.

## (d) Comparación con la predicción registrada antes (sin retocar)

Predicción del sustituto, escrita en `results/qpu/predictions.json` antes de la llamada.
El sustituto es SA sobre el mismo Ising incrustado, con el mismo gauge y ruido gaussiano σ en h y J; no es
la dinámica de la QPU. Valores: media de 3 réplicas de 100 lecturas, con el mínimo y el máximo entre
paréntesis.

| | factibles | p_opt | ratio medio factibles | cadenas rotas |
|---|---|---|---|---|
| sustituto σ = 0,01, 1000 barridos (predicción central) | 0,16 (0,12–0,19) | 0,017 (0,01–0,03) | 1,23 (1,19–1,25) | 0 |
| sustituto σ = 0,01, 10⁴ barridos | 0,22 (0,17–0,26) | 0,037 (0,02–0,05) | 1,16 (1,15–1,17) | 0 |
| sustituto σ = 0 / 0,005 / 0,02, 1000 barridos | 0,18 / 0,19 / 0,18 | 0,023 / 0,033 / 0,027 | 1,28 / 1,23 / 1,27 | 0 |
| **QPU real** | **0,24 (IC95 % 0,17–0,33)** | **0,06 (IC95 % 0,03–0,12)** | **1,16** | **0** |

Lectura frente a los criterios fijados de antemano:

- **No se cumple** «p_opt ≥ 10 % o factibles ≥ 50 %, que indicaría que el sustituto subestima a la QPU»:
  - p_opt = 6 %, con IC 3–12 %.
  - Factibles = 24 %.
- **No se cumple** «factibles < 5 % o muchas cadenas rotas, que indicaría que la QPU es peor que el
  sustituto».
- **Sí se cumple, en lo esencial**, el escenario «coincide» (factibles entre 10 y 30 %, p_opt entre 0 y
  5 %):
  - La fracción factible (24 %) cae dentro.
  - p_opt (6 %) está algo por encima de la predicción central (1,7 %) y del máximo de sus réplicas (3 %).
  - Su IC al 95 % (3–12 %) sí se solapa con el sustituto de 10⁴ barridos (2–5 %).
- Con 100 lecturas, la QPU no se puede distinguir de un SA bien ajustado sobre el mismo problema
  incrustado.
- El sustituto acierta lo cualitativo: la mayoría de lecturas son no factibles con λ crítico, sin cadenas
  rotas con este chain strength.

Comparación con el experimento original, que se hizo sobre otra instancia: la sintética de 6 vehículos
de los tests, con λ = 415,85 de la fórmula original y 100 lecturas por prueba.

| | factibles | p_opt |
|---|---|---|
| original, chain strength por defecto (418,5) | 100 % | 0 % (mejor coste 163,07, el 2.º mejor) |
| original, chain strength = 300 | 100 % | 1 % |
| **esta prueba: Madrid N = 6, λ crítico (8,4× menor que el actual), chain strength por defecto** | **24 %** | **6 %** |

Hay dos diferencias con el original:

- **Cambia la instancia.** No es la misma y los huecos entre soluciones son distintos: en el original,
  2,4 s sobre 160 s.
- **Cambia el λ.** Aquí el original no se repite con λ actual sobre la misma instancia.

Por eso la diferencia no se puede atribuir solo a λ. Lo que es coherente con el modelo de B3/B4 es la
dirección del cambio: bajar λ cambia factibilidad por calidad. Con λ crítico, el hueco óptimo→2.º en el
hardware es 0,208 (frente a 0,025 con λ actual), y la QPU encuentra el óptimo pero produce muchas
lecturas no factibles.

## (e) Intervalos de Wilson (95 %) y qué se puede concluir con 100 lecturas

| proporción | estimación | IC95 % (Wilson) |
|---|---|---|
| factibles | 24/100 | 0,17 – 0,33 |
| óptimo (p_opt) | 6/100 | 0,03 – 0,12 |
| a menos del 1 % | 6/100 | 0,03 – 0,12 |
| lecturas con cadenas rotas | 0/100 | 0,00 – 0,04 |

**Se puede concluir:**

- **El flujo completo funciona en la QPU real**, con los resultados de esperar. Ese flujo es: QUBO
  penalizada, Ising, embedding fijo, escalado en el cliente, gauge, envío, desgauge, voto por mayoría y
  métricas.
- **La contabilidad cuadra con la estimación offline**: 46,6 ms medidos frente a 48,5 ms estimados. La
  estimación de C1 (≈ 14 s) es creíble.
- Con λ crítico y el chain strength por defecto, en N = 6:
  - No se rompen cadenas: menos del 4 % de lecturas con alguna cadena rota, al 95 %.
  - La QPU encuentra el óptimo probado.
  - La mayoría de las lecturas (≈ 3/4) son no factibles por vehículos sin ruta.
- Bajar λ tiene un coste en factibilidad que es real y medible. El margen de 1 s sobre λ crítico es
  demasiado pequeño para una QPU analógica. Subir el margen (p. ej. λ crítico + 10–20 %) es una palanca
  evidente para C1, pendiente de decisión.

**NO se puede concluir:**

- **Nada sobre ventaja cuántica.** En N = 6, la enumeración (729 asignaciones) o CP-SAT dan el óptimo
  probado en milisegundos. El voraz + búsqueda local da 1,34 y el SA nativo lo encuentra en todas las
  ejecuciones del banco. Además, el reloj de la llamada (2,45 s con red y cola) es cientos de veces el de CP-SAT
  (6 ms) y decenas de miles el de la enumeración (0,1 ms).
- **Nada sobre el escalado con N.** Es una sola instancia de 18 variables, y el sustituto predice un
  deterioro fuerte en N ≥ 20 que solo C1 puede medir.
- **Nada fino sobre chain strength, annealing time o gauges.** Hay una sola configuración, un solo gauge
  y 100 lecturas, y la diferencia con el sustituto (6 % frente a 2–4 %) no es significativa.
- **Que la QPU sea mejor que el SA sobre el problema incrustado.** Los IC se solapan con el sustituto de
  10⁴ barridos.

## (f) Desviaciones del plan y errores

- Ninguna desviación: se lanzó exactamente el plan con hash `6567f93108c996d0`, en una llamada y sin
  reintentos ni errores.
- La estimación previa era de 48,5 ms y se consumieron 46,6 ms, muy por debajo del tope de 0,5 s.
- Después de esta llamada no se ha vuelto a usar la QPU. El camino `--smoke-test` se niega a repetirla
  porque ya existe `results/qpu/runs/smoke_*.json`.
- La campaña C1 (280 llamadas, ≈ 14,1 s estimados, hash `70b95e2f8d77b0b9`) **no** se ha lanzado. Queda
  pendiente de confirmación del usuario. (Situación a 2026-12-21: C1 y C3 se lanzaron el 2026-12-22.)
