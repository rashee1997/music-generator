// synthkit.js - the instrument designer's controls, drawn the way a commercial instrument draws them:
//   knob         a rotary control with its unit, its range from the engine (instrument_engine/shaping.ui_spec), drag / wheel /
//                double-click to reset / click the readout to type; a knob a macro drives wears the macro's ring
//   envEditor    a DAHDSR envelope you drag by its corners, with its knobs (Ableton Sampler, Vital)
//   filterEditor the filter's response curve (the engine's SVF, drawn from its analog prototype), cutoff and resonance by drag
//   lfoEditor    an LFO's shape over two seconds, with its rate, delay and fade
//   modMatrix    source → target → amount routings (Vital's matrix tab)
//   keymap       every voice / layer as a zone on a key × velocity grid, moved and resized by drag (Kontakt's mapping editor)
//   macroBar     named knobs that each drive several parameters; "Assign" then click any knob to route it (Serum, Vital)
// Nothing here knows a preset's schema: the designer passes values, ranges and what to do with a change.
import { h } from './strip.js';
import { pitchName } from './beats.js';

const NS = 'http://www.w3.org/2000/svg';
export function sv(tag, attrs = {}, ...kids) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v != null && v !== false) e.setAttribute(k, v);
  for (const c of kids.flat()) if (c != null) e.append(c instanceof Node ? c : document.createTextNode(String(c)));
  return e;
}
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));

export function fmt(v, unit) {
  if (v == null || Number.isNaN(v)) return '—';
  if (typeof v !== 'number') return String(v);
  let s;
  if (unit === 'MIDI') return `${pitchName(Math.round(v))} · ${Math.round(v)}`;
  if (unit === 'Hz' && Math.abs(v) >= 1000) return `${(v / 1000).toFixed(v >= 10000 ? 1 : 2)} kHz`;
  if (unit === 's' && Math.abs(v) < 1 && v !== 0) return `${Math.round(v * 1000)} ms`;
  const a = Math.abs(v);
  if (a === 0) return unit ? `0 ${unit}` : '0';
  s = a >= 100 ? v.toFixed(0) : a >= 10 ? v.toFixed(1) : a >= 1 ? v.toFixed(2) : v.toFixed(3);
  return unit ? `${s} ${unit}` : s;
}

// ---------------------------------------------------------------- macro learn: "Assign" arms it, the next knob click routes
export const learn = { macro: null, take: null, mapped: new Map() };   // mapped: path -> macro index (drawn as a ring)
export function setLearn(i, take) { learn.macro = i; learn.take = take; document.body.classList.toggle('sk-learning', i != null); }

// ---------------------------------------------------------------- knob
// o: { label, value, def, min, max, unit, help, step, log, bipolar, path, size, free (a typed value may leave the range), onInput(v), onChange(v) }
export function knob(o) {
  let { value, min, max } = o;
  min = +min; max = +max;
  const log = o.log ?? (min > 0 && max / min >= 50);
  const step = o.step ?? (Number.isInteger(min) && Number.isInteger(max) && max - min <= 128 && Number.isInteger(o.def ?? min) ? 1 : 0);
  const toN = (v) => (log ? Math.log(clamp(v, min, max) / min) / Math.log(max / min) : (clamp(v, min, max) - min) / (max - min || 1));
  const fromN = (n) => { let v = log ? min * Math.pow(max / min, clamp(n, 0, 1)) : min + (max - min) * clamp(n, 0, 1); if (step) v = Math.round(v / step) * step; return +v.toPrecision(5); };
  const size = o.size || 38, r = size / 2 - 4, cx = size / 2, cy = size / 2;
  const A0 = 135, SPAN = 270;
  const pt = (deg) => [cx + r * Math.cos(deg * Math.PI / 180), cy + r * Math.sin(deg * Math.PI / 180)];
  const arc = (d0, d1) => { if (Math.abs(d1 - d0) < 0.01) return ''; const [x0, y0] = pt(d0), [x1, y1] = pt(d1); return `M${x0} ${y0} A${r} ${r} 0 ${Math.abs(d1 - d0) > 180 ? 1 : 0} ${d1 > d0 ? 1 : 0} ${x1} ${y1}`; };
  const track = sv('path', { d: arc(A0, A0 + SPAN), class: 'sk-ktrack' });
  const fill = sv('path', { class: 'sk-kfill' });
  const dot = sv('line', { class: 'sk-kptr' });
  const svg = sv('svg', { width: size, height: size, viewBox: `0 0 ${size} ${size}` }, track, fill, dot);
  const read = h('span', { class: 'sk-kval', title: 'Click to type a value' });
  const mi = o.path != null ? learn.mapped.get(o.path) : undefined;
  const el = h('div', { class: `sk-knob${mi != null ? ` mapped m${mi % 8}` : ''}${value == null ? ' unset' : ''}`,
    title: `${o.label}${o.unit ? ` (${o.unit})` : ''}: ${o.help || ''}\n${fmt(min, o.unit)} … ${fmt(max, o.unit)}${o.def != null ? ` · default ${fmt(o.def, o.unit)}` : ''}\nDrag up/down (Shift: fine) · click, then wheel or arrow keys · double-click: default${mi != null ? `\nDriven by macro ${mi + 1}` : ''}` },
  svg, h('span', { class: 'sk-klab' }, o.label), read);
  function draw() {
    const v = value ?? o.def ?? min;
    const n = toN(v), a = A0 + SPAN * n;
    const zero = o.bipolar || (min < 0 && max > 0) ? A0 + SPAN * toN(0) : A0;
    fill.setAttribute('d', arc(Math.min(zero, a), Math.max(zero, a)));
    const [x, y] = pt(a), [x0, y0] = [cx + (r - 9) * Math.cos(a * Math.PI / 180), cy + (r - 9) * Math.sin(a * Math.PI / 180)];
    dot.setAttribute('x1', x0); dot.setAttribute('y1', y0); dot.setAttribute('x2', x); dot.setAttribute('y2', y);
    read.textContent = value == null && o.def == null ? '—' : fmt(v, o.unit);
    el.classList.toggle('unset', value == null);
  }
  const set = (v, final) => { value = v; draw(); if (final) o.onChange && o.onChange(v); else o.onInput && o.onInput(v); };
  svg.addEventListener('pointerdown', (e) => {
    if (learn.macro != null && o.path != null) { e.preventDefault(); learn.take(o.path, { min, max, value: value ?? o.def ?? min, label: o.label, unit: o.unit }); return; }
    e.preventDefault(); el.focus({ preventScroll: true }); svg.setPointerCapture(e.pointerId);
    const y0 = e.clientY; let n0 = toN(value ?? o.def ?? min), moved = false;
    const mv = (ev) => { moved = true; const k = ev.shiftKey ? 1200 : 180; set(fromN(n0 + (y0 - ev.clientY) / k), false); };
    const up = () => { svg.removeEventListener('pointermove', mv); svg.removeEventListener('pointerup', up); svg.removeEventListener('pointercancel', up); if (moved) set(value, true); };
    svg.addEventListener('pointermove', mv); svg.addEventListener('pointerup', up); svg.addEventListener('pointercancel', up);
  });
  // the wheel and the arrow keys move a knob only once it has been clicked (focused): scrolling the rack never turns a knob by accident
  el.tabIndex = 0;
  const nudge = (dir, fine) => { let n = toN(value ?? o.def ?? min) + dir * (fine ? 0.002 : 0.02); let v = fromN(n); if (step && v === (value ?? o.def ?? min)) v = clamp(v + dir * step, min, max); set(v, true); };
  svg.addEventListener('wheel', (e) => { if (document.activeElement !== el) return; e.preventDefault(); nudge(e.deltaY < 0 ? 1 : -1, e.shiftKey); }, { passive: false });
  el.addEventListener('keydown', (e) => {
    if (e.target !== el) return;
    const dir = { ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1 }[e.key];
    if (dir) { e.preventDefault(); e.stopPropagation(); nudge(dir, e.shiftKey); }
  });
  svg.addEventListener('dblclick', () => { if (o.def != null) set(o.def, true); });
  read.addEventListener('click', () => {
    const inp = h('input', { class: 'sk-kin', value: value ?? o.def ?? '' });
    inp.addEventListener('keydown', (e) => { e.stopPropagation(); if (e.key === 'Enter') inp.blur(); if (e.key === 'Escape') { inp.value = ''; inp.blur(); } });
    inp.addEventListener('blur', () => { const t = inp.value.trim(); inp.replaceWith(read); if (t !== '' && !Number.isNaN(+t)) set(o.free ? +t : clamp(+t, min, max), true); });   // free: the range is a guide, not a limit
    read.replaceWith(inp); inp.focus(); inp.select();
  });
  draw();
  el.setValue = (v) => { value = v; draw(); };
  return el;
}

// a knob bound to obj[key], with its spec {default, min, max, unit, label, help}
export function bound(obj, key, spec, opt = {}) {
  return knob({ label: opt.label || spec.label || key, value: obj[key], def: spec.default, min: spec.min, max: spec.max, unit: spec.unit,
    help: spec.help, step: opt.step, log: opt.log, path: opt.path, size: opt.size,
    onInput: (v) => { obj[key] = v; opt.onInput && opt.onInput(v); },
    onChange: (v) => { obj[key] = v; opt.onChange && opt.onChange(v); } });
}

export function seg(options, value, onPick, title) {
  return h('div', { class: 'seg sk-seg', title: title || '' }, ...options.map(([v, t]) => h('button', { class: v === value ? 'on' : '', onclick: () => onPick(v) }, t)));
}

// ---------------------------------------------------------------- envelope
function envPoints(e, S) {
  const g = (k) => (e[k] ?? S[k].default);
  const d = g('delay'), a = g('attack'), ho = g('hold'), dc = g('decay'), s = g('sustain'), r = g('release'), c = g('curve') * 8;
  const segp = (x0, x1, u) => (c < 1e-3 ? x0 + (x1 - x0) * u : x0 + (x1 - x0) * (1 - Math.exp(-c * u)) / (1 - Math.exp(-c)));
  const held = Math.max(0.25, 0.3 * (d + a + ho + dc + r));
  const gate = d + a + ho + dc + held, end = gate + r;
  const pts = [];
  const N = 160;
  for (let i = 0; i <= N; i++) {
    const t = end * i / N;
    let y;
    if (t < d) y = 0; else if (t < d + a) y = a > 0 ? segp(0, 1, (t - d) / a) : 1; else if (t < d + a + ho) y = 1;
    else if (t < d + a + ho + dc) y = segp(1, s, (t - d - a - ho) / Math.max(dc, 1e-9)); else if (t < gate) y = s;
    else y = r > 0 ? segp(s, 0, (t - gate) / r) : 0;
    pts.push([t, y]);
  }
  return { pts, d, a, ho, dc, s, r, gate, end };
}

// o: { env (object, edited in place), spec (shaping env spec), title, onCommit(), pathBase, color }
export function envEditor(o) {
  const e = o.env, S = o.spec;
  const W = 900, H = 150, P = 10;
  const svg = sv('svg', { viewBox: `0 0 ${W} ${H}`, class: 'sk-graph'});
  const knobsRow = h('div', { class: 'sk-knobs' });
  const box = h('div', { class: 'sk-env' }, o.title ? h('div', { class: 'sk-gt' }, o.title) : null, svg, knobsRow);
  let geo = null;
  function drawGraph() {
    geo = envPoints(e, S);
    const X = (t) => P + (W - 2 * P) * t / geo.end, Y = (y) => H - P - (H - 2 * P) * y;
    const line = geo.pts.map(([t, y], i) => `${i ? 'L' : 'M'}${X(t).toFixed(1)} ${Y(y).toFixed(1)}`).join(' ');
    const hd = (cls, x, y, title) => sv('circle', { class: `sk-h ${cls}`, cx: X(x), cy: Y(y), r: 6 }, sv('title', {}, title));
    svg.replaceChildren(
      sv('line', { class: 'sk-gate', x1: X(geo.gate), x2: X(geo.gate), y1: P, y2: H - P }),
      sv('text', { class: 'sk-gtx', x: X(geo.gate) + 4, y: P + 12 }, 'key up'),
      sv('path', { class: 'sk-area', d: `${line} L${X(geo.end)} ${Y(0)} L${X(0)} ${Y(0)} Z` }),
      sv('path', { class: 'sk-line', d: line }),
      hd('ha', geo.d + geo.a, 1, 'Attack: drag sideways'), hd('hd', geo.d + geo.a + geo.ho + geo.dc, geo.s, 'Decay (sideways) and sustain (up/down)'),
      hd('hr', geo.end, 0, 'Release: drag sideways'));
  }
  function drawKnobs() {
    knobsRow.replaceChildren(...Object.keys(S).map((k) => bound(e, k, S[k], {
      size: 34, path: o.pathBase ? `${o.pathBase}.${k}` : null, onInput: drawGraph, onChange: () => { drawGraph(); o.onCommit(); } })));
  }
  svg.addEventListener('pointerdown', (ev) => {
    const t = ev.target;
    if (!t.classList || !t.classList.contains('sk-h')) return;
    ev.preventDefault(); svg.setPointerCapture(ev.pointerId);
    const rect = svg.getBoundingClientRect(), endAt = geo.end, which = t.classList.contains('ha') ? 'a' : t.classList.contains('hd') ? 'd' : 'r';
    const tAt = (cx) => clamp((cx - rect.left) / rect.width, 0, 1) * endAt;
    const g = (k) => e[k] ?? S[k].default;
    const mv = (m) => {
      const tt = tAt(m.clientX);
      if (which === 'a') e.attack = +clamp(tt - g('delay'), 0, S.attack.max).toPrecision(3);
      if (which === 'd') {
        e.decay = +clamp(tt - g('delay') - g('attack') - g('hold'), 0, S.decay.max).toPrecision(3);
        e.sustain = +clamp(1 - (m.clientY - rect.top - P * rect.height / H) / (rect.height * (H - 2 * P) / H), 0, 1).toFixed(3);
      }
      if (which === 'r') e.release = +clamp(tt - geo.gate, 0, S.release.max).toPrecision(3);
      drawGraph();
    };
    const up = () => { svg.removeEventListener('pointermove', mv); svg.removeEventListener('pointerup', up); drawKnobs(); o.onCommit(); };
    svg.addEventListener('pointermove', mv); svg.addEventListener('pointerup', up);
  });
  drawGraph(); drawKnobs();
  return box;
}

// ---------------------------------------------------------------- filter
// |H(f)| of the engine's SVF (shaping.svf): k = kbase (1 - res) + 0.02 res on the last stage, Butterworth k on the first
export function svfMag(f, fc, res, type, slope) {
  const stages = +slope === 24 ? 2 : 1, kb = stages === 2 ? 0.7654 : 1.4142, kl = kb * (1 - res) + 0.02 * res;
  let mag = 1;
  for (let s = 0; s < stages; s++) {
    const k = s === stages - 1 ? kl : 1.8478, w = f / fc;
    const reD = 1 - w * w, imD = k * w, den = Math.hypot(reD, imD);
    const num = type === 'lp' ? 1 : type === 'hp' ? w * w : type === 'bp' ? k * w : Math.abs(1 - w * w);
    mag *= num / den;
  }
  return mag;
}

// o: { filter (edited in place), spec, types, envSpec, pathBase, onCommit(), redraw() }
export function filterEditor(o) {
  const f = o.filter, S = o.spec;
  const W = 900, H = 150, F0 = 20, F1 = 20000, DB0 = -48, DB1 = 24;
  const X = (hz) => (W * Math.log(hz / F0)) / Math.log(F1 / F0), Hz = (x) => F0 * Math.pow(F1 / F0, x / W);
  const Y = (db) => H * (DB1 - clamp(db, DB0, DB1)) / (DB1 - DB0);
  const svg = sv('svg', { viewBox: `0 0 ${W} ${H}`, class: 'sk-graph'});
  const g = (k) => f[k] ?? S[k].default;
  function drawGraph() {
    const fc = g('cutoff_hz'), res = g('resonance'), type = f.type || 'lp', slope = f.slope || 12;
    let d = '';
    for (let x = 0; x <= W; x += 2) d += `${x ? 'L' : 'M'}${x} ${Y(20 * Math.log10(svfMag(Hz(x), fc, res, type, slope) + 1e-9)).toFixed(1)}`;
    const grid = [100, 1000, 10000].map((hz) => sv('line', { class: 'sk-grid', x1: X(hz), x2: X(hz), y1: 0, y2: H }));
    const lab = [[100, '100'], [1000, '1k'], [10000, '10k']].map(([hz, t]) => sv('text', { class: 'sk-gtx', x: X(hz) + 2, y: H - 3 }, t));
    const peak = 20 * Math.log10(svfMag(fc, fc, res, type, slope) + 1e-9);
    svg.replaceChildren(...grid, ...lab, sv('line', { class: 'sk-grid z', x1: 0, x2: W, y1: Y(0), y2: Y(0) }),
      sv('path', { class: 'sk-area', d: `${d} L${W} ${H} L0 ${H} Z` }), sv('path', { class: 'sk-line', d }),
      sv('circle', { class: 'sk-h', cx: X(fc), cy: Y(type === 'notch' ? 0 : peak), r: 6 }, sv('title', {}, 'Drag: cutoff sideways, resonance up/down')));
  }
  svg.addEventListener('pointerdown', (ev) => {
    if (!ev.target.classList || !ev.target.classList.contains('sk-h')) return;
    ev.preventDefault(); svg.setPointerCapture(ev.pointerId);
    const rect = svg.getBoundingClientRect(), y0 = ev.clientY, r0 = g('resonance');
    const mv = (m) => {
      f.cutoff_hz = +clamp(Hz(((m.clientX - rect.left) / rect.width) * W), S.cutoff_hz.min, S.cutoff_hz.max).toPrecision(4);
      f.resonance = +clamp(r0 + (y0 - m.clientY) / 120, 0, 1).toFixed(3);
      drawGraph();
    };
    const up = () => { svg.removeEventListener('pointermove', mv); svg.removeEventListener('pointerup', up); o.onCommit(true); };
    svg.addEventListener('pointermove', mv); svg.addEventListener('pointerup', up);
  });
  drawGraph();
  const kn = (k, extra = {}) => bound(f, k, S[k], { size: 34, path: o.pathBase ? `${o.pathBase}.${k}` : null, onInput: drawGraph, onChange: () => { drawGraph(); o.onCommit(); }, ...extra });
  const typeSeg = seg(o.types.map((t) => [t, { lp: 'LP', hp: 'HP', bp: 'BP', notch: 'Notch' }[t] || t]), f.type || 'lp', (t) => { f.type = t; o.onCommit(true); }, 'Filter type');
  const slopeSeg = seg([[12, '12 dB'], [24, '24 dB']], f.slope || 12, (s) => { f.slope = s; o.onCommit(true); }, 'Slope');
  const hasEnv = !!f.env;
  const envToggle = h('label', { class: 'sk-chk', title: 'Give the filter its own envelope; "Env amount" sets how far it moves the cutoff' },
    (() => { const c = h('input', { type: 'checkbox', checked: hasEnv }); c.onchange = () => { if (c.checked) { f.env = { attack: 0.005, decay: 0.4, sustain: 0.3, release: 0.4 }; if (!f.env_amount) f.env_amount = 3; } else { delete f.env; delete f.env_amount; } o.onCommit(true); }; return c; })(),
    'Filter envelope');
  return h('div', { class: 'sk-filter' }, h('div', { class: 'sk-row' }, typeSeg, slopeSeg, h('span', { class: 'grow' }), envToggle), svg,
    h('div', { class: 'sk-knobs' }, kn('cutoff_hz'), kn('resonance'), kn('key_track'), kn('vel_track'), hasEnv ? kn('env_amount') : null),
    hasEnv ? envEditor({ env: f.env, spec: o.envSpec, title: 'Filter envelope', pathBase: o.pathBase ? `${o.pathBase}.env` : null, onCommit: () => o.onCommit() }) : null);
}

// ---------------------------------------------------------------- LFO
export function lfoWave(lf, t) {
  const hz = lf.hz ?? 5, delay = lf.delay_s ?? 0, fade = lf.fade_s ?? 0, ph = (lf.phase ?? 0) + hz * Math.max(t - delay, 0), fr = ph - Math.floor(ph);
  const shape = lf.shape || 'sine';
  let w = shape === 'sine' ? Math.sin(2 * Math.PI * ph) : shape === 'triangle' ? 1 - 4 * Math.abs(fr - 0.5) : shape === 'saw' ? 2 * fr - 1
    : shape === 'square' ? (fr < 0.5 ? 1 : -1) : Math.sin(Math.floor(ph) * 12.9898) * 43758.5453 % 1;
  const dep = fade > 0 ? clamp((t - delay) / fade, 0, 1) : t >= delay ? 1 : 0;
  return w * dep;
}
export function lfoEditor(o) {
  const lf = o.lfo, S = o.spec, W = 900, H = 90, SEC = 2;
  const svg = sv('svg', { viewBox: `0 0 ${W} ${H}`, class: 'sk-graph sk-lfo'});
  function drawGraph() {
    let d = '';
    for (let x = 0; x <= W; x++) d += `${x ? 'L' : 'M'}${x} ${(H / 2 - (H / 2 - 4) * lfoWave(lf, SEC * x / W)).toFixed(1)}`;
    svg.replaceChildren(sv('line', { class: 'sk-grid z', x1: 0, x2: W, y1: H / 2, y2: H / 2 }), sv('path', { class: 'sk-line', d }),
      sv('text', { class: 'sk-gtx', x: W - 26, y: H - 4 }, '2 s'));
  }
  drawGraph();
  const kn = (k) => bound(lf, k, S[k], { size: 34, path: o.pathBase ? `${o.pathBase}.${k}` : null, onInput: drawGraph, onChange: () => { drawGraph(); o.onCommit(); } });
  const free = h('label', { class: 'sk-chk', title: 'Free: every note starts the LFO at a different phase. Off: every note starts at the phase set here' },
    (() => { const c = h('input', { type: 'checkbox', checked: lf.phase == null }); c.onchange = () => { if (c.checked) delete lf.phase; else lf.phase = 0; o.onCommit(true); }; return c; })(), 'Free phase');
  return h('div', { class: 'sk-lfobox' }, h('div', { class: 'sk-row' }, h('b', {}, o.title), seg(o.shapes.map((s) => [s, { sine: '∿', triangle: '△', saw: '⟋', square: '⊓', sh: 'S&H' }[s] || s]), lf.shape || 'sine', (s) => { lf.shape = s; o.onCommit(true); }, 'Shape'),
    h('span', { class: 'grow' }), free, o.remove ? h('button', { class: 'ds-x', title: 'Remove this LFO (and its routings)', onclick: o.remove }, '×') : null),
  svg, h('div', { class: 'sk-knobs' }, kn('hz'), kn('delay_s'), kn('fade_s'), lf.phase != null ? kn('phase') : null));
}

// ---------------------------------------------------------------- mod matrix
// o: { mods (array, edited in place), sources [{id, help}], targets {id: {min, max, unit, label}}, available(sourceId) -> bool, onCommit() }
export function modMatrix(o) {
  const M = o.mods;
  const rows = M.map((m, i) => {
    const t = o.targets[m.target] || { min: -1, max: 1, unit: '' };
    const srcSel = h('select', {}, ...o.sources.map((s) => h('option', { value: s.id, title: s.help, disabled: !o.available(s.id) }, s.id.replace('_', ' '))));
    srcSel.value = m.source; srcSel.onchange = () => { m.source = srcSel.value; o.onCommit(true); };
    const tgtSel = h('select', {}, ...Object.entries(o.targets).map(([k, v]) => h('option', { value: k, disabled: o.enabled && !o.enabled(k) }, v.label)));
    tgtSel.value = m.target; tgtSel.onchange = () => { const nt = o.targets[tgtSel.value]; m.target = tgtSel.value; m.amount = +(nt.max / 4).toPrecision(3); o.onCommit(true); };
    const amt = knob({ label: 'Amount', value: m.amount, def: 0, min: t.min, max: t.max, unit: t.unit, bipolar: true, size: 30, help: 'How far the source moves the target at its full value',
      onInput: (v) => { m.amount = v; bar(); }, onChange: (v) => { m.amount = v; bar(); o.onCommit(); } });
    const meter = h('div', { class: 'sk-mbar' }, h('i'));
    const bar = () => { const n = m.amount / (t.max || 1); meter.firstChild.style.cssText = `left:${50 + Math.min(0, n) * 50}%;width:${Math.abs(n) * 50}%`; };
    bar();
    return h('div', { class: 'sk-mrow' }, srcSel, h('span', { class: 'sk-arrow' }, '→'), tgtSel, meter, amt,
      h('button', { class: 'ds-x', title: 'Remove this routing', onclick: () => { M.splice(i, 1); o.onCommit(true); } }, '×'));
  });
  return h('div', { class: 'sk-matrix' }, rows.length ? h('div', { class: 'sk-mhead' }, h('span', {}, 'Source'), h('span', {}, 'Target'), h('span', {}, 'Amount')) : h('div', { class: 'sub' }, 'No routings yet. A routing moves a target (pitch, filter, level, pan) by a source (an LFO, an envelope, velocity, the key, a random value per note).'),
    ...rows, M.length < o.max ? h('button', { onclick: () => { const src = o.sources.find((s) => o.available(s.id)); M.push({ source: src ? src.id : 'velocity', target: 'gain', amount: 6 }); o.onCommit(true); } }, '+ Add routing') : null);
}

// ---------------------------------------------------------------- keymap: zones on a key × velocity grid
// o: { items: [{label, keys:[lo,hi] | null, vels:[lo,hi] | null, kind, faded?}], range:[lo,hi], onChange(i, keys, vels, final), onPick(i) }
export function keymap(o) {
  const W = 1000, ROWH = 0, H = 150, KB = 26;
  const lo = clamp(Math.min(o.range[0], ...o.items.map((it) => (it.keys || o.range)[0])) - 6, 0, 127);
  const hi = clamp(Math.max(o.range[1], ...o.items.map((it) => (it.keys || o.range)[1])) + 6, 0, 127);
  const span = hi - lo + 1, kw = W / span;
  const X = (k) => (k - lo) * kw, K = (x) => lo + x / kw, Y = (v) => (127 - v) / 127 * (H - ROWH), V = (y) => 127 - y / (H - ROWH) * 127;
  const svg = sv('svg', { viewBox: `0 0 ${W} ${H + KB}`, class: 'sk-keymap'});
  const tip = h('div', { class: 'sk-ktip sub' }, 'Drag a zone to move it, its edges to resize it (left/right: keys, top/bottom: velocity). Click a zone to open its voice.');
  function draw() {
    const kids = [];
    kids.push(sv('rect', { class: 'sk-outr', x: 0, y: 0, width: X(o.range[0]), height: H }), sv('rect', { class: 'sk-outr', x: X(o.range[1] + 1), y: 0, width: W - X(o.range[1] + 1), height: H }));
    for (let v = 32; v < 127; v += 32) kids.push(sv('line', { class: 'sk-grid', x1: 0, x2: W, y1: Y(v), y2: Y(v) }), sv('text', { class: 'sk-gtx', x: 2, y: Y(v) - 2 }, `v${v}`));
    o.items.forEach((it, i) => {
      const [k0, k1] = it.keys || [lo, hi], [v0, v1] = it.vels || [0, 127];
      const x = X(Math.max(k0, lo)), w = X(Math.min(k1, hi) + 1) - x, y = Y(v1), hh = Y(v0) - Y(v1);
      kids.push(sv('g', { class: `sk-zone z${i % 8}${it.muted ? ' muted' : ''}`, 'data-i': i },
        sv('rect', { x, y, width: Math.max(2, w), height: Math.max(2, hh), rx: 3 }),
        sv('text', { x: x + 4, y: y + 14 + (i % 8) * 15 }, `${it.label} · ${pitchName(k0)}–${pitchName(k1)}${it.vels ? ` · v${v0}–${v1}` : ''}`)));
    });
    for (let k = lo; k <= hi; k++) {
      const black = [1, 3, 6, 8, 10].includes(k % 12);
      kids.push(sv('rect', { class: `sk-key${black ? ' b' : ''}${k < o.range[0] || k > o.range[1] ? ' out' : ''}`, x: X(k), y: H + 1, width: kw - 0.5, height: black ? KB * 0.62 : KB - 1 }));
      if (k % 12 === 0) kids.push(sv('text', { class: 'sk-gtx', x: X(k) + 1, y: H + KB - 3 }, pitchName(k)));
    }
    svg.replaceChildren(...kids);
  }
  svg.addEventListener('pointerdown', (ev) => {
    const g = ev.target.closest && ev.target.closest('.sk-zone');
    if (!g) return;
    ev.preventDefault(); svg.setPointerCapture(ev.pointerId);
    const i = +g.dataset.i, it = o.items[i], rect = svg.getBoundingClientRect();
    const px = (cx) => (cx - rect.left) / rect.width * W, py = (cy) => (cy - rect.top) / rect.height * (H + KB);
    const keys0 = [...(it.keys || [lo, hi])], vels0 = [...(it.vels || [0, 127])];
    const x = px(ev.clientX), y = py(ev.clientY), EDGE = 7;
    const ex0 = X(keys0[0]), ex1 = X(keys0[1] + 1), ey1 = Y(vels0[1]), ey0 = Y(vels0[0]);
    const mode = Math.abs(x - ex0) < EDGE ? 'l' : Math.abs(x - ex1) < EDGE ? 'r' : Math.abs(y - ey1) < EDGE * 0.7 ? 't' : Math.abs(y - ey0) < EDGE * 0.7 ? 'b' : 'm';
    let moved = false;
    const mv = (m) => {
      moved = true;
      const dk = Math.round(K(px(m.clientX)) - K(x)), dv = Math.round(V(py(m.clientY)) - V(y));
      let k = [...keys0], v = [...vels0];
      if (mode === 'm') { const d = clamp(dk, -k[0], 127 - k[1]); k = [k[0] + d, k[1] + d]; }
      if (mode === 'l') k[0] = clamp(keys0[0] + dk, 0, k[1]);
      if (mode === 'r') k[1] = clamp(keys0[1] + dk, k[0], 127);
      if (mode === 't') v[1] = clamp(vels0[1] + dv, v[0], 127);
      if (mode === 'b') v[0] = clamp(vels0[0] + dv, 0, v[1]);
      it.keys = k; if (mode === 't' || mode === 'b' || it.vels) it.vels = v;
      tip.textContent = `${it.label}: keys ${pitchName(k[0])}–${pitchName(k[1])} (${k[0]}–${k[1]}), velocity ${v[0]}–${v[1]}`;
      o.onChange(i, it.keys, it.vels, false); draw();
    };
    const up = () => { svg.removeEventListener('pointermove', mv); svg.removeEventListener('pointerup', up); if (moved) o.onChange(i, it.keys, it.vels, true); else o.onPick && o.onPick(i); };
    svg.addEventListener('pointermove', mv); svg.addEventListener('pointerup', up);
  });
  svg.addEventListener('pointermove', (ev) => {
    const g = ev.target.closest && ev.target.closest('.sk-zone');
    svg.style.cursor = g ? 'move' : '';
    if (!g) return;
    const rect = svg.getBoundingClientRect(), x = (ev.clientX - rect.left) / rect.width * W, y = (ev.clientY - rect.top) / rect.height * (H + KB);
    const it = o.items[+g.dataset.i], k = it.keys || [lo, hi], v = it.vels || [0, 127];
    if (Math.abs(x - X(k[0])) < 7 || Math.abs(x - X(k[1] + 1)) < 7) svg.style.cursor = 'ew-resize';
    else if (Math.abs(y - Y(v[1])) < 5 || Math.abs(y - Y(v[0])) < 5) svg.style.cursor = 'ns-resize';
  });
  draw();
  return h('div', { class: 'sk-kmap' }, svg, tip);
}

// ---------------------------------------------------------------- macros
// o: { macros (array, edited in place), max, maxTargets, get(path), set(path, value), onCommit(rebuild), describe(path) }
export function macroBar(o) {
  const M = o.macros;
  const slots = M.map((m, i) => {
    const apply = (v) => { m.value = v; for (const t of m.targets || []) o.set(t.path, +(t.min + (t.max - t.min) * v).toPrecision(5)); };
    const k = knob({ label: m.name, value: m.value, def: 0.5, min: 0, max: 1, size: 44, help: `Macro ${i + 1}: drives ${(m.targets || []).length} parameter(s)`,
      onInput: apply, onChange: (v) => { apply(v); o.onCommit(true); } });
    k.classList.add('mapped', `m${i % 8}`);
    const name = h('input', { class: 'sk-mname', value: m.name, title: 'Macro name' });
    name.addEventListener('keydown', (e) => e.stopPropagation());
    name.addEventListener('change', () => { m.name = name.value.trim() || `Macro ${i + 1}`; o.onCommit(true); });
    const armed = learn.macro === i;
    const assign = h('button', { class: `ds-x${armed ? ' on' : ''}`, title: armed ? 'Assigning: click any knob in the designer to route it to this macro. Click here (or Esc) to stop' : 'Assign: then click any knob to route it to this macro', onclick: () => o.arm(armed ? null : i) }, armed ? '◉ Assigning…' : '⊕ Assign');
    const tg = (m.targets || []).map((t, j) => {
      const mn = h('input', { class: 'ds-num', value: t.min, title: 'Value at 0' }), mx = h('input', { class: 'ds-num', value: t.max, title: 'Value at 1' });
      for (const [inp, key] of [[mn, 'min'], [mx, 'max']]) { inp.addEventListener('keydown', (e) => e.stopPropagation()); inp.addEventListener('change', () => { if (!Number.isNaN(+inp.value)) { t[key] = +inp.value; apply(m.value); o.onCommit(true); } }); }
      return h('div', { class: 'sk-mt' }, h('span', { class: 'sk-mtp', title: t.path }, o.describe(t.path)), mn, h('span', {}, '→'), mx,
        h('button', { class: 'ds-x', title: 'Remove this target', onclick: () => { m.targets.splice(j, 1); o.onCommit(true); } }, '×'));
    });
    return h('div', { class: `sk-macro m${i % 8}${armed ? ' armed' : ''}` }, h('div', { class: 'sk-row' }, k, h('div', { class: 'sk-mcol' }, name, h('div', { class: 'sk-row' }, assign,
      h('button', { class: 'ds-x', title: 'Delete this macro (its targets keep their current values)', onclick: () => { M.splice(i, 1); o.arm(null); o.onCommit(true); } }, '×')))),
    ...tg);
  });
  return h('div', { class: 'sk-macros' }, ...slots,
    M.length < o.max ? h('button', { class: 'sk-madd', title: 'A macro is one knob that drives several parameters, each between its own two values', onclick: () => { M.push({ name: `Macro ${M.length + 1}`, value: 0.5, targets: [] }); o.onCommit(true); } }, '+ Macro') : null);
}
