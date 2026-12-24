# Validación en SUMO: diseño y criterio (escrito el 2026-12-23, antes de medir)

**Pregunta.** La QUBO minimiza un coste construido con trayectorias en flujo libre. ¿Sus rutas reducen el
tiempo de viaje cuando los coches interactúan de verdad en un simulador microscópico?

Script: `scripts/20_validacion_sumo.py`. Solo CPU.

## Diseño

- Fondo: la demanda calibrada de Madrid, adelgazada, sin los vehículos de las instancias. Los N vehículos de
  la instancia se añaden en su instante real de salida.
- Emparejado: con la misma semilla, todas las variantes comparten fondo, estado inicial y aleatoriedad.
- Variantes: `egoista` (todos por la más rápida en flujo libre), `qubo` (mejor solución clásica; óptimo probado
  en N ≤ 50), `qpu` (mejor lectura de C1/C3 si difiere de la anterior), `azar` (una de las 3 rutas) y
  `navegador` (de las 3, la más rápida según el tráfico simulado de los 10 minutos previos).
- Medida: tiempo de viaje medio de los N vehículos, con la espera para entrar en la red. Una hora de
  simulación; los viajes sin acabar cuentan con el tiempo acumulado (cota inferior) y se declaran.

## Escala del tráfico de fondo

La fase 1 eligió 0,15 por el criterio GEH. Un piloto mostró que a esa escala la red simulada **se bloquea**: 30
minutos después de acabar la demanda queda sin terminar el 11–12 % de los viajes de fondo. En N = 6, casi todo
el tiempo perdido estaba en una sola arista (Claudio Coello antes de Goya, un cruce que el modelo trata sin
semáforo). Ahí cualquier ruta que esquive el bloqueo gana, sin mérito de la optimización.

Regla, que no mira ninguna comparación entre variantes: la mayor escala probada en la que el fondo solo deja sin
acabar < 0,5 % de los viajes.

| escala | sin acabar (2 semillas) |
|---|---|
| 0,05 | 0,0 / 0,0 % |
| **0,075** | **0,3 / 0,0 %** |
| 0,10 | 3,1 / 2,1 % |
| 0,125 | 7,7 / 6,9 % |
| 0,15 | 12,5 / 10,8 % |

Escala principal: **0,075**. La 0,15 queda como escenario de estrés, descriptivo.

## Criterio

- **Principal, por tamaño** (N = 6 … 1000, 12 semillas): `qubo` − `egoista`. «Mejora» si la diferencia es
  negativa y p < 0,05/8 (permutación exacta de signos entre semillas).
- **Principal, instancias pequeñas** (las 20 nuevas de N = 6 y 8, 6 semillas): la unidad es la instancia;
  p < 0,05. Dice si lo que pase en N = 6 se puede generalizar.
- **Atribución**: aunque `qubo` gane a `egoista`, solo se atribuye a la optimización si también gana a `azar`. La
  comparación con `navegador` dice si compensa frente a lo que ya hace un GPS.
- Secundario: efecto sobre el tráfico de fondo y relación entre coste QUBO y tiempo simulado.

## Qué se espera

- **N = 6–20: el efecto de la interacción debería ser casi imperceptible.** Son 6–20 coches entre unos 1.000 que
  salen en el mismo cuarto de hora, y la QUBO los manda por rutas unos 15–30 s más lentas en flujo libre. Si
  aparece una diferencia grande, la causa más probable es que la ruta rápida cruce un punto atascado.
- **N ≥ 200:** el grupo ya pesa como el fondo que sale en su franja, y repartirlo debería ayudar frente a
  `egoista`. No está claro que gane a `navegador`, que ve el atasco real.

## Lo que ya se había visto al escribir esto

Pilotos con las semillas 97–99, que no entran en el análisis: a escala 0,15, `egoista` y `qubo` en N = 6, 200 y
1000, y las cuatro variantes en N = 6, 20 y 200 (con la semilla 99, `qubo` ganaba a `egoista` y perdía frente a
`navegador`); a 0,075, solo `egoista`.
