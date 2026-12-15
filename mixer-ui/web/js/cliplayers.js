// cliplayers.js - a recorded clip's layers as the page reads them: the same list the render applies in order
// (scripts/clip_layers.py), and the cut that splits a clip in two without moving its sound.
import { cut as warpCut } from './warpmarkers.js';
export const TYPES = ['gain', 'reverse', 'normalise', 'varispeed', 'invert', 'stretch'];
export const LABELS = { gain: 'Gain envelope', reverse: 'Reverse', normalise: 'Normalise', varispeed: 'Varispeed', invert: 'Invert polarity', stretch: 'Time-stretch & pitch' };
export const MAX_LAYERS = 16;       // the first page; more are allowed, each one more pass over the clip

// a new layer of a kind, with the values a user would start from
export function freshLayer(type) {
  if (type === 'gain') return { type, points: [[0, 0], [1, 0]] };
  if (type === 'normalise') return { type, peak_db: -1 };
  if (type === 'varispeed') return { type, semitones: 0 };
  if (type === 'stretch') return { type, ratio: 1.0, pitch_st: 0 };
  return { type };
}

// what a layer does, in a few words
export function describe(ly) {
  if (!ly) return '';
  if (ly.type === 'gain') return `${LABELS.gain} · ${(ly.points || []).length} point(s)`;
  if (ly.type === 'normalise') return `${LABELS.normalise} to ${ly.peak_db ?? -1} dB`;
  if (ly.type === 'varispeed') return `${LABELS.varispeed} ${(ly.semitones > 0 ? '+' : '') + (ly.semitones || 0)} st`;
  if (ly.type === 'stretch') return `${LABELS.stretch} ×${(ly.ratio ?? 1).toFixed(2)} ${(ly.pitch_st > 0 ? '+' : '') + (ly.pitch_st || 0)} st`;
  return LABELS[ly.type] || ly.type;
}

// the short mark a clip shows on the timeline for its layers
export function badge(layers) {
  const m = { gain: 'G', reverse: 'R', normalise: 'N', varispeed: 'V', invert: 'Ø', stretch: 'S' };
  return (layers || []).map((ly) => m[ly.type] || '?').join('');
}

// the linear gain of a gain layer at u (0..1 of the clip): straight lines in dB, flat past the ends
export function gainAt(points, u) {
  const p = (points || []).slice().sort((a, b) => a[0] - b[0]);
  if (!p.length) return 1;
  let db;
  if (u <= p[0][0]) db = p[0][1];
  else if (u >= p[p.length - 1][0]) db = p[p.length - 1][1];
  else {
    let i = 1;
    while (i < p.length && p[i][0] < u) i++;
    const [u0, d0] = p[i - 1], [u1, d1] = p[i];
    db = u1 > u0 ? d0 + (d1 - d0) * (u - u0) / (u1 - u0) : d1;
  }
  return Math.pow(10, db / 20);
}

// seconds of the file read per second of the clip
export function rate(layers) {
  const v = (layers || []).find((x) => x.type === 'varispeed');
  return v ? Math.pow(2, (+v.semitones || 0) / 12) : 1;
}

// what the render will refuse (clip_layers.problems), so the page says it before a save
export function problems(layers) {
  if (layers == null) return [];
  if (!Array.isArray(layers)) return ['layers: a list'];
  const out = [];
  if (layers.filter((x) => x && x.type === 'varispeed').length > 1) out.push('at most one varispeed layer');
  layers.forEach((ly, i) => {
    if (!ly || !TYPES.includes(ly.type)) { out.push(`layer ${i + 1}: type is one of ${TYPES.join(', ')}`); return; }
    if (ly.type === 'gain') {
      const pts = ly.points;
      if (!Array.isArray(pts) || !pts.length || pts.length > 64) out.push(`layer ${i + 1}: 1..64 points`);
      else if (pts.some((p, j) => !(p[0] >= 0 && p[0] <= 1 && p[1] >= -60 && p[1] <= 24) || (j && p[0] < pts[j - 1][0]))) out.push(`layer ${i + 1}: points are u 0..1 in order, dB -60..+24`);
    }
    if (ly.type === 'normalise' && !(ly.peak_db >= -30 && ly.peak_db <= 0)) out.push(`layer ${i + 1}: peak -30..0 dB`);
    if (ly.type === 'varispeed' && !(ly.semitones >= -24 && ly.semitones <= 24)) out.push(`layer ${i + 1}: -24..+24 semitones`);
  });
  return out;
}

// a gain envelope cut to the part [lo, hi] of the clip, as its own 0..1
function cutPoints(points, lo, hi) {
  const p = points.slice().sort((a, b) => a[0] - b[0]);
  const db = (u) => 20 * Math.log10(gainAt(p, u));
  return [[0, +db(lo).toFixed(2)], ...p.filter((x) => x[0] > lo && x[0] < hi).map((x) => [+((x[0] - lo) / (hi - lo)).toFixed(4), x[1]]), [1, +db(hi).toFixed(2)]];
}

// one clip as two, cut at a beat inside it: {t, d, off (s), kw} each; null when the cut is outside. The halves read
// the file where the whole clip did (varispeed and reverse followed), the left keeps the fade-in and the right the
// fade-out, a gain envelope is cut where it stands. sec(beat) is the tempo map. Mirrors clip_layers.split.
export function split(n, atBeat, sec) {
  if (!(atBeat > n.t && atBeat < n.t + n.d)) return null;
  const kw = Object.assign({}, n.kw || {}), layers = kw.layers || [];
  if (kw.warp) return splitWarped(n, kw, layers, atBeat, sec);
  const r = rate(layers), rev = layers.some((x) => x.type === 'reverse');
  const s0 = sec(n.t), whole = sec(n.t + n.d) - s0, left = sec(atBeat) - s0, a = whole > 0 ? left / whole : 0.5, off = n.off || 0;
  const half = (t, d, offset, lo, hi, keep) => {
    const k = {};
    for (const [key, v] of Object.entries(kw)) if (!['fade_in', 'fade_out', 'layers'].includes(key)) k[key] = v;
    for (const f of keep) if (kw[f]) k[f] = +Math.min(kw[f], d / 2).toFixed(4);
    if (!k.fade_in && !k.fade_out) delete k.fade_shape;
    if (layers.length) k.layers = layers.map((ly) => (ly.type === 'gain' ? Object.assign({}, ly, { points: cutPoints(ly.points, lo, hi) }) : Object.assign({}, ly)));
    return Object.assign({}, n, { t: +t.toFixed(4), d: +d.toFixed(4), off: +Math.max(0, offset).toFixed(4), kw: Object.keys(k).length ? k : null });
  };
  const [lo, hi] = rev ? [off + (whole - left) * r, off] : [off, off + left * r];
  const L = half(n.t, atBeat - n.t, lo, 0, a, ['fade_in']);
  const R = half(atBeat, n.t + n.d - atBeat, hi, a, 1, ['fade_out']);
  R.idx = null;                             // the right half is a new clip in the score; the left keeps the original's place
  return [L, R];
}

// split() of a clip with warp markers: each half keeps the markers on its side, the right half reads the file from where
// the warp has reached at the cut. A reversed warped clip is not cut (null). Mirrors clip_layers._split_warped.
function splitWarped(n, kw, layers, atBeat, sec) {
  if (layers.some((x) => x.type === 'reverse')) return null;
  const rel = atBeat - n.t, s0 = sec(n.t), whole = sec(n.t + n.d) - s0, a = whole > 0 ? (sec(atBeat) - s0) / whole : 0.5;
  const w = warpCut(kw.warp, rel, (b) => sec(n.t + b) - s0), off = n.off || 0;
  const half = (t, d, offset, lo, hi, keep, ww) => {
    const k = {};
    for (const [key, v] of Object.entries(kw)) if (!['fade_in', 'fade_out', 'layers', 'warp'].includes(key)) k[key] = v;
    for (const f of keep) if (kw[f]) k[f] = +Math.min(kw[f], d / 2).toFixed(4);
    if (!k.fade_in && !k.fade_out) delete k.fade_shape;
    if (ww) k.warp = ww;
    if (layers.length) k.layers = layers.map((ly) => (ly.type === 'gain' ? Object.assign({}, ly, { points: cutPoints(ly.points, lo, hi) }) : Object.assign({}, ly)));
    return Object.assign({}, n, { t: +t.toFixed(4), d: +d.toFixed(4), off: +Math.max(0, offset).toFixed(4), kw: Object.keys(k).length ? k : null });
  };
  const L = half(n.t, rel, off, 0, a, ['fade_in'], w.left);
  const R = half(atBeat, n.t + n.d - atBeat, off + w.fCut, a, 1, ['fade_out'], w.right);
  R.idx = null;
  return [L, R];
}
