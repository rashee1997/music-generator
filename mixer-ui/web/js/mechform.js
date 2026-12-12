// mechform.js - the physical scene's events and motion, shared by the SFX and ambience designers.
//   eventsEditor   one row per timeline event: when, which mechanism (impact, rain, bubbles, aeolian, fire, engine,
//                  thunder, ...), on which object if it rings one, its moving parameters, then every other key as a form
//   controlInput   a parameter that may move: a constant, a curve over the event ([seconds, value] breakpoints) or a
//                  drift around a mean (an Ornstein-Uhlenbeck process: gusts, flicker), as phys_core/controls.py reads it
//   motionEditor   a source that moves: none, a straight pass-by, or a path of [t, x, y, z] points (Doppler, 1/r, air)
// The catalog (cat.mechanisms) comes from phys_core.mechanisms.catalog(): the law, a starting event, which keys move.
import { h } from './strip.js';
import { treeForm } from './treeform.js';

const MODES = [['const', 'constant'], ['curve', 'curve'], ['drift', 'drift'], ['both', 'curve + drift']];
const modeOf = (v) => (v && typeof v === 'object' ? (v.curve && v.ou ? 'both' : v.curve ? 'curve' : v.ou ? 'drift' : 'const') : 'const');
const numOf = (v, d) => (typeof v === 'number' ? v : v && typeof v === 'object'
  ? (v.value ?? (v.ou && v.ou.mean) ?? (v.curve && v.curve.length ? v.curve[0][1] : d)) : d);

function numIn(v, step, onSet, title) {
  const i = h('input', { type: 'number', step: step || 'any', value: v ?? '', class: 'mf-num', title: title || '' });
  i.addEventListener('keydown', (e) => e.stopPropagation());       // Space types here, it does not start playback
  i.addEventListener('change', () => { const n = Number(i.value); if (i.value !== '' && Number.isFinite(n)) onSet(n); });
  return i;
}

function spark(pairs) {
  const c = h('canvas', { class: 'mf-spark', width: 120, height: 26 });
  if (!pairs || pairs.length < 2) return c;
  const g = c.getContext('2d'), xs = pairs.map((p) => p[0]), ys = pairs.map((p) => p[1]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  g.strokeStyle = '#7aa2ff'; g.lineWidth = 1.5; g.beginPath();
  pairs.forEach(([x, y], i) => {
    const px = 2 + (x - x0) / Math.max(1e-9, x1 - x0) * 116, py = 23 - (y - y0) / Math.max(1e-9, y1 - y0) * 20;
    i ? g.lineTo(px, py) : g.moveTo(px, py);
  });
  g.stroke();
  return c;
}

const fmtCurve = (c) => (c || []).map(([t, v]) => `${t}:${v}`).join(', ');
const parseCurve = (s) => String(s).split(/[,;]/).map((p) => p.trim()).filter(Boolean)
  .map((p) => p.split(/[:\s]+/).map(Number)).filter((p) => p.length === 2 && p.every(Number.isFinite)).sort((a, b) => a[0] - b[0]);

// one parameter that may move over time; `len` is the event's length in seconds (for a new curve's end point)
export function controlInput(obj, key, onChange, len = 4) {
  const box = h('span', { class: 'mf-ctl' });
  function draw() {
    const v = obj[key], mode = modeOf(v), base = numOf(v, 1);
    const ms = h('select', { class: 'mf-mode', title: 'constant, a planned curve, a random drift, or both' },
      ...MODES.map(([k, l]) => h('option', { value: k, selected: k === mode || undefined }, l)));
    ms.addEventListener('change', () => {
      const b = numOf(obj[key], 1);
      const curve = [[0, b], [Math.round(len * 100) / 100, b]];
      const ou = { mean: b, sigma: Math.abs(b) * 0.25 || 0.5, tau_s: 3 };
      obj[key] = ms.value === 'const' ? b : ms.value === 'curve' ? { curve } : ms.value === 'drift' ? { ou } : { curve, ou: { sigma: ou.sigma, tau_s: ou.tau_s } };
      onChange(); draw();
    });
    const parts = [h('b', { class: 'mf-k' }, key), ms];
    if (mode === 'const') parts.push(numIn(base, 'any', (n) => { obj[key] = n; onChange(); }));
    if (mode === 'curve' || mode === 'both') {
      const t = h('input', { type: 'text', class: 'mf-curve', value: fmtCurve(v.curve), title: 'seconds:value, seconds:value, ... (linear between points)' });
      t.addEventListener('keydown', (ev) => ev.stopPropagation());
      t.addEventListener('change', () => { const c = parseCurve(t.value); if (c.length) { v.curve = c; onChange(); draw(); } });
      const lg = h('label', { class: 'mf-log', title: 'interpolate on a log scale (speeds, rates, frequencies)' }, h('input', { type: 'checkbox', checked: v.shape === 'log' || undefined }), 'log');
      lg.firstChild.addEventListener('change', () => { if (lg.firstChild.checked) v.shape = 'log'; else delete v.shape; onChange(); });
      parts.push(t, lg, spark(v.curve));
    }
    if (mode === 'drift' || mode === 'both') {
      const ou = v.ou = v.ou || {};
      if (mode === 'drift') parts.push(h('span', { class: 'sub' }, 'mean'), numIn(ou.mean, 'any', (n) => { ou.mean = n; onChange(); }));
      parts.push(h('span', { class: 'sub' }, 'σ'), numIn(ou.sigma, 'any', (n) => { ou.sigma = n; onChange(); }, 'how far it wanders'),
        h('span', { class: 'sub' }, 'τ s'), numIn(ou.tau_s, 'any', (n) => { ou.tau_s = n; onChange(); }, 'how slowly it wanders (seconds)'));
    }
    if (mode !== 'const') {
      parts.push(h('span', { class: 'sub' }, 'min'), numIn(v.min, 'any', (n) => { v.min = n; onChange(); }, 'never below this'));
    }
    box.replaceChildren(...parts);
  }
  draw();
  return box;
}

const mechOf = (cat, k) => (cat.mechanisms || {})[k] || null;
const targetMode = (cat, k) => (mechOf(cat, k) ? mechOf(cat, k).target : 'required');

// S: a scene ({objects, timeline, seconds}); targets: object names; onChange(structural)
export function eventsEditor(S, cat, onChange, opts = {}) {
  S.timeline = S.timeline || [];
  const names = Object.keys(S.objects || {});
  const len = Number(S.seconds || opts.seconds || 4);
  const interactions = cat.interactions || Object.keys(cat.mechanisms || {});
  const rows = S.timeline.map((e, i) => {
    const m = mechOf(cat, e.interaction), tm = targetMode(cat, e.interaction);
    const isel = h('select', { title: m ? m.doc : 'a contact on an object' },
      ...interactions.map((k) => h('option', { value: k, selected: k === e.interaction || undefined, title: (mechOf(cat, k) || {}).doc || '' }, k)));
    isel.addEventListener('change', () => {
      e.interaction = isel.value;
      const nm = mechOf(cat, e.interaction);
      if (nm) {
        for (const [k, v] of Object.entries(nm.defaults || {})) if (e[k] === undefined) e[k] = JSON.parse(JSON.stringify(v));
        if (nm.target === 'none') delete e.target;
      } else if (!e.target && names.length) e.target = names[0];
      onChange(true);
    });
    let tsel = '';
    if (tm !== 'none' && names.length) {
      tsel = h('select', { title: tm === 'optional' ? 'the object it rings (optional)' : 'the object it hits' },
        tm === 'optional' ? h('option', { value: '' }, '— none —') : '',
        ...names.map((n) => h('option', { value: n, selected: n === e.target || undefined }, n)));
      tsel.addEventListener('change', () => { if (tsel.value) e.target = tsel.value; else delete e.target; onChange(false); });
    }
    const ctlKeys = m ? m.controlled.filter((k) => k !== 'level_db' && e[k] !== undefined) : [];
    const ctl = ctlKeys.map((k) => h('div', { class: 'mf-row' }, controlInput(e, k, () => onChange(false), len)));
    const lvl = h('div', { class: 'mf-row' }, e.level_db !== undefined ? controlInput(e, 'level_db', () => onChange(false), len)
      : h('button', { class: 'ds-x', title: 'Give this event a level that moves: a swell, a fade, a drift', onclick: () => { e.level_db = { curve: [[0, 0], [len, 0]] }; onChange(true); } }, '＋ level over time'));
    return h('div', { class: 'mf-ev' },
      h('div', { class: 'sx-row' },
        h('label', {}, 'at ', numIn(e.at ?? 0, 0.01, (n) => { e.at = n; onChange(false); }), ' s'),
        isel, tsel ? h('label', {}, 'on ', tsel) : '',
        m && m.continuous ? h('label', { title: 'how long it lasts (empty: the whole scene)' }, 'for ', numIn(e.for, 0.1, (n) => { e.for = n; onChange(false); }), ' s') : '',
        h('button', { class: 'ds-x', title: 'Remove this event', onclick: () => { S.timeline.splice(i, 1); onChange(true); } }, '✕')),
      m ? h('div', { class: 'sub mf-doc' }, m.doc) : '',
      ...ctl, lvl,
      h('details', { class: 'sx-more' }, h('summary', {}, 'more'),
        treeForm(e, { onChange: () => onChange(false), skip: new Set(['at', 'interaction', 'target', 'for', 'level_db', ...ctlKeys]), openDepth: 0 })));
  });
  const add = h('select', { class: 'mf-add', title: 'Add an event: a mechanism (needs no object) or a contact on an object' },
    h('option', { value: '' }, '＋ event…'),
    ...interactions.map((k) => h('option', { value: k, disabled: (targetMode(cat, k) === 'required' && !names.length) || undefined }, k)));
  add.addEventListener('change', () => {
    const k = add.value; add.value = ''; if (!k) return;
    const last = S.timeline[S.timeline.length - 1];
    const e = { at: last ? Math.round((Number(last.at || 0) + 0.1) * 100) / 100 : 0.0, interaction: k };
    const m = mechOf(cat, k);
    if (m) Object.assign(e, JSON.parse(JSON.stringify(m.defaults || {})));
    else { e.target = names[0]; e.velocity_m_s = 1.5; }
    S.timeline.push(e); onChange(true);
  });
  return h('div', { class: 'mf-events' }, ...rows, add);
}

// a moving source: none, a pass-by, or a path; S.motion as phys_core/motion.py reads it
export function motionEditor(S, onChange, len = 6) {
  const box = h('div', { class: 'mf-motion' });
  function draw() {
    const m = S.motion, kind = !m ? 'none' : m.path ? 'path' : 'pass_by';
    const ks = h('select', { title: 'A moving source is heard with its Doppler shift, its 1/r level and the air between' },
      ...[['none', 'still'], ['pass_by', 'passes by'], ['path', 'follows a path']].map(([k, l]) => h('option', { value: k, selected: k === kind || undefined }, l)));
    ks.addEventListener('change', () => {
      if (ks.value === 'none') delete S.motion;
      else if (ks.value === 'pass_by') S.motion = { pass_by: { speed_m_s: 20, closest_m: 8, at_s: Math.round(len / 2 * 10) / 10 } };
      else S.motion = { path: [[0, -40, 10, 0], [len, 40, 10, 0]] };
      onChange(true); draw();
    });
    const parts = [h('b', {}, 'Source '), ks];
    if (kind === 'pass_by') {
      const pb = m.pass_by;
      parts.push(h('label', {}, ' speed ', numIn(pb.speed_m_s, 0.5, (n) => { pb.speed_m_s = n; onChange(false); }), ' m/s'),
        h('label', {}, ' closest ', numIn(pb.closest_m, 0.5, (n) => { pb.closest_m = n; onChange(false); }), ' m'),
        h('label', {}, ' at ', numIn(pb.at_s, 0.1, (n) => { pb.at_s = n; onChange(false); }), ' s'),
        h('label', { title: 'which way it goes' }, ' ', (() => {
          const d = h('select', {}, h('option', { value: '' }, 'left → right'), h('option', { value: 'right_to_left', selected: pb.side === 'right_to_left' || undefined }, 'right → left'));
          d.addEventListener('change', () => { if (d.value) pb.side = d.value; else delete pb.side; onChange(false); });
          return d;
        })()));
    }
    if (kind === 'path') parts.push(h('div', { class: 'sub' }, '[seconds, x right, y ahead, z up] in metres around the listener'), treeForm(m, { onChange: () => onChange(false), openDepth: 1 }));
    box.replaceChildren(...parts);
  }
  draw();
  return box;
}
