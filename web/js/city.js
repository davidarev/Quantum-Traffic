// Las tres escenas de la ciudad: portada, juego y simulador.
import { $, clock, el, loop, nf, num, radios, redraws, reduced } from './util.js';
import { at, camera, frame, rgb, Scene, viewSwitch } from './scene.js';
import { chart, legend, table } from './charts.js';
import { t as ui } from './i18n.js';

const VIEWS = Object.entries(ui.views);
const narrow = () => innerWidth <= 900;

// --- portada ---------------------------------------------------------------------------------------
export function hero(net, T) {
  const cars = T.flujo.filter((p) => p.length > 3), end = 560, [x0, y0, x1, y1] = frame(cars, 0.97);
  const cam = camera({ el: 1.5, az: 0 }), step = 4;
  const scene = new Scene($('flow'), net, {
    box: [x0, y0, x1, y1], cam, k: 8, span: 330, tau: 210, thread: 0.8, halo: 1.5, top: 1, flat: [0.95, 0.95], keepOff: true,
    fit: () => (narrow() ? [1.75, 1.3] : [1.3, 1.3]), off: () => (narrow() ? [0.42, 0.16] : [0.76, 0.0]),
  });
  // qué coches van pegados (< 25 m) en cada instante, en pasos de 4 s
  const grid = []; for (let t = 0; t <= end; t += step) { const pos = cars.map((p) => at(p, t)); grid.push(pos.map((p, i) => !!p && pos.some((q, j) => q && i !== j && Math.hypot(p[0] - q[0], p[1] - q[1]) < 25))); }
  const near = (i, t) => grid[Math.min(grid.length - 1, Math.round(t / step))][i];
  const white = rgb('--beam'), amber = rgb('--warn'), segs = [];
  cars.forEach((p, i) => {
    for (let a = 3; a < p.length; a += 3) {
      const [t0, x, y, t1, X, Y] = p.slice(a - 3, a + 3), n = Math.max(1, Math.ceil((t1 - t0) / step));
      for (let s = 0; s < n; s++) { const f = s / n, g = (s + 1) / n, c = near(i, t0 + ((t1 - t0) * (f + g)) / 2) ? amber : white; segs.push([t0 + (t1 - t0) * f, x + (X - x) * f, y + (Y - y) * f, t0 + (t1 - t0) * g, x + (X - x) * g, y + (Y - y) * g, c, i]); }
    }
  });
  scene.segments(segs.sort((a, b) => (a[6] === amber) - (b[6] === amber))); // el ámbar, encima
  for (const [name, x, y] of T.calles) if (!name.includes('Serrano')) scene.label(name.replace(/^(Calle|Paseo) de (la )?/, ''), x, y);
  let t = 170;
  const show = () => {
    const pts = []; let live = 0, close = 0;
    cars.forEach((p, i) => { const q = at(p, t); if (!q) return; const n = near(i, t); live++; close += n; pts.push([t, q[0], q[1], n ? amber : white, 1, n ? 17 : 12]); });
    scene.points(pts); scene.now = t; scene.alpha = Math.min(1, (end - t) / 14, t / 8 + 0.2); scene.render();
    num($('clock'), clock(t)); $('live').textContent = live; $('close').textContent = close;
  };
  const views = { map: { az: 0, el: 1.5, lift: 0 }, time: { az: 0.8, el: 0.42, lift: 1 } }, go = viewSwitch(cam, views, () => scene.render());
  radios($('hero-view'), VIEWS, 'time', (v) => { go(v); $('key').textContent = ui.hero[v]; });
  show();
  if (reduced) go('time'); else setTimeout(() => { if (!cam.touched) go('time', 3200); }, 900); // el único movimiento de entrada
  const l = loop($('flow'), (dt) => { t += dt * 14; if (t >= end) t = 0; show(); });
  const label = () => { $('play').textContent = l.playing ? ui.pause : ui.play; };
  label(); $('play').onclick = () => { l.toggle(); label(); };
  redraws.push(() => { scene.resize(); show(); });
}

// --- juego -----------------------------------------------------------------------------------------
const NAMES = 'ABC';
export function costOf(J, a) {
  let c = 0;
  a.forEach((r, i) => { c += J.d[3 * i + r]; for (let j = i + 1; j < a.length; j++) c += J.S[3 * i + r][3 * j + a[j]]; });
  return c;
}
export function game(net, J, T) {
  const all = T.juego.flat(), now = Math.max(...all.map((p) => p.at(-3))) + 5, cam = camera({ el: 0.42, az: 1.12, lift: 1 });
  const scene = new Scene($('game'), net, { box: frame(all, 1), cam, k: 5.4, span: now - 30, tau: 900, thread: 0.85, halo: 1.25, width: 2.2, fit: [1.02, 1.06], off: [0.15, 0], bg: '--deck' });
  scene.now = now;
  const white = rgb('--beam'), amber = rgb('--warn');
  const ends = J.cars.map((c, i) => { const p = T.juego[i][0]; return scene.label(String(i + 1), p.at(-2), p.at(-1), 'num'); });
  let a = [0, 0, 0, 0, 0, 0], focus = -1, run = 0;
  const go = viewSwitch(cam, { map: { az: 0, el: 1.5, lift: 0 }, time: { az: 1.12, el: 0.42, lift: 1 } }, () => scene.render());
  radios($('game-view'), VIEWS, 'time', (v) => go(v));
  const btns = [];
  J.cars.forEach((c, i) => {
    const seg = el('div', { class: 'seg', role: 'group', 'aria-label': ui.game.routesOf(i + 1) });
    btns.push(c.routes.map((r, k) => { const x = el('button', { type: 'button', title: ui.game.freeFlow(Math.round(r.s)), 'aria-label': ui.game.route(NAMES[k]), onclick: () => { run++; a[i] = k; draw(); } }, NAMES[k]); seg.append(x); return x; }));
    const small = el('small'), set = (f) => () => { focus = f; draw(); };
    const li = el('li', { onpointerenter: set(i), onpointerleave: set(-1), onfocusin: set(i), onfocusout: set(-1) }, el('span', { class: 'n' }, String(i + 1)), el('span', { class: 't' }, ui.game.to(c.to), small), seg);
    $('cars').append(li); c.li = li; c.small = small;
  });
  function draw() {
    const cost = costOf(J, a), segs = [], spots = new Map();
    a.forEach((k, i) => { const p = T.juego[i][k]; for (let s = 3; s < p.length; s += 3) segs.push([...p.slice(s - 3, s + 3), white, i]); });
    for (const [u, v, x, y, s, t] of J.conflicts) if (a[Math.floor(u / 3)] === u % 3 && a[Math.floor(v / 3)] === v % 3) {
      const hit = focus < 0 || Math.floor(u / 3) === focus || Math.floor(v / 3) === focus, key = `${t},${Math.round(x / 60)},${Math.round(y / 60)}`, e = spots.get(key) ?? { t, x, y, s: 0, hit: false };
      e.s += s; e.hit ||= hit; spots.set(key, e);
    }
    scene.focus = focus; scene.segments(segs);
    scene.points([...spots.values()].map((e) => [e.t, e.x, e.y, amber, e.hit ? 0.9 : 0.12, (11 + 3.6 * Math.sqrt(e.s)) * Math.min(1, scene.w / 620)]));
    ends.forEach((l, i) => { const p = T.juego[i][a[i]]; l.t = p.at(-3); l.x = p.at(-2); l.y = p.at(-1); l.e.classList.toggle('on', focus === i); }); scene.render();
    const gap = cost / J.best_cost - 1, ok = gap < 1e-6, load = Math.min(1, cost / J.selfish_cost);
    $('cost').textContent = nf(cost); $('bar').style.width = `${100 * load}%`;
    $('bar').style.background = `var(${ok ? '--go' : gap < 1 ? '--warn' : '--stop'})`;
    $('verdict').textContent = ok ? ui.game.optimal : gap >= 1 ? ui.game.times(nf(cost / J.best_cost, 1), nf(J.best_cost)) : ui.game.above(nf(100 * gap), nf(J.best_cost));
    J.cars.forEach((c, i) => { c.li.classList.toggle('on', a[i] > 0); c.small.textContent = a[i] ? ui.game.detour(Math.round(J.d[3 * i + a[i]])) : ui.game.fastest; btns[i].forEach((x, k) => x.setAttribute('aria-pressed', a[i] === k)); });
  }
  $('g-self').onclick = () => { run++; a = [0, 0, 0, 0, 0, 0]; draw(); };
  $('g-solve').onclick = async () => {
    const me = ++run; let best = a.slice(), moves = 0;
    for (let temp = 300; temp > 2; temp *= 0.93) {
      for (let s = 0; s < 24; s++) {
        const b = a.slice(), i = Math.floor(Math.random() * 6); b[i] = (b[i] + 1 + Math.floor(Math.random() * 2)) % 3;
        const dE = costOf(J, b) - costOf(J, a); moves++;
        if (dE < 0 || Math.random() < Math.exp(-dE / temp)) a = b;
        if (costOf(J, a) < costOf(J, best)) best = a.slice();
      }
      if (!reduced) { draw(); await new Promise((r) => setTimeout(r, 35)); if (me !== run) return; }
    }
    a = best; draw();
    $('solve-note').textContent = ui.game.solved(nf(moves), costOf(J, a) < J.best_cost + 1e-6);
  };
  redraws.push(() => { scene.resize(); draw(); }); draw();
}

// --- simulador -------------------------------------------------------------------------------------
const SLOW = 5 / 3.6; // m/s
export function simulator(net, S) {
  const both = [...S.arms.egoista.cars, ...S.arms.qubo.cars], box = frame(both, 0.97), end = Math.max(...both.map((p) => p.at(-3))) + 20;
  const cam = camera({ az: 1.0, el: 0.4, lift: 1 }), scenes = [], white = rgb('--beam'), red = rgb('--stop'), all = () => scenes.forEach((s) => s.scene.render());
  for (const [arm, name] of Object.entries(ui.sim.arms)) {
    const mean = el('b'); num(mean, nf(S.arms[arm].mean_s / 60, 1));
    const c = el('canvas', { role: 'img', 'aria-label': ui.sim.canvas(name) }), live = el('b'), slow = el('b'), fig = el('figure');
    fig.append(el('h3', {}, name), el('p', { class: 'mean' }, mean, ui.sim.mean), el('div', { class: 'stage tall' }, c), el('p', { class: 'read' }, live, ui.sim.onNet, slow, ui.sim.stopped));
    $('sim').append(fig);
    const cars = S.arms[arm].cars, scene = new Scene(c, net, { box, cam, k: 1.3, span: 1750, tau: 1100, thread: 0.6, halo: 1.3, width: 1.4, fit: () => (narrow() ? [1.1, 1] : [1.3, 1]), bg: '--deck', onturn: all });
    scene.segments(cars.flatMap((p, i) => { const out = []; for (let s = 3; s < p.length; s += 3) { const q = p.slice(s - 3, s + 3), v = Math.hypot(q[4] - q[1], q[5] - q[2]) / Math.max(q[3] - q[0], 0.1); out.push([...q, v < SLOW ? red : white, i]); } return out; }).sort((a, b) => (a[6] === red) - (b[6] === red)));
    scene.label(ui.sim.junction, ...S.cruce, 'hot');
    scenes.push({ scene, cars, live, slow });
  }
  let t = 700;
  const show = () => {
    for (const { scene, cars, live, slow } of scenes) {
      const pts = []; let n = 0, k = 0;
      for (const p of cars) { const q = at(p, t); if (!q) continue; const s = q[2] < SLOW; n++; k += s; pts.push([t, q[0], q[1], s ? red : white, 0.9, s ? 14 : 11]); }
      scene.points(pts); scene.now = t; scene.render(); live.textContent = n; slow.textContent = k;
    }
    num($('sim-time'), clock(t)); $('sim-t').value = t;
  };
  $('sim-t').max = end;
  const go = viewSwitch(cam, { map: { az: 0, el: 1.5, lift: 0 }, time: { az: 1.0, el: 0.4, lift: 1 } }, all);
  radios($('sim-view'), VIEWS, 'time', (v) => go(v));
  const l = loop($('sim'), (dt) => { t += dt * 45; if (t >= end) t = 0; show(); }), label = () => { $('sim-play').textContent = l.playing ? ui.pause : ui.play; };
  label(); $('sim-play').onclick = () => { l.toggle(); label(); };
  $('sim-t').oninput = (e) => { t = +e.target.value; if (l.playing) { l.toggle(); label(); } show(); };
  redraws.push(() => { scenes.forEach((s) => s.scene.resize()); show(); }); show();

  // resumen de las 900 simulaciones
  $('sumo-lead').textContent = ui.sumo.lead; $('sim-cap').textContent = ui.sumo.mapCaption; $('sumo-cap').textContent = ui.sumo.chartCaption;
  $('sumo-text').append(...ui.sumo.body.map((p) => el('p', {}, p)));
  const main = S.summary.filter((r) => !r.instance.includes('_w') && r.ref === 'egoista'), ns = [...new Set(main.map((r) => r.n))], box2 = $('sumo-chart'), pad = (x) => Math.ceil(x / 50) * 50;
  const arms = [['qubo', '--go'], ['azar', '--azar'], ['navegador', '--beam']].map(([a, color]) => [a, ui.sumo.arms[a], color]), rows = [];
  for (const n of ns) for (const [a, name, color] of arms) {
    const r = main.find((x) => x.n === n && x.arm === a); if (!r) continue;
    rows.push({ name, group: a === 'qubo' ? ui.sumo.cars(n) : '', v: r.diff_s, lo: r.ci_lo, hi: r.ci_hi, color, tip: `${ui.sumo.cars(n)}, ${name}\n${nf(r.diff_s)} s [${nf(r.ci_lo)}, ${nf(r.ci_hi)}]\n${nf(r.ref_s)} s → ${nf(r.arm_s)} s\np = ${nf(r.p, 4)}, ${ui.sumo.seeds(r.seeds)}` });
  }
  const lo = -pad(-Math.min(...rows.map((r) => r.lo), 0)), hi = pad(Math.max(...rows.map((r) => r.hi), 50)), step = Math.max(50, pad((hi - lo) / 6)), ticks = [];
  for (let x = Math.ceil(lo / step) * step; x <= hi; x += step) ticks.push(x);
  const draw = () => {
    chart(box2, { kind: 'dots', rows, h: 24 * rows.length + 50, x0: lo, x1: hi, ticks, xlabel: ui.sumo.xlabel, label: ui.sumo.label });
    const b = el('div'); legend(b, arms.map(([, n, c]) => [n, c])); box2.prepend(b);
    table(box2, ui.sumo.head, main.filter((r) => arms.some((x) => x[0] === r.arm)).map((r) => [r.n, ui.sumo.armIds[r.arm], `${nf(r.ref_s)} s`, `${nf(r.arm_s)} s`, `${nf(r.diff_s)} s`, nf(r.p, 4)]));
  };
  redraws.push(draw); draw();
}
