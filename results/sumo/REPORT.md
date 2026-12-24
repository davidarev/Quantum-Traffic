# Validación en SUMO: ¿las rutas de la QUBO ahorran tiempo de verdad?

Diseño y criterio escritos antes de medir en [PLAN.md](PLAN.md). Script: `scripts/20_validacion_sumo.py`. Datos:
`runs_s0.075.csv` (900 simulaciones del plan y 48 de `evita_cruce`) y `summary_s0.075.csv` (contrastes); `*_s0.15.csv`, el escenario de estrés (72). Solo CPU.

## Resumen

1. **Con grupos grandes, sí.** De N = 50 a N = 500, el reparto de la QUBO baja el tiempo medio de viaje del grupo
   entre un 23 y un 33 % frente a «todos por la ruta rápida», y también gana a repartir al azar. **Pero entre el 60 y el
   77 % de esa ganancia se consigue con solo esquivar un cruce**, y todos los tamaños son la misma familia de coches.
2. **Con 6–8 coches, no se nota.** En 20 grupos distintos la diferencia media es de +6 s (IC95 −28 a +39,
   p = 0,73): mejora en 9 y empeora en 11.
3. **El mérito es de repartir bien, no del procesador cuántico.** Las rutas `qubo` son de solvers clásicos. Las mejores
   lecturas de la QPU también mejoran mucho a la ruta rápida, pero en N = 50 y 100 quedan por detrás.
4. **El coste de la QUBO orienta, no mide el tiempo.** En N = 20, un reparto con un coste un 0,8 % peor que el óptimo
   fue 32 s más rápido que el óptimo en las 12 semillas.
5. **Depende de cuánto tráfico haya.** Con la red simulada al borde del bloqueo, la QUBO sigue ganando a la ruta rápida,
   pero **pierde frente a un navegador sencillo que mira el tráfico** en los cuatro tamaños probados.

## Resultado principal (12 semillas por tamaño)

Tiempo medio de viaje del grupo, en segundos. Diferencias emparejadas por semilla; p por permutación exacta de signos
(el mínimo posible con 12 semillas es 0,0005). «Mejora» exige p < 0,00625 (0,05/8).

| N | todos por la rápida | QUBO | diferencia [IC95] | p | mejora | QUBO − azar (p) | ¿atribuible a optimizar? |
|---|---|---|---|---|---|---|---|
| 6 | 672 | 657 | −15 [−22, −6] (−2 %) | 0,0093 | no | +64 (0,0005) | no: el azar va mejor |
| 10 | 631 | 601 | −30 [−36, −24] (−5 %) | 0,0005 | sí | +29 (0,027) | no: el azar va mejor |
| 20 | 714 | 645 | −69 [−75, −63] (−10 %) | 0,0005 | sí | −38 (0,016) | dudoso |
| 50 | 766 | 588 | −178 [−187, −169] (−23 %) | 0,0005 | sí | −109 (0,0005) | **sí** |
| 100 | 900 | 619 | −281 [−295, −270] (−31 %) | 0,0005 | sí | −166 (0,0005) | **sí** |
| 200 | 946 | 632 | −313 [−319, −307] (−33 %) | 0,0005 | sí | −212 (0,0005) | **sí** |
| 500 | 1.267 | 933 | −335 [−343, −327] (−26 %) | 0,0005 | sí | −179 (0,0005) | **sí** |
| 1000 | 1.216 | 959 | −257 [−282, −230] (−21 %) | 0,0005 | sí | −85 (0,011) | dudoso |

«Dudoso»: gana al azar con p < 0,05, pero no con el umbral corregido. El plan pedía «que también gane a `azar`» sin fijar
umbral, así que se dan las dos lecturas.

- **Los tamaños no son ocho pruebas independientes.** Cada grupo contiene al anterior: los 6 coches están entre los 10,
  estos entre los 20, y así hasta 1.000.
- **La media exagera el viaje típico.** Medianas, ruta rápida → QUBO: 714 → 559 s (N = 50), 708 → 576 (100),
  586 → 545 (200) y 769 → 630 (500). En N = 200 la mediana baja un 7 %, frente al 33 % de la media: casi todo el ahorro
  es de los coches que quedaban atrapados.
- **No lo paga el resto del tráfico.** El tiempo medio de los viajes de fondo también baja de N = 50 en adelante (de 6
  a 21 s, p < 0,005).
- **Viajes sin acabar.** En N ≥ 200 algunos coches no llegan en la hora simulada, y son más con la ruta rápida que con la QUBO
  (814 frente a 315 en N = 500, sumando semillas). Cuentan con el tiempo acumulado, una cota inferior, así que el
  ahorro real en esos tamaños sería, si acaso, mayor.

## De dónde sale la ganancia: sobre todo, de un cruce (a posteriori)

La auditoría señaló que una calle domina el resultado: el final de María de Molina, que en la red simulada acaba en un
cruce sin semáforo. Se añadió después una variante sin optimización, `evita_cruce`: cada coche va por su ruta más rápida
que no pase por ahí. 12 semillas.

| N | ruta rápida | esquivar el cruce | QUBO | parte de la ganancia | QUBO − esquivar [IC95] |
|---|---|---|---|---|---|
| 50 | 766 | 659 | 588 | 60 % | −71 [−81, −60] |
| 100 | 900 | 684 | 619 | 77 % | −65 [−74, −56] |
| 200 | 946 | 713 | 632 | 74 % | −81 [−89, −74] |
| 500 | 1.267 | 1.009 | 933 | 77 % | −76 [−90, −63] |

La QUBO gana a esa regla en las 12 semillas de los cuatro tamaños, así que repartir aporta algo más: entre 65 y 81 s, un
8–11 %. Es la cifra más prudente de lo que añade la optimización. La regla juega con ventaja, porque la calle se eligió
después de ver los resultados; la QUBO no sabía nada de ese cruce. No se ha comprobado si en la realidad tiene semáforo.

## Por qué no se generaliza a pocos coches

Las semillas cambian el tráfico de fondo, no el grupo. Un IC estrecho en la tabla dice «en este grupo el efecto es
estable», no «ocurre en cualquier grupo». Las 20 instancias nuevas de 6 y 8 coches miden justo eso:

| contraste (20 grupos, 6 semillas) | diferencia [IC95] | p | mejor en |
|---|---|---|---|
| QUBO − ruta rápida | +6 [−28, +39] | 0,73 | 9 de 20 |
| azar − ruta rápida | +25 [−3, +50] | 0,094 | 7 de 20 |
| navegador − ruta rápida | −11 [−40, +15] | 0,46 | 10 de 20 |
| QUBO − azar | −19 [−34, −4] | 0,029 | 15 de 20 |

- La desviación entre grupos es de 79 s sobre un viaje medio de 526 s. Con 20 grupos, el menor efecto detectable con un
  80 % de potencia es de unos **52 s (10 %)**. Un ahorro real menor pasaría desapercibido.
- El patrón tiene sentido: la QUBO manda a los coches por rutas 15–30 s más lentas en vacío. Si la ruta rápida está
  libre, eso es una pérdida segura; si está atascada, es una ganancia. En los diez grupos con el viaje más lento (más
  de 540 s) gana en 9; en los diez más rápidos, en ninguno. Es una lectura a posteriori, no un contraste previsto.
- **Las cifras de N ≥ 50 salen de una sola familia de coches.** El efecto es grande y estable ante el tráfico, pero falta
  repetirlo con otras familias para darle un valor general.

## Frente a un navegador

`navegador` elige, para cada coche y con el tráfico de los 10 minutos previos, la más rápida de sus tres rutas. Entre
N = 50 y 200 es **peor que no hacer nada** (+114 a +225 s) en la media: manda a varios coches a la vez hacia un
cruce que acaba bloqueado. En N = 50 y 100 su mediana sí mejora. La QUBO gana ahí por 290–510 s. En N ≥ 500 el navegador sí ayuda, y la QUBO le gana por 140–190 s.

No es una comparación con un navegador comercial: este decide una vez, no recalcula en marcha y no reparte.

## Con la red saturada (escala 0,15; descriptivo, 4 semillas)

Escenario de estrés previsto en el plan, sin contraste: con 4 semillas la p mínima posible es 0,125.

| N | ruta rápida | QUBO | azar | navegador |
|---|---|---|---|---|
| 6 | 2.216 | 1.270 | 1.311 | **686** |
| 20 | 1.705 | 1.304 | 1.399 | **1.050** |
| 100 | 1.631 | 1.448 | 1.548 | **1.144** |
| 500 | 1.849 | 1.494 | 1.664 | **1.336** |

El navegador gana a la QUBO en las 4 semillas de los 4 tamaños, por 157 a 585 s. Tiene sentido: cuando manda el atasco
que ya existe, saber dónde está vale más que evitar que los coches del grupo coincidan. La QUBO no ve el tráfico de
fondo. Aquí hasta N = 6 mejora mucho frente a la ruta rápida, pero no más que el azar: basta con esquivar una calle
bloqueada. La mejora natural sería alimentar la QUBO con tiempos de viaje medidos y no con los de flujo libre.

## La QPU en el simulador

`qpu` es la mejor lectura factible de C1 y C3; en N = 6 y 10 coincide con el óptimo.

| N | coste QUBO: óptimo o mejor conocido / QPU | tiempo: QUBO / QPU | QUBO − QPU (p) |
|---|---|---|---|
| 20 | 876 / 884 | 645 / 613 | +32 (0,0005) |
| 50 | 1.790 / 2.617 | 588 / 609 | −20 (0,018) |
| 100 | 4.737 / 8.535 | 619 / 669 | −50 (0,0005) |

En N = 100 la QPU cuesta un 80 % más en la QUBO y solo un 8 % más de tiempo. El coste QUBO comprime mal la
realidad: cuenta coincidencias en flujo libre, y muchas no llegan a provocar un retraso.

## Límites

- **Escala del tráfico: 0,075**, no la 0,15 de la fase 1, porque a 0,15 la red simulada se bloquea. La regla
  para elegirla está en el plan y no mira las variantes. En Madrid hay mucho más tráfico que en esta simulación.
- **Ya hay congestión de partida**: el viaje medio dura el doble que en vacío incluso con seis coches. Parte viene de
  cruces que la red de OpenStreetMap trata sin semáforo.
- Los grupos están elegidos por ser conflictivos entre sí: salen de la misma zona en cinco minutos. Con coches
  cualesquiera el efecto sería menor.
- La magnitud depende de cuándo SUMO «teletransporta» un coche atascado. Con otros umbrales (120 s, 600 s o ninguno; N = 100
  y 200, 2 semillas) la QUBO siempre gana, entre un 19 y un 42 %.
- Rutas fijas durante el viaje y tres opciones por coche.

## Auditoría

Una revisión aparte recalculó todas las cifras, repitió 30 simulaciones (idénticas) y reimplementó `azar` y
`navegador` (432 repartos, idénticos). No encontró sesgo a favor de la QUBO. Sí corrigió la primera redacción, que no
decía que los grupos están anidados ni el peso de ese cruce.
