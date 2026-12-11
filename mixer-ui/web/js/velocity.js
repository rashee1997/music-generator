// velocity.js - what the note editor's Velocity menu does to a set of notes. Pure: each op takes the notes (copies), the
// indices it acts on and its parameters, and changes `v` (1..127) in place. Order in time is the notes' `t` (beats).
//   set       every note to one value
//   offset    add (or take away) a number
//   scale     multiply by a percentage, around 0 (louder/softer, the shape kept)
//   ramp      from one value to another across the notes' time: a crescendo or a decrescendo; `curve` > 1 back-loads it
//   humanize  a random change of up to +- amount (seeded, so the same press gives the same result)
//   compress  pull every value toward the notes' mean by a percentage (negative: push away, an expansion)
//   limit     keep every value inside min..max
//   accent    add an amount to the notes on a bar's first beat (or every beat), take it from the rest
export const clampV = (v) => Math.max(1, Math.min(127, Math.round(v)));

function rng(seed) {
  let s = (seed >>> 0) || 1;
  return () => { s ^= s << 13; s ^= s >>> 17; s ^= s << 5; return ((s >>> 0) % 1e6) / 1e6; };
}

export const OPS = {
  set: { label: 'Set', params: [['value', 'to', 1, 127, 1, 100]],
    run: (notes, ks, { value }) => { for (const i of ks) notes[i].v = clampV(value); } },
  offset: { label: 'Add', params: [['amount', '±', -126, 126, 1, 8]],
    run: (notes, ks, { amount }) => { for (const i of ks) notes[i].v = clampV(notes[i].v + amount); } },
  scale: { label: 'Scale', params: [['percent', '%', 1, 400, 1, 110]],
    run: (notes, ks, { percent }) => { for (const i of ks) notes[i].v = clampV(notes[i].v * percent / 100); } },
  ramp: { label: 'Ramp', params: [['from', 'from', 1, 127, 1, 50], ['to', 'to', 1, 127, 1, 110], ['curve', 'curve', 0.25, 4, 0.05, 1]],
    run: (notes, ks, { from, to, curve }) => {
      const list = [...ks].sort((a, b) => notes[a].t - notes[b].t);
      if (!list.length) return;
      const t0 = notes[list[0]].t, t1 = notes[list[list.length - 1]].t, span = t1 - t0;
      list.forEach((i, j) => {
        const f = span > 1e-9 ? (notes[i].t - t0) / span : (list.length > 1 ? j / (list.length - 1) : 0);
        notes[i].v = clampV(from + (to - from) * Math.pow(f, curve || 1));
      });
    } },
  humanize: { label: 'Humanize', params: [['amount', '±', 1, 40, 1, 8]],
    run: (notes, ks, { amount, seed = 7 }) => { const r = rng(seed); for (const i of ks) notes[i].v = clampV(notes[i].v + (r() * 2 - 1) * amount); } },
  compress: { label: 'Compress', params: [['percent', '%', -100, 100, 1, 50]],
    run: (notes, ks, { percent }) => {
      const list = [...ks]; if (!list.length) return;
      const mean = list.reduce((a, i) => a + notes[i].v, 0) / list.length;
      for (const i of list) notes[i].v = clampV(mean + (notes[i].v - mean) * (1 - percent / 100));
    } },
  limit: { label: 'Limit', params: [['min', 'min', 1, 127, 1, 40], ['max', 'max', 1, 127, 1, 112]],
    run: (notes, ks, { min, max }) => { const lo = Math.min(min, max), hi = Math.max(min, max); for (const i of ks) notes[i].v = clampV(Math.max(lo, Math.min(hi, notes[i].v))); } },
  accent: { label: 'Accent', params: [['amount', '±', 1, 60, 1, 14], ['every', 'on', null, null, null, 'bar']],
    run: (notes, ks, { amount, every = 'bar' }, clock) => {
      for (const i of ks) {
        const n = notes[i], bar = clock.barAt(n.t), unit = 4 / bar.den, inBar = n.t - bar.b;
        const onBeat = Math.abs(inBar / unit - Math.round(inBar / unit)) < 0.06;
        const strong = every === 'beat' ? onBeat : inBar < 0.06 * unit;
        n.v = clampV(n.v + (strong ? amount : -amount / 2));
      }
    } },
};

// a line drawn in the velocity lane: notes between the two times take the line's value at their time
export function line(notes, ks, b0, v0, b1, v1) {
  const lo = Math.min(b0, b1), hi = Math.max(b0, b1);
  for (const i of ks) {
    const n = notes[i];
    if (n.t < lo || n.t > hi) continue;
    const f = hi - lo > 1e-9 ? (n.t - b0) / (b1 - b0) : 0;
    n.v = clampV(v0 + (v1 - v0) * f);
  }
}

export function stats(notes, ks) {
  const vs = [...ks].map((i) => notes[i].v);
  if (!vs.length) return null;
  const mean = vs.reduce((a, b) => a + b, 0) / vs.length;
  return { min: Math.min(...vs), max: Math.max(...vs), mean: Math.round(mean), n: vs.length };
}
