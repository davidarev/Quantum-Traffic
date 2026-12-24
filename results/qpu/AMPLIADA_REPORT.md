# Campaña ampliada en la QPU real: etapas D, E, F y G

Plan, criterios y predicciones registrados **antes** de medir en [AMPLIADA_PLAN.md](AMPLIADA_PLAN.md).
Advantage2_system1, 22 y 23 de diciembre de 2026. La lancé yo, cada etapa una
sola vez.

Reproducir sin conexión:

```
uv run --extra bench python scripts/17_analisis_ampliada.py --stages D F E G     # criterios fijados
uv run --extra bench python scripts/23_exploratorio_ampliada.py consumo D E F G pred   # exploratorio
uv run --extra bench --extra qpu python scripts/21_postproceso_ampliado.py --stages D F E G
```

## Resumen

1. **La mejora de λ que se vio en C3 no se confirma en instancias nuevas (D).** Ni con `utc` ni con `maxj` se cumple el
   criterio. La receta «λ crítico × 1,25–1,5» queda retirada como regla general.
2. **Un anneal más largo cumple el criterio, pero el efecto solo es claro en una instancia (E).** 500 µs sube los
   aciertos de 3,5 a 5,0 % y la pausa en s = 0,45, a 4,5 %, de media en 5 instancias. El 71 % de la ganancia de 500 µs
   sale de la instancia original.
3. **La mejor cadena está entre las dos que se habían usado (F, descriptivo).** `utc` equivale a unas 2,1–2,2 veces
   `maxj`; el mejor valor medido está en maxj × 1,25–1,5. Con × 1,25 la QPU acierta el 23 % en N = 6,
   el mejor valor de todo el proyecto. En N = 20 apareció **el primer óptimo: 1 lectura de las 42.000** hechas con ese
   tamaño.
4. **En la instancia de C3, la mejora sí se reproduce unas seis horas después (G).** Las cuatro combinaciones contrastadas
   cumplen el criterio. Lo de C3 no fue suerte: es una propiedad de esa instancia que no se ha podido extender (D).
5. **Nada de esto cambia la comparación con los clásicos.** El mejor caso de la QPU en N = 6 necesita unos 37 ms de
   acceso; enumerar las 729 asignaciones, 0,1 ms.

## Consumo

| etapa | llamadas | lecturas | QPU medida | estimada |
|---|---|---|---|---|
| D | 3.200 / 3.200 | 320.000 | 153,76 s | 156,12 s |
| F | 360 / 360 | 36.000 | 17,23 s | 17,79 s |
| E | 800 / 800 | 80.000 | 46,48 s | 47,28 s |
| G | 240 / 240 | 24.000 | 11,19 s | 11,65 s |

Ninguna llamada repetida ni fallida, un fichero completo por llamada y ninguna por encima de su estimación. Acumulado de
la campaña según el registro: **276,97 s**, bajo el tope de 300 s.

## D: ¿se repite la mejora de λ en instancias nuevas? No

20 instancias (10 de N = 6 y 10 de N = 8), 16 lotes por configuración. p_opt medio de la banda λ crítico × 1,25 y × 1,5
frente a sus dos extremos. La unidad es la instancia. «Se confirma» exige diferencia positiva y p < 0,0125 frente a
**los dos**.

| cadena | banda | frente a crítico + 1 s | frente a max-min | resultado |
|---|---|---|---|---|
| `utc` | 1,79 % | +0,38 puntos (p = 0,025; 12 de 20) | +0,98 (p = 0,0001; 16 de 20) | **no se confirma** |
| `maxj` | 2,08 % | +0,84 (p = 0,17; 13 de 20) | +0,58 (p = 0,38; 8 de 20) | **no se confirma** |

p_opt medio en % / factibles en %:

| N | cadena | crítico | × 1,25 | × 1,5 | × 2 | max-min |
|---|---|---|---|---|---|---|
| 6 | `utc` | 1,67 / 41 | 1,96 / 68 | 1,74 / 82 | 1,07 / 93 | 1,21 / 90 |
| 6 | `maxj` | 1,73 / 41 | 1,72 / 64 | 1,63 / 73 | 1,22 / 84 | 1,75 / 85 |
| 8 | `utc` | 1,15 / 26 | 1,91 / 52 | 1,57 / 71 | 1,31 / 85 | 0,42 / 91 |
| 8 | `maxj` | 0,76 / 23 | 1,86 / 40 | 3,11 / 54 | 3,99 / 78 | 1,26 / 86 |

- **La instancia de C3 no era representativa.** Allí la QPU acertaba entre el 10 y el 13 % en la banda; en las nuevas
  de N = 6, menos del 2 % de media. No se ha podido confirmar que la mejora se extienda a otras.
- **«No se confirma» no es «se demuestra que no hay efecto».** Con `utc` la mejora apunta en la dirección esperada
  (IC95 +0,10 a +0,70 puntos), pero es pequeña y se queda fuera del umbral. La predicción del sustituto era esta:
  que no se confirmaría.
- **Con `maxj` manda la instancia.** Dos de N = 8 (`w3300` y `w4500`) aportan casi toda la diferencia. En N = 8 el mejor
  valor medido es × 2 (3,99 %), fuera de la banda.

*Exploratorio (no estaba en el criterio).* En 3 de las 20 instancias el valor × 1,5 cae por encima de max-min, así que
la «banda» no queda entre los extremos. Con las 17 en las que sí, `utc` frente a crítico da +0,43 (p = 0,030): tampoco
pasa el umbral. La permutación exacta (2²⁰ signos) da p equivalentes.

## E: tiempo de anneal y pausa

5 instancias, λ crítico × 1,25, `maxj`, 20 lotes. Emparejado por instancia y lote frente a 20 µs. «Mejora» exige
p < 0,0071 (0,05/7).

| programa | p_opt % | diferencia | p | mejor en | resultado | aciertos por s de QPU |
|---|---|---|---|---|---|---|
| 1 µs | 2,13 | −1,41 | < 0,0001 | 0 de 5 | peor | 46 |
| 5 µs | 2,71 | −0,83 | 0,0020 | 2 de 5 | peor | 59 |
| **20 µs** (base) | 3,54 | | | | | 74 |
| 100 µs | 4,35 | +0,81 | 0,010 | 5 de 5 | no pasa | 78 |
| 500 µs | 4,97 | +1,43 | < 0,0001 | 4 de 5 | **mejora** | 52 |
| pausa s = 0,25 | 3,42 | −0,12 | 0,73 | 3 de 5 | no | 59 |
| pausa s = 0,35 | 3,76 | +0,22 | 0,37 | 4 de 5 | no | 65 |
| pausa s = 0,45 | 4,50 | +0,96 | 0,0044 | 4 de 5 | **mejora** | 78 |

- La tendencia con el tiempo es regular: más lento, más aciertos.
- **Por segundo de QPU no compensa** llegar a 500 µs (52 aciertos/s frente a 74). La pausa en 0,45 y los 100 µs quedan al
  nivel de la base; las otras dos pausas, por debajo. Con llamadas de 100 lecturas manda la programación; con más lecturas por llamada, un anneal
  largo saldría aún peor.
- **El efecto solo se ve con claridad en `n6_k3`**, la instancia original (500 µs: 10,7 → 15,8 %, p = 0,0001). Sin ella, las
  otras cuatro juntas dan p = 0,08 para 500 µs y p = 0,05 para la pausa. En las dos de N = 8 hay 5 aciertos o menos por
  programa: no dicen nada.
- **No se puede atribuir la mejora a la pausa.** Los programas con pausa duran 120 µs, y el de s = 0,45 no se distingue
  de un anneal lineal de 100 µs (4,50 frente a 4,35 %, p = 0,69). Puede ser solo el mayor tiempo total.
- El criterio une los 100 pares instancia × lote, así que una sola instancia fuerte basta para cumplirlo. Es lo que se
  fijó y se respeta, pero después de lo ocurrido con D conviene leerlo con esa cautela.

## F: chain strength (descriptivo, sin test)

λ crítico × 1,5, 20 lotes. p_opt % / factibles % / cadenas rotas %.

| × maxj | N = 6 | N = 10 | N = 20 |
|---|---|---|---|
| 0,5 | 0 / 11 / 18 | 0 / 0,2 / 25 | 0 / 0 / 24 |
| 0,75 | 2,1 / 41 / 8,6 | 0 / 0,2 / 15 | 0 / 1,5 / 6,7 |
| 1 | 13,9 / 89 / 1,1 | 0,1 / 3,9 / 8,5 | 0 / 48 / 1,5 |
| **1,25** | **23,3 / 90 / 0,3** | **1,1** / 52 / 2,2 | 0 / **77** / 0,3 |
| 1,5 | 20,4 / 83 / 0,1 | 0,8 / **76** / 0,3 | **0,05** / 75 / 0,04 |
| 2 | 15,8 / 70 / 0 | 0,5 / 68 / 0 | 0 / 64 / 0 |

- Por debajo de × 1 las cadenas se rompen y casi nada sirve. El máximo medido está hacia
  × 1,25–1,5; el sustituto lo ponía algo antes en N = 6 (× 1–1,25).
- En N = 6, los intervalos de × 1,25 (20,2–26,3 %) y × 1,5 (17,6–23,2 %) se solapan: no se puede decir cuál es mejor.
- **El óptimo de N = 20** (coste 876,27, probado con CP-SAT) salió una vez, con × 1,5. Se reconstruyó desde los espines
  y se recalculó con la matriz: es el reparto óptimo exacto. Con una sola lectura, la tasa real podría estar entre
  casi cero y el 0,3 % en esa configuración. Corrige la frase «0 óptimos en N ≥ 20» de los informes anteriores, que era
  cierta con los datos de entonces.
- Hay una sola instancia por tamaño y el máximo se elige a posteriori. En N = 10 la diferencia entre × 1,25 y × 1,5 son
  22 aciertos frente a 16, y N = 6 es la instancia «fácil» de C3. Falta comprobarlo en otras.

## G: ¿se reproduce C3? En su instancia, sí

Las 12 configuraciones de C3 en N = 6, con los mismos 20 gauges. C3 se midió el 22 de diciembre entre las 17:47 y las 18:03
UTC; G, el 23 entre las 00:00 y las 00:03. **Es otra fecha, pero solo seis horas después**: el plan pedía «al menos un
día» y también «no antes del 23 en UTC», y se cumplió lo segundo. Como prueba de estabilidad a largo plazo vale poco.

«Mejora» exige más p_opt que los dos extremos con p < 0,00625 (0,05/8) frente a ambos.

| cadena | λ | G % | C3 % | p frente a crítico | p frente a max-min | mejora |
|---|---|---|---|---|---|---|
| `utc` | × 1,25 | 12,5 | 10,4 | 0,0024 | < 0,0001 | **sí** |
| `utc` | × 1,5 | 13,1 | 12,0 | 0,0002 | < 0,0001 | **sí** |
| `maxj` | × 1,25 | 12,2 | 12,7 | 0,0001 | < 0,0001 | **sí** |
| `maxj` | × 1,5 | 13,8 | 11,7 | < 0,0001 | < 0,0001 | **sí** |

- El script fijado contrasta esas cuatro combinaciones, con el umbral de las ocho de C3. *Exploratorio*: en las otras cuatro
  pasa lo mismo que en C3 (mejora `maxj` × 2; no `utc` × 2 ni las dos × 3). Coinciden las ocho.
- *Exploratorio*: G acierta algo más que C3 en conjunto, +1,3 puntos [+0,6, +1,9] de media en las 12 configuraciones (p = 0,001). El
  procesador no se comporta exactamente igual de una sesión a otra, así que comparar valores absolutos de sesiones distintas
  exige cuidado. Afecta a F, cuyo 23 % se midió en otra sesión que C3.

## Postproceso (exploratorio)

Reparar cada lectura y aplicar búsqueda local 1-opt. Porcentaje que acaba en el óptimo; medias de D sobre las cinco λ:

| instancias nuevas | QPU | azar | marginales | SA, 1.000 barridos |
|---|---|---|---|---|
| N = 6 `utc` | 15,8 | 16,4 | 16,3 | 20,3 |
| N = 6 `maxj` | 14,8 | 16,4 | 15,2 | 20,1 |
| N = 8 `utc` | 36,2 | 36,3 | 36,0 | 39,8 |
| N = 8 `maxj` | 44,0 | 36,4 | 42,5 | 39,5 |

«Marginales» sortea cada variable por separado con la frecuencia que tuvo en las lecturas: conserva el sesgo de cada
qubit y borra la relación entre ellos.

- **La ventaja frente al azar que se veía en la instancia original desaparece en las nuevas.** Con tres de las cuatro
  combinaciones, empezar en una lectura de la QPU da lo mismo, de media, que empezar en un reparto al azar. Por instancia varía
  entre unos 11 puntos menos y 20 más.
- En N = 8 `maxj` la QPU va por delante (+7,6 puntos, p = 0,13 entre instancias), pero los marginales explican casi todo.

## Predicciones frente a lo medido

El sustituto clásico (σ = 0,01) acertó lo principal: que D no se confirmaría y, a grandes rasgos, dónde está la mejor cadena. Error absoluto
medio de p_opt: 0,7 puntos en D, 1,9 en F y 1,6 en E; correlación entre configuraciones, 0,89–0,92. En E no modela el
tiempo de anneal, así que no podía anticipar la mejora. En F se quedó corto en N = 6: predijo un máximo del 13–14 %
y se midió un 23 %.

## Límites

- Un solo procesador, un embedding fijo por instancia y pocas horas de medidas: D, F y E se hicieron en 50
  minutos seguidos y G poco después.
- Instancias de 6 y 8 vehículos elegidas por conflictivas dentro de su franja.
- «λ crítico» exige resolver antes el problema de forma exacta. No es una receta que se pueda usar en la práctica.

## Qué convendría medir (no se ha lanzado)

1. La cadena × 1,25–1,5 en las 20 instancias nuevas, con la instancia como unidad. Es la pregunta de más valor.
2. Si un anneal de 100–500 µs ayuda en instancias que no sean la original.

## Auditoría y correcciones

Una revisión aparte rehízo las 436.000 lecturas de D, E y F desde los espines, sin ninguna discrepancia, y volvió a
probar los óptimos. Corrigió la primera redacción de este informe: decía que convenía una cadena «más fuerte que la de
C3» (falso: `utc` ya lo era más), atribuía la mejora de E a las cinco instancias y a la pausa, y daba los aciertos por
segundo con el tiempo estimado y no con el medido. La etapa G se midió después: sus
24.000 lecturas se rehicieron desde los espines, sin discrepancias, pero sin una revisión aparte.
