// Gráficos SVG mínimos, sin dependencias. Colores por variable CSS: cambian solos con el tema.
import { locale, t } from './i18n.js';
import { hideTip, showTip } from './util.js';

const NS = 'http://www.w3.org/2000/svg';
const s = (tag, attrs, text) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (text !== undefined) e.textContent = text; return e; };
const nf = (x, d = 1) => x.toLocaleString(locale, { maximumFractionDigits: d });

export function legend(box, items) {
  const l = document.createElement('div'); l.className = 'legend';
  for (const [name, color] of items) { const e = document.createElement('span'), i = document.createElement('i'); i.style.background = `var(${color})`; e.append(i, name); l.append(e); }
  box.append(l);
}
export function table(box, head, body) {
  const open = box.dataset.open === '1', d = document.createElement('details'); d.open = open; d.ontoggle = () => { box.dataset.open = d.open ? '1' : ''; };
  const sm = document.createElement('summary'); sm.textContent = t.charts.table;
  const w = document.createElement('div'); w.className = 'scroll'; const grid = document.createElement('table');
  const tr = (cells, tag) => { const r = document.createElement('tr'); cells.forEach((c, i) => { const e = document.createElement(tag); if (tag === 'th') e.scope = 'col'; if (i) e.className = 'r'; e.textContent = c; r.append(e); }); return r; };
  const h = document.createElement('thead'), b = document.createElement('tbody'); h.append(tr(head, 'th')); b.append(...body.map((r) => tr(r, 'td')));
  grid.append(h, b); w.append(grid); d.append(sm, w); box.append(d);
}
export function chart(box, o) {
  box.replaceChildren();
  const W = Math.max(280, box.clientWidth), H = o.h, svg = s('svg', { viewBox: `0 0 ${W} ${H}`, height: H, role: 'img', 'aria-label': o.label ?? o.series?.map((x) => x.name).join(', ') ?? o.xlabel });
  ({ bars, lines, dots })[o.kind](svg, W, H, o, box);
  box.append(svg);
}
const hover = (e, text) => { e.addEventListener('pointermove', (ev) => showTip(ev, text)); e.addEventListener('pointerleave', hideTip); };

function bars(svg, W, H, o) {
  const B = 44, T = 22, bw = W / o.bars.length, max = Math.max(...o.bars.map((b) => b.v), 1), y = (v) => H - B - ((H - B - T) * v) / max;
  svg.append(s('line', { x1: 0, x2: W, y1: H - B, y2: H - B, style: 'stroke:var(--line)' }));
  o.bars.forEach((b, i) => {
    const w = Math.min(24, bw - 6), x = bw * i + (bw - w) / 2, h = H - B - y(b.v), r = Math.min(4, h);
    if (b.v > 0) svg.append(s('path', { d: `M${x} ${H - B}v${-(h - r)}q0 ${-r} ${r} ${-r}h${w - 2 * r}q${r} 0 ${r} ${r}v${h - r}z`, style: `fill:var(${b.c ?? o.color})` }));
    svg.append(s('text', { x: x + w / 2, y: y(b.v) - 6, 'text-anchor': 'middle', class: 'lb' }, nf(b.v)));
    svg.append(s('text', { x: x + w / 2, y: H - B + 17, 'text-anchor': 'middle', class: 'ax' }, b.k));
    const hit = s('rect', { x: bw * i, y: 0, width: bw, height: H - B, fill: 'transparent' }); hover(hit, `${b.k}: ${nf(b.v)}${o.unit}`); svg.append(hit);
  });
  svg.append(s('text', { x: W / 2, y: H - 6, 'text-anchor': 'middle', class: 'ax' }, t.charts.ofReads(o.xlabel)));
}
function lines(svg, W, H, o, box) {
  legend(box, o.series.map((x) => [x.name, x.color]));
  const L = 46, R = typeof o.x[0] === 'number' ? 18 : 28, B = 42, T = 12, X = (n) => L + ((W - L - R) * o.x.indexOf(n)) / (o.x.length - 1), Y = (v) => H - B - ((H - B - T) * (v - o.y0)) / (o.y1 - o.y0);
  for (const v of o.ticks) { svg.append(s('line', { x1: L, x2: W - R, y1: Y(v), y2: Y(v), style: 'stroke:var(--line)' }), s('text', { x: L - 8, y: Y(v) + 4, 'text-anchor': 'end', class: 'ax' }, nf(v, 2))); }
  for (const n of o.x) svg.append(s('text', { x: X(n), y: H - B + 20, 'text-anchor': 'middle', class: 'ax' }, n));
  svg.append(s('text', { x: (L + W - R) / 2, y: H - 4, 'text-anchor': 'middle', class: 'ax' }, o.xlabel));
  const rule = s('line', { y1: T, y2: H - B, style: 'stroke:var(--dim)', visibility: 'hidden' }); svg.append(rule);
  for (const q of o.series) {
    const p = q.pts.filter((a) => a[1] != null);
    svg.append(s('polyline', { points: p.map(([n, v]) => `${X(n)},${Y(v)}`).join(' '), fill: 'none', 'stroke-width': 2, 'stroke-linejoin': 'round', style: `stroke:var(${q.color})` }));
    for (const [n, v] of p) svg.append(s('circle', { cx: X(n), cy: Y(v), r: 5, 'stroke-width': 2, style: `fill:var(${q.color});stroke:var(--ground)` }));
  }
  const step = (W - L - R) / (o.x.length - 1);
  for (const n of o.x) {
    const hit = s('rect', { x: X(n) - step / 2, y: 0, width: step, height: H - B, fill: 'transparent' });
    hover(hit, [typeof n === 'number' ? t.charts.cars(n) : n, ...o.series.map((q) => { const p = q.pts.find((a) => a[0] === n); return `${q.name}: ${p?.[1] != null ? o.fmt(p[1]) : t.charts.noData}`; })].join('\n'));
    hit.addEventListener('pointerenter', () => { rule.setAttribute('x1', X(n)); rule.setAttribute('x2', X(n)); rule.setAttribute('visibility', 'visible'); });
    hit.addEventListener('pointerleave', () => rule.setAttribute('visibility', 'hidden'));
    svg.append(hit);
  }
}
/** Filas con intervalo: o.rows = [{name, v, lo, hi, color, tip}], eje horizontal con el cero marcado. */
function dots(svg, W, H, o) {
  const L = Math.min(210, W * 0.5), R = 20, B = 40, T = 8, X = (v) => L + ((W - L - R) * (v - o.x0)) / (o.x1 - o.x0), h = (H - B - T) / o.rows.length;
  for (const v of o.ticks) svg.append(s('line', { x1: X(v), x2: X(v), y1: T, y2: H - B, style: `stroke:var(${v === 0 ? '--dim' : '--line'})` }), s('text', { x: X(v), y: H - B + 18, 'text-anchor': 'middle', class: 'ax' }, nf(v)));
  svg.append(s('text', { x: (L + W - R) / 2, y: H - 4, 'text-anchor': 'middle', class: 'ax' }, o.xlabel));
  o.rows.forEach((r, i) => {
    const y = T + h * (i + 0.5);
    if (r.group) { svg.append(s('text', { x: 0, y: y + 4, class: 'lb' }, r.group)); if (i) svg.append(s('line', { x1: 0, x2: W, y1: y - h / 2, y2: y - h / 2, style: 'stroke:var(--line)' })); }
    svg.append(s('text', { x: L - 14, y: y + 4, 'text-anchor': 'end', class: 'ax' }, r.name));
    if (r.lo != null) svg.append(s('line', { x1: X(Math.max(r.lo, o.x0)), x2: X(Math.min(r.hi, o.x1)), y1: y, y2: y, 'stroke-width': 2, style: `stroke:var(${r.color})` }));
    svg.append(s('circle', { cx: X(r.v), cy: y, r: 5, 'stroke-width': 2, style: `fill:var(${r.color});stroke:var(--ground)` }));
    const hit = s('rect', { x: 0, y: y - h / 2, width: W, height: h, fill: 'transparent' }); hover(hit, r.tip); svg.append(hit);
  });
}
