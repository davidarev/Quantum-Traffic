# Memoria del proyecto: ¿puede un ordenador cuántico repartir mejor los coches?

## En una frase

Cogí datos de tráfico reales de una zona de Madrid, convertí la pregunta «¿por dónde debe ir cada coche?» en un problema
matemático, lo resolví en un ordenador cuántico de D-Wave y comparé el resultado con lo que consigue un portátil.
**Ganó el portátil.** Esta memoria explica cómo lo comprobé y por qué.

Demo interactiva: <https://quantum.davidarevalo.com/traffic/>

## El problema

A las ocho y media, tu aplicación de mapas te manda por el camino más rápido. A ti y a todos los demás. Cuando demasiada
gente coge el mismo camino «rápido», deja de serlo.

La alternativa es repartir: que algunos coches den un pequeño rodeo para que, en conjunto, todos lleguen antes. El
número de repartos posibles se dispara enseguida:

| Coches (con 3 rutas cada uno) | Repartos posibles |
|---|---|
| 6 | 729 |
| 20 | unos 3.500 millones |
| 100 | un número de 48 cifras |

No se pueden probar todos. Hace falta una forma lista de buscar.

El planteamiento parte del artículo de R. Rusnáková, M. Chovanec y J. Gazda, *Quantum Annealing for Realistic Traffic
Flow Optimization: Clustering and Data-Driven QUBO* ([arXiv:2510.06053](https://arxiv.org/abs/2510.06053)).

## Qué es un ordenador cuántico de recocido

No es un ordenador más rápido para todo. Es una máquina especializada en una sola tarea: buscar la combinación de menor
coste entre muchísimas.

Imagina un paisaje de montañas y valles en el que cada punto es un reparto y la altura es lo mal que funciona. Buscamos
el valle más hondo. La máquina deja que un sistema físico «se asiente» en un valle. No siempre cae en el más hondo, así
que se repite muchas veces y se mira la mejor respuesta. Cada respuesta se llama **lectura**.

## Cómo lo hice

### 1. Datos reales

- **Calles:** [OpenStreetMap](https://www.openstreetmap.org/copyright), un mapa libre.
- **Tráfico:** los sensores que el Ayuntamiento de Madrid publica en su [portal de datos abiertos](https://datos.madrid.es).
- **Zona:** Salamanca, Chamberí y Retiro, un cuadrado de unos 3,4 × 3,3 km con muchas calles alternativas.
- **Día:** el martes 27 de octubre de 2026, un laborable típico de ese mes.

### 2. Una ciudad virtual

Con esas calles y sus semáforos monté la zona en [SUMO](https://eclipse.dev/sumo/), un simulador de tráfico: 4.355
tramos de calle y 282 cruces con semáforo. Después generé coches hasta que los recuentos simulados se parecieron a los
de los sensores.

Aquí apareció el primer límite. Con todo el tráfico medido, la ciudad simulada se bloquea por completo. Solo reproduce
bien los sensores con alrededor de un **15 %** del volumen real. La causa no la he identificado.

### 3. Coches y rutas

De los coches que salen entre las 08:30 y las 08:35 (unos 5.000) elegí grupos de **6 a 1.000**. No son coches
cualesquiera: se eligen los que más se estorban entre sí, para que repartirlos tenga sentido.

Cada coche tiene **tres rutas**: la más rápida y dos alternativas algo más lentas.

### 4. La fórmula

El coste de un reparto suma dos cosas:

- lo que pierde cada coche por dar un rodeo, y
- una penalización cada vez que dos coches coinciden en la misma calle en el mismo momento.

Además hay una regla obligatoria: **cada coche toma exactamente una ruta**. La máquina cuántica solo entiende fórmulas
de decisiones de sí o no, sin reglas obligatorias (el formato se llama **QUBO**). Por eso la regla se convierte en un
castigo añadido al coste, cuyo peso se llama **λ** (lambda). Si λ es pequeño, la máquina hace trampas; si es muy grande,
tapa las diferencias entre un reparto bueno y uno regular.

### 5. Primero, en un ordenador normal

Antes de usar la máquina cuántica resolví los mismos problemas en un portátil, con varios métodos:

- **Probar todos los repartos**, posible solo con muy pocos coches.
- **CP-SAT**, un buscador exacto de Google: da el mejor reparto, y lo demuestra, hasta 50 coches.
- **Una heurística a medida**: repartir coche a coche y después ir haciendo mejoras. Es la que mejor funciona.
- **Recocido simulado y búsqueda tabú**, métodos de propósito general.

### 6. En el ordenador cuántico

Usé el procesador **Advantage2** de D-Wave, a través de internet. El tiempo disponible es limitado, así que cada tanda se
ensayó antes en simulación y se anotó de antemano qué se esperaba obtener y, en las preguntas clave, con qué criterio se
daría algo por confirmado.

| Tanda | Qué preguntaba | Lecturas |
|---|---|---|
| Prueba | ¿Funciona todo el circuito? | 100 |
| [C1](results/qpu/C1_REPORT.md) | ¿Hasta qué tamaño responde, de 6 a 100 coches? | 28.000 |
| [C3](results/qpu/C3_REPORT.md) | ¿Cuál es el mejor peso λ? | 72.000 |
| [Ampliada](results/qpu/AMPLIADA_REPORT.md) | ¿Se repite en otros grupos? ¿Ayudan otros ajustes? | 460.000 |

En total, unas 560.000 lecturas y **277 segundos** de tiempo de procesador.

El procesador tiene algo más de 4.500 qubits, pero no están todos conectados entre sí. Para representar una decisión
conectada con muchas otras hay que unir varios qubits en una **cadena**. Por eso el problema más grande que cupo fue el
de 100 coches, con cadenas de hasta 17 qubits.

### 7. ¿Se llega antes de verdad?

El coste de la fórmula no es un tiempo de viaje. Por eso probé los repartos en la ciudad virtual, donde los coches sí se
estorban, y medí cuánto tardan. Fueron 900 simulaciones ([informe](results/sumo/REPORT.md)).

## Qué salió

### ¿Gana el ordenador cuántico? No

| Coches | Ordenador cuántico | Portátil |
|---|---|---|
| 6 | Encuentra el mejor reparto | Lo encuentra en menos de una milésima de segundo |
| 10 | Lo encuentra pocas veces | Lo encuentra en milisegundos |
| 20 | Una sola vez en 42.000 lecturas | Lo encuentra en milisegundos |
| 50 | Nunca; su mejor lectura queda un 46 % por encima | Lo encuentra en milisegundos |
| 100 | Nunca; apenas mejora a elegir al azar | Queda a un 0,2 % de la mejor solución conocida en una décima de segundo |

**La explicación más probable** es la regla «cada coche, una sola ruta». El castigo que la impone ocupa casi todo el
margen de precisión del procesador, y las diferencias pequeñas entre repartos se pierden en el ruido. Los métodos que
respetan la regla por construcción no pagan ese precio: incluso en el portátil, resolver la fórmula con castigo da peores
resultados que resolver el problema directamente.

### Un ajuste que parecía bueno

Subir λ entre un 25 y un 50 % por encima del mínimo necesario hacía que la máquina acertara bastante más en el primer
grupo de 6 coches (del 6–7 % al 10–13 % de las lecturas), y horas después volvió a ocurrir. Pero al probarlo en
**20 grupos nuevos** no superó el criterio que había fijado antes de medir. Era una propiedad de aquel grupo, no una
regla.

### ¿Sirve repartir los coches? Sí, con matices

En la ciudad virtual, con grupos de 50 a 500 coches, repartir redujo el tiempo medio de viaje **entre un 23 y un 33 %**
frente a «todos por la ruta más rápida». Pero:

- La mayor parte de la mejora (del 60 al 77 %) se consigue solo evitando **un cruce que se atasca**. Calcular el mejor
  reparto añade entre un 8 y un 11 %.
- Con **muy pocos coches** (6 u 8) no se nota nada.
- Con la ciudad **casi colapsada**, un navegador sencillo que mira los atascos lo hace mejor que mi fórmula.
- Los repartos de estas cifras los calculan los métodos normales. No hace falta nada cuántico.

## Qué no demuestra este proyecto

- No dice que la computación cuántica no sirva. Dice que, **para este problema, con esta formulación, esta máquina y
  hoy**, no compensa.
- Es **una zona** de Madrid, **un día** y grupos de coches elegidos porque se estorban mucho.
- Los grupos grandes del simulador están anidados (cada uno contiene al anterior), así que no son pruebas independientes.
- El simulador solo aguanta una parte del tráfico real.
- D-Wave ofrece además un servicio híbrido, que combina ordenadores normales y cuánticos y admite reglas obligatorias.
  Dejé el problema formulado y comprobado en local, pero no lo he ejecutado: el tiempo disponible no lo incluía.

## Lo que me llevo

- **Un buen resultado en un caso no es una regla.** Hay que repetirlo en casos nuevos.
- **Hay que comparar con un rival serio.** «La máquina cuántica lo resuelve» no significa nada si un portátil lo hace
  antes.
- **La forma de plantear el problema pesa tanto como la máquina.**
- **Contar lo que no funciona** también es un resultado.

## Pruébalo

En la [demo](https://quantum.davidarevalo.com/traffic/) puedes elegir tú la ruta de seis coches y ver cuánto cuesta cada
reparto, además de recorrer la ciudad en 3D: el suelo es el mapa y **la altura es el tiempo**, así que un coche parado en
un atasco dibuja una columna vertical.

Para ejecutar el código, ver el [README](README.md).

## Palabras que aparecen

| Palabra | Qué significa |
|---|---|
| **QPU** | El procesador cuántico. |
| **Qubit** | La pieza básica de ese procesador. |
| **Cadena** | Varios qubits unidos que representan una sola decisión. |
| **Lectura** | Cada respuesta que devuelve el procesador. |
| **QUBO** | El formato de fórmula que entiende la máquina: decisiones de sí o no y el coste de combinarlas. |
| **λ (lambda)** | Cuánto pesa el castigo por saltarse la regla «una ruta por coche». |
| **Óptimo** | El mejor reparto posible. |
| **SUMO** | El simulador de tráfico: la ciudad virtual. |
