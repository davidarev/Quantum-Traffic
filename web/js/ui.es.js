// Textos en español que pone el JavaScript. Misma forma que ui.en.js (lo comprueba tests/test_web_i18n.py).
// El resto de textos está en index.html. Los de las campañas salen de results/qpu/AMPLIADA_REPORT.md y
// results/sumo/REPORT.md.
export default {
  pct: ' %',
  views: { map: 'Mapa', time: 'Tiempo' },
  play: 'Reproducir',
  pause: 'Pausar',

  hero: {
    time: 'La altura es el tiempo: cada coche va por la calle y deja un hilo que sube. En ámbar, dos coches en el mismo sitio a la misma hora. Arrastra para girar.',
    map: 'Visto desde arriba, cada coche deja su estela sobre la calle. En ámbar, los tramos en que iba pegado a otro.',
  },

  game: {
    routesOf: (car) => `Ruta del coche ${car}`,
    route: (route) => `Ruta ${route}`,
    freeFlow: (s) => `${s} s en flujo libre`,
    to: (street) => `Hasta ${street}`,
    optimal: 'Es el óptimo: ningún reparto cuesta menos.',
    times: (x, best) => `${x} veces el óptimo (${best}).`,
    above: (pct, best) => `Un ${pct} % por encima del óptimo (${best}).`,
    detour: (s) => `+${s} s de rodeo`,
    fastest: 'la más rápida',
    solved: (moves, ok) => `Recocido simulado en tu navegador: ${moves} movimientos. ${ok ? 'Ha llegado al óptimo.' : 'Esta vez se ha quedado cerca; vuelve a probar.'}`,
  },

  matrix: {
    variable: (car, route) => `coche ${car}, ruta ${route}`,
    detour: (s) => `rodeo ${s} s − λ`,
    twoRoutes: (car, penalty) => `coche ${car}: dos rutas a la vez\npenalización 2λ = ${penalty}`,
    overlap: (times, s) => `coinciden ${times} ${times === 1 ? 'vez' : 'veces'}: ${s} s`,
    noOverlap: 'no coinciden',
    presets: ['Mínima válida', '× 1,25', 'Cota max-min', 'Fórmula del paper'],
    caption: 'Azul: la regla «una ruta por coche». Ámbar: conflictos de tráfico. Pasa el cursor o el dedo por una casilla para ver qué coches chocan.',
  },

  chip: {
    whole: (total, used) => `Los ${total} qubits operativos del Advantage2 y, en azul claro, los ${used} que usa este problema.`,
    detail: 'Detalle de la zona usada. Puntos grandes: uniones dentro de una cadena. Puntos pequeños: conflictos y penalizaciones. Señala un qubit para ver su variable.',
    oneQubit: 'un qubit',
    chain: (n) => `cadena de ${n} qubits`,
  },

  reads: {
    lams: { critical: 'mínima', 'critical_x1.25': '× 1,25', 'critical_x1.5': '× 1,5', critical_x2: '× 2', critical_x3: '× 3', maxmin: 'max-min', current: 'del paper' },
    strength: { maxj: 'cadenas flojas', utc: 'cadenas fuertes' },
    optimal: 'óptimo',
    invalid: 'no válida',
    xlabel: 'coste respecto al óptimo',
    note: (opt, bad) => `${opt} % de las lecturas son el óptimo; ${bad} % no son válidas (algún coche sin ruta o con dos).`,
  },

  results: {
    qpuBest: 'Mejor lectura de la QPU',
    random: 'Mejor de 1.000 al azar',
    classical: 'Heurística clásica, 0,1 s',
    lamMaxmin: 'λ max-min',
    lamCritical: 'λ mínima',
    cars: 'coches',
    xlabel: 'número de coches',
  },

  replication: {
    maxj: 'Cadenas flojas',
    utc: 'Cadenas fuertes',
    xlabel: 'penalización λ',
    title: 'Creí haber encontrado un truco. Solo valía para mi grupo',
    body: [
      'En mi primer grupo de seis coches, subir λ entre un 25 y un 50 % por encima del mínimo multiplicaba los aciertos por entre 1,5 y 2. Parecía una receta.',
      'Antes de darla por buena fijé un criterio y la probé en veinte grupos nuevos, con 320.000 lecturas. No lo cumple. Con cadenas fuertes hay una mejora pequeña que se queda corta (p = 0,025, hacía falta 0,0125). Con las flojas, el resultado depende de dos o tres grupos.',
      'No fue suerte: repetí la medida horas después en mi primer grupo y volvió a salir. Pero ese grupo era fácil: con ese ajuste acertaba entre el 10 y el 13 % de las lecturas; en los nuevos, alrededor del 2 %.',
    ],
    caption: 'Lecturas que dan el óptimo, media de veinte grupos nuevos de seis y ocho coches. Las líneas unen valores de λ de menor a mayor; max-min es la cota que se puede calcular sin resolver antes el problema.',
  },

  sim: {
    arms: { egoista: 'Todos por la rápida', qubo: 'Reparto de la QUBO' },
    canvas: (name) => `Simulación de cien coches: ${name}`,
    mean: ' min de media',
    onNet: ' en la red, ',
    stopped: ' casi parados',
    junction: 'Final de María de Molina',
  },

  sumo: {
    arms: { qubo: 'QUBO', azar: 'al azar', navegador: 'navegador' },
    armIds: { qubo: 'qubo', azar: 'azar', navegador: 'navegador' },
    cars: (n) => `${n} coches`,
    seeds: (n) => `${n} semillas`,
    xlabel: 'segundos (menos es mejor)',
    label: 'Cambio en el tiempo medio de viaje por tamaño y variante',
    head: ['coches', 'variante', 'todos por la rápida', 'variante', 'cambio', 'p'],
    lead: 'La QUBO trabaja con coches que nunca se frenan entre sí. Para saber si sus rutas ahorran tiempo hay que ponerlas en un simulador donde los coches sí se estorban. Lo hice en 900 simulaciones.',
    mapCaption: 'Los mismos cien coches con el mismo tráfico alrededor (que no se dibuja). La altura es el tiempo: el hilo de un coche sube mientras circula y, si se para, sube en vertical. En rojo, los tramos a menos de 5 km/h. Es una de las doce simulaciones.',
    chartCaption: 'Media de doce simulaciones por tamaño, con intervalo del 95 %. «Al azar» reparte sin optimizar; «navegador» manda a cada coche por la ruta que iba mejor en los diez minutos anteriores.',
    body: [
      'Con cincuenta coches o más, el reparto recorta entre un 21 y un 33 % el tiempo de viaje. Entre 50 y 500 gana también, con claridad, a repartir al azar.',
      'Con un matiz grande: entre el 60 y el 77 % de esa ganancia se consigue solo con esquivar un cruce que se bloquea. Lo que añade optimizar, frente a esa regla tan simple, es entre un 8 y un 11 %.',
      'El navegador sale mal entre 50 y 200: manda a varios coches a un cruce que acaba bloqueado. Pero con el doble de tráfico, y la red casi bloqueada, se da la vuelta: gana el navegador, porque ve los atascos y la QUBO no.',
      'Con pocos coches no hay efecto que contar. En veinte grupos de seis y ocho la diferencia media es de 6 segundos a peor, dentro del ruido. Con tan pocos solo vería un cambio de unos 50 segundos.',
      'Cada grupo contiene al anterior y se eligieron por conflictivos: es una sola prueba que crece, no ocho. Las rutas las calculó un algoritmo clásico, así que el mérito es de repartir bien, no del procesador cuántico.',
    ],
  },

  charts: {
    table: 'Ver los datos en tabla',
    ofReads: (label) => `${label} (% de las lecturas)`,
    cars: (n) => `${n} coches`,
    noData: 'sin dato',
  },

  conclusions: [
    ['Repartir funciona. Lo cuántico no hacía falta', 'El reparto acorta los viajes en el simulador cuando hay muchos coches, aunque buena parte del ahorro sale de un solo cruce. Lo calcula mejor y antes un algoritmo clásico: con cincuenta coches da el óptimo en unos milisegundos.'],
    ['La regla pesa más que el problema', 'Es la explicación más probable: obligar a que cada coche tenga una sola ruta se come casi todo el rango del chip. Los algoritmos que respetan la regla de serie no pagan ese precio.'],
    ['Un buen resultado en un caso es una pista', 'El ajuste de λ que brillaba en mi primer grupo no superó la prueba en veinte grupos nuevos.'],
    ['La máquina llega lejos muy pocas veces', 'Con veinte coches encontró el óptimo en 1 de 42.000 lecturas. Con cincuenta o más, en ninguna.'],
  ],
};
