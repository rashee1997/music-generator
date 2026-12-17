// jsonbox.js - paste JSON into a designer: the whole preset, or one part of it (a layer, a voice, a resonator, an
// effect, a macro...). The page checks nothing itself: after an Apply the designer runs its engine's own check on the
// whole preset (designer.py / ambience.py / rooms.py / presetlib.py), and a save is refused while it finds a problem.
import { api } from './api.js';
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

/** opts: get() -> the preset, set(preset) after an Apply (the designer redraws and rechecks), toast(msg, bad),
 *  example() -> a promise of {preset, name}: a shipped preset this designer's own check accepts (designer.py example).
 *  set() may return a string or a promise of one (the JSON went elsewhere, e.g. a setup); setupExample() -> a promise of a
 *  setup JSON; templates() -> a promise of [{name, label}]: shipped presets of this kind to load; extra: an element added
 *  to the buttons. kind + pid(): the box loads the kind's templates and AI guide itself (a folded guide, the strictness
 *  line, Copy for an AI). */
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
      const said = opts.set(d);                    // a designer may route the JSON elsewhere and say where it went
      if (typeof said === 'string') { ta.classList.remove('bad'); msg.textContent = said; return; }
      if (said && typeof said.then === 'function') {
        msg.textContent = 'Checking…';
        said.then((m) => { ta.classList.remove('bad'); msg.textContent = m || 'Applied.'; }, (e) => bad(e.message));
        return;
      }
    } else {
      const was = at(P, p);
      if (kindOf(d) !== kindOf(was)) { bad(`${sel.selectedOptions[0].textContent} is a JSON ${kindOf(was)}: paste one of those`); return; }
      const copy = JSON.parse(JSON.stringify(P));
      at(copy, p.slice(0, -1))[p[p.length - 1]] = d;
      opts.set(copy);
    }
    ta.classList.remove('bad'); msg.textContent = 'Applied: the engine check runs on the whole preset (see its problems before saving).';
  };
  // an example the engine accepts: the whole preset, or the same part of it when the example has one. Shown, not applied.
  const example = async () => {
    try {
      const ex = await opts.example(), p = path(), part = p.length ? at(ex.preset, p) : null;
      const shown = p.length && part !== undefined && kindOf(part) === kindOf(at(opts.get(), p)) ? part : ex.preset;
      ta.value = JSON.stringify(shown, null, 2); ta.classList.remove('bad');
      if (shown === ex.preset && p.length) sel.value = '';
      msg.textContent = `An example the engine accepts (${shown === ex.preset ? 'the whole' : 'this part of the'} shipped preset "${ex.name}"). Copy it, change it, or press Apply to use it.`;
    } catch (e) { msg.textContent = `No example: ${e.message}`; }
  };
  // a setup with several instruments and an arrangement (testbed/1), with its AI instructions inside (for_an_ai)
  const setupExample = async () => {
    msg.textContent = 'Building the example with several instruments…';
    try {
      ta.value = JSON.stringify(await opts.setupExample(), null, 2); ta.classList.remove('bad'); sel.value = '';
      msg.textContent = 'An example setup: several instruments and their parts. The instructions for an AI are inside it (for_an_ai). Copy it, change it, or press Apply.';
    } catch (e) { msg.textContent = `No example: ${e.message}`; }
  };
  const copy = async () => { try { await navigator.clipboard.writeText(ta.value); msg.textContent = 'Copied.'; } catch { ta.select(); msg.textContent = 'Selected: press Ctrl+C to copy.'; } };
  // kind + pid: the shipped presets of the kind and its guide, fetched here so every designer gets the same box
  let tplPresets = {}, guide = null;
  if (opts.kind && opts.pid && opts.templates === undefined) {   // templates: null keeps the page's own menu
    opts.templates = () => api.design.templates(opts.pid(), opts.kind).then((r) => { tplPresets = r.presets || {}; return r.templates; });
    opts.template = (n) => Promise.resolve({ preset: tplPresets[n], name: n });
  }
  const guideBox = h('details', { class: 'ds-guide' }, h('summary', {}, 'Guide for an AI'));
  const rules = h('div', { class: 'note' });
  if (opts.kind && opts.pid) {
    api.design.guide(opts.pid(), opts.kind).then((g) => {
      guide = g;
      guideBox.append(h('pre', { class: 'mono' }, g.lines.join('\n')));
      rules.textContent = `Unknown keys: ${g.unknown}. Out of range: ${g.out_of_range}.`;
    }, () => {});
  }
  const copyForAi = async () => {
    let d;
    try { d = JSON.parse(ta.value); } catch { d = opts.get(); }
    const text = JSON.stringify({ for_an_ai: guide ? guide.lines : [], ...(d && typeof d === 'object' && !Array.isArray(d) ? d : { value: d }) }, null, 2);
    try { await navigator.clipboard.writeText(text); msg.textContent = 'Copied the guide and the JSON together.'; } catch { ta.value = text; ta.select(); msg.textContent = 'Selected: press Ctrl+C to copy.'; }
  };
  // a shipped preset of this kind, with its guide: the same thing "Show an example" shows, picked by name
  const tpl = opts.templates ? h('select', { title: 'Load a shipped preset of this kind (with its AI guide)' }, h('option', { value: '' }, 'Load a template…')) : null;
  if (tpl) {
    opts.templates().then((rows) => tpl.replaceChildren(h('option', { value: '' }, 'Load a template…'),
      ...(rows || []).map((r) => h('option', { value: r.name }, r.label || r.name))), () => {});
    tpl.onchange = async () => {
      if (!tpl.value) return;
      try {
        const ex = await opts.template(tpl.value), shown = path().length && at(ex.preset, path()) !== undefined ? at(ex.preset, path()) : ex.preset;
        ta.value = JSON.stringify(shown, null, 2); ta.classList.remove('bad');
        msg.textContent = `Loaded "${tpl.value}". Copy it, change it, or press Apply.`;
      } catch (e) { msg.textContent = `Could not load it: ${e.message}`; }
      tpl.value = '';
    };
  }
  load();
  return h('div', { class: 'ds-jsonbox' }, h('div', { class: 'row' }, h('span', {}, 'Edit '), sel, tpl), ta,
    h('div', { class: 'row' }, h('button', { onclick: apply }, 'Apply'), h('button', { onclick: load }, 'Refresh'),
      opts.example ? h('button', { title: 'A shipped preset that passes this designer\'s check, as a schema sample', onclick: example }, 'Show an example') : null,
      opts.setupExample ? h('button', { title: 'A setup with several instruments and an arrangement, as a schema sample', onclick: setupExample }, 'Example with several instruments') : null,
      h('button', { onclick: copy }, 'Copy'), opts.kind && opts.pid ? h('button', { title: 'The AI guide and this JSON in one copy', onclick: copyForAi }, 'Copy for an AI') : null,
      opts.extra || null), msg, opts.kind && opts.pid ? rules : null, opts.kind && opts.pid ? guideBox : null);
}
