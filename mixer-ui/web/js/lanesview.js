// lanesview.js - a part's articulation map and its take lanes with their comp (scripts/articulation_map.py,
// scripts/comping.py), opened from the note editor's Lanes button. Every change is one undoable edit of the score;
// the render plays it. A comp edit is heard after a save (the save writes the part's notes as the comp plays them).
import { h } from './strip.js';
import { choose, toast } from './ui.js';

export const SHIPPED_MAPS = ['orchestral_strings', 'sampler_keyswitch'];

// the page's note ({t, d, p, v, art, kw, off}) as the score keeps it
export function scoreNote(n) {
  const o = { t: +(+n.t).toFixed(4), d: +(+n.d).toFixed(4), p: n.p, v: n.v };
  if (n.art) o.art = n.art;
  const kw = Object.assign({}, n.kw || {});
  if (n.off) kw.offset_s = +(+n.off).toFixed(4);
  if (Object.keys(kw).length) o.kw = kw;
  return o;
}

// c: {valuesOf(t), notesBeats(t), clock(), playheadBeat(), edit(t, patch, label)}
export function createLanesDialog(c) {
  let t = null;
  const body = h('div', { class: 'lanes-ed' });
  const put = (patch, label) => { c.edit(t, patch, label); paint(); };
  const num = (val, attrs, onSet) => {
    const el = h('input', Object.assign({ type: 'number', value: val }, attrs));
    el.addEventListener('change', () => { const x = parseFloat(el.value); if (Number.isFinite(x)) onSet(x); else el.value = val; });
    return el;
  };

  function mapPart(v) {
    const m = v.articulation_map;
    const sel = h('select', { 'aria-label': 'Articulation map' }, h('option', { value: '' }, 'None (the engine\'s own names)'),
      ...SHIPPED_MAPS.map((x) => h('option', { value: x }, x)), h('option', { value: '_custom' }, 'Custom (JSON below)'));
    sel.value = !m ? '' : typeof m === 'string' && SHIPPED_MAPS.includes(m) ? m : '_custom';
    const text = h('textarea', { rows: 6, class: 'mono', 'aria-label': 'Articulation map as JSON', spellcheck: 'false' },
      m ? JSON.stringify(m, null, 1) : '{"extends": "orchestral_strings", "articulations": {}}');
    text.hidden = sel.value !== '_custom';
    sel.addEventListener('change', () => {
      if (sel.value === '_custom') { text.hidden = false; return; }
      put({ articulation_map: sel.value || null }, 'articulation map');
    });
    const apply = h('button', { hidden: sel.value !== '_custom', onclick: () => {
      try { put({ articulation_map: JSON.parse(text.value) }, 'articulation map'); } catch (e) { toast(`Not JSON: ${e.message}`, true); }
    } }, 'Use this map');
    sel.addEventListener('change', () => { apply.hidden = sel.value !== '_custom'; });
    return h('div', { class: 'lanes-sec' }, h('div', { class: 'clip-sec' }, 'Articulation map'),
      h('div', { class: 'note' }, 'Names the part\'s notes use (the Art menu in the editor) and what each one sends: a technique, keyswitch, CC, program, length or velocity.'),
      sel, text, apply);
  }

  function takesPart(v) {
    const takes = (v.takes || []).map((x) => JSON.parse(JSON.stringify(x)));
    const comp = (v.comp_regions || []).map((r) => (Array.isArray(r) ? { from: r[0], to: r[1], take: r[2] } : Object.assign({}, r)));
    const setTakes = (next, label) => put({ takes: next.length ? next : null }, label);
    const setComp = (next, label) => put({ comp_regions: next.length ? next.sort((a, b) => a.from - b.from) : null }, label);
    const rows = takes.map((tk, i) => h('div', { class: 'lanes-row' },
      h('span', { class: 'mono' }, String(i)),
      (() => { const el = h('input', { type: 'text', value: tk.name || `Take ${i + 1}`, 'aria-label': `Take ${i} name` });
        el.addEventListener('change', () => { takes[i].name = el.value; setTakes(takes, 'rename take'); }); return el; })(),
      h('span', { class: 'sub' }, `${(tk.notes || []).length} ${t.audio ? 'clip(s)' : 'note(s)'}`),
      h('button', { class: 'clip-small', title: 'Play this take everywhere', onclick: () => {
        const ns = tk.notes || [], end = ns.reduce((e, n) => Math.max(e, +n.t + (+n.d || 1)), 1);
        setComp([{ from: 0, to: +end.toFixed(4), take: i }], `use take ${i}`);
      } }, 'Use'),
      h('button', { class: 'clip-small', 'aria-label': `Remove take ${i}`, disabled: comp.some((r) => r.take === i), title: comp.some((r) => r.take === i) ? 'The comp plays this take' : 'Remove this take',
        onclick: () => setTakes(takes.filter((_, k) => k !== i), 'remove take') }, '×')));
    const compRows = comp.map((r, i) => h('div', { class: 'lanes-row' },
      num(r.from, { step: 0.25, min: 0, 'aria-label': `Region ${i + 1} from (beats)` }, (x) => { comp[i].from = x; setComp(comp, 'comp region'); }),
      num(r.to, { step: 0.25, min: 0, 'aria-label': `Region ${i + 1} to (beats)` }, (x) => { comp[i].to = x; setComp(comp, 'comp region'); }),
      (() => { const s = h('select', { 'aria-label': `Region ${i + 1} take` }, ...takes.map((tk, k) => h('option', { value: k }, `${k}: ${tk.name || `Take ${k + 1}`}`)));
        s.value = String(r.take); s.addEventListener('change', () => { comp[i].take = +s.value; setComp(comp, 'comp take'); }); return s; })(),
      t.audio ? num(r.xfade_s ?? 0.01, { step: 0.005, min: 0, max: 0.5, 'aria-label': `Region ${i + 1} crossfade (s)` }, (x) => { comp[i].xfade_s = Math.max(0, Math.min(0.5, x)); setComp(comp, 'comp crossfade'); }) : '',
      h('button', { class: 'clip-small', 'aria-label': `Remove region ${i + 1}`, onclick: () => setComp(comp.filter((_, k) => k !== i), 'remove comp region') }, '×')));
    return h('div', { class: 'lanes-sec' }, h('div', { class: 'clip-sec' }, 'Takes'),
      h('div', { class: 'note' }, 'Every take is kept. The comp below says which take plays where; with no comp the part plays its notes as they are.'),
      takes.length ? h('div', { class: 'lanes-list' }, ...rows) : h('div', { class: 'note' }, 'No takes yet.'),
      h('button', { disabled: takes.length >= 64, onclick: () => {
        setTakes([...takes, { name: `Take ${takes.length + 1}`, notes: c.notesBeats(t).map(scoreNote) }], 'keep as a take');
      } }, 'Keep the current notes as a take'),
      h('div', { class: 'clip-sec' }, `Comp${t.audio ? ' (crossfade in seconds at each join)' : ''}`),
      comp.length ? h('div', { class: 'lanes-list' }, ...compRows) : h('div', { class: 'note' }, 'No comp: the part plays its own notes.'),
      h('button', { disabled: !takes.length, onclick: () => {
        const a = Math.max(0, Math.round(c.playheadBeat() * 4) / 4), last = comp.length ? comp[comp.length - 1].to : 0;
        const from = comp.some((r) => a >= r.from && a < r.to) ? last : a;
        setComp([...comp, { from, to: from + 4, take: 0 }], 'add comp region');
      } }, 'Add a region at the playhead'),
      comp.length ? h('button', { onclick: () => setComp([], 'clear comp') }, 'Clear the comp') : '');
  }

  function paint() {
    if (!t) return;
    const v = c.valuesOf(t);
    body.replaceChildren(t.audio ? '' : mapPart(v), takesPart(v));
  }

  return {
    async open(track) {
      t = track; paint();
      await choose(`Lanes · ${track.name}`, body, [{ label: 'Close', value: true, primary: true }]);
      t = null;
    },
    refresh() { paint(); },
  };
}
