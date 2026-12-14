// schemaform.js - a form built from a JSON Schema (draft 2020-12, the subset scripts/schema_check.py reads): each
// property becomes a field by its type (text, number, yes/no, a list of choices for an enum, one line per item for a
// list of strings, a folded group for an object). `title` labels a field and `description` is its tooltip; a
// `readOnly` field is shown but not editable (the engine writes it). The form never decides whether a value is valid:
// it asks the server (POST /api/validate, the same validator the CLI, the pipeline and the gate use) and marks the
// fields the answer names. Edits mutate `data` and call onChange().
import { h } from './strip.js';
import { api } from './api.js';

const stop = (e) => e.stopPropagation();
const types = (s) => [].concat(s.type || (s.const !== undefined ? typeof s.const : 'string'));

function labelOf(key, s) { return s.title || String(key).replace(/_/g, ' '); }

// opts: {onChange, schemaName (for live checks), skip: Set of top-level keys, labels: {value: text} for enum choices,
//        custom: {path: (data, set) => element} to draw a field another way}
export function schemaForm(schema, data, opts = {}) {
  const box = h('div', { class: 'sf' });
  const onChange = opts.onChange || (() => {});
  const fields = new Map();                  // path -> the element to mark
  const msgs = new Map();                    // path -> the message element
  const summary = h('ul', { class: 'sf-problems' });
  let timer = null;

  function changed() { onChange(); if (opts.schemaName) { clearTimeout(timer); timer = setTimeout(check, 250); } }

  async function check() {
    try {
      const r = await api.validate(opts.schemaName, data);
      show(r.problems || []);
    } catch (e) { show([{ path: '', message: `the check could not run: ${e.message}` }]); }
  }

  function show(problems) {
    for (const el of fields.values()) el.classList.remove('bad');
    for (const m of msgs.values()) m.textContent = '';
    const loose = [];
    for (const p of problems) {
      const el = fields.get(p.path);
      if (el) { el.classList.add('bad'); const m = msgs.get(p.path); if (m) m.textContent = p.message; }
      else loose.push(p);
    }
    summary.replaceChildren(...loose.map((p) => h('li', { class: 'bad' }, `${p.path ? `${p.path}: ` : ''}${p.message}`)));
  }

  function field(obj, key, s, path, depth) {
    if (opts.custom && opts.custom[path]) return opts.custom[path](obj, (v) => { obj[key] = v; changed(); });
    const t = types(s), nullable = t.includes('null'), ro = !!s.readOnly || !!opts.readOnly;
    const v = obj[key];
    const msg = h('span', { class: 'sf-msg' });
    msgs.set(path, msg);
    const wrap = (control, wide) => {
      const lab = h('label', { class: `fk sf-f${wide ? ' fk-wide' : ''}${ro ? ' sf-ro' : ''}`, title: s.description || '' },
        h('span', { class: 'fk-l' }, labelOf(key, s)), h('span', { class: 'fk-c' }, control), msg);
      fields.set(path, lab);
      return lab;
    };
    const set = (nv) => { if (nv === undefined) delete obj[key]; else obj[key] = nv; changed(); };

    if ((t.includes('object') && s.properties) || (v && typeof v === 'object' && !Array.isArray(v) && s.properties)) {
      if (ro) return wrap(h('span', { class: 'sf-val' }, v == null ? '—' : Object.entries(v).map(([k, x]) => `${k}: ${Array.isArray(x) ? x.join(', ') : x}`).join(' · ')), true);
      if (v == null) {
        if (!nullable) obj[key] = {};
        else return wrap(h('button', { class: 'ds-x', onclick: () => { obj[key] = {}; changed(); redraw(); } }, '+ add'));
      }
      const det = h('details', { class: 'sf-group', open: depth < 1 || undefined },
        h('summary', { title: s.description || '' }, labelOf(key, s)),
        s.description ? h('div', { class: 'note' }, s.description) : '',
        ...Object.entries(s.properties).map(([k, ss]) => field(obj[key], k, ss, `${path}.${k}`, depth + 1)));
      fields.set(path, det);
      return det;
    }
    if (ro) return wrap(h('span', { class: 'sf-val' }, v == null || v === '' ? '—' : String(v)));
    if (s.enum) {
      const choices = s.enum.map((x) => [x == null ? '' : String(x), x == null ? '(not chosen)' : (opts.labels && opts.labels[x]) || String(x)]);
      const sel = h('select', {}, ...choices.map(([val, txt]) => h('option', { value: val }, txt)));
      sel.value = v == null ? '' : String(v);
      sel.addEventListener('change', () => set(sel.value === '' && nullable ? null : sel.value));
      return wrap(sel);
    }
    if (t.includes('boolean')) {
      const cb = h('input', { type: 'checkbox', checked: v ?? s.default ?? false });
      cb.addEventListener('change', () => set(cb.checked));
      return wrap(cb);
    }
    if (t.includes('integer') || t.includes('number')) {
      const inp = h('input', { type: 'number', step: t.includes('integer') ? 1 : 'any', min: s.minimum, max: s.maximum, value: v ?? '' });
      inp.addEventListener('keydown', stop);
      inp.addEventListener('input', () => set(inp.value === '' ? (nullable ? null : undefined) : Number(inp.value)));
      return wrap(inp);
    }
    if (t.includes('array')) {
      const ta = h('textarea', { rows: 3, placeholder: 'one per line' }, (v || []).join('\n'));
      ta.addEventListener('keydown', stop);
      ta.addEventListener('input', () => set(ta.value.split('\n').map((x) => x.trim()).filter(Boolean)));
      return wrap(ta, true);
    }
    const long = (s.maxLength || 0) > 300;
    const inp = long ? h('textarea', { rows: 3 }, v ?? '') : h('input', { value: v ?? '', spellcheck: 'false', placeholder: s.description && s.description.length < 40 ? s.description : '' });
    inp.addEventListener('keydown', stop);
    inp.addEventListener('input', () => set(inp.value));
    return wrap(inp, long);
  }

  function redraw() {
    fields.clear(); msgs.clear();
    const props = Object.entries(schema.properties || {}).filter(([k]) => !k.startsWith('$') && !(opts.skip && opts.skip.has(k)));
    const editable = props.filter(([, s]) => !s.readOnly), fixed = props.filter(([, s]) => s.readOnly);
    box.replaceChildren(summary,
      ...editable.map(([k, s]) => field(data, k, s, k, 0)),
      fixed.length ? h('details', { class: 'sf-group sf-fixed' }, h('summary', {}, 'Written by the engine (read only)'),
        ...fixed.map(([k, s]) => field(data, k, s, k, 1))) : '');
    if (opts.schemaName) check();
  }

  redraw();
  box.check = check;
  box.redraw = redraw;
  return box;
}
