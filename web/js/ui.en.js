// Textos en inglés que pone el JavaScript. Misma forma que ui.es.js (lo comprueba tests/test_web_i18n.py).
// El resto de textos está en en/index.html. Los nombres de calles no se traducen.
export default {
  pct: '%',
  views: { map: 'Map', time: 'Time' },
  play: 'Play',
  pause: 'Pause',

  hero: {
    time: 'Height is time: each car drives along the street and leaves a thread that rises. In amber, two cars in the same place at the same time. Drag to rotate.',
    map: 'Seen from above, each car leaves its trail on the street. In amber, the stretches where it was right up against another one.',
  },

  game: {
    routesOf: (car) => `Route for car ${car}`,
    route: (route) => `Route ${route}`,
    freeFlow: (s) => `${s} s in free flow`,
    to: (street) => `To ${street}`,
    optimal: 'This is the optimum: no assignment costs less.',
    times: (x, best) => `${x} times the optimum (${best}).`,
    above: (pct, best) => `${pct}% above the optimum (${best}).`,
    detour: (s) => `+${s} s detour`,
    fastest: 'the fastest',
    solved: (moves, ok) => `Simulated annealing in your browser: ${moves} moves. ${ok ? 'It reached the optimum.' : 'It got close this time; try again.'}`,
  },

  matrix: {
    variable: (car, route) => `car ${car}, route ${route}`,
    detour: (s) => `detour ${s} s − λ`,
    twoRoutes: (car, penalty) => `car ${car}: two routes at once\npenalty 2λ = ${penalty}`,
    overlap: (times, s) => `they meet ${times} ${times === 1 ? 'time' : 'times'}: ${s} s`,
    noOverlap: 'they never meet',
    presets: ['Lowest valid', '× 1.25', 'Max-min bound', "Paper's formula"],
    caption: 'Blue: the “one route per car” rule. Amber: traffic conflicts. Hover or touch a cell to see which cars clash.',
  },

  chip: {
    whole: (total, used) => `The ${total} working qubits of Advantage2 and, in light blue, the ${used} this problem uses.`,
    detail: 'Close-up of the area in use. Large dots: links within a chain. Small dots: conflicts and penalties. Point at a qubit to see its variable.',
    oneQubit: 'one qubit',
    chain: (n) => `chain of ${n} qubits`,
  },

  reads: {
    lams: { critical: 'lowest', 'critical_x1.25': '× 1.25', 'critical_x1.5': '× 1.5', critical_x2: '× 2', critical_x3: '× 3', maxmin: 'max-min', current: 'from the paper' },
    strength: { maxj: 'weak chains', utc: 'strong chains' },
    optimal: 'optimum',
    invalid: 'invalid',
    xlabel: 'cost relative to the optimum',
    note: (opt, bad) => `${opt}% of the reads are the optimum; ${bad}% are invalid (some car has no route, or two).`,
  },

  results: {
    qpuBest: 'Best QPU read',
    random: 'Best of 1,000 at random',
    classical: 'Classical heuristic, 0.1 s',
    lamMaxmin: 'λ max-min',
    lamCritical: 'λ lowest',
    cars: 'cars',
    xlabel: 'number of cars',
  },

  replication: {
    maxj: 'Weak chains',
    utc: 'Strong chains',
    xlabel: 'penalty λ',
    title: 'I thought I had found a trick. It only worked for my group',
    body: [
      'In my first group of six cars, raising λ 25 to 50% above the minimum multiplied the hits by 1.5 to 2. It looked like a recipe.',
      'Before accepting it I set a criterion and tested it on twenty new groups, with 320,000 reads. It does not meet it. With strong chains there is a small improvement that falls short (p = 0.025, it needed 0.0125). With weak ones, the result depends on two or three groups.',
      'It was not luck: I repeated the measurement hours later on my first group and it came out again. But that group was easy: with that setting, 10 to 13% of the reads were right; in the new ones, around 2%.',
    ],
    caption: 'Reads that give the optimum, averaged over twenty new groups of six and eight cars. The lines join values of λ from lowest to highest; max-min is the bound you can compute without solving the problem first.',
  },

  sim: {
    arms: { egoista: 'Everyone on the fastest', qubo: 'QUBO assignment' },
    canvas: (name) => `Simulation of a hundred cars: ${name}`,
    mean: ' min on average',
    onNet: ' on the network, ',
    stopped: ' nearly stopped',
    junction: 'End of María de Molina',
  },

  sumo: {
    arms: { qubo: 'QUBO', azar: 'random', navegador: 'satnav' },
    armIds: { qubo: 'qubo', azar: 'random', navegador: 'satnav' },
    cars: (n) => `${n} cars`,
    seeds: (n) => `${n} seeds`,
    xlabel: 'seconds (lower is better)',
    label: 'Change in mean travel time by size and variant',
    head: ['cars', 'variant', 'everyone on the fastest', 'variant', 'change', 'p'],
    lead: 'The QUBO works with cars that never slow each other down. To know whether its routes save time, you have to put them in a simulator where cars do get in each other’s way. I did that in 900 simulations.',
    mapCaption: 'The same hundred cars with the same traffic around them (not drawn). Height is time: a car’s thread rises while it drives and, if it stops, goes straight up. In red, the stretches below 5 km/h. This is one of the twelve simulations.',
    chartCaption: 'Mean of twelve simulations per size, with a 95% interval. “Random” assigns without optimising; “satnav” sends each car along the route that was doing best in the previous ten minutes.',
    body: [
      'With fifty cars or more, the assignment cuts travel time by 21 to 33%. Between 50 and 500 it also clearly beats assigning at random.',
      'With one big caveat: 60 to 77% of that gain comes just from avoiding a junction that locks up. What optimising adds over such a simple rule is 8 to 11%.',
      'The satnav does badly between 50 and 200: it sends several cars to a junction that ends up blocked. But with twice the traffic, and the network almost gridlocked, it flips: the satnav wins, because it sees the jams and the QUBO does not.',
      'With few cars there is no effect to report. Across twenty groups of six and eight the mean difference is 6 seconds for the worse, within the noise. With so few I would only see a change of about 50 seconds.',
      'Each group contains the previous one and they were chosen for being conflict-heavy: it is a single test that grows, not eight. The routes were computed by a classical algorithm, so the credit goes to assigning well, not to the quantum processor.',
    ],
  },

  charts: {
    table: 'View the data as a table',
    ofReads: (label) => `${label} (% of reads)`,
    cars: (n) => `${n} cars`,
    noData: 'no data',
  },

  conclusions: [
    ['Spreading cars out works. Quantum was not needed', 'The assignment shortens journeys in the simulator when there are many cars, although much of the saving comes from a single junction. A classical algorithm computes it better and sooner: with fifty cars it reaches the optimum in a few milliseconds.'],
    ['The rule weighs more than the problem', 'This is the most likely explanation: forcing each car to have exactly one route eats up almost the whole range of the chip. Algorithms that respect the rule by design do not pay that price.'],
    ['A good result in one case is only a lead', 'The λ setting that shone in my first group did not pass the test on twenty new groups.'],
    ['The machine very rarely gets far', 'With twenty cars it found the optimum in 1 of 42,000 reads. With fifty or more, in none.'],
  ],
};
