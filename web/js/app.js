// Arranque y secciones de la máquina: matriz, chip, lecturas y resultados.
import { $, css, el, get, hideTip, nf, num, radios, redraws, showTip, tween } from './util.js';
import { game, hero, simulator } from './city.js';
import { chart, table } from './charts.js';
import { t } from './i18n.js';

const NAMES = 'ABC';

function canvas(c, ratio) {
  const w = c.clientWidth, h = Math.round(w * ratio), dpr = Math.min(devicePixelRatio || 1, 2);
  c.width = w * dpr; c.height = h * dpr; c.style.height = `${h}px`;
  const g = c.getContext('2d'); g.scale(dpr, dpr);
  return { g, w, h };
}

// --- matriz ---
function heat(J) {
  const c = $('heat'), n = 18; let view, lam = Math.round(J.lam.critical * 1.25);
  const all = J.S.flatMap((r, i) => r.filter((x, j) => j > i && x > 0)).sort((x, y) => x - y);
  const q = (i, j) => (i === j ? J.d[i] - lam : Math.floor(i / 3) === Math.floor(j / 3) ? 2 * lam : J.S[i][j]);
  function draw() {
    const { g, w } = canvas(c, 1), pad = 34, s = (w - pad - 6) / n; view = { pad, s };
    let max = 0; for (let i = 0; i < n; i++) for (let j = i; j < n; j++) max = Math.max(max, Math.abs(q(i, j)));
    g.font = '11px "B612 Mono", monospace'; g.textAlign = 'center'; g.textBaseline = 'middle';
    for (let i = 0; i < n; i++) {
      g.globalAlpha = 1; g.fillStyle = css('--dim'); const m = pad + (i + 0.5) * s;
      if (i % 3 === 1) { g.fillText(`c${(i - 1) / 3 + 1}`, m, 11); g.fillText(`c${(i - 1) / 3 + 1}`, 10, m); }
      g.fillText(NAMES[i % 3], m, 25); g.fillText(NAMES[i % 3], 25, m);
      for (let j = 0; j < n; j++) {
        const v = q(i, j), same = Math.floor(i / 3) === Math.floor(j / 3), gap = 1;
        g.globalAlpha = 1; g.fillStyle = css('--cell'); g.fillRect(pad + j * s, pad + i * s, s - gap, s - gap);
        if (v) { g.globalAlpha = Math.min(1, 0.04 + 0.96 * Math.abs(v) / max); g.fillStyle = css(same ? '--qpu' : '--warn'); g.fillRect(pad + j * s, pad + i * s, s - gap, s - gap); }
      }
    }
    g.globalAlpha = 1;
    const top = Math.max(lam / 2, all.at(-1) / 4), pct = (x) => `${nf((100 * x) / 4 / top, 1)}${t.pct}`;
    $('lamv').textContent = nf(lam); $('lam').value = lam; num($('hmax'), pct(all.at(-1))); num($('hmed'), pct(all[Math.floor(all.length / 2)]));
  }
  c.onpointermove = (ev) => {
    const r = c.getBoundingClientRect(), j = Math.floor((ev.clientX - r.left - view.pad) / view.s), i = Math.floor((ev.clientY - r.top - view.pad) / view.s);
    if (i < 0 || j < 0 || i >= n || j >= n) return hideTip();
    const name = (u) => t.matrix.variable(Math.floor(u / 3) + 1, NAMES[u % 3]);
    const times = J.conflicts.filter(([u, v]) => (u === Math.min(i, j) && v === Math.max(i, j))).length;
    showTip(ev, i === j ? `${name(i)}\n${t.matrix.detour(nf(J.d[i]))}` : Math.floor(i / 3) === Math.floor(j / 3) ? t.matrix.twoRoutes(Math.floor(i / 3) + 1, nf(2 * lam))
      : `${name(i)}\n${name(j)}\n${times ? t.matrix.overlap(times, nf(J.S[i][j], 1)) : t.matrix.noOverlap}`);
  };
  c.onpointerleave = hideTip;
  $('lam').oninput = (e) => { lam = Math.max(1, +e.target.value); draw(); };
  for (const [k, v] of [J.lam.critical + 1, J.lam.critical * 1.25, J.lam.maxmin, J.lam.current].map((v, i) => [t.matrix.presets[i], v])) $('lamp').append(el('button', { type: 'button', onclick: () => { lam = Math.round(v); draw(); } }, k));
  $('heatcap').textContent = t.matrix.caption;
  redraws.push(draw); draw();
}

// --- chip ---
function chip(C) {
  const c = $('chipc'), owner = new Map(); C.chains.forEach((ch, v) => ch.forEach((q) => owner.set(q, v)));
  const segs = [...owner].map(([q, v]) => ({ q, v, s: C.qubits[C.index[q]] })), byQ = new Map(segs.map((s) => [s.q, s.s]));
  const xs = segs.flatMap(({ s }) => [s[0], s[2]]), ys = segs.flatMap(({ s }) => [s[1], s[3]]);
  const near = [Math.min(...xs) - 0.6, Math.min(...ys) - 0.6, Math.max(...xs) + 0.6, Math.max(...ys) + 0.6];
  const side = Math.max(near[2] - near[0], near[3] - near[1]); for (const i of [0, 1]) { near[i] = Math.max(0, (near[i] + near[i + 2] - side) / 2); near[i + 2] = near[i] + side; }
  const full = [-0.3, -0.3, C.size + 0.6, C.size + 0.6]; let whole = false, hot = -1, view, z = 0, stop = () => {};
  const cross = (a, b) => { const v = a[0] === a[2] ? a : b, h = v === a ? b : a; return v[0] === v[2] && h[1] === h[3] ? [v[0], h[1]] : [(a[0] + a[2] + b[0] + b[2]) / 4, (a[1] + a[3] + b[1] + b[3]) / 4]; };
  function draw() {
    const { g, w } = canvas(c, 1), box = near.map((v, i) => v + (full[i] - v) * z), k = w / (box[2] - box[0]);
    const X = (x) => (x - box[0]) * k, Y = (y) => (y - box[1]) * k; view = { box, k };
    const line = (s) => { g.moveTo(X(s[0]), Y(s[1])); g.lineTo(X(s[2]), Y(s[3])); };
    g.lineCap = 'round'; g.lineWidth = 2 - 1.4 * z; g.strokeStyle = css('--qubit'); g.beginPath(); C.qubits.forEach(line); g.stroke();
    for (const { v, s } of segs) { g.globalAlpha = hot < 0 || hot === v ? 1 : 0.35; g.strokeStyle = css('--qpu'); g.lineWidth = (hot === v ? 9 : 6) * (1 - z) + 2.5 * z; g.beginPath(); line(s); g.stroke(); }
    g.globalAlpha = 1;
    if (z < 0.5) {
      for (const [a, b, ch] of C.couplers) { const [x, y] = cross(byQ.get(a), byQ.get(b)); g.beginPath(); g.fillStyle = css(ch ? '--text' : '--cold'); g.arc(X(x), Y(y), ch ? 5 : 2.5, 0, 7); g.fill(); }
    }
    $('chipcap').textContent = whole ? t.chip.whole(nf(C.n_qubits), segs.length) : t.chip.detail;
  }
  c.onpointermove = (ev) => {
    const r = c.getBoundingClientRect(), x = (ev.clientX - r.left) / view.k + view.box[0], y = (ev.clientY - r.top) / view.k + view.box[1];
    let best = null, bd = 9 / view.k;
    for (const o of segs) { const [a, b, e, f] = o.s, px = Math.max(a, Math.min(e, x)), py = Math.max(b, Math.min(f, y)), dd = Math.hypot(px - x, py - y); if (dd < bd) { bd = dd; best = o; } }
    const v = best ? best.v : -1; if (v !== hot) { hot = v; draw(); }
    best ? showTip(ev, `${t.matrix.variable(Math.floor(v / 3) + 1, NAMES[v % 3])}\n${C.chains[v].length === 1 ? t.chip.oneQubit : t.chip.chain(C.chains[v].length)}`) : hideTip();
  };
  c.onpointerleave = () => { hot = -1; hideTip(); draw(); };
  $('zoom').onclick = () => { whole = !whole; $('zoom').setAttribute('aria-pressed', whole); stop(); const a = z, b = whole ? 1 : 0; stop = tween(1200, (x) => { z = a + (b - a) * x; draw(); }); };
  redraws.push(draw); draw();
}
function reads(L) {
  let cs = 'maxj', lam = 'critical_x1.25';
  const draw = () => {
    const r = L.rows.find((x) => x.cs === cs && x.lam === lam), feas = r.hist.reduce((a, b) => a + b, 0), bad = r.reads - feas;
    // el primer grupo (1,0–1,1) se parte: óptimo exacto / resto
    const bars = [{ k: t.reads.optimal, v: r.opt, c: '--qpu' }, { k: `< ${nf(1.1, 1)}`, v: r.hist[0] - r.opt }];
    for (let i = 1; i < L.bins.length; i += 5) bars.push({ k: i + 5 < L.bins.length ? `${nf(L.bins[i], 1)}–${nf(L.bins[i] + 0.5, 1)}` : `> ${nf(L.bins[i], 1)}`, v: r.hist.slice(i, i + 5).reduce((a, b) => a + b, 0) });
    bars.push({ k: t.reads.invalid, v: bad, c: '--warn' });
    chart($('hist'), { kind: 'bars', bars: bars.map((b) => ({ ...b, v: (100 * b.v) / r.reads })), unit: t.pct, h: 230, xlabel: t.reads.xlabel, color: '--qpu2' });
    $('histnote').textContent = t.reads.note(nf((100 * r.opt) / r.reads, 1), nf((100 * bad) / r.reads, 1));
  };
  radios($('csb'), Object.entries(t.reads.strength), cs, (v) => { cs = v; draw(); });
  radios($('lamb'), ['critical', 'critical_x1.25', 'critical_x1.5', 'critical_x2', 'critical_x3', 'maxmin'].map((k) => [k, `λ ${t.reads.lams[k]}`]), lam, (v) => { lam = v; draw(); });
  redraws.push(draw); draw();
}

// --- resultados ---
function results(E) {
  const ns = [6, 10, 20, 50, 100], best = (n, k, f) => f(...E.qpu.filter((r) => r.n === n && r[k] !== null).map((r) => r[k]));
  const cl = (m, s) => [20, 50, 100].map((n) => [n, E.clasicos.find((r) => r.n === n && r.m === m && r.s === s)?.r]);
  const Q = [
    { name: t.results.qpuBest, color: '--qpu', pts: ns.map((n) => [n, best(n, 'best_ratio', Math.min)]) },
    { name: t.results.random, color: '--azar', pts: ns.map((n) => [n, E.qpu.find((r) => r.n === n).random_best_ratio]) },
    { name: t.results.classical, color: '--clas', pts: cl('greedy_ils', 0.1) },
  ];
  const drawQ = () => {
    chart($('c-quality'), { kind: 'lines', series: Q, x: ns, h: 320, y0: 1, y1: 2, fmt: (v) => `${nf(v, 2)}×`, xlabel: t.results.xlabel, ticks: [1, 1.25, 1.5, 1.75, 2] });
    table($('c-quality'), [t.results.cars, ...Q.map((s) => s.name)], ns.map((n) => [n, ...Q.map((s) => { const p = s.pts.find((q) => q[0] === n); return p?.[1] ? `${nf(p[1], 3)}×` : '—'; })]));
  };
  const lam = [['maxmin', t.results.lamMaxmin, '--qpu'], ['critical', t.results.lamCritical, '--qpu2']];
  const F = lam.map(([k, name, color]) => ({ name, color, pts: ns.map((n) => [n, E.qpu.find((r) => r.n === n && r.lam === k && r.cs === 'utc')?.frac_feasible * 100]).filter((p) => p[1] === p[1]) }));
  const drawF = () => {
    chart($('c-feas'), { kind: 'lines', series: F, x: ns, h: 320, y0: 0, y1: 100, fmt: (v) => `${nf(v, 1)}${t.pct}`, xlabel: t.results.xlabel, ticks: [0, 25, 50, 75, 100] });
    table($('c-feas'), [t.results.cars, ...F.map((s) => s.name)], ns.map((n) => [n, ...F.map((s) => { const p = s.pts.find((q) => q[0] === n); return p ? `${nf(p[1], 1)}${t.pct}` : '—'; })]));
  };
  redraws.push(drawQ, drawF); drawQ(); drawF();
}

// --- réplica en veinte grupos -----------------------------------------------------------------------
function replication(D) {
  const lams = ['critical', 'critical_x1.25', 'critical_x1.5', 'critical_x2', 'maxmin'], names = lams.map((l) => t.reads.lams[l]), box = $('d-chart');
  const mean = (cs, l) => { const r = D.filter((x) => x.cs === cs && x.lam === l); return (100 * r.reduce((a, x) => a + x.p_opt, 0)) / r.length; };
  const series = [['maxj', t.replication.maxj, '--qpu'], ['utc', t.replication.utc, '--qpu2']].map(([cs, name, color]) => ({ name, color, pts: lams.map((l, i) => [names[i], mean(cs, l)]) }));
  $('d-text').append(el('h3', {}, t.replication.title), ...t.replication.body.map((p) => el('p', {}, p))); $('d-cap').textContent = t.replication.caption;
  const top = Math.ceil(Math.max(...series.flatMap((s) => s.pts.map((p) => p[1]))) / 2) * 2;
  const draw = () => {
    chart(box, { kind: 'lines', series, x: names, h: 300, y0: 0, y1: top, ticks: [0, top / 2, top], fmt: (v) => `${nf(v, 1)}${t.pct}`, xlabel: t.replication.xlabel });
    table(box, ['λ', ...series.map((s) => s.name)], names.map((n, i) => [n, ...series.map((s) => `${nf(s.pts[i][1], 2)}${t.pct}`)]));
  };
  redraws.push(draw); draw();
}

// --- arranque ---------------------------------------------------------------------------------------
$('concl').append(...t.conclusions.map(([title, body]) => el('li', {}, el('h3', {}, title), el('p', {}, body))));
await document.fonts.ready;
const need = (...names) => Promise.all(names.map(get));
const [net, T] = await need('red', 'trazas');
hero(net, T);
const [J, C, L, E, A, S] = await need('juego', 'chip', 'lecturas', 'escala', 'ampliada', 'sumo');
game(net, J, T); heat(J); chip(C); reads(L); results(E); replication(A.D); simulator(net, S);
if (location.hash) document.querySelector(location.hash)?.scrollIntoView({ behavior: 'instant' });
