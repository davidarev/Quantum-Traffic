# Campaña ampliada: plan y predicciones (preparada el 2026-12-22, sin lanzar al escribir esto)

Etapas D a G. Planes en `ext_{d,e,f,g}_plan.json` (`scripts/16_campana_ampliada.py`), criterios de análisis en
`scripts/17_analisis_ampliada.py`, predicciones del sustituto en `predictions_ext.csv`. Todo se ha preparado
sin conexión. Tope de la campaña: **300 s acumulados**, de los que ya se han gastado 48,3 s.

| etapa | pregunta | configuraciones | llamadas | QPU est. | hash |
|---|---|---|---|---|---|
| D | ¿la mejora de λ × 1,25–1,5 se repite en instancias nuevas? | 20 instancias × 5 λ × 2 cadenas × 16 lotes | 3.200 | 156,1 s | `8a1d1355c3ef4cba` |
| E | ¿ayuda otro tiempo de anneal o una pausa? | 5 instancias × (5 tiempos + 3 pausas) × 20 lotes | 800 | 47,3 s | `c3a5749973517b33` |
| F | ¿qué chain strength conviene? | N = 6, 10, 20 × 6 múltiplos de maxj × 20 lotes | 360 | 17,8 s | `35bd7afae379471f` |
| G | ¿C3 (N = 6) se reproduce otro día? | 12 configuraciones × 20 lotes | 240 | 11,6 s | `a77b5fac30e40bbf` |

Total 232,8 s estimados; acumulado al terminar ≈ 281,1 s. Cada llamada son 100 lecturas. Lotes intercalados y
gauges emparejados dentro de cada instancia y lote (G usa exactamente los de C3).

## Instancias nuevas (D y E)

`scripts/15_instancias_extra.py`: 10 franjas de 5 minutos distintas de la original; en cada una un grupo de
6 vehículos y otro de 8 sin vehículos en común. Control: con la franja original, el generador reproduce
exactamente las instancias de 6 y 10 vehículos. Las 20 pasan la regla de exclusión fijada de antemano
(óptimo distinto del reparto egoísta, λ crítico certificado y ≥ 1 s). Óptimos por enumeración. Referencias en
`results/ext/`.

E usa la instancia original de N = 6 y, por orden de franja, las dos primeras válidas de N = 6 y de N = 8.

## Criterios fijados antes de lanzar

- **D (principal).** La unidad es la instancia. Para cada cadena, p_opt medio de λ crítico × 1,25 y × 1,5
  frente a crítico + 1 s y frente a max-min; permutación de signos entre las 20 instancias. «Se confirma» si la
  diferencia es positiva y p < 0,0125 frente a los dos extremos. N = 6 y N = 8 por separado son descriptivos.
- **E.** Cada programa frente a 20 µs lineal, emparejado por instancia y lote; p < 0,05/7. Las conclusiones
  solo valen para las 5 instancias medidas.
- **F.** Descriptivo, sin test.
- **G.** El criterio de C3 sobre los datos del otro día. Debe lanzarse al menos un día después de C3
  (2026-12-22); no antes del 2026-12-23 UTC.

## Predicciones del sustituto (σ = 0,01, 10⁴ barridos, 1 réplica; NO es la QPU)

- **D: el sustituto no predice que se confirme.** `utc`: banda +0,1 puntos frente a crítico (p = 0,25) y
  +0,6 frente a max-min (p = 0,003). `maxj`: +0,8 (p = 0,04) y +0,8 (p = 0,09). En la instancia original el
  sustituto acertó la mejora con `maxj` y falló con `utc`.
- **E:** el sustituto no modela ni el tiempo de anneal ni la pausa, así que no predice nada. Sirve de ensayo
  nulo del análisis: ningún programa sale «mejor» (todas las p > 0,3).
- **F:** máximo de p_opt en N = 6 con maxj × 1–1,25 (13–14 %); en N = 10 y 20, p_opt casi nulo, con la
  factibilidad máxima hacia × 1,5 y × 1,25.
- **G:** se toma como predicción lo medido en C3.

## Lanzamiento

En un terminal interactivo, etapa a etapa; pide teclear el hash. Reanudable: no repite llamadas guardadas.

```
uv run --extra qpu --extra bench python scripts/16_campana_ampliada.py --run D
uv run --extra bench python scripts/17_analisis_ampliada.py --stages D
```
