// fixkit.js - one-press fixes for the common refusals of a designer's engine check, in plain words, for someone who
// does not know which key goes where. Each fix changes a copy of the preset; the designer then checks it again, so a
// fix never skips the engine. A message no pattern here knows gets no button (its own text still says what is wrong).
import { h } from './strip.js';

const clone = (x) => JSON.parse(JSON.stringify(x));
const PLURAL = { voice: 'voices', layer: 'layers', register: 'registers', resonator: 'resonators', effect: 'fx', item: 'items', call: 'calls' };

// "voice 0 \"core\".excite", "voices[1].resonators[0]", "layers.2", "preset" -> the object it names inside P, or null
function resolve(P, where) {
  let o = P;
  const w = String(where || '').replace(/"[^"]*"/g, '').trim();
  if (!w || /^(preset|top|the preset)$/i.test(w)) return P;
  for (const seg of w.split('.')) {
    const m = /^\s*([a-z_]+)\s*(?:\[(\d+)\]|\s(\d+))?\s*$/i.exec(seg);
    if (!m) return null;
    let k = m[1];
    if (o && !(k in o) && PLURAL[k] && PLURAL[k] in o) k = PLURAL[k];
    if (/^\d+$/.test(k) && Array.isArray(o)) { o = o[Number(k)]; continue; }
    if (!o || typeof o !== 'object' || !(k in o)) return null;
    o = o[k];
    const i = m[2] ?? m[3];
    if (i != null) { if (!Array.isArray(o)) return null; o = o[Number(i)]; }
  }
  return o && typeof o === 'object' ? o : null;
}
// every object in P that holds key k (for a message that names no place)
function holders(P, k, out = []) {
  if (P && typeof P === 'object') {
    if (!Array.isArray(P) && k in P) out.push(P);
    for (const v of Object.values(P)) holders(v, k, out);
  }
  return out;
}
function near(k, known) {
  const d = (a, b) => {
    const m = Array.from({ length: b.length + 1 }, (_, i) => [i]);
    for (let j = 1; j <= a.length; j++) m[0][j] = j;
    for (let i = 1; i <= b.length; i++) for (let j = 1; j <= a.length; j++) m[i][j] = Math.min(m[i - 1][j] + 1, m[i][j - 1] + 1, m[i - 1][j - 1] + (b[i - 1] === a[j - 1] ? 0 : 1));
    return m[b.length][a.length];
  };
  let best = null;
  for (const c of known) { const s = d(k, c); if (s <= 2 && (!best || s < best[1])) best = [c, s]; }
  return best && best[0];
}
const slug = (s) => String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^[^a-z]+/, '').replace(/_+$/, '').slice(0, 40);

/** [{label, apply(copy)}] for one problem text. `extra` may hold {fill} (the server's suggested values). */
export function fixesFor(problem, P, extra = {}) {
  const t = String(problem), out = [];
  let m;
  if ((m = /^(.*?):?\s*unknown key "([^"]+)"(?: \(known: ([^)]*)\))?/.exec(t))) {
    const where = m[1].replace(/:$/, ''), k = m[2], known = (m[3] || '').split(',').map((s) => s.trim()).filter(Boolean);
    const target = () => { const o = resolve(P, where); return o && k in o ? [o] : holders(P, k).slice(0, 1); };
    if (target().length) {
      const to = near(k, known);
      if (to && !(to in target()[0])) out.push({ label: `Rename "${k}" to "${to}" (the name the engine knows)`, apply: (c) => { const o = resolve(c, where) || holders(c, k)[0]; if (o && !(to in o)) { o[to] = o[k]; } if (o) delete o[k]; } });
      out.push({ label: `Remove "${k}" (the engine does not read it here)`, apply: (c) => { const o = resolve(c, where); if (o && k in o) delete o[k]; else { const x = holders(c, k)[0]; if (x) delete x[k]; } } });
    }
  }
  if ((m = /(?:^|\b)([\w.[\]]+)\s*[=:]\s*(-?[\d.]+(?:e-?\d+)?)\s+(?:is\s+)?outside\s+\[?(-?[\d.]+)(?:\.\.|,\s*|\s+to\s+)(-?[\d.]+)\]?/i.exec(t))) {
    const path = m[1], v = Number(m[2]), lo = Number(m[3]), hi = Number(m[4]);
    const parts = path.split('.'), key = parts.pop(), o = parts.length ? resolve(P, parts.join('.')) : P;
    if (o && typeof o[key] === 'number') {
      const c0 = Math.min(hi, Math.max(lo, v));
      out.push({ label: `Set ${key} to ${c0}, the nearest value the engine allows (${lo} to ${hi})`, apply: (c) => { const x = parts.length ? resolve(c, parts.join('.')) : c; if (x) x[key] = c0; } });
    }
  }
  if (/^name:|missing "name"|a name\b.*lowercase/i.test(t)) {
    const n = (extra.fill && extra.fill.name) || slug(P.summary ? String(P.summary).split(':')[0] : P.character || P.name) || 'my_preset';
    if (/^[a-z][a-z0-9_]{1,39}$/.test(n)) out.push({ label: `Name it "${n}"`, apply: (c) => { c.name = n; } });
  }
  if (/^character:|missing "character"/i.test(t) && !(extra.fill && extra.fill.character)) {
    const src = String(P.summary || P.description || P.notes || '').split(':').pop().trim().split('. ')[0];
    if (src.length >= 20) out.push({ label: 'Use the summary as the character sentence', apply: (c) => { c.character = src.endsWith('.') ? src : `${src}.`; } });
  }
  if (/^sources:/i.test(t) && extra.from) out.push({ label: `Cite the shipped preset it started from (${extra.from})`, apply: (c) => { c.sources = [`Started from the shipped music-generator preset ${extra.from}; changed by ear in the designer`]; } });
  if (/^sources:/i.test(t)) out.push({ label: 'Mark it as an original design (sources: your own design)', apply: (c) => { c.sources = ['Original design made in the designer; values are starting values, not measurements']; } });
  return out;
}

/** The buttons for one problem, or null. get() -> the preset, set(copy) after a fix (the designer redraws and rechecks). */
export function fixRow(problem, get, set, extra) {
  const P = get();
  if (!P) return null;
  const F = fixesFor(problem, P, extra);
  if (!F.length) return null;
  return h('div', { class: 'ds-fixes' }, h('span', { class: 'sub' }, 'Fix: '),
    ...F.map((f) => h('button', { class: 'ds-x', title: 'Changes the preset; the engine checks it again', onclick: () => { const c = clone(get()); f.apply(c); set(c); } }, f.label)));
}
