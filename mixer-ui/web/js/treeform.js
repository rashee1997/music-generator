// treeform.js - a form for any JSON block of a preset (a biome generator, a distance law, a medium, controls): every
// key editable in place, typed by its value (a documented enum is a select), nested blocks folded, keys and list items added and removed. The engine's
// documented numbers (path -> {doc, unit, low, high}) are shown as tooltips and an out-of-range number is marked; the
// engine's own check still decides. Edits mutate the object and call onChange().
import { h } from './strip.js';
import { knob } from './synthkit.js';
import { specOf } from './rackkit.js';

export function parseVal(s) {
  s = String(s).trim();
  if (s === '') return undefined;
  if (/^[[{"]/.test(s) || s === 'null') return JSON.parse(s);
  if (/^-?(\d+\.?\d*|\.\d+)(e-?\d+)?$/i.test(s)) return Number(s);
  if (/^-?[\d.e-]+(\s*,\s*-?[\d.e-]+)+$/i.test(s)) return s.split(',').map(Number);
  if (s === 'true' || s === 'false') return s === 'true';
  return s;
}
const isPairs = (v) => Array.isArray(v) && v.length > 1 && v.every((p) => Array.isArray(p) && p.length === 2 && p.every((x) => typeof x === 'number'));
const isNums = (v) => Array.isArray(v) && v.length > 0 && v.every((x) => typeof x === 'number');
const isStrs = (v) => Array.isArray(v) && v.length && v.every((x) => typeof x === 'string');

function spark(pairs) {
  const c = h('canvas', { class: 'tf-spark', width: 160, height: 34 });
  const g = c.getContext('2d'), xs = pairs.map((p) => p[0]), ys = pairs.map((p) => p[1]);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  g.strokeStyle = '#7aa2ff'; g.lineWidth = 1.5; g.beginPath();
  pairs.forEach(([x, y], i) => {
    const px = 3 + (x - x0) / Math.max(1e-9, x1 - x0) * 154, py = 31 - (y - y0) / Math.max(1e-9, y1 - y0) * 28;
    i ? g.lineTo(px, py) : g.moveTo(px, py);
  });
  g.stroke();
  return c;
}

export function treeForm(obj, opts = {}) {
  const box = h('div', { class: 'tf' });
  const onChange = opts.onChange || (() => {});
  const doc = opts.doc || (() => null);
  const skip = opts.skip || new Set();
  const path0 = opts.path || '';
  const stop = (e) => e.stopPropagation();

  function row(o, k, path, depth) {
    const v = o[k], p = path ? `${path}.${k}` : String(k), d = doc(p.replace(/\[\d+\]/g, '')) || {};
    const del = Array.isArray(o) ? '' : h('button', { class: 'ds-x', title: `Remove "${k}"`, onclick: () => { delete o[k]; onChange(); draw(); } }, '×');
    const lbl = h('span', { class: 'tf-k', title: [d.doc, d.unit && `unit: ${d.unit}`, d.low != null && `range ${d.low} … ${d.high}`].filter(Boolean).join('\n') }, String(k), d.unit && d.unit !== '-' ? h('i', {}, ` ${d.unit}`) : '');
    if (v && typeof v === 'object' && !isNums(v) && !isPairs(v) && !isStrs(v)) {
      const det = h('details', { class: 'tf-sub', open: depth < (opts.openDepth ?? 1) || undefined });
      const kids = Array.isArray(v) ? v.map((_, i) => row(v, i, `${p}[${i}]`, depth + 1)) : Object.keys(v).map((kk) => row(v, kk, p, depth + 1));
      const tools = Array.isArray(v)
        ? h('div', { class: 'tf-tools' },
          h('button', { class: 'ds-x', title: 'Add an item (a copy of the last)', onclick: () => { v.push(JSON.parse(JSON.stringify(v[v.length - 1] ?? {}))); onChange(); draw(); } }, '+ item'),
          v.length ? h('button', { class: 'ds-x', title: 'Remove the last item', onclick: () => { v.pop(); onChange(); draw(); } }, '− last') : '')
        : addKey(v);
      det.append(h('summary', {}, lbl, h('span', { class: 'sub' }, Array.isArray(v) ? ` [${v.length}]` : ` {${Object.keys(v).length}}`), del), ...kids, tools);
      return det;
    }
    let inp;
    const set = (nv) => { o[k] = nv; onChange(); };
    if (opts.knobs && typeof v === 'number' && !Array.isArray(o)) {
      // a number as a knob: the engine's documented range when there is one, else a guide around the value (typing may leave it)
      const sp = specOf(String(k), v, { range: d.low != null && d.high != null ? [d.low, d.high] : null, unit: d.unit && d.unit !== '-' ? d.unit : undefined, help: d.doc });
      if (sp.free) { sp.min = Math.min(sp.min, v); sp.max = Math.max(sp.max, v); }
      const kn = knob({ label: String(k), value: v, def: v, min: sp.min, max: sp.max, unit: sp.unit, help: sp.help, step: sp.step, log: sp.log, size: 34, free: sp.free, onChange: (nv) => set(nv) });
      return h('div', { class: 'tf-knob' }, kn, del);
    }
    if (typeof v === 'boolean') {
      inp = h('input', { type: 'checkbox', checked: v }); inp.addEventListener('change', () => set(inp.checked));
    } else if (typeof v === 'number') {
      inp = h('input', { type: 'number', step: 'any', value: v, class: 'tf-num' });
      const mark = () => inp.classList.toggle('bad', d.low != null && (+inp.value < d.low || +inp.value > d.high));
      mark();
      inp.addEventListener('input', () => { if (inp.value !== '' && isFinite(+inp.value)) { set(+inp.value); mark(); } });
    } else if (typeof v === 'string' && Array.isArray(d.options)) {
      inp = h('select', {}, ...[...new Set([...d.options, v])].map((x) => h('option', { value: x }, x)));
      inp.value = v; inp.addEventListener('change', () => set(inp.value));
    } else if (isStrs(v)) {
      inp = h('textarea', { rows: Math.min(5, v.length + 1) }, v.join('\n'));
      inp.addEventListener('input', () => set(inp.value.split('\n').map((x) => x.trim()).filter(Boolean)));
    } else if (typeof v === 'string' && v.length > 50) {
      inp = h('textarea', { rows: 2 }, v); inp.addEventListener('input', () => set(inp.value));
    } else {
      const txt = isPairs(v) ? JSON.stringify(v) : isNums(v) ? v.join(', ') : v === null ? 'null' : String(v);
      inp = h('input', { value: txt });
      inp.addEventListener('change', () => {
        try { const nv = typeof v === 'string' && !/^[[{]/.test(inp.value.trim()) ? inp.value : parseVal(inp.value); inp.classList.remove('bad'); set(nv === undefined ? '' : nv); if (isPairs(nv)) draw(); } catch { inp.classList.add('bad'); }
      });
    }
    inp.addEventListener('keydown', stop);
    return h('label', { class: 'tf-row' }, lbl, inp, isPairs(v) ? spark(v) : '', del);
  }

  function addKey(o) {
    const k = h('input', { placeholder: 'key', class: 'tf-newk' }), v = h('input', { placeholder: 'value (number, text, [..], {..})', class: 'tf-newv' });
    [k, v].forEach((x) => x.addEventListener('keydown', stop));
    return h('div', { class: 'tf-tools' }, k, v, h('button', { class: 'ds-x', onclick: () => {
      const name = k.value.trim(); if (!name) return;
      try { o[name] = v.value.trim() === '' ? {} : parseVal(v.value); onChange(); draw(); } catch { v.classList.add('bad'); }
    } }, '+ key'));
  }

  function draw() {
    const keys = Object.keys(obj).filter((k) => !skip.has(k));
    box.replaceChildren(...keys.map((k) => row(obj, k, path0, 0)), opts.noAdd ? '' : addKey(obj));
    if (opts.knobs) box.classList.add('tf-knobs');
  }
  draw();
  box.redraw = draw;
  return box;
}
