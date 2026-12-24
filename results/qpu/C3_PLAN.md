# Plan C3: λ intermedia

Hash `81c5dead40b6e8f5` · 720 llamadas × 100 lecturas · **35,58 s de QPU estimados** · preparado el 2026-12-22, sin conexión.

**Estado: lanzado el 2026-12-22; resultados en [C3_REPORT.md](C3_REPORT.md).** El resto del documento es el registro previo al lanzamiento, sin cambios.

## Pregunta

En C1, bajar λ de max-min a crítico subió los aciertos en N = 6, pero hundió la factibilidad. C1 solo midió los extremos. ¿Hay una λ intermedia que dé más lecturas óptimas que los dos?

**Lo que C3 no puede cambiar:** la conclusión frente a los clásicos. En N = 6 la QPU necesitaría ≈ 70 % de lecturas óptimas para igualar los 0,5 ms del SA de asignaciones, incluso contando solo el muestreo. El mejor valor de C1 es 7,6 % y la predicción para C3 ronda el 12 %.

## Diseño

- **Tamaños:** N = 6, 10 y 20. N = 50 y 100 quedan fuera: en C1 no dieron ningún óptimo y con λ crítico casi ninguna lectura factible.
- **λ:** crítico + 1 s, crítico × 1,25 / 1,5 / 2 / 3 y max-min. Los extremos se repiten como control de la misma sesión.
- **Cadenas:** `utc` y `maxj`. Anneal de 20 µs, como en C1.
- **20 lotes de 100 lecturas** por configuración (C1: 10).
- **Orden intercalado:** el lote 0 de todas las configuraciones, luego el lote 1, etc. En C1 iban seguidas, y una deriva del hardware se habría confundido con el efecto de λ.
- **Mismo gauge por N y lote en todas las configuraciones:** se compara por pares. En C1, p_opt variaba del 2 % al 20 % entre gauges.

## Criterio de decisión, fijado antes de lanzar

Programado en `scripts/14_analisis_c3.py`.

- **Principal (N = 6):** una λ intermedia «mejora» si, con la misma cadena, su p_opt supera a los dos extremos con p < 0,05/8 en un test de permutación por lotes emparejados (8 comparaciones).
- **Descriptivo:** p_1 % en N = 10 y calidad de las factibles en N = 20. No se decide nada con ellos.
- **Si ninguna mejora:** se informa así. No se buscará otra λ después de ver los datos.
- **Potencia:** calculada con la dispersión real de C1 y sin contar la ventaja del emparejado, pasar de 7,6 % a 13 % se detecta ≈ 2 de cada 3 veces; pasar a 11 %, ≈ 1 de cada 4. **Un resultado negativo no descartaría una mejora pequeña.**

## Predicciones registradas (sustituto, NO la QPU)

σ = 0,01, 3 réplicas de 2.000 lecturas. La predicción central usa 10⁴ barridos porque en C1 se acercó más a la QPU en factibilidad (error medio de 3,6 puntos frente a 9,7). Detalle en `results/qpu/predictions_c3.json`.

| N | λ | valor λ | cadena | chain strength | factibles % | p_opt % | p_1 % | ratio medio | con 10³ barridos: factibles % / p_opt % |
|---|---|---|---|---|---|---|---|---|---|
| 6 | crítico + 1 s | 117,6 | utc | 146,6 | 22,8 | 4,42 | 4,42 | 1,18 | 18,8 / 2,82 |
| 6 | crítico + 1 s | 117,6 | maxj | 58,8 | 33,1 | 8,30 | 8,30 | 1,32 | 27,8 / 4,57 |
| 6 | crítico × 1,25 | 145,8 | utc | 170,0 | 34,2 | 4,67 | 4,67 | 1,24 | 27,6 / 2,50 |
| 6 | crítico × 1,25 | 145,8 | maxj | 72,9 | 60,5 | 12,22 | 12,22 | 1,28 | 51,8 / 5,88 |
| 6 | crítico × 1,5 | 174,9 | utc | 195,6 | 50,5 | 4,58 | 4,58 | 1,31 | 39,4 / 2,62 |
| 6 | crítico × 1,5 | 174,9 | maxj | 87,5 | 74,3 | 11,50 | 11,50 | 1,28 | 64,8 / 6,28 |
| 6 | crítico × 2 | 233,2 | utc | 249,1 | 73,2 | 3,97 | 3,97 | 1,42 | 60,2 / 1,92 |
| 6 | crítico × 2 | 233,2 | maxj | 116,6 | 88,1 | 11,23 | 11,23 | 1,31 | 82,3 / 4,67 |
| 6 | crítico × 3 | 349,9 | utc | 360,6 | 94,1 | 2,67 | 2,67 | 1,59 | 83,9 / 1,43 |
| 6 | crítico × 3 | 349,9 | maxj | 174,9 | 95,1 | 6,33 | 6,33 | 1,42 | 91,7 / 2,48 |
| 6 | max-min | 559,6 | utc | 566,4 | 97,2 | 1,38 | 1,38 | 1,76 | 89,6 / 0,75 |
| 6 | max-min | 559,6 | maxj | 279,8 | 100,0 | 2,55 | 2,55 | 1,61 | 99,5 / 1,03 |
| 10 | crítico + 1 s | 150,2 | utc | 170,8 | 18,8 | 0,18 | 0,55 | 1,23 | 16,9 / 0,07 |
| 10 | crítico + 1 s | 150,2 | maxj | 75,1 | 0,5 | 0,00 | 0,00 | 1,15 | 1,3 / 0,05 |
| 10 | crítico × 1,25 | 186,5 | utc | 203,4 | 34,3 | 0,08 | 0,38 | 1,29 | 27,8 / 0,03 |
| 10 | crítico × 1,25 | 186,5 | maxj | 93,2 | 4,2 | 0,10 | 0,20 | 1,19 | 6,5 / 0,03 |
| 10 | crítico × 1,5 | 223,8 | utc | 238,1 | 49,8 | 0,20 | 0,62 | 1,35 | 39,5 / 0,03 |
| 10 | crítico × 1,5 | 223,8 | maxj | 111,9 | 12,8 | 0,17 | 0,40 | 1,24 | 16,7 / 0,10 |
| 10 | crítico × 2 | 298,3 | utc | 309,2 | 73,8 | 0,20 | 0,38 | 1,45 | 61,5 / 0,08 |
| 10 | crítico × 2 | 298,3 | maxj | 149,2 | 37,0 | 0,20 | 0,75 | 1,30 | 39,2 / 0,20 |
| 10 | crítico × 3 | 447,5 | utc | 454,8 | 89,7 | 0,08 | 0,15 | 1,60 | 77,8 / 0,00 |
| 10 | crítico × 3 | 447,5 | maxj | 223,8 | 69,1 | 0,15 | 0,42 | 1,42 | 67,6 / 0,08 |
| 10 | max-min | 581,2 | utc | 586,8 | 94,2 | 0,03 | 0,07 | 1,72 | 84,3 / 0,00 |
| 10 | max-min | 581,2 | maxj | 290,6 | 84,1 | 0,05 | 0,12 | 1,50 | 77,2 / 0,08 |
| 20 | crítico + 1 s | 169,0 | utc | 188,0 | 13,5 | 0,00 | 0,00 | 1,29 | 6,9 / 0,00 |
| 20 | crítico + 1 s | 169,0 | maxj | 84,5 | 8,1 | 0,00 | 0,00 | 1,22 | 6,4 / 0,00 |
| 20 | crítico × 1,25 | 210,1 | utc | 225,6 | 27,1 | 0,00 | 0,00 | 1,36 | 16,6 / 0,00 |
| 20 | crítico × 1,25 | 210,1 | maxj | 105,0 | 22,5 | 0,00 | 0,02 | 1,23 | 16,0 / 0,00 |
| 20 | crítico × 1,5 | 252,1 | utc | 265,1 | 47,6 | 0,00 | 0,00 | 1,43 | 29,4 / 0,00 |
| 20 | crítico × 1,5 | 252,1 | maxj | 126,0 | 43,4 | 0,03 | 0,03 | 1,26 | 31,4 / 0,00 |
| 20 | crítico × 2 | 336,1 | utc | 346,0 | 71,5 | 0,00 | 0,00 | 1,54 | 48,2 / 0,00 |
| 20 | crítico × 2 | 336,1 | maxj | 168,0 | 63,7 | 0,00 | 0,00 | 1,34 | 51,4 / 0,00 |
| 20 | crítico × 3 | 504,1 | utc | 510,7 | 87,2 | 0,00 | 0,00 | 1,72 | 64,5 / 0,00 |
| 20 | crítico × 3 | 504,1 | maxj | 252,1 | 81,2 | 0,00 | 0,00 | 1,47 | 68,6 / 0,00 |
| 20 | max-min | 581,2 | utc | 586,9 | 89,4 | 0,00 | 0,00 | 1,79 | 66,9 / 0,00 |
| 20 | max-min | 581,2 | maxj | 290,6 | 83,6 | 0,00 | 0,00 | 1,52 | 71,4 / 0,00 |

- **N = 6, `maxj`:** máximo entre crítico × 1,25 y × 2 (p_opt 11–12 %), por encima del crítico (8,3 %) y de max-min (2,6 %).
- **N = 6, `utc`:** sin mejora; plano (4–5 %) hasta crítico × 2 y luego baja.
- **N = 10:** p_opt ≤ 0,2 % en todas; no se espera distinguir configuraciones.
- **N = 20:** p_opt ≈ 0. Subir λ aumenta las factibles y empeora su calidad.
- **Aviso:** en N = 6 crítico el sustituto prefiere `maxj` (8,3 % frente a 4,4 %), pero la QPU dio en C1 7,6 % con `utc` y 6,0 % con `maxj`. El orden entre cadenas es lo menos fiable de esta predicción.
- **Ensayo del análisis** con las 3 réplicas simuladas: el criterio detecta mejora en las 3. La QPU varía más entre lotes, así que la potencia real será menor.

## Presupuesto

Gastado en la campaña: 13,86 s. Con C3 llegaría a ≈ 49,4 s, por debajo del tope duro de 60 s, que acumula todas las etapas. Quedarían ≈ 850 s de los 900.

## Lanzamiento (solo con autorización expresa)

En un terminal interactivo; pide teclear el hash. Es reanudable.

```
uv run --extra qpu --extra bench python scripts/10_campana_qpu.py --backend qpu --stage C3
uv run --extra bench python scripts/14_analisis_c3.py
```
