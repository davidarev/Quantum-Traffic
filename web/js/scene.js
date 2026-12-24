// Escena 3D en WebGL2, sin dependencias. El suelo es el mapa y la altura es el tiempo: cada coche está siempre a ras de
// calle y deja detrás un hilo que sube. Un coche parado dibuja una columna vertical.
import { css, el, reduced, tween } from './util.js';

const COMMON = `#version 300 es
precision highp float;
uniform vec4 uCam; uniform vec3 uTarget; uniform vec2 uOff, uPx; uniform float uF, uNow, uK;
vec4 view(vec3 p){
  float ca=cos(uCam.x), sa=sin(uCam.x), ce=cos(uCam.y), se=sin(uCam.y);
  vec3 r=vec3(ca,sa,0.), f=vec3(-ce*sa,ce*ca,-se), u=cross(r,f), q=p-uTarget;
  float w=max(dot(f,q)+uCam.z,1.);
  return vec4(uF*uPx.y/uPx.x*dot(r,q)/w+uOff.x, uF*dot(u,q)/w+uOff.y, w, uCam.z/w);
}`;
const SEG_V = `${COMMON}
layout(location=0) in vec2 q; layout(location=1) in vec3 A; layout(location=2) in vec3 B; layout(location=3) in vec4 C;
uniform float uLive, uWidth, uAlpha, uTau, uFocus, uR;
out vec3 vC; out float vN, vH, vW;
void main(){
  vec3 a=A, b=B; float k=uAlpha;
  if(uLive>.5){
    if(a.z>=uNow){ gl_Position=vec4(2.,2.,0.,1.); return; }
    if(b.z>uNow) b=mix(a,b,(uNow-a.z)/(b.z-a.z));
    float t=mix(a.z,b.z,q.x);
    k*=mix(.2,1.,exp(-(uNow-t)/uTau));
    if(uFocus>-.5) k*=abs(C.w-uFocus)<.5?1.7:.1;
    a.z=(uNow-a.z)*uK; b.z=(uNow-b.z)*uK;
  } else { a.z=0.; b.z=0.; k*=C.w*(1.-smoothstep(uR*.72,uR*1.3,length(mix(a.xy,b.xy,q.x)))); }
  vec4 va=view(a), vb=view(b); vec2 pa=va.xy*uPx, pb=vb.xy*uPx, d=pb-pa; float l=length(d);
  d=l>.001?d/l:vec2(0.,1.);
  float w=uWidth*clamp(mix(va.w,vb.w,q.x),.5,1.8), h=uLive>.5?w*3.5+1.5:w+1.;
  vec2 p=mix(pa,pb,q.x)+vec2(-d.y,d.x)*q.y*h;
  vC=C.rgb*k; if(uLive<.5) vC=vec3(k); vN=q.y*h; vH=h; vW=w;
  gl_Position=vec4(p/uPx,0.,1.);
}`;
const SEG_F = `#version 300 es
precision highp float; in vec3 vC; in float vN, vH, vW; uniform float uLive; uniform vec3 uRoad; out vec4 o;
void main(){ float d=abs(vN), core=1.-smoothstep(vW*.5-.4,vW*.5+.8,d);
  float g=.085*exp(-d*d/(vH*vH*.16)), a=max(vC.r,max(vC.g,vC.b));
  o=uLive>.5?vec4(vC*(core+g),min(1.,core*a)):vec4(uRoad*vC*core,0.); }`;
const PT_V = `${COMMON}
layout(location=0) in vec3 P; layout(location=1) in vec4 C; layout(location=2) in float S; uniform float uAlpha; out vec3 vC;
void main(){ vec4 v=view(vec3(P.xy,(uNow-P.z)*uK)); gl_PointSize=S*clamp(v.w,.6,1.6); vC=C.rgb*C.a*uAlpha; gl_Position=vec4(v.xy,0.,1.); }`;
const PT_F = `#version 300 es
precision highp float; in vec3 vC; out vec4 o;
void main(){ float r=length(gl_PointCoord*2.-1.); if(r>1.) discard; float c=1.-smoothstep(.28,.4,r); o=vec4(vC*(c+.38*pow(1.-r,2.2)*(1.-c)),c*max(vC.r,max(vC.g,vC.b))); }`;

export const rgb = (name) => { const h = css(name).slice(1); return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16) / 255); };

/** Cámara: puede compartirse entre dos escenas para que giren a la vez. */
export const camera = (o = {}) => ({ az: 0, el: 1.2, lift: 0, ...o });

export class Scene {
  /** ``o``: {box: [x0, y0, x1, y1] en metros, cam, k: metros de altura por segundo, span: segundos visibles, fit, off, bg} */
  constructor(canvas, net, o) {
    Object.assign(this, { canvas, o, cam: o.cam, now: 0, focus: -1, alpha: 1, labels: [], width: o.width ?? 1.7, nSeg: 0, nPt: 0 });
    this.c = [(o.box[0] + o.box[2]) / 2, (o.box[1] + o.box[3]) / 2];
    this.R = Math.hypot(o.box[2] - o.box[0], o.box[3] - o.box[1]) / 2;
    const gl = this.gl = canvas.getContext('webgl2', { antialias: false, alpha: false, powerPreference: 'high-performance' });
    if (!gl) { canvas.replaceWith(el('p', { class: 'nogl' }, 'Este mapa necesita WebGL 2 y tu navegador no lo ofrece. El resto de la página funciona igual.')); return; }
    canvas.addEventListener('webglcontextlost', (e) => { e.preventDefault(); this.gl = null; });
    canvas.addEventListener('webglcontextrestored', () => { this.gl = gl; this.init(net); this.segments(...this.lastSeg); this.points(this.lastPt); this.render(); });
    this.lastSeg = [[]]; this.lastPt = [];
    this.init(net); this.resize(); this.drag();
  }

  init(net) {
    const gl = this.gl, prog = (v, f) => {
      const p = gl.createProgram();
      for (const [t, src] of [[gl.VERTEX_SHADER, v], [gl.FRAGMENT_SHADER, f]]) { const s = gl.createShader(t); gl.shaderSource(s, src); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); gl.attachShader(p, s); }
      gl.linkProgram(p);
      const u = {}; for (let i = 0; i < gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i++) { const { name } = gl.getActiveUniform(p, i); u[name] = gl.getUniformLocation(p, name); }
      return { p, u };
    };
    this.seg = prog(SEG_V, SEG_F); this.pt = prog(PT_V, PT_F);
    const quad = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, quad); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, -1, 1, -1, 0, 1, 1, 1]), gl.STATIC_DRAW);
    const strip = () => {
      const vao = gl.createVertexArray(), buf = gl.createBuffer(); gl.bindVertexArray(vao);
      gl.bindBuffer(gl.ARRAY_BUFFER, quad); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, buf);
      [[1, 3, 0], [2, 3, 12], [3, 4, 24]].forEach(([i, n, at]) => { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, n, gl.FLOAT, false, 40, at); gl.vertexAttribDivisor(i, 1); });
      return { vao, buf };
    };
    this.roads = strip(); this.threads = strip();
    this.dots = { vao: gl.createVertexArray(), buf: gl.createBuffer() }; gl.bindVertexArray(this.dots.vao); gl.bindBuffer(gl.ARRAY_BUFFER, this.dots.buf);
    [[0, 3, 0], [1, 4, 12], [2, 1, 28]].forEach(([i, n, at]) => { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, n, gl.FLOAT, false, 32, at); });
    const r = [], bright = [0.34, 0.6, 0.95];
    for (const [rank, p] of net.edges) for (let i = 2; i < p.length; i += 2) r.push(p[i - 2] - this.c[0], this.c[1] - p[i - 1], 0, p[i] - this.c[0], this.c[1] - p[i + 1], 0, 0, 0, 0, bright[rank]);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.roads.buf); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(r), gl.STATIC_DRAW); this.nRoad = r.length / 10;
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
  }

  /** ``list``: [[t0, x0, y0, t1, x1, y1, color, id], …] */
  segments(list) {
    this.lastSeg = [list]; if (!this.gl) return;
    const f = new Float32Array(list.length * 10), [cx, cy] = this.c;
    list.forEach(([t0, x0, y0, t1, x1, y1, c, id], i) => f.set([x0 - cx, cy - y0, t0, x1 - cx, cy - y1, t1, ...c, id], i * 10));
    this.gl.bindBuffer(this.gl.ARRAY_BUFFER, this.threads.buf); this.gl.bufferData(this.gl.ARRAY_BUFFER, f, this.gl.STATIC_DRAW); this.nSeg = list.length;
  }

  /** ``list``: [[t, x, y, color, alfa, tamaño en px], …] */
  points(list) {
    this.lastPt = list; if (!this.gl) return;
    const f = new Float32Array(list.length * 8), [cx, cy] = this.c;
    list.forEach(([t, x, y, c, a, s], i) => f.set([x - cx, cy - y, t, ...c, a, s * this.dpr], i * 8));
    this.gl.bindBuffer(this.gl.ARRAY_BUFFER, this.dots.buf); this.gl.bufferData(this.gl.ARRAY_BUFFER, f, this.gl.DYNAMIC_DRAW); this.nPt = list.length;
  }

  /** Texto pegado a un punto del mapa. */
  label(text, x, y, cls = '') { const e = el('span', { class: `pin ${cls}`, 'aria-hidden': 'true' }, text); this.canvas.after(e); const l = { e, x, y, t: null }; this.labels.push(l); return l; }

  resize() {
    if (!this.gl) return;
    this.dpr = Math.min(devicePixelRatio || 1, 2); this.w = this.canvas.clientWidth; this.h = this.canvas.clientHeight;
    this.canvas.width = Math.round(this.w * this.dpr); this.canvas.height = Math.round(this.h * this.dpr);
  }

  /** En plano manda ``flat``: el mapa entero, centrado; con altura, ``fit`` y ``off``. */
  mix(a, b) { const l = this.cam.lift; return a.map((v, i) => v * l + b[i] * (1 - l)); }
  get off() { const f = this.o.off, v = typeof f === 'function' ? f() : f ?? [0, 0]; return this.o.keepOff ? v : this.mix(v, [0, 0]); }

  project([x, y, z], D, tz) {
    const { az, el: e } = this.cam, ca = Math.cos(az), sa = Math.sin(az), ce = Math.cos(e), se = Math.sin(e), q = [x, y, z - tz];
    const w = -ce * sa * q[0] + ce * ca * q[1] - se * q[2] + D, F = 3.4;
    return [(F * this.h / this.w * (ca * q[0] + sa * q[1])) / w, (F * (-sa * se * q[0] + ca * se * q[1] + ce * q[2])) / w, w];
  }

  /** Distancia a la que cabe el cilindro (mapa × tiempo). No depende del giro, así el tamaño no «respira». */
  distance(tz, top) {
    const f = this.o.fit, [sx, sy] = this.mix(typeof f === 'function' ? f() : f, this.o.flat ?? [0.76, 0.76]), az = this.cam.az, R = this.R * 0.8; this.cam.az = 0;
    let lo = R, hi = R * 60;
    for (let i = 0; i < 22; i++) {
      const D = (lo + hi) / 2; let ok = true;
      for (let a = 0; a < 12 && ok; a++) for (const z of [0, top]) { const [x, y, w] = this.project([R * Math.cos(a * Math.PI / 6), R * Math.sin(a * Math.PI / 6), z], D, tz); if (w < 1 || Math.abs(x) > sx || Math.abs(y) > sy) ok = false; }
      if (ok) hi = D; else lo = D;
    }
    this.cam.az = az; return hi;
  }

  render() {
    const { gl, cam, o } = this; if (!gl || !this.w) return;
    const top = o.k * o.span * cam.lift, tz = top * 0.46, D = this.distance(tz, top), [ox, oy] = this.off;
    gl.viewport(0, 0, this.canvas.width, this.canvas.height);
    gl.clearColor(...rgb(o.bg ?? '--night'), 1); gl.clear(gl.COLOR_BUFFER_BIT);
    const use = ({ p, u }) => { gl.useProgram(p); gl.uniform4f(u.uCam, cam.az, cam.el, D, 0); gl.uniform3f(u.uTarget, 0, 0, tz); gl.uniform2f(u.uOff, ox, oy); gl.uniform2f(u.uPx, this.canvas.width / 2, this.canvas.height / 2); gl.uniform1f(u.uF, 3.4); gl.uniform1f(u.uNow, this.now); gl.uniform1f(u.uK, o.k * cam.lift); return u; };
    let u = use(this.seg);
    gl.uniform3f(u.uRoad, ...rgb('--road')); gl.uniform1f(u.uR, this.R * (o.halo ?? 1));
    gl.uniform1f(u.uLive, 0); gl.uniform1f(u.uWidth, 1.1 * this.dpr); gl.uniform1f(u.uAlpha, 1); gl.uniform1f(u.uFocus, -1); gl.uniform1f(u.uTau, 1);
    gl.bindVertexArray(this.roads.vao); gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, this.nRoad);
    gl.uniform1f(u.uLive, 1); gl.uniform1f(u.uWidth, this.width * this.dpr); gl.uniform1f(u.uAlpha, this.alpha * (o.thread ?? 0.5)); gl.uniform1f(u.uFocus, this.focus); gl.uniform1f(u.uTau, o.tau ?? 200);
    if (this.nSeg) { gl.bindVertexArray(this.threads.vao); gl.drawArraysInstanced(gl.TRIANGLE_STRIP, 0, 4, this.nSeg); }
    u = use(this.pt); gl.uniform1f(u.uAlpha, this.alpha);
    if (this.nPt) { gl.bindVertexArray(this.dots.vao); gl.drawArrays(gl.POINTS, 0, this.nPt); }
    for (const l of this.labels) {
      const [x, y] = this.project([l.x - this.c[0], this.c[1] - l.y, l.t == null ? 0 : (this.now - l.t) * o.k * cam.lift], D, tz), X = ((x + ox + 1) / 2) * this.w, Y = ((1 - y - oy) / 2) * this.h;
      const flip = X + l.e.offsetWidth + 16 > this.w && l.e.classList.contains('hot');
      l.e.style.transform = `translate(${X.toFixed(1)}px,${Y.toFixed(1)}px)${flip ? ' translate(calc(-100% - 24px))' : ''}`; l.e.hidden = X < 4 || X > this.w - (l.e.classList.contains('num') ? 8 : 60) || Y < 60 * (o.top ?? 0) || Y > this.h - 14;
    }
  }

  drag() {
    const c = this.canvas; let p = null;
    const turn = (dx, dy) => { this.cam.az += dx; this.cam.el = Math.max(0.12, Math.min(1.55, this.cam.el + dy)); this.cam.touched = true; (this.o.onturn ?? (() => this.render()))(); };
    c.tabIndex = 0;
    c.addEventListener('pointerdown', (e) => { p = [e.clientX, e.clientY]; c.setPointerCapture(e.pointerId); c.classList.add('held'); });
    c.addEventListener('pointermove', (e) => { if (!p) return; turn((p[0] - e.clientX) * 0.006, e.pointerType === 'mouse' ? (e.clientY - p[1]) * 0.005 : 0); p = [e.clientX, e.clientY]; });
    for (const n of ['pointerup', 'pointercancel']) c.addEventListener(n, () => { p = null; c.classList.remove('held'); });
    c.addEventListener('keydown', (e) => { const d = { ArrowLeft: [0.12, 0], ArrowRight: [-0.12, 0], ArrowUp: [0, 0.08], ArrowDown: [0, -0.08] }[e.key]; if (d) { e.preventDefault(); turn(...d); } });
  }
}

/** Mueve la cámara entre el plano (sin altura) y el espacio-tiempo. */
export function viewSwitch(cam, views, render) {
  let stop = () => {};
  return (name, ms = 1100) => {
    stop(); const a = { az: cam.az, el: cam.el, lift: cam.lift }, b = views[name];
    a.az = Math.atan2(Math.sin(a.az - b.az), Math.cos(a.az - b.az)) + b.az; // por el camino corto
    stop = tween(ms, (x) => { for (const k of ['az', 'el', 'lift']) cam[k] = a[k] + (b[k] - a[k]) * x; render(); });
  };
}

// --- trazas [t, x, y, …] ---------------------------------------------------------------------------
export function at(p, t) {
  const n = p.length / 3; if (t < p[0] || t > p[3 * n - 3]) return null;
  let a = 0, b = n - 1; while (b - a > 1) { const m = (a + b) >> 1; if (p[3 * m] <= t) a = m; else b = m; }
  const [t0, x0, y0, t1, x1, y1] = p.slice(3 * a, 3 * a + 6), f = t1 > t0 ? (t - t0) / (t1 - t0) : 0;
  return [x0 + (x1 - x0) * f, y0 + (y1 - y0) * f, t1 > t0 ? Math.hypot(x1 - x0, y1 - y0) / (t1 - t0) : 0];
}
/** Encuadre con el ``keep`` central de los puntos. */
export function frame(traces, keep = 0.94) {
  const q = (k) => { const v = traces.flatMap((p) => p.filter((_, i) => i % 3 === k)).sort((a, b) => a - b), c = (1 - keep) / 2; return [v[Math.floor(v.length * c)], v[Math.ceil(v.length * (1 - c)) - 1]]; };
  const [x0, x1] = q(1), [y0, y1] = q(2); return [x0, y0, x1, y1];
}
export { reduced };
