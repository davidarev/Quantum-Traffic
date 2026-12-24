# Etapa C3 en la QPU real: λ intermedia

Plan `81c5dead40b6e8f5` ([C3_PLAN.md](C3_PLAN.md)), Advantage2_system1, 2026-12-22 (17:47–18:03 UTC). 36 configuraciones × 20 lotes × 100 lecturas = 72.000 lecturas, anneal de 20 µs. La lancé yo. Predicciones y criterio de decisión registrados antes de lanzar.

Reproducir sin conexión: `uv run --extra bench python scripts/14_analisis_c3.py` → `results/qpu/c3_summary.csv`.

## Resumen

1. **Sí: en N = 6, una λ algo mayor que la crítica mejora a los dos extremos.** Con λ crítico × 1,25–1,5, la QPU acierta el óptimo en el 10–13 % de las lecturas, frente al 6–7 % con λ crítico y el 1–3 % con max-min. Se cumple con las dos cadenas y con el criterio fijado de antemano.
2. **También sube la factibilidad.** Con `maxj`, pasar de crítico + 1 s a crítico × 1,25 la lleva del 53 % al 80 %.
3. **No cambia nada frente a los clásicos.** En N = 6 el tiempo hasta el óptimo baja de 42 a 39 ms (casi todo es programación; contando solo el muestreo, de 7,1 a 4,1 ms). El mejor SA necesita 0,5 ms y enumerar las 729 asignaciones, 0,1 ms. En N = 20 siguen sin aparecer óptimos (0 de 24.000 lecturas).

## Consumo

720 de 720 llamadas, sin errores. qpu_access_time medido **34,45 s** (estimado 35,58 s); 16 min de reloj. Acumulado de la campaña: 48,31 s de un tope de 60 s.

## Contraste principal (N = 6)

«Mejora» = más p_opt que los dos extremos con la misma cadena y p < 0,00625 (0,05/8) frente a ambos. Test de permutación sobre lotes emparejados.

| cadena | λ | p_opt % | p frente a crítico | p frente a max-min | mejora |
|---|---|---|---|---|---|
| utc | crítico × 1,25 | 10,4 | 0,0055 | < 0,0001 | **sí** |
| utc | crítico × 1,5 | 12,0 | 0,0002 | < 0,0001 | **sí** |
| utc | crítico × 2 | 6,5 | 0,6169 | < 0,0001 | no |
| utc | crítico × 3 | 3,6 | 0,0004 | 0,0011 | no |
| maxj | crítico × 1,25 | 12,7 | < 0,0001 | < 0,0001 | **sí** |
| maxj | crítico × 1,5 | 11,7 | < 0,0001 | < 0,0001 | **sí** |
| maxj | crítico × 2 | 10,6 | 0,0001 | < 0,0001 | **sí** |
| maxj | crítico × 3 | 6,3 | 0,8955 | 0,0005 | no |

Mejoran 5 de las 8 combinaciones. La más justa es `utc` con crítico × 1,25 (p = 0,0055, cerca del umbral). Los datos no permiten decir cuál es la mejor de las cinco: sus intervalos se solapan.

## Resultados completos

Ratio = coste / mejor conocida, solo factibles. La última columna es la predicción central registrada (sustituto clásico con 10⁴ barridos).

| N | cadena | λ | factibles % | p_opt % [IC95] | p_1 % | ratio medio | mejor ratio | cadenas rotas % | predicho: factibles % / p_opt % |
|---|---|---|---|---|---|---|---|---|---|
| 6 | utc | crítico + 1 s | 26,5 | 7,00 [5,45–8,65] | 7,00 | 1,12 | 1,000 | 0,0 | 22,8 / 4,42 |
| 6 | utc | crítico × 1,25 | 46,6 | 10,40 [8,25–12,75] | 10,40 | 1,17 | 1,000 | 0,0 | 34,2 / 4,67 |
| 6 | utc | crítico × 1,5 | 62,9 | 12,05 [9,90–14,20] | 12,05 | 1,22 | 1,000 | 0,0 | 50,5 / 4,58 |
| 6 | utc | crítico × 2 | 80,9 | 6,50 [4,85–8,35] | 6,50 | 1,35 | 1,000 | 0,0 | 73,2 / 3,97 |
| 6 | utc | crítico × 3 | 92,8 | 3,60 [2,50–4,80] | 3,60 | 1,52 | 1,000 | 0,0 | 94,1 / 2,67 |
| 6 | utc | max-min | 96,6 | 1,35 [0,65–2,15] | 1,35 | 1,73 | 1,000 | 0,0 | 97,2 / 1,38 |
| 6 | maxj | crítico + 1 s | 53,3 | 6,20 [4,60–8,00] | 6,20 | 1,17 | 1,000 | 5,9 | 33,1 / 8,30 |
| 6 | maxj | crítico × 1,25 | 79,8 | 12,70 [10,60–15,10] | 12,70 | 1,13 | 1,000 | 1,8 | 60,5 / 12,22 |
| 6 | maxj | crítico × 1,5 | 85,5 | 11,70 [9,65–13,70] | 11,70 | 1,15 | 1,000 | 1,4 | 74,3 / 11,50 |
| 6 | maxj | crítico × 2 | 90,1 | 10,60 [8,30–13,10] | 10,60 | 1,21 | 1,000 | 1,1 | 88,1 / 11,23 |
| 6 | maxj | crítico × 3 | 96,3 | 6,35 [4,60–8,10] | 6,35 | 1,33 | 1,000 | 0,4 | 95,1 / 6,33 |
| 6 | maxj | max-min | 98,9 | 3,15 [2,20–4,25] | 3,15 | 1,49 | 1,000 | 0,1 | 100,0 / 2,55 |
| 10 | utc | crítico + 1 s | 17,9 | 0,00 [0,00–0,19] | 0,20 | 1,21 | 1,006 | 0,0 | 18,8 / 0,18 |
| 10 | utc | crítico × 1,25 | 39,4 | 0,30 [0,00–0,70] | 0,65 | 1,25 | 1,000 | 0,0 | 34,3 / 0,08 |
| 10 | utc | crítico × 1,5 | 59,9 | 0,40 [0,05–0,85] | 0,75 | 1,29 | 1,000 | 0,0 | 49,8 / 0,20 |
| 10 | utc | crítico × 2 | 80,4 | 0,15 [0,00–0,40] | 0,35 | 1,36 | 1,000 | 0,0 | 73,8 / 0,20 |
| 10 | utc | crítico × 3 | 91,0 | 0,15 [0,00–0,40] | 0,40 | 1,52 | 1,000 | 0,0 | 89,7 / 0,08 |
| 10 | utc | max-min | 95,2 | 0,05 [0,00–0,25] | 0,05 | 1,61 | 1,000 | 0,0 | 94,2 / 0,03 |
| 10 | maxj | crítico + 1 s | 0,0 | 0,00 [0,00–0,19] | 0,00 | — | — | 10,4 | 0,5 / 0,00 |
| 10 | maxj | crítico × 1,25 | 0,3 | 0,00 [0,00–0,19] | 0,00 | 1,28 | 1,069 | 9,8 | 4,2 / 0,10 |
| 10 | maxj | crítico × 1,5 | 4,0 | 0,10 [0,00–0,35] | 0,15 | 1,24 | 1,000 | 8,7 | 12,8 / 0,17 |
| 10 | maxj | crítico × 2 | 28,9 | 0,25 [0,00–0,60] | 0,75 | 1,27 | 1,000 | 5,2 | 37,0 / 0,20 |
| 10 | maxj | crítico × 3 | 75,4 | 0,30 [0,05–0,65] | 0,80 | 1,34 | 1,000 | 1,2 | 69,1 / 0,15 |
| 10 | maxj | max-min | 87,9 | 0,15 [0,00–0,40] | 0,60 | 1,41 | 1,000 | 0,6 | 84,1 / 0,05 |
| 20 | utc | crítico + 1 s | 15,7 | 0,00 [0,00–0,19] | 0,00 | 1,26 | 1,050 | 0,0 | 13,5 / 0,00 |
| 20 | utc | crítico × 1,25 | 38,8 | 0,00 [0,00–0,19] | 0,00 | 1,30 | 1,051 | 0,0 | 27,1 / 0,00 |
| 20 | utc | crítico × 1,5 | 53,1 | 0,00 [0,00–0,19] | 0,00 | 1,36 | 1,042 | 0,0 | 47,6 / 0,00 |
| 20 | utc | crítico × 2 | 73,9 | 0,00 [0,00–0,19] | 0,00 | 1,45 | 1,069 | 0,0 | 71,5 / 0,00 |
| 20 | utc | crítico × 3 | 85,7 | 0,00 [0,00–0,19] | 0,00 | 1,63 | 1,095 | 0,0 | 87,2 / 0,00 |
| 20 | utc | max-min | 87,6 | 0,00 [0,00–0,19] | 0,00 | 1,70 | 1,137 | 0,0 | 89,4 / 0,00 |
| 20 | maxj | crítico + 1 s | 10,0 | 0,00 [0,00–0,19] | 0,05 | 1,21 | 1,008 | 3,3 | 8,1 / 0,00 |
| 20 | maxj | crítico × 1,25 | 26,6 | 0,00 [0,00–0,19] | 0,05 | 1,20 | 1,008 | 2,2 | 22,5 / 0,00 |
| 20 | maxj | crítico × 1,5 | 46,8 | 0,00 [0,00–0,19] | 0,00 | 1,23 | 1,022 | 1,5 | 43,4 / 0,03 |
| 20 | maxj | crítico × 2 | 68,5 | 0,00 [0,00–0,19] | 0,00 | 1,28 | 1,036 | 0,8 | 63,7 / 0,00 |
| 20 | maxj | crítico × 3 | 82,2 | 0,00 [0,00–0,19] | 0,00 | 1,40 | 1,045 | 0,4 | 81,2 / 0,00 |
| 20 | maxj | max-min | 86,2 | 0,00 [0,00–0,19] | 0,00 | 1,44 | 1,070 | 0,3 | 83,6 / 0,00 |

**N = 10 (descriptivo).** p_opt ≤ 0,4 % en todas las configuraciones: no se distinguen. Con `maxj` cerca de λ crítico las cadenas se rompen y casi no hay factibles (0–4 % hasta × 1,5), así que el buen ajuste de N = 6 (`maxj`, × 1,25) aquí falla (0,3 % factibles). Con `utc` no ocurre.

**N = 20 (descriptivo).** Ningún óptimo. Subir λ aumenta las factibles pero, en general, empeora su coste medio. La mejor lectura quedó a un 0,8 % del óptimo (`maxj`, crítico y crítico × 1,25), entre 2.000 lecturas por configuración.

## Explicación probable

Con λ crítico + 1 s, dejar un vehículo sin ruta cuesta casi lo mismo que la solución óptima, y muchas lecturas se pierden ahí. Un margen relativo separa esos estados. Si λ crece demasiado, los costes quedan comprimidos en el rango del hardware y se distinguen peor. El máximo intermedio que se mide es coherente con ese equilibrio, pero C3 no aísla las causas.

## Comprobaciones

- **Repetición de C1:** en las 12 configuraciones comunes la factibilidad difiere como mucho 4,9 puntos, y en N = 6 p_opt queda a menos de 0,7 puntos. Son sesiones separadas por unos minutos, no días distintos.
- **Deriva:** el p_opt medio de N = 6 pasa del 7,0 % en los 10 primeros lotes al 8,3 % en los 10 últimos. Con el orden intercalado afecta por igual a todas las λ. En ambas mitades, × 1,25 y × 1,5 superan a los dos extremos.

## Frente a las predicciones

- **Acierta** en `maxj`: máximo previsto entre × 1,25 y × 2 con 11–12 %; medido, 10,6–12,7 %.
- **Falla** en `utc`: preveía que no habría mejora (4–5 %) y sí la hay (hasta 12,0 %).
- **Falla** en N = 10 con `maxj` y λ baja: preveía 4 % y 13 % de factibles con × 1,25 y × 1,5; salieron 0,3 % y 4 %.
- Error medio en factibilidad: 5,3 puntos (13,8 con 1.000 barridos).

## Frente a los clásicos (N = 6)

| método | p_opt por lectura | tiempo hasta el óptimo (99 %) |
|---|---|---|
| QPU, mejor de C3 (`maxj`, × 1,25) | 12,7 % | 39 ms (una llamada de 34 lecturas; 4,1 ms contando solo el muestreo) |
| SA sobre la QUBO, λ parecida (≈ crítico × 1,2) | 27,3 % | 1,2 ms |
| SA de asignaciones | 17 % | 0,5 ms |
| enumeración de las 729 asignaciones | — | 0,1 ms |

Los clásicos son de una sola semilla y las mejores configuraciones se eligieron a posteriori, también la de la QPU.

## Limitaciones

- La mejora está demostrada en **una instancia de 6 vehículos**, un embedding y una sesión. En N = 10 no hay datos suficientes para confirmarla.
- λ crítico se conoce porque la instancia se resolvió antes con métodos exactos. **No es una receta práctica** para un problema nuevo: haría falta estimar λ de otra forma.
- Lecturas en bruto, sin reparación ni búsqueda local.
- El repositorio no permite acreditar por sí solo que los criterios, ni los de C3 ni los de las etapas posteriores, se fijaran antes de medir: se publica sin el historial de trabajo.

## Correcciones (auditoría del 2026-12-22)

Dos revisiones independientes recalcularon el informe desde las lecturas guardadas. Las 36 configuraciones cuadran y, con la permutación exacta (2²⁰ signos), se mantienen las mismas 5 mejoras de 8 (la más justa, p = 0,0053). Se ha corregido:

- **Tiempo hasta el óptimo: decía 15,8 ms y son 39 ms.** Se repartía la programación entre 100 lecturas cuando bastan 34. El error favorecía a la QPU.
- Se añade la enumeración a la tabla de clásicos.
- `maxj` × 2 frente a crítico: p = 0,0001 (exacta), no menor.
