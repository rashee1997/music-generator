// roomrack.js - the Room designer's physical-engine modules, in the instrument designer's rack style (synthkit.js knobs):
//   view3d          the room in 3-D, every face coloured by what it absorbs at 1 kHz; drag to orbit, wheel to zoom,
//                   click a face to select it (its material is then edited on its own). Listener, source, the image
//                   reflections, the late-field directions and coupled rooms are drawn in the same space.
//   shapeModule     the room's shape and its dimension knobs (room_engine.geometry)
//   surfaceModule   what every face is made of: by label (floor, ceiling, walls, each side) or one face, picked from the
//                   physical library, the legacy table, or a material built in the lab
//   materialLab     a material built from its layers (porous, panel, perforated, rigid): knobs on the engine's own
//                   validity ranges, its absorption curve (random incidence and at 0/45/75 degrees) redrawn on every turn
//   physicsModule   air, speed of sound and the surreal layers (wall gain, inner scale, dispersion, drift, decay shape)
//   coupledModule   rooms joined through an aperture (a nave's chapel, a stage house), or through a portal (a delay)
//   outdoorModule   a path in the open: ground, distance, heights, wind and temperature gradient, turbulence
// Every curve and number is the engine's (rooms_physical.py); the page only draws and edits the preset.
import { api } from './api.js';
import { h } from './strip.js';
import { fmt, knob, seg, sv } from './synthkit.js';

const clone = (x) => JSON.parse(JSON.stringify(x));
const BAND_1K = 4;                          // index of 1 kHz in the engine's octave list (63 … 16k)
export const alphaColor = (a, alpha = 1) => `hsla(${Math.round(215 - 195 * Math.min(1, Math.max(0, a)))}, 70%, ${Math.round(58 - 14 * Math.min(1, a))}%, ${alpha})`;
const matName = (m) => (m == null ? '—' : typeof m === 'string' ? m : m.name || (m.base ? `${m.base}*` : `custom ${m.kind || ''}`));

// ---------------------------------------------------------------- small charts
export function alphaSpark(alpha, w = 64, hh = 18) {
  if (!alpha) return '';
  const bw = w / alpha.length;
  return sv('svg', { class: 'rr-spark', width: w, height: hh, viewBox: `0 0 ${w} ${hh}` },
    h('title', {}, `absorption ${alpha.map((x) => x.toFixed(2)).join(' ')}`),
    ...alpha.map((a, i) => sv('rect', { x: i * bw + 0.5, y: hh - a * hh, width: bw - 1, height: Math.max(0.5, a * hh), fill: alphaColor(a) })));
}

// one or more curves over log frequency, 0..1 (absorption) or dB
export function curveChart(o) {
  const W = 320, H = o.height || 120, L = 30, R = W - 6, T = 6, B = H - 16;
  const f0 = o.f[0], f1 = o.f[o.f.length - 1];
  const X = (f) => L + Math.log(f / f0) / Math.log(f1 / f0) * (R - L);
  const [y0, y1] = o.range || [0, 1];
  const Y = (v) => B - (Math.min(y1, Math.max(y0, v)) - y0) / (y1 - y0) * (B - T);
  const kids = [];
  for (const g of o.yticks || [y0, (y0 + y1) / 2, y1]) {
    kids.push(sv('line', { x1: L, x2: R, y1: Y(g), y2: Y(g), class: 'sk-grid' }), sv('text', { x: 2, y: Y(g) + 3, class: 'sk-gtx' }, o.ytick ? o.ytick(g) : g));
  }
  for (const f of [63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]) {
    if (f < f0 || f > f1) continue;
    kids.push(sv('line', { x1: X(f), x2: X(f), y1: T, y2: B, class: 'sk-grid' }), sv('text', { x: X(f) - 8, y: H - 3, class: 'sk-gtx' }, f >= 1000 ? `${f / 1000}k` : f));
  }
  for (const c of o.curves) {
    if (!c.y) continue;
    const d = c.y.map((v, i) => `${i ? 'L' : 'M'}${X(o.f[i]).toFixed(1)} ${Y(v).toFixed(1)}`).join(' ');
    if (c.fill) kids.push(sv('path', { d: `${d} L${X(f1)} ${Y(y0)} L${X(f0)} ${Y(y0)} Z`, class: 'sk-area' }));
    kids.push(sv('path', { d, class: 'sk-line', style: `stroke:${c.color || 'var(--accent)'};${c.dash ? 'stroke-dasharray:4 3;' : ''}` }));
  }
  const legend = h('div', { class: 'rr-legend' }, ...o.curves.filter((c) => c.label && c.y).map((c) => h('span', {}, h('i', { style: `background:${c.color || 'var(--accent)'}` }), c.label)));
  return h('div', { class: 'rr-chart' }, sv('svg', { class: 'sk-graph', viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: 'none' }, ...kids), legend);
}

// where the late energy arrives from, seen from above (azimuth around, elevation as the distance from the rim)
export function polarDirections(dirs) {
  const S = 160, c = S / 2, R = S / 2 - 14;
  const kids = [sv('circle', { cx: c, cy: c, r: R, class: 'rr-ring' }), sv('circle', { cx: c, cy: c, r: R / 2, class: 'rr-ring' }),
    sv('line', { x1: c, x2: c, y1: c - R, y2: c + R, class: 'rr-ring' }), sv('line', { x1: c - R, x2: c + R, y1: c, y2: c, class: 'rr-ring' }),
    sv('text', { x: c - 10, y: 10, class: 'sk-gtx' }, 'front'), sv('text', { x: c - 9, y: S - 2, class: 'sk-gtx' }, 'back'),
    sv('text', { x: 0, y: c - 3, class: 'sk-gtx' }, 'L'), sv('text', { x: S - 8, y: c - 3, class: 'sk-gtx' }, 'R')];
  const mx = Math.max(0.01, ...dirs.map((d) => d.share));
  for (const d of dirs) {
    const a = d.azimuth * Math.PI / 180, rr = R * (1 - Math.abs(d.elevation) / 90);
    const x = c + Math.sin(a) * rr, y = c - Math.cos(a) * rr;
    kids.push(sv('circle', { cx: x, cy: y, r: 3 + 9 * d.share / mx, class: `rr-dir${d.elevation > 15 ? ' up' : d.elevation < -15 ? ' down' : ''}` },
      sv('title', {}, `${d.azimuth}° az, ${d.elevation}° el: ${Math.round(d.share * 100)} % of the late energy`)));
  }
  kids.push(sv('circle', { cx: c, cy: c, r: 4, fill: '#e8ecf7' }));
  return sv('svg', { class: 'rr-polar', viewBox: `0 0 ${S} ${S}` }, ...kids);
}

// ---------------------------------------------------------------- 3-D view
// o: { canvas, get: () => ({ faces, coupled, listener, source, taps, dirs, selected, bounds }), onPick(face|null) }
export function view3d(o) {
  const cv = o.canvas;
  const cam = { yaw: -0.65, pitch: 0.55, zoom: 1 };
  let proj = null;
  function project(p, ctr, s, W, H) {
    const x = p[0] - ctr[0], y = p[1] - ctr[1], z = p[2] - ctr[2];
    const cy = Math.cos(cam.yaw), sy = Math.sin(cam.yaw), cp = Math.cos(cam.pitch), sp = Math.sin(cam.pitch);
    const x1 = x * cy - y * sy, y1 = x * sy + y * cy;           // turn about z
    const y2 = y1 * cp - z * sp, z2 = y1 * sp + z * cp;          // tilt: y2 is depth, z2 up
    const persp = 1 / (1 + y2 / (s.span * 3.2));
    return [W / 2 + x1 * s.k * persp, H / 2 - z2 * s.k * persp, y2];
  }
  function draw() {
    const st = o.get();
    const r = cv.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    if (r.width < 10) return;
    cv.width = r.width * dpr; cv.height = r.height * dpr;
    const g = cv.getContext('2d'); g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, r.width, r.height);
    if (!st || !st.faces) { g.fillStyle = '#8790a8'; g.font = '12px system-ui'; g.fillText('working out the room…', 12, 20); return; }
    const [lo, hi] = st.bounds;
    // coupled rooms sit beside the main one (+x), a gap apart: their place is not physical, only their size is
    const extra = [];
    let off = hi[0] + Math.max(2, 0.15 * (hi[0] - lo[0]));
    for (const c of st.coupled || []) {
      if (!c.faces) continue;
      let cx0 = Infinity, cx1 = -Infinity;
      for (const f of c.faces) for (const p of f) { cx0 = Math.min(cx0, p[0]); cx1 = Math.max(cx1, p[0]); }
      extra.push({ faces: c.faces.map((f) => f.map((p) => [p[0] - cx0 + off, p[1], p[2]])), info: c });
      off += (cx1 - cx0) + 2;
    }
    const all = [lo, hi]; for (const e of extra) for (const f of e.faces) all.push(...f);
    const mn = [0, 1, 2].map((i) => Math.min(...all.map((p) => p[i]))), mxp = [0, 1, 2].map((i) => Math.max(...all.map((p) => p[i])));
    const ctr = mn.map((v, i) => (v + mxp[i]) / 2), span = Math.max(1, Math.hypot(mxp[0] - mn[0], mxp[1] - mn[1], mxp[2] - mn[2]));
    const s = { k: Math.min(r.width, r.height) / span * 0.95 * cam.zoom, span };
    const P = (p) => project(p, ctr, s, r.width, r.height);
    // floor grid
    g.strokeStyle = 'rgba(70,80,120,.25)'; g.lineWidth = 1;
    const step = Math.pow(10, Math.floor(Math.log10(span / 4)));
    for (let x = Math.floor(mn[0] / step) * step; x <= mxp[0]; x += step) { const a = P([x, mn[1], 0]), b = P([x, mxp[1], 0]); g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.stroke(); }
    for (let y = Math.floor(mn[1] / step) * step; y <= mxp[1]; y += step) { const a = P([mn[0], y, 0]), b = P([mxp[0], y, 0]); g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.stroke(); }
    // faces, far to near
    const polys = st.faces.map((f) => ({ f, pts: f.poly.map(P) }));
    for (const e of extra) for (const f of e.faces) polys.push({ ghost: true, pts: f.map(P) });
    for (const p of polys) p.depth = p.pts.reduce((a, q) => a + q[2], 0) / p.pts.length;
    polys.sort((a, b) => b.depth - a.depth);
    for (const p of polys) {
      g.beginPath(); p.pts.forEach((q, i) => (i ? g.lineTo(q[0], q[1]) : g.moveTo(q[0], q[1]))); g.closePath();
      if (p.ghost) { g.fillStyle = 'rgba(143,155,255,.05)'; g.fill(); g.strokeStyle = 'rgba(143,155,255,.45)'; g.setLineDash([4, 3]); g.lineWidth = 1; g.stroke(); g.setLineDash([]); continue; }
      const sel = st.selected != null && st.selected === p.f.i, open = p.f.material === 'open';
      g.fillStyle = open ? 'rgba(0,0,0,0)' : alphaColor(p.f.alpha[BAND_1K], sel ? 0.55 : 0.22); g.fill();
      g.strokeStyle = sel ? '#fff' : open ? 'rgba(200,200,255,.35)' : alphaColor(p.f.alpha[BAND_1K], 0.9); g.lineWidth = sel ? 2.2 : 1;
      if (open) g.setLineDash([3, 4]); g.stroke(); g.setLineDash([]);
    }
    // reflections: a ray from the listener toward each image (brighter = louder), late directions as short arrows
    const L = P(st.listener);
    for (const t of st.taps || []) {
      const az = t.azimuth * Math.PI / 180, el = t.elevation * Math.PI / 180, d = Math.min(t.distance_m * 0.5, span * 0.22);
      const q = P([st.listener[0] + Math.sin(az) * Math.cos(el) * d, st.listener[1] + Math.cos(az) * Math.cos(el) * d, st.listener[2] + Math.sin(el) * d]);
      g.strokeStyle = `rgba(122,162,255,${Math.max(0.12, Math.min(0.9, 1 + t.level_db / 30))})`; g.lineWidth = 1.4;
      g.beginPath(); g.moveTo(L[0], L[1]); g.lineTo(q[0], q[1]); g.stroke();
    }
    for (const dd of st.dirs || []) {
      const az = dd.azimuth * Math.PI / 180, el = dd.elevation * Math.PI / 180, d = span * 0.08 * (0.6 + 3 * dd.share);
      const q = P([st.listener[0] + Math.sin(az) * Math.cos(el) * d, st.listener[1] + Math.cos(az) * Math.cos(el) * d, st.listener[2] + Math.sin(el) * d]);
      g.strokeStyle = 'rgba(255,184,77,.75)'; g.lineWidth = 2; g.beginPath(); g.moveTo(L[0], L[1]); g.lineTo(q[0], q[1]); g.stroke();
    }
    const Sx = P(st.source);
    g.strokeStyle = 'rgba(255,255,255,.4)'; g.lineWidth = 1; g.beginPath(); g.moveTo(L[0], L[1]); g.lineTo(Sx[0], Sx[1]); g.stroke();
    dot(g, Sx[0], Sx[1], 6, '#ff8a5b'); dot(g, L[0], L[1], 7, '#e8ecf7');
    // ear-height shadows on the floor, so the eye can place the two points
    for (const [p, c] of [[st.listener, '#e8ecf7'], [st.source, '#ff8a5b']]) {
      const a = P(p), b = P([p[0], p[1], 0]); g.strokeStyle = c; g.globalAlpha = 0.35; g.setLineDash([2, 3]); g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.stroke(); g.setLineDash([]); g.globalAlpha = 1;
    }
    for (const e of extra) {
      const top = P([e.faces[0][0][0], (mn[1] + mxp[1]) / 2, mxp[2]]);
      g.fillStyle = '#aab3ff'; g.font = '11px system-ui';
      g.fillText(`coupled ${Math.round(e.info.volume_m3)} m³ · ${e.info.aperture_m2} m²${e.info.delay_ms ? ` · portal ${e.info.delay_ms} ms` : ''}`, top[0], top[1] - 6);
    }
    proj = polys.filter((p) => !p.ghost);
  }
  const dot = (g, x, y, r, c) => { g.fillStyle = c; g.beginPath(); g.arc(x, y, r, 0, 7); g.fill(); g.strokeStyle = '#0b0d16'; g.lineWidth = 2; g.stroke(); };
  const inside = (pts, x, y) => { let c = false; for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) { const [xi, yi] = pts[i], [xj, yj] = pts[j]; if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi || 1e-9) + xi) c = !c; } return c; };
  cv.addEventListener('pointerdown', (e) => {
    e.preventDefault(); cv.setPointerCapture(e.pointerId);
    const x0 = e.clientX, y0 = e.clientY, c0 = { ...cam }; let moved = false;
    const mv = (ev) => { if (Math.hypot(ev.clientX - x0, ev.clientY - y0) > 3) moved = true; cam.yaw = c0.yaw + (ev.clientX - x0) * 0.008; cam.pitch = Math.max(-0.1, Math.min(1.5, c0.pitch + (ev.clientY - y0) * 0.006)); draw(); };
    const up = (ev) => {
      cv.removeEventListener('pointermove', mv); cv.removeEventListener('pointerup', up); cv.removeEventListener('pointercancel', up);
      if (moved || !proj) return;
      const r = cv.getBoundingClientRect(), x = ev.clientX - r.left, y = ev.clientY - r.top;
      // the nearest face under the pointer (faces are sorted far to near: take the last hit)
      let hit = null; for (const p of proj) if (inside(p.pts, x, y)) hit = p.f;
      o.onPick && o.onPick(hit ? hit.i : null);
    };
    cv.addEventListener('pointermove', mv); cv.addEventListener('pointerup', up); cv.addEventListener('pointercancel', up);
  });
  cv.addEventListener('wheel', (e) => { e.preventDefault(); cam.zoom = Math.max(0.4, Math.min(4, cam.zoom * (e.deltaY < 0 ? 1.1 : 1 / 1.1))); draw(); }, { passive: false });
  cv.addEventListener('dblclick', () => { Object.assign(cam, { yaw: -0.65, pitch: 0.55, zoom: 1 }); draw(); });
  return { draw, view: (yaw, pitch) => { cam.yaw = yaw; cam.pitch = pitch; draw(); } };
}

// ---------------------------------------------------------------- rack module chrome
export function module(title, kids, o = {}) {
  const d = h('details', { class: `fk-card sk-module rr-mod${o.cls ? ` ${o.cls}` : ''}`, open: o.closed ? undefined : true });
  d.append(h('summary', {}, h('span', { class: 'rr-mt' }, title), o.badge ? h('span', { class: 'fk-badge' }, o.badge) : '', o.right || ''), ...[].concat(kids).filter(Boolean));
  return d;
}
const knobs = (...k) => h('div', { class: 'sk-knobs' }, ...k.filter(Boolean));
const spec = (row) => ({ min: row[0], max: row[1], unit: row[2], label: row[3], log: row[4], def: row[5] });

// a knob writing obj[key]; `final` runs after a drag ends (re-analyse), `live` while it turns (redraw)
function kb(obj, key, row, o = {}) {
  const s = spec(row);
  return knob({ label: o.label || s.label, value: obj[key], def: o.def ?? s.def, min: s.min, max: s.max, unit: s.unit, log: s.log || undefined, step: o.step,
    help: o.help || '', onInput: (v) => { obj[key] = v; o.live && o.live(v); }, onChange: (v) => { obj[key] = v; o.final && o.final(v); } });
}

// ---------------------------------------------------------------- shape
export function shapeModule(G, S, on) {
  const shape = String(G.shape || 'box');
  const pick = (v) => {
    if (v === shape) return;
    for (const k of Object.keys((S.shapes[shape] || {}).keys || {})) delete G[k];
    G.shape = v; G.engine = 'physical';
    Object.assign(G, S.shapes[v].keys);
    if (v === 'polyhedron' && !G.vertices) G.vertices = [[0, 0, 0], [10, 0, 0], [5, 9, 0], [0, 0, 6], [10, 0, 6], [5, 9, 6], [5, 3, 10]];
    // null, not deleted: a scene's room is merged over the room before it, so a missing key would bring the old
    // listener back; null puts the listener at the new room's default place (geometry.Room.listener)
    G.listener = null;
    on.rebuild();
  };
  const dims = Object.keys((S.shapes[shape] || {}).keys || {}).map((k) => kb(G, k, S.dims[k], { def: S.shapes[shape].keys[k], step: k === 'segments' ? 1 : undefined, live: on.live, final: on.final,
    help: k === 'segments' ? 'How many flat faces approximate the curve (more: rounder, slower)' : '' }));
  const gallery = h('div', { class: 'rr-shapes' }, ...Object.entries(S.shapes).map(([k, v]) => h('button', { class: `rr-shape${k === shape ? ' on' : ''}`, title: v.note, onclick: () => pick(k) }, shapeIcon(k), h('span', {}, v.label))));
  const verts = shape === 'polyhedron' ? vertexEditor(G, on) : '';
  return module('Shape', [gallery, knobs(...dims), verts, h('div', { class: 'note' }, S.shapes[shape] ? S.shapes[shape].note : '')], { badge: (S.shapes[shape] || {}).label });
}
function vertexEditor(G, on) {
  const ta = h('textarea', { class: 'mono rd-raw', rows: 5, spellcheck: 'false' }, (G.vertices || []).map((p) => p.join(', ')).join('\n'));
  ta.addEventListener('keydown', (e) => e.stopPropagation());
  ta.addEventListener('change', () => {
    const v = ta.value.split('\n').map((l) => l.split(/[ ,]+/).filter(Boolean).map(Number)).filter((p) => p.length === 3 && p.every(Number.isFinite));
    if (v.length >= 4) { G.vertices = v; G.listener = null; on.rebuild(); } else ta.classList.add('bad');
  });
  return h('div', {}, h('div', { class: 'sk-gt' }, 'Points of the hull (x, y, z in m, one per line): the room is the smallest convex shape around them'), ta);
}
function shapeIcon(k) {
  const P = {
    box: 'M4 8 L14 4 L24 8 L24 20 L14 24 L4 20 Z M4 8 L14 12 L24 8 M14 12 L14 24',
    dome: 'M4 22 L4 14 A10 10 0 0 1 24 14 L24 22 Z M4 14 L24 14',
    cylinder: 'M6 6 A8 3 0 0 0 22 6 A8 3 0 0 0 6 6 L6 22 A8 3 0 0 0 22 22 L22 6',
    vault: 'M4 22 L4 14 A10 10 0 0 1 24 14 L24 22 Z',
    tunnel: 'M2 22 L2 16 A6 6 0 0 1 14 16 L14 22 Z M14 16 L26 12 M14 22 L26 18',
    wedge: 'M4 22 L4 14 L14 5 L24 14 L24 22 Z',
    hexagonal: 'M9 5 L19 5 L24 14 L19 23 L9 23 L4 14 Z',
    octagonal: 'M10 4 L18 4 L24 10 L24 18 L18 24 L10 24 L4 18 L4 10 Z',
    ellipsoid: 'M2 14 A12 8 0 1 0 26 14 A12 8 0 1 0 2 14 M2 14 A12 3 0 0 0 26 14',
    polyhedron: 'M5 18 L10 5 L22 8 L24 20 L13 25 Z M10 5 L13 25 M22 8 L5 18',
  };
  return sv('svg', { width: 28, height: 28, viewBox: '0 0 28 28' }, sv('path', { d: P[k] || P.box, class: 'rr-icon' }));
}

// ---------------------------------------------------------------- surfaces
// The assignment precedence is the engine's: faces{i} > label > walls > default.
export function surfaceModule(G, S, A, ctx) {
  const mats = G.materials || (G.materials = {});
  const faces = (A && A.faces) || [];
  const labels = [...new Set(faces.map((f) => f.label))];
  const sides = labels.filter((l) => ['left', 'right', 'front', 'back'].includes(l));
  const slots = [['default', 'everything not named'], ...labels.filter((l) => !sides.includes(l)).map((l) => [l, '']), ...(sides.length ? [['walls', 'the four sides']] : []), ...sides.map((l) => [l, ''])];
  const areaOf = (lab) => faces.filter((f) => (lab === 'walls' ? sides.includes(f.label) : f.label === lab)).reduce((a, f) => a + f.area_m2, 0);
  const alphaOf = (lab) => { const f = faces.find((x) => (lab === 'walls' ? sides.includes(x.label) : lab === 'default' ? true : x.label === lab)); return f && f.alpha; };
  const row = (key, note, isFace) => {
    const cur = isFace ? (mats.faces || {})[key] : mats[key];
    const area = isFace ? (faces[key] || {}).area_m2 : areaOf(key);
    return h('div', { class: `rr-slot${ctx.selected === (isFace ? +key : key) ? ' on' : ''}` },
      h('span', { class: 'rr-sl' }, isFace ? `face ${key} (${(faces[key] || {}).label})` : key, note ? h('span', { class: 'sub' }, ` ${note}`) : ''),
      h('span', { class: 'sub mono' }, area ? `${Math.round(area)} m²` : ''),
      h('button', { class: `rr-mat${cur ? '' : ' inherit'}`, title: cur ? JSON.stringify(cur) : 'inherited: click to choose', onclick: () => ctx.browse(isFace ? { face: +key } : { label: key }) },
        alphaSpark(isFace ? (faces[key] || {}).alpha : alphaOf(key), 44, 14), matName(cur) + (cur ? '' : ' ↑')),
      cur != null ? h('button', { class: 'ds-x', title: 'Inherit from the less specific slot', onclick: () => { if (isFace) { delete mats.faces[key]; if (!Object.keys(mats.faces).length) delete mats.faces; } else delete mats[key]; ctx.rebuild(); } }, '×') : '');
  };
  const faceRows = Object.keys(mats.faces || {}).map((k) => row(k, '', true));
  const selFace = ctx.selected != null && typeof ctx.selected === 'number' && faces[ctx.selected];
  return module('Surfaces', [
    h('div', { class: 'sk-gt' }, 'What each part of the room is made of. A face named on its own wins over its label, a label over "walls", "walls" over "default".'),
    ...slots.map(([k, n]) => row(k, n, false)), ...faceRows,
    selFace ? h('div', { class: 'rr-pick' }, `Selected in the 3-D view: face ${selFace.i} (${selFace.label}, ${Math.round(selFace.area_m2)} m²) · ${matName(selFace.material)}`,
      h('button', { class: 'primary', onclick: () => ctx.browse({ face: selFace.i }) }, 'Give this face its own material')) : h('div', { class: 'note' }, 'Click a face in the 3-D view to give it a material of its own.'),
  ], { badge: `${faces.length} faces` });
}

// the material browser: library (built), legacy table, and "build one"
export function materialBrowser(S, legacy, cur, onPick, onBuild) {
  const q = h('input', { placeholder: 'Filter materials…', class: 'rr-q' });
  const box = h('div', { class: 'rr-mlist' });
  const items = [
    ...S.physical_materials.map((m) => ({ name: m.name, kind: m.kind, why: m.why, alpha: m.alpha, src: 'built' })),
    ...Object.entries(legacy || {}).map(([k, a]) => ({ name: k, kind: 'table', why: 'measured coefficients (legacy table)', alpha: a, src: 'table' })),
    { name: 'open', kind: 'open', why: 'no surface: sound leaves and never returns (a doorway, the sky)', alpha: S.bands_hz.map(() => 1), src: 'built' },
  ];
  const draw = () => {
    const t = q.value.trim().toLowerCase();
    box.replaceChildren(...items.filter((m) => !t || m.name.includes(t) || (m.why || '').toLowerCase().includes(t) || m.kind.includes(t)).map((m) =>
      h('button', { class: `rr-mitem${matName(cur) === m.name ? ' on' : ''}`, title: m.why, onclick: () => onPick(m.name) },
        alphaSpark(m.alpha, 72, 18), h('b', {}, m.name), h('span', { class: `rr-kind k-${m.kind}` }, m.kind), h('span', { class: 'sub rr-why' }, m.why || ''))));
  };
  q.addEventListener('input', draw); q.addEventListener('keydown', (e) => e.stopPropagation());
  draw();
  return h('div', { class: 'rr-browser' }, h('div', { class: 'sk-row' }, q, h('button', { onclick: onBuild }, '＋ Build a material')), box);
}

// ---------------------------------------------------------------- material lab
// spec is edited in place; onApply(spec) writes it to the slot. Curves come from /room/material on every change.
export function materialLab(pid, S, spec0, onApply, onCancel) {
  const m = clone(typeof spec0 === 'object' && spec0 ? spec0 : { kind: 'porous', flow_resistivity: 15000, thickness_m: 0.05 });
  const el = h('div', { class: 'rr-lab' });
  const chart = h('div', {}), info = h('div', { class: 'sub' });
  let t = null, seqn = 0;
  const refresh = () => { clearTimeout(t); t = setTimeout(async () => {
    const my = ++seqn;
    try {
      const r = await api.room.material(pid, { spec: m });
      if (my !== seqn) return;
      const by = r.by_angle || {};
      chart.replaceChildren(curveChart({ f: r.f_hz, height: 130, curves: [
        { y: r.alpha, label: 'random incidence', fill: true },
        { y: by['0'], label: '0°', color: '#3ee0a1', dash: true }, { y: by['45'], label: '45°', color: '#ffcf7a', dash: true }, { y: by['75'], label: '75°', color: '#ff7ab8', dash: true },
        { y: r.scattering, label: 'scattering', color: '#8f9bb3' }] }));
      info.textContent = `α per octave ${r.octaves.alpha.map((x) => x.toFixed(2)).join(' · ')}`;
    } catch (e) { if (my === seqn) info.textContent = e.message; }
  }, 120); };
  const draw = () => {
    const kind = m.kind;
    const ks = S.kinds[kind] || {};
    const base = h('select', { title: 'Start from a library material' }, h('option', { value: '' }, 'start from…'),
      ...S.physical_materials.filter((x) => S.kinds[x.kind]).map((x) => h('option', { value: x.name }, `${x.name} (${x.kind})`)));
    base.addEventListener('change', () => { const x = S.physical_materials.find((y) => y.name === base.value); if (x) { for (const k of Object.keys(m)) delete m[k]; Object.assign(m, { kind: x.kind }, clone(x.params)); draw(); } });
    const name = h('input', { value: m.name || '', placeholder: 'name (optional)', class: 'rr-q' });
    name.addEventListener('input', () => { if (name.value.trim()) m.name = name.value.trim(); else delete m.name; });
    name.addEventListener('keydown', (e) => e.stopPropagation());
    el.replaceChildren(
      h('div', { class: 'sk-row' }, seg(Object.keys(S.kinds).map((k) => [k, k]), kind, (v) => {
        for (const k of Object.keys(m)) if (k !== 'name') delete m[k];
        const ex = S.physical_materials.find((x) => x.kind === v);        // start from the library's first of that kind
        Object.assign(m, ex ? clone(ex.params) : {}, { kind: v }); draw();
      }, 'How the surface is built'), base),
      knobs(...Object.entries(ks).map(([k, row]) => kb(m, k, row, { final: refresh, help: (S.units || {})[k] || '' }))),
      h('div', { class: 'sk-row' }, h('label', { class: 'sk-chk', title: 'Free air behind the layer: it radiates through (a window, a tent)' },
        (() => { const c = h('input', { type: 'checkbox', checked: m.back === 'open' }); c.addEventListener('change', () => { if (c.checked) m.back = 'open'; else delete m.back; refresh(); }); return c; })(), 'open behind'), name),
      chart, info,
      h('div', { class: 'sk-row' }, h('button', { class: 'primary', onclick: () => onApply(clone(m)) }, 'Use this material'), h('button', { onclick: onCancel }, 'Close')));
    refresh();
  };
  draw();
  return el;
}

// ---------------------------------------------------------------- absorbers laid on a face
export function absorberModule(G, S, legacy, A, on) {
  const list = G.absorbers || [];
  const labels = [...new Set(((A && A.faces) || []).map((f) => f.label))];
  const names = [...S.physical_materials.map((m) => m.name), ...Object.keys(legacy || {})];
  return module('Absorbers', [
    ...list.map((a, i) => h('div', { class: 'rr-abs' },
      selBox(names, a.surface, (v) => { a.surface = v; on.final(); }),
      h('span', { class: 'sub' }, 'on'), selBox(labels.length ? labels : ['floor'], a.on || 'floor', (v) => { a.on = v; on.final(); }),
      knob({ label: 'Area', value: a.area_m2, min: 0, max: 20000, unit: 'm²', log: false, size: 30, onChange: (v) => { a.area_m2 = v; on.final(); } }),
      h('button', { class: 'ds-x', onclick: () => { list.splice(i, 1); on.rebuild(); } }, '×'))),
    h('button', { class: 'ds-x', onclick: () => { (G.absorbers || (G.absorbers = [])).push({ surface: 'audience_seated', area_m2: 40, on: 'floor' }); on.rebuild(); } }, '+ absorber (an audience, a rug, a bass trap)'),
    h('div', { class: 'note' }, 'An area laid on a face (the floor unless you choose): the face absorbs what the share of its area says.'),
  ], { closed: !list.length, badge: list.length ? String(list.length) : '' });
}
function selBox(opts, v, on) { const s = h('select', {}, ...opts.map((x) => h('option', { value: x }, x))); s.value = v; s.addEventListener('change', () => on(s.value)); return s; }

// ---------------------------------------------------------------- physics and the surreal
export function physicsModule(G, S, on) {
  const ph = G.physics || {};
  const commit = () => { const clean = Object.fromEntries(Object.entries(ph).filter(([, v]) => v != null && v !== '')); if (Object.keys(clean).length) G.physics = clean; else delete G.physics; on.final(); };
  const k = (key, o = {}) => kb(ph, key, S.physics[key], { final: commit, ...o });
  const shape = ph.decay_shape || 'natural';
  const shapeKnob = { bloom: 'bloom_s', gate: 'gate_s', freeze: 'freeze_s' }[shape];
  const surreal = ['reflection_gain', 'inner_scale', 'dispersion', 'drift_hz_per_s'].some((x) => ph[x] != null && ph[x] !== S.physics[x][5]) || shape !== 'natural';
  return module('Physics', [
    h('div', { class: 'sk-gt' }, 'The air'),
    knobs(k('temp_c'), k('rh'), k('c_m_s', { help: 'The speed of sound itself: 343 m/s in air; slower makes a room larger in time, faster smaller' })),
    h('div', { class: 'sk-gt' }, 'Beyond the real (a real room leaves these at their defaults)'),
    knobs(k('reflection_gain', { help: 'Energy a wall gives back per bounce, ×(1-α): above 1 the walls feed the sound (bounded, never runaway)' }),
      k('inner_scale', { help: 'The room is this many times larger inside than outside: the tail takes the large room\'s time' }),
      k('dispersion', { help: 'Speed of sound per band ∝ (f/1 kHz)^k: the tail chirps; k > 0 highs arrive and die first' }),
      k('drift_hz_per_s', { help: 'Every later reflection is frequency-shifted further: the room climbs or sinks in pitch' }),
      k('max_tail_s')),
    h('div', { class: 'sk-row' }, h('span', { class: 'sub' }, 'Decay shape'), seg(S.decay_shapes.map((x) => [x, x]), shape, (v) => { if (v === 'natural') delete ph.decay_shape; else ph.decay_shape = v; G.physics = ph; commit(); on.rebuild(); },
      'natural; bloom swells first; reverse runs backwards and stops dead; gate holds then cuts; freeze holds the field')),
    shapeKnob ? knobs(k(shapeKnob)) : '',
  ], { badge: surreal ? 'surreal' : 'real', cls: surreal ? 'rr-surreal' : '' });
}

// ---------------------------------------------------------------- coupled rooms
export function coupledModule(G, S, A, on) {
  const links = G.coupled || [];
  const add = () => { (G.coupled || (G.coupled = [])).push({ geometry: { width_m: 8, depth_m: 10, height_m: 12, materials: { default: 'rough_stone' } }, aperture_m2: 12 }); on.rebuild(); };
  return module('Coupled rooms', [
    h('div', { class: 'sk-gt' }, 'A second volume joined through an opening: a chapel off a nave, a stage house, a stairwell. Its own decay comes back through the aperture as a second, slower slope. A delay turns the opening into a portal to a place that is not next door.'),
    ...links.map((l, i) => {
      const g2 = l.geometry || (l.geometry = {});
      const shape = String(g2.shape || 'box');
      const info = (A && A.coupled && A.coupled[i]) || {};
      return h('div', { class: 'rr-link' },
        h('div', { class: 'sk-row' }, h('b', {}, `Room ${i + 2}`), h('span', { class: 'sub' }, info.volume_m3 ? `${Math.round(info.volume_m3)} m³` : ''),
          selBox(Object.keys(S.shapes).filter((x) => x !== 'polyhedron'), shape, (v) => { for (const k of Object.keys((S.shapes[shape] || {}).keys || {})) delete g2[k]; g2.shape = v; Object.assign(g2, S.shapes[v].keys); on.rebuild(); }),
          selBox([...S.physical_materials.map((m) => m.name), 'plaster', 'wood', 'concrete'], typeof (g2.materials || {}).default === 'string' ? g2.materials.default : 'rough_stone', (v) => { g2.materials = Object.assign(g2.materials || {}, { default: v }); on.final(); }),
          h('button', { class: 'ds-x', onclick: () => { links.splice(i, 1); if (!links.length) delete G.coupled; on.rebuild(); } }, '×')),
        knobs(...Object.keys((S.shapes[shape] || {}).keys || {}).filter((k) => k !== 'segments').map((k) => kb(g2, k, S.dims[k], { def: S.shapes[shape].keys[k], final: on.final })),
          kb(l, 'aperture_m2', [0.01, 10000, 'm²', 'Aperture', true, 12], { final: on.final, help: 'The opening between the two rooms' }),
          kb(l, 'delay_ms', [0, 2000, 'ms', 'Portal delay', false, 0], { final: on.final, help: '0: rooms that touch. More: the second room is heard from somewhere else, later' })),
        h('div', { class: 'sk-row' }, h('span', { class: 'sub' }, 'Listener in'), seg([['this', 'this room'], ['other', `room ${i + 2}`]], l.listener_in || 'this', (v) => { if (v === 'this') delete l.listener_in; else l.listener_in = v; on.final(); on.rebuild(); })));
    }),
    h('button', { class: 'ds-x', onclick: add }, '+ couple a room'),
  ], { closed: !links.length, badge: links.length ? `${links.length + 1} volumes` : '' });
}

// ---------------------------------------------------------------- the tracer and the early reflections
export function engineModule(G, S, A, opt, on) {
  return module('Engine', [
    knobs(knob({ label: 'Rays', value: opt.rays, min: 2000, max: 200000, log: true, step: 1000, def: 20000, help: 'Rays the tracer sends while you design (the render uses its own 20 000): more is smoother, slower', onChange: (v) => { opt.rays = v; on.final(); } }),
      kb(G, 'max_order', S.trace.max_order, { step: 1, final: on.final, help: 'Bounces followed per image source' }),
      kb(G, 'max_taps', S.trace.max_taps, { step: 1, final: on.final, help: 'Early reflections kept (the loudest)' }),
      kb(G, 'min_level_db', S.trace.min_level_db, { final: on.final, help: 'A reflection quieter than this is dropped' })),
    A ? h('div', { class: 'note' }, `Mean free path ${A.mean_free_path_m} m · mixing time ${A.mixing_ms} ms · Schroeder ${A.schroeder_hz} Hz · ${A.rays} rays`) : '',
  ], { closed: true });
}

// ---------------------------------------------------------------- listener and source, as knobs
export function placeModule(G, A, src, on) {
  if (!A) return '';
  const [lo, hi] = A.bounds, lis = G.listener || {};
  const L = A.listener;
  const set = (k) => (v) => { G.listener = Object.assign({ x: L[0], y: L[1], z: L[2] }, G.listener || {}, { [k]: v }); };
  const mk = (k, i, label) => knob({ label, value: lis[k] ?? L[i], min: +(lo[i] + 0.1).toFixed(2), max: +(hi[i] - 0.1).toFixed(2), unit: 'm', log: false, onInput: set(k), onChange: (v) => { set(k)(v); on.final(); } });
  return module('Listener and source', [
    knobs(mk('x', 0, 'Listener x'), mk('y', 1, 'Listener y'), mk('z', 2, 'Ear height'),
      knob({ label: 'Azimuth', value: src.azimuth, min: -180, max: 180, unit: '°', log: false, bipolar: true, onChange: (v) => { src.azimuth = v; on.final(); } }),
      knob({ label: 'Elevation', value: src.elevation, min: -45, max: 80, unit: '°', log: false, onChange: (v) => { src.elevation = v; on.final(); } }),
      knob({ label: 'Distance', value: src.distance, min: 0.3, max: 200, unit: 'm', log: true, onChange: (v) => { src.distance = v; on.final(); } })),
    h('div', { class: 'note' }, 'The listener is saved with the room. The source is only where the analysis listens from: a part keeps its own place in the score.'),
  ]);
}

// ---------------------------------------------------------------- outdoors
export function outdoorModule(pid, S, cfg, hearFn) {
  const grounds = ['grass_ground', 'forest_floor', 'fresh_snow', 'sand', 'asphalt', 'water_surface'].filter((g) => S.physical_materials.some((m) => m.name === g));
  for (const [k, row] of Object.entries(S.outdoor)) if (cfg[k] == null) cfg[k] = row[5];
  cfg.ground = cfg.ground || 'grass_ground';
  const chart = h('div', {}), info = h('div', { class: 'sub' });
  let t = null, seqn = 0;
  const refresh = () => { clearTimeout(t); t = setTimeout(async () => {
    const my = ++seqn;
    try {
      const r = await api.room.outdoor(pid, { cfg });
      if (my !== seqn) return;
      const tot = r.excess_db.map((v, i) => v + (r.air_db ? r.air_db[i] : 0));
      chart.replaceChildren(curveChart({ f: r.f_hz, height: 130, range: [-40, 10], yticks: [-40, -20, 0, 10], ytick: (v) => `${v}`,
        curves: [{ y: r.excess_db, label: 'ground + wind + turbulence', fill: false }, { y: r.air_db, label: 'air', color: '#5ad7ff', dash: true }, { y: tot, label: 'together', color: '#ffcf7a' }] }));
      info.textContent = `ground dip ${r.dip_db} dB at ${fmt(r.dip_hz, 'Hz')} · ground path +${r.ground_delay_ms} ms · spreading ${r.spreading_db} dB · ${r.gradient < 0 ? 'upward refraction (a shadow can form)' : r.gradient > 0 ? 'downward refraction (sound carries)' : 'still air'}`;
    } catch (e) { if (my === seqn) info.textContent = e.message; }
  }, 120); };
  const k = (key, o = {}) => kb(cfg, key, S.outdoor[key], { final: refresh, ...o });
  const groundSeg = seg(grounds.map((g) => [g, g.replace(/_ground|_surface|_floor/, '').replace('fresh_', '')]), cfg.ground, (v) => {
    cfg.ground = v; refresh();
    [...groundSeg.children].forEach((b, i) => b.classList.toggle('on', grounds[i] === v));
  });
  const el = module('Outdoors (a path in the open)', [
    h('div', { class: 'sk-gt' }, 'What a sound goes through between a source and a listener in the open: the ground it skims (impedance, the comb dip), wind and temperature bending it (a shadow upwind), turbulence blurring it, and the air.'),
    h('div', { class: 'sk-row' }, h('span', { class: 'sub' }, 'Ground'), groundSeg),
    knobs(k('distance_m'), k('source_h_m'), k('receiver_h_m'), k('wind_m_s'), k('wind_angle_deg', { help: '0: wind from the source (downwind), 180: into the wind (upwind)' }),
      k('temp_gradient_k_per_m', { help: 'Negative: air cools with height (a sunny day, sound bends up). Positive: an inversion (a still night, sound carries)' }), k('turbulence'), k('temp_c'), k('rh')),
    chart, info,
    h('div', { class: 'sk-row' }, h('button', { class: 'primary', onclick: () => hearFn(cfg) }, '▶ Hear across it'),
      h('button', { title: 'Copy the block for an ambience scene\'s propagation.outdoor', onclick: () => { navigator.clipboard && navigator.clipboard.writeText(JSON.stringify({ outdoor: cfg }, null, 2)); } }, 'Copy as JSON')),
    h('div', { class: 'note' }, 'Outdoors is a path, not a room: an ambience scene carries it as propagation.outdoor (the ambience designer), and a space with no walls is a room of "open" faces.'),
  ], { closed: true });
  el.addEventListener('toggle', () => { if (el.open) refresh(); });
  return el;
}
