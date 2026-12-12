// rackkit.js - the rack the instrument designer draws (synthkit.js), made for any engine block: a module with tabs, and a
// knob for every number of a block, its range and help taken from what the engine sends (clamp ranges, schema bounds,
// descriptions). A number the engine leaves at its default is drawn "unset" (the default, in grey) and is not written:
// turning a knob writes the key, turning it back to the default (or double-clicking it) removes the key again.
//   specOf(key, def, o)    {min, max, unit, label, help, step, log} for a number: the engine's range when it has one,
//                          else a range around the default (marked as a guide in the help)
//   paramKnob(o)           a knob bound to obj[key] with the unset / default behaviour above
//   blockRack(o)           every key of a block as a control: numbers as knobs, enums as segments, booleans as switches,
//                          number sub-blocks as a labelled group of knobs; anything else is left to the caller (o.rest)
//   tabbed(state, key, list) a tab strip and its body ([id, label, () => nodes, badge]); remembers the open tab
//   rackModule(title, kids, o) a module of the rack (the instrument designer's .ds-card.sk-module)
import { h } from './strip.js';
import { knob, seg } from './synthkit.js';

const UNIT_RX = [[/(^|_)ms$/, 'ms'], [/_s$/, 's'], [/(^|_)hz$/, 'Hz'], [/(^|_)db$/, 'dB'], [/(^|_)cents$/, 'ct'], [/_m$/, 'm'],
  [/semitones$/, 'st'], [/(^|_)midi$/, 'MIDI'], [/_deg$/, '°'], [/_bpm$/, 'BPM']];
export function unitOf(key) { for (const [rx, u] of UNIT_RX) if (rx.test(key)) return u; return ''; }
export function labelOf(key) {
  const k = String(key).replace(/_(ms|s|hz|db|cents|m|deg|bpm|pct)$/, '').replace(/_/g, ' ');
  return k.charAt(0).toUpperCase() + k.slice(1);
}
const KEEP = (v) => +(+v).toPrecision(4);

// a range around the default, for a number the engine does not clamp
export function guessRange(key, def, unit) {
  const d = typeof def === 'number' ? def : 0, a = Math.abs(d);
  if (unit === 'MIDI') return [0, 127];
  if (unit === 'st') return [-24, 24];
  if (unit === 'dB') return [Math.min(-48, d * 2), Math.max(24, d * 2)];
  if (unit === 'Hz') return d > 0 ? [Math.max(1, KEEP(d / 8)), KEEP(Math.min(24000, d * 8))] : [0, 20000];
  if (unit === '°') return [-180, 180];
  if (/tuning|bias|offset|shift|pan$/.test(key)) return [-Math.max(1, a * 4, unit === 'ct' ? 50 : 1), Math.max(1, a * 4, unit === 'ct' ? 50 : 1)];
  if (unit === 'ms') return [0, KEEP(Math.max(50, a * 4))];
  if (unit === 's') return [0, KEEP(Math.max(1, a * 4))];
  if (unit === 'ct') return [0, KEEP(Math.max(50, a * 4))];
  if (unit === 'm') return [0, KEEP(Math.max(5, a * 4))];
  if (d < 0) return [KEEP(d * 4), KEEP(-d * 4)];
  if (d === 1) return [0, 2];
  if (d >= 0 && d < 1) return [0, 1];
  return [0, KEEP(Math.max(4, a * 4))];
}

// o: { range: [lo, hi] (the engine clamps to it), schema: {minimum, maximum, description, type, enum}, help, label, unit }
export function specOf(key, def, o = {}) {
  const sc = o.schema || {}, unit = o.unit ?? unitOf(key);
  let min, max, guide = false;
  if (o.range) [min, max] = o.range;
  else if (sc.minimum != null && sc.maximum != null) { min = sc.minimum; max = sc.maximum; }
  else {
    [min, max] = guessRange(key, def, unit); guide = true;
    if (sc.minimum != null) min = sc.minimum;
    if (sc.maximum != null) max = sc.maximum;
    if (typeof def === 'number') { min = Math.min(min, def); max = Math.max(max, def); }
  }
  const int = sc.type === 'integer' || (Number.isInteger(def) && Number.isInteger(min) && Number.isInteger(max) && max - min <= 64 && !unit);
  const help = [o.help || sc.description || '', guide ? 'The engine sets no limit here: the knob\'s range is a guide (click the value to type any number).' : ''].filter(Boolean).join('\n');
  return { min, max, unit, def, label: o.label || labelOf(key), help, step: int ? 1 : undefined, log: unit === 'Hz' && min > 0 && max / min >= 20, free: guide };
}

// o: { obj, key, spec, path, size, onInput(v), onChange(v), keep (never remove the key) }
export function paramKnob(o) {
  let s = o.spec;
  const cur0 = o.obj[o.key];
  if (s.free && typeof cur0 === 'number' && (cur0 < s.min || cur0 > s.max)) s = Object.assign({}, s, { min: Math.min(s.min, cur0), max: Math.max(s.max, cur0 * (cur0 > 0 ? 2 : 1)) });
  const near = (a, b) => typeof a === 'number' && typeof b === 'number' && Math.abs(a - b) <= 1e-9 + Math.abs(b) * 1e-6;
  const k = knob({ label: s.label, value: o.obj[o.key], def: s.def, min: s.min, max: s.max, unit: s.unit, help: s.help, step: s.step, log: s.log,
    path: o.path, size: o.size || 36, free: s.free,
    onInput: (v) => { o.obj[o.key] = v; o.onInput && o.onInput(v); },
    onChange: (v) => {
      if (!o.keep && near(v, s.def)) { delete o.obj[o.key]; k.classList.add('unset'); } else o.obj[o.key] = v;
      o.onChange && o.onChange(v);
    } });
  return k;
}

// a switch for a boolean (unset shows the default)
export function toggle(label, value, def, onPick, help) {
  const on = value ?? def;
  return h('button', { class: `rk-tog${on ? ' on' : ''}${value == null ? ' unset' : ''}`, title: `${help || label}${value == null ? `\nEngine default: ${def ? 'on' : 'off'}` : ''}`,
    onclick: () => onPick(!on) }, h('i'), label);
}

// every key of a block as a control.
// o: { own (the preset's block, edited in place), defs (the engine's defaults for it), spec(key, def) -> specOf(...) | null,
//      path (macro path of the block), skip (Set), choices {key: [values]}, help(key), onInput(v) (while dragging),
//      onChange(redraw), rest(key, def) -> node | null }
export function blockRack(o) {
  const knobs = [], extra = [], groups = [];
  for (const [k, d] of Object.entries(o.defs || {})) {
    if (k.startsWith('_') || (o.skip && o.skip.has(k))) continue;
    const cur = o.own[k];
    const ch = o.choices && o.choices[k];
    if (ch) {
      extra.push(h('div', { class: 'rk-pick', title: (o.help && o.help(k)) || '' }, h('span', { class: 'rk-pl' }, labelOf(k)),
        seg(ch.map((c) => [c, String(c).replace(/_/g, ' ')]), cur ?? d, (v) => { if (v === d) delete o.own[k]; else o.own[k] = v; o.onChange(true); })));
    } else if (typeof d === 'number' || (d == null && o.spec(k, d))) {
      const s = o.spec(k, d);
      if (s) knobs.push(paramKnob({ obj: o.own, key: k, spec: s, path: o.path ? `${o.path}.${k}` : null, onInput: o.onInput, onChange: () => o.onChange(false) }));
    } else if (typeof d === 'boolean') {
      extra.push(toggle(labelOf(k), cur, d, (v) => { if (v === d) delete o.own[k]; else o.own[k] = v; o.onChange(true); }, o.help && o.help(k)));
    } else if (d && typeof d === 'object' && !Array.isArray(d) && Object.values(d).some((x) => typeof x === 'number')
      && Object.values(d).every((x) => typeof x === 'number' || typeof x === 'boolean')) {
      // a small block of numbers (a band, a compressor): its own group of knobs, written as a sub-block only when touched
      const sub = (cur && typeof cur === 'object') ? cur : {};
      const attach = () => { if (Object.keys(sub).length) o.own[k] = sub; else delete o.own[k]; };
      const ks = Object.entries(d).filter(([, x]) => typeof x === 'number').map(([kk, x]) => {
        const s = o.spec(`${k}.${kk}`, x, kk);
        return s ? paramKnob({ obj: sub, key: kk, spec: s, size: 32, path: o.path ? `${o.path}.${k}.${kk}` : null, onInput: (v) => { attach(); o.onInput && o.onInput(v); }, onChange: () => { attach(); o.onChange(false); } }) : null;
      });
      groups.push(h('div', { class: `rk-group${Object.keys(sub).length ? ' set' : ''}` }, h('div', { class: 'rk-gl' }, labelOf(k)), h('div', { class: 'sk-knobs' }, ...ks)));
    } else if (o.rest) {
      const n = o.rest(k, d);
      if (n) extra.push(n);
    }
  }
  return h('div', { class: 'rk-block' }, extra.length ? h('div', { class: 'rk-picks' }, ...extra) : null,
    knobs.length ? h('div', { class: 'sk-knobs' }, ...knobs) : null, groups.length ? h('div', { class: 'rk-groups' }, ...groups) : null);
}

export function tabbed(state, key, list) {
  const cur = state.get(key) && list.some(([id]) => id === state.get(key)) ? state.get(key) : list[0][0];
  const body = h('div', { class: 'sk-tabbody' }), strip = h('div', { class: 'sk-tabs' });
  const show = (id) => {
    state.set(key, id);
    strip.querySelectorAll('button').forEach((b) => b.classList.toggle('on', b.dataset.id === id));
    const t = list.find((x) => x[0] === id); body.replaceChildren(...[].concat(t[2]()).filter(Boolean));
  };
  list.forEach(([id, label, , badge]) => strip.append(h('button', { 'data-id': id, onclick: () => show(id), title: label }, label, badge ? h('i', { class: 'sk-dot', title: 'Changed from the engine\'s defaults' }) : null)));
  show(cur);
  return [strip, body];
}

// o: { cls, sub (a line under the title), tools (nodes on the right of the title), id }
export function rackModule(title, kids, o = {}) {
  return h('div', { class: `ds-card sk-module rk-mod ${o.cls || ''}`, 'data-mod': o.id || '' },
    h('div', { class: 'ds-ct' }, h('b', {}, title), o.sub ? h('span', { class: 'sub' }, o.sub) : null, h('span', { class: 'grow' }), ...[].concat(o.tools || [])),
    ...[].concat(kids).filter(Boolean));
}

// where a path into a preset points, in words: "vibrato · Depth" / "ensemble · alto · Level"
export function describePath(path) {
  const ps = String(path).split('.');
  return [ps[0], ...ps.slice(1, -1).filter((x) => !/^\d+$/.test(x) && x !== 'layers'), labelOf(ps[ps.length - 1])].join(' · ');
}
export const getPath = (obj, path) => String(path).split('.').reduce((o, k) => (o == null ? o : Array.isArray(o) && !/^\d+$/.test(k) ? o.find((x) => x && x.name === k) : o[k]), obj);
export function setPath(obj, path, v) {
  const ps = String(path).split('.'); let o = obj;
  for (const k of ps.slice(0, -1)) { const nx = Array.isArray(o) && !/^\d+$/.test(k) ? o.find((x) => x && x.name === k) : o[k]; if (nx == null) { o[k] = {}; o = o[k]; } else o = nx; }
  o[ps[ps.length - 1]] = v;
}
