// naming.js - a design is saved under a name that says what it is, never my_sfx, a_mine copy or a blank.
//   suggestName(P, kind, taken)   a name drawn from the design itself: its character / description / summary words, then
//                                 what it is made of (an effect's layer sources, an ambience's layers, a voice's style,
//                                 a room's shape and surface), made unique against `taken`
//   isGeneric(name)               my_*, new_*, untitled, blank, *_mine, *_copy, *_room2 ...: a placeholder, not a name
//   ensureName(name, P, kind, taken)   the name to save under: unchanged when it is a real one, else the person is asked,
//                                 with the suggestion filled in (null when they cancel)
import { h } from './strip.js';
import { choose } from './ui.js';

const STOP = new Set(['a', 'an', 'the', 'of', 'and', 'or', 'in', 'on', 'at', 'to', 'for', 'with', 'from', 'by', 'into', 'its',
  'it', 'is', 'that', 'this', 'as', 'be', 'are', 'one', 'two', 'very', 'like', 'sound', 'sounds', 'preset', 'effect', 'layer',
  'layers', 'my', 'new', 'some', 'than', 'then', 'which', 'who', 'what', 'over', 'under', 'up', 'down', 'out', 'so', 'not']);
const GENERIC = /^(my|new|untitled|blank|copy|test|preset|design|instrument|voice|room|ambience|sfx|effect|layer|layers)(_\d+|_[a-z]+(_\d+)?)?$|_(mine|copy|new|room|clone)\d*$/;

export const slug = (s, max = 36) => String(s || '').toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, max).replace(/_+$/, '');
export const isGeneric = (name) => !name || GENERIC.test(String(name)) || /^my_/.test(String(name));

function words(text, n = 3) {
  return String(text || '').toLowerCase().split(/[^a-z0-9]+/).filter((w) => w.length > 2 && !STOP.has(w) && !/^\d+$/.test(w)).slice(0, n);
}

function madeOf(P, kind) {
  if (!P || typeof P !== 'object') return [];
  if (kind === 'sfx') {
    if (Array.isArray(P.layers)) {
      const src = (L) => { const s = L.source || (L.alternatives || [])[0] || {}; return s.generator || s.preset || Object.keys(s)[0] || L.name; };
      return [...new Set(P.layers.filter((L) => !L.mute).map(src))].slice(0, 2).concat(['layered']);
    }
    if (P.generator) return [P.generator];
    if (P.trailer) return ['trailer', P.trailer.category];
    if (P.scene) { const o = Object.values(P.scene.objects || {})[0] || {}; const ev = (P.scene.timeline || [])[0] || {}; return [o.material, ev.interaction]; }
    if (P.model) { const v = (P.model.voices || [])[0] || {}; return [v.name, (v.resonator || {}).law]; }
    if (P.recorded) return ['recorded', ...(P.recorded.files || []).slice(0, 1).map((f) => String(f).split('/').pop().replace(/\.[a-z0-9]+$/i, ''))];
    return [];
  }
  if (kind === 'ambience' || kind === 'environment') {
    const L = P.layers || P.scene_layers || P.sources || [];
    return L.slice(0, 2).map((x) => x.name || x.primitive || x.type).concat(P.schema ? ['biome'] : []);
  }
  if (kind === 'vocal') return [P.style, P.expression, P.role].filter(Boolean).concat(['voice']);
  if (kind === 'room' || kind === 'space') {
    const g = P.geometry || {}, r = P.room || {};
    return [g.shape || r.shape, (g.materials && Object.values(g.materials)[0]) || r.material, r.rt60 ? `rt${String(r.rt60).replace('.', 'p')}` : ''].filter(Boolean);
  }
  return [P.family, P.kind, P.instrument].filter(Boolean);
}

export function suggestName(P, kind, taken = []) {
  const own = words(P && (P.character || P.description || P.summary || P.note || P.title), 3);
  const parts = own.length >= 2 ? own : [...own, ...madeOf(P, kind).map((w) => slug(w, 14))].filter(Boolean);
  let base = slug(parts.join('_')) || slug(kind) || 'design';
  if (isGeneric(base)) base = `${base}_${slug(madeOf(P, kind)[0] || 'piece', 12)}`;
  const set = new Set(taken);
  let nm = base, i = 2;
  while (set.has(nm)) nm = `${base}_${i++}`;
  return nm;
}

// a name for one element inside a design (a layer, a source, a singer): asked, with a suggestion, made unique
export async function askName(title, hint, suggestion, taken = []) {
  const set = new Set(taken);
  let sug = slug(suggestion) || 'element', i = 2;
  while (set.has(sug)) sug = `${slug(suggestion)}_${i++}`;
  const inp = h('input', { value: sug, spellcheck: 'false', style: 'width:100%' });
  inp.addEventListener('keydown', (e) => e.stopPropagation());
  setTimeout(() => { inp.focus(); inp.select(); }, 30);
  const ok = await choose(title, h('div', {}, h('p', {}, hint), inp), [{ label: 'Cancel', value: false }, { label: 'Add', value: true, primary: true }]);
  if (!ok) return null;
  let v = slug(inp.value) || sug, j = 2;
  const base = v; while (set.has(v)) v = `${base}_${j++}`;
  return v;
}

export async function ensureName(name, P, kind, taken = []) {
  if (!isGeneric(name)) return name;
  const sug = suggestName(P, kind, taken);
  const inp = h('input', { value: sug, spellcheck: 'false', style: 'width:100%' });
  inp.addEventListener('keydown', (e) => e.stopPropagation());
  setTimeout(() => { inp.focus(); inp.select(); }, 30);
  const ok = await choose('Name this preset', h('div', {},
    h('p', {}, `"${name || '(no name)'}" is a placeholder. Save it under a name that says what it is (lower case, letters, digits and _):`), inp),
  [{ label: 'Cancel', value: false }, { label: 'Save', value: true, primary: true }]);
  if (!ok) return null;
  const v = slug(inp.value) || sug;
  return v;
}
