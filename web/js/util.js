// Utilidades compartidas por todas las secciones.
import { locale } from './i18n.js';

export const $ = (id) => document.getElementById(id);
export const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
export const get = (name) => fetch(new URL(`../data/${name}.json`, import.meta.url)).then((r) => { if (!r.ok) throw new Error(name); return r.json(); });
export const nf = (x, d = 0) => x.toLocaleString(locale, { minimumFractionDigits: d, maximumFractionDigits: d });
export const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
export const el = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) k.startsWith('on') ? e.addEventListener(k.slice(2), v) : e.setAttribute(k, v);
  e.append(...kids);
  return e;
};
/** Cifra monoespaciada con la coma y los dos puntos pegados: ``num(nodo, '14,8')``. */
export const num = (node, text) => node.replaceChildren(...String(text).split(/([.,:])/).map((c) => (/^[.,:]$/.test(c) ? el('i', { class: 'sep' }, c) : c)));
export const clock = (t) => { const m = 510 + Math.floor(t / 60); return `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`; };

export const redraws = []; // al cambiar de tamaño
let timer;
addEventListener('resize', () => { clearTimeout(timer); timer = setTimeout(() => redraws.forEach((f) => f()), 100); });

const tip = $('tip');
export const showTip = (ev, text) => {
  tip.textContent = text; tip.style.display = 'block';
  tip.style.left = `${Math.min(ev.clientX + 14, innerWidth - tip.offsetWidth - 8)}px`;
  tip.style.top = `${Math.min(ev.clientY + 14, innerHeight - tip.offsetHeight - 8)}px`;
};
export const hideTip = () => { tip.style.display = 'none'; };

/** Bucle de animación que solo corre si el elemento se ve. */
export function loop(node, frame) {
  let playing = !reduced, visible = false, last = 0, id = 0;
  const step = (now) => { id = 0; const dt = Math.min(0.1, (now - last) / 1000); last = now; frame(dt); if (playing && visible) id = requestAnimationFrame(step); };
  const kick = () => { if (playing && visible && !id) { last = performance.now(); id = requestAnimationFrame(step); } };
  new IntersectionObserver((es) => { visible = es.at(-1).isIntersecting; kick(); }).observe(node);
  return { toggle() { playing = !playing; kick(); return playing; }, get playing() { return playing; } };
}
/** Anima de 0 a 1 en ``ms``; con movimiento reducido salta al final. Devuelve cómo cancelarla. */
export function tween(ms, f) {
  if (reduced) { f(1); return () => {}; }
  let id, t0;
  const step = (now) => { t0 ??= now; const x = Math.min(1, (now - t0) / ms); f(x < 0.5 ? 4 * x ** 3 : 1 - (2 - 2 * x) ** 3 / 2); if (x < 1) id = requestAnimationFrame(step); };
  id = requestAnimationFrame(step);
  return () => cancelAnimationFrame(id);
}
/** Grupo de botones de opción excluyente, con flechas del teclado. */
export function radios(box, items, value, set) {
  const bs = items.map(([v, label]) => el('button', { type: 'button', role: 'radio', onclick: () => pick(v) }, label));
  const mark = (v) => items.forEach(([x], i) => { bs[i].setAttribute('aria-checked', x === v); bs[i].tabIndex = x === v ? 0 : -1; });
  const pick = (v) => { mark(v); set(v); };
  box.addEventListener('keydown', (ev) => {
    const d = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[ev.key], i = bs.indexOf(document.activeElement);
    if (!d || i < 0) return;
    ev.preventDefault(); const j = (i + d + bs.length) % bs.length; bs[j].focus(); pick(items[j][0]);
  });
  box.append(...bs); mark(value);
  return mark;
}
