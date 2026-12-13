// notetools.js - what the note editor's Notes menu (and the control API's notes.transform) does to a set of notes.
// Pure: each op takes copies of the notes ({t, d, p, v, ...} in beats), the indices it acts on and its parameters, and
// returns { notes, keep }: the new list (any order; the editor sorts it) and the indices in it that stay selected.
// Ops that only move or reshape notes keep a note's link to the score (idx); a note split in two keeps it on the first
// half only, so the score knows the second half is new.
//   legato    stretch each note to where the next one starts (a gap can be left)
//   reverse   play the selection backwards in time (a retrograde): the last note comes first
//   invert    mirror the pitches around the middle of their range (or a given note)
//   humanize  move starts and lengths by a small random amount (seeded: the same press gives the same result)
//   strum     notes that start together start one after another, upward or downward, like a strummed chord
//   chop      cut each note into pieces of a given length
//   glue      join notes of the same pitch that touch or overlap into one
//   swing     push the off-beat notes of a grid later (50% is straight, 66% is a triplet feel)
//   length    give every note one length
//   stretch   make the selection longer or shorter in time from its first note (2 = half speed, 0.5 = double)
//   dedupe    drop notes that repeat another note's pitch and start (the longer one stays)
// sliceAt(notes, ks, beat) cuts the notes that cross one beat: the slice tool.

const EPS = 1e-6, MIN_D = 0.01;

function rng(seed) {
  let s = (seed >>> 0) || 1;
  return () => { s ^= s << 13; s ^= s >>> 17; s ^= s << 5; return ((s >>> 0) % 1e6) / 1e6; };
}
const cp = (n) => Object.assign({}, n, n.kw ? { kw: Object.assign({}, n.kw) } : {});
const r4 = (x) => +x.toFixed(4);
const sortedIdx = (notes, ks) => [...ks].sort((a, b) => notes[a].t - notes[b].t || notes[a].p - notes[b].p);
const same = (notes, ks) => ({ notes, keep: new Set(ks) });

function legato(notes, ks, { gap = 0 }) {
  const list = sortedIdx(notes, ks);
  list.forEach((i, j) => {
    const n = notes[i], next = list.slice(j + 1).map((k) => notes[k]).find((m) => m.t > n.t + EPS);
    if (next) n.d = Math.max(MIN_D, r4(next.t - n.t - gap));
  });
  return same(notes, ks);
}
function reverse(notes, ks) {
  const list = [...ks]; if (list.length < 2) return same(notes, ks);
  const a = Math.min(...list.map((i) => notes[i].t)), e = Math.max(...list.map((i) => notes[i].t + notes[i].d));
  for (const i of list) notes[i].t = r4(a + e - (notes[i].t + notes[i].d));
  return same(notes, ks);
}
function invert(notes, ks, { around = null }) {
  const list = [...ks]; if (!list.length) return same(notes, ks);
  const lo = Math.min(...list.map((i) => notes[i].p)), hi = Math.max(...list.map((i) => notes[i].p));
  const twice = around == null ? lo + hi : 2 * around;
  for (const i of list) notes[i].p = Math.max(0, Math.min(127, Math.round(twice - notes[i].p)));
  return same(notes, ks);
}
function humanize(notes, ks, { timing = 0.02, length = 0.02, seed = 7 }) {
  const r = rng(seed);
  for (const i of sortedIdx(notes, ks)) {
    const n = notes[i];
    n.t = Math.max(0, r4(n.t + (r() * 2 - 1) * timing));
    n.d = Math.max(MIN_D, r4(n.d + (r() * 2 - 1) * length));
  }
  return same(notes, ks);
}
function strum(notes, ks, { step = 0.03, direction = 'up' }) {
  const groups = new Map();
  for (const i of ks) { const k = Math.round(notes[i].t * 1000); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(i); }
  for (const g of groups.values()) {
    if (g.length < 2) continue;
    g.sort((a, b) => (direction === 'down' ? notes[b].p - notes[a].p : notes[a].p - notes[b].p));
    g.forEach((i, j) => { const n = notes[i], end = n.t + n.d; n.t = r4(n.t + j * step); n.d = Math.max(MIN_D, r4(end - n.t)); });
  }
  return same(notes, ks);
}
function chop(notes, ks, { step = 0.25 }) {
  if (!(step > MIN_D)) throw new Error('chop needs a piece length above 0.01 beat');
  const out = [], keep = new Set();
  notes.forEach((n, i) => {
    if (!ks.has(i) || n.d <= step + EPS) { if (ks.has(i)) keep.add(out.length); out.push(n); return; }
    const count = Math.min(512, Math.ceil(n.d / step - EPS));
    for (let k = 0; k < count; k++) {
      const piece = cp(n); piece.t = r4(n.t + k * step); piece.d = r4(Math.min(step, n.t + n.d - piece.t));
      if (k) { piece.idx = null; piece.off = 0; }
      if (piece.d >= MIN_D) { keep.add(out.length); out.push(piece); }
    }
  });
  return { notes: out, keep };
}
function glue(notes, ks, { tolerance = 0.01 }) {
  const byPitch = new Map();
  for (const i of sortedIdx(notes, ks)) { const p = notes[i].p; if (!byPitch.has(p)) byPitch.set(p, []); byPitch.get(p).push(i); }
  const gone = new Set();
  for (const list of byPitch.values()) {
    let head = null;
    for (const i of list) {
      const n = notes[i];
      if (head != null && n.t <= notes[head].t + notes[head].d + tolerance) {
        const h = notes[head]; h.d = r4(Math.max(h.t + h.d, n.t + n.d) - h.t); gone.add(i);
      } else head = i;
    }
  }
  const out = [], keep = new Set();
  notes.forEach((n, i) => { if (gone.has(i)) return; if (ks.has(i)) keep.add(out.length); out.push(n); });
  return { notes: out, keep };
}
function swing(notes, ks, { amount = 60, grid = 0.5 }) {
  const shift = (Math.max(50, Math.min(80, amount)) - 50) / 50 * grid;
  for (const i of ks) {
    const n = notes[i], k = Math.round(n.t / grid);
    if (k % 2 === 1 && Math.abs(n.t - k * grid) < grid * 0.2) {
      const end = n.t + n.d; n.t = r4(k * grid + shift); n.d = Math.max(MIN_D, r4(Math.min(end, n.t + n.d) - n.t));
    }
  }
  return same(notes, ks);
}
function length(notes, ks, { beats = 1 }) {
  if (!(beats >= MIN_D)) throw new Error('length needs beats of 0.01 or more');
  for (const i of ks) notes[i].d = r4(beats);
  return same(notes, ks);
}
function stretch(notes, ks, { factor = 2 }) {
  if (!(factor > 0)) throw new Error('stretch needs a factor above 0');
  const list = [...ks]; if (!list.length) return same(notes, ks);
  const a = Math.min(...list.map((i) => notes[i].t));
  for (const i of list) { const n = notes[i]; n.t = r4(a + (n.t - a) * factor); n.d = Math.max(MIN_D, r4(n.d * factor)); }
  return same(notes, ks);
}
function dedupe(notes, ks) {
  const best = new Map();
  for (const i of ks) {
    const n = notes[i], k = `${n.p}@${Math.round(n.t * 1000)}`, o = best.get(k);
    if (o == null || notes[o].d < n.d) best.set(k, i);
  }
  const winners = new Set(best.values()), out = [], keep = new Set();
  notes.forEach((n, i) => { if (ks.has(i) && !winners.has(i)) return; if (ks.has(i)) keep.add(out.length); out.push(n); });
  return { notes: out, keep };
}

export function sliceAt(notes, ks, beat) {
  const out = [], keep = new Set();
  notes.forEach((n, i) => {
    if (ks.has(i) && n.t < beat - EPS && n.t + n.d > beat + EPS) {
      const a = cp(n), b = cp(n);
      a.d = r4(beat - n.t); b.t = r4(beat); b.d = r4(n.t + n.d - beat); b.idx = null; b.off = 0;
      keep.add(out.length); out.push(a); keep.add(out.length); out.push(b);
    } else { if (ks.has(i)) keep.add(out.length); out.push(n); }
  });
  return { notes: out, keep };
}

// [name, label, lo, hi, step, default] per parameter; a select when lo is an array of choices
export const TRANSFORMS = {
  legato: { label: 'Legato', params: [['gap', 'gap (beats)', 0, 4, 0.01, 0]], run: legato },
  reverse: { label: 'Reverse', params: [], run: reverse },
  invert: { label: 'Invert', params: [], run: invert },
  humanize: { label: 'Humanize timing', params: [['timing', '± start', 0, 0.5, 0.005, 0.02], ['length', '± length', 0, 0.5, 0.005, 0.02]], run: humanize },
  strum: { label: 'Strum', params: [['step', 'step (beats)', 0.005, 0.5, 0.005, 0.03], ['direction', 'way', ['up', 'down'], null, null, 'up']], run: strum },
  chop: { label: 'Chop', params: [['step', 'piece (beats)', 0.0625, 16, 0.0625, 0.25]], run: chop },
  glue: { label: 'Glue', params: [], run: glue },
  swing: { label: 'Swing', params: [['amount', '%', 50, 80, 1, 60], ['grid', 'grid (beats)', 0.125, 1, 0.125, 0.5]], run: swing },
  length: { label: 'Set length', params: [['beats', 'beats', 0.01, 64, 0.0625, 1]], run: length },
  stretch: { label: 'Stretch', params: [['factor', '×', 0.125, 8, 0.125, 2]], run: stretch },
  dedupe: { label: 'Remove doubles', params: [], run: dedupe },
};

// one call for the editor and the control API: copies in, copies out
export function transform(name, notes, ks, params = {}) {
  const op = TRANSFORMS[name];
  if (!op) throw new Error(`no note transform "${name}" (${Object.keys(TRANSFORMS).join(', ')})`);
  const p = Object.fromEntries(op.params.map((q) => [q[0], q[5]]));
  for (const [k, v] of Object.entries(params || {})) if (v != null) p[k] = v;
  const list = notes.map(cp), set = new Set([...(ks || list.map((_, i) => i))].filter((i) => i >= 0 && i < list.length));
  return op.run(list, set, p);
}
