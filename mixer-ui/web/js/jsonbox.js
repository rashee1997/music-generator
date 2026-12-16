// jsonbox.js - paste JSON into a designer: the whole preset, or one part of it (a layer, a voice, a resonator, an
// effect, a macro...). The page checks nothing itself: after an Apply the designer runs its engine's own check on the
// whole preset (designer.py / ambience.py / rooms.py / presetlib.py), and a save is refused while it finds a problem.
import { h } from './strip.js';

const kindOf = (v) => (Array.isArray(v) ? 'array' : v && typeof v === 'object' ? 'object' : 'value');

// every object or list inside the preset, four levels deep, as [path, label]; a list of plain numbers is a value
function parts(P, depth = 4) {
  const out = [];
  const walk = (v, path, label, d) => {
    if (d > depth || !v || typeof v !== 'object' || (Array.isArray(v) && v.every((x) => typeof x !== 'object'))) return;
    if (path.length) out.push([path, label]);
    if (Array.isArray(v)) v.forEach((x, i) => walk(x, [...path, i], `${label}[${i}]${x && typeof x === 'object' && x.name ? ` ${x.name}` : ''}`, d + 1));
    else for (const [k, x] of Object.entries(v)) if (!k.startsWith('_')) walk(x, [...path, k], label ? `${label}.${k}` : k, d + 1);
  };
  walk(P, [], '', 0);
  return out;
}
const at = (P, path) => path.reduce((o, k) => (o == null ? undefined : o[k]), P);

/** opts: get() -> the preset, set(preset) after an Apply (the designer redraws and rechecks), toast(msg, bad). */
export function jsonBox(opts) {
  const P0 = opts.get() || {};
  const list = parts(P0);
  const sel = h('select', { title: 'Paste the whole preset, or only one part of it' },
    h('option', { value: '' }, 'The whole preset'), ...list.map(([p, l], i) => h('option', { value: String(i) }, l)));
  const ta = h('textarea', { class: 'mono rd-raw', rows: 16, spellcheck: 'false' });
  const msg = h('div', { class: 'note' });
  ta.addEventListener('keydown', (e) => e.stopPropagation());
  const path = () => (sel.value === '' ? [] : list[Number(sel.value)][0]);
  const load = () => { ta.value = JSON.stringify(path().length ? at(opts.get(), path()) : opts.get(), null, 2); ta.classList.remove('bad'); msg.textContent = ''; };
  sel.onchange = load;
  const apply = () => {
    let d;
    const bad = (m) => { ta.classList.add('bad'); msg.textContent = m; if (opts.toast) opts.toast(m, true); };
    try { d = JSON.parse(ta.value); } catch (e) { bad(`Not JSON: ${e.message}`); return; }
    const p = path(), P = opts.get();
    if (!p.length) {
      if (kindOf(d) !== 'object') { bad('A preset is one JSON object { ... }'); return; }
      opts.set(d);
    } else {
      const was = at(P, p);
      if (kindOf(d) !== kindOf(was)) { bad(`${sel.selectedOptions[0].textContent} is a JSON ${kindOf(was)}: paste one of those`); return; }
      const copy = JSON.parse(JSON.stringify(P));
      at(copy, p.slice(0, -1))[p[p.length - 1]] = d;
      opts.set(copy);
    }
    ta.classList.remove('bad'); msg.textContent = 'Applied: the engine check runs on the whole preset (see its problems before saving).';
  };
  load();
  return h('div', { class: 'ds-jsonbox' }, h('div', { class: 'row' }, h('span', {}, 'Edit '), sel), ta,
    h('div', { class: 'row' }, h('button', { onclick: apply }, 'Apply'), h('button', { onclick: load }, 'Refresh')), msg);
}
