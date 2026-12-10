// beats.js - beats <-> seconds, bars and snap, from the session's `beatmap` ([[beat, s]] every 1/4 beat, the engine's
// own tempo map) and `grid.bars`. A score holds notes in beats (quarter notes); the page draws and plays in seconds.

export function createClock(S) {
  const bm = (S && S.beatmap) || [[0, 0], [1, 60 / ((S && S.bpm) || 120)]];
  const B = bm.map((x) => x[0]), T = bm.map((x) => x[1]);
  const last = bm.length - 1, kEnd = (T[last] - T[last - 1]) / (B[last] - B[last - 1] || 1);
  const find = (arr, x) => { let lo = 0, hi = arr.length - 1; while (hi - lo > 1) { const m = (lo + hi) >> 1; if (arr[m] <= x) lo = m; else hi = m; } return lo; };
  function sec(b) {
    if (b <= 0) return b * (T[1] - T[0]) / (B[1] - B[0]);
    if (b >= B[last]) return T[last] + (b - B[last]) * kEnd;
    const i = find(B, b); return T[i] + (b - B[i]) * (T[i + 1] - T[i]) / (B[i + 1] - B[i]);
  }
  function beat(s) {
    if (s <= 0) return s * (B[1] - B[0]) / (T[1] - T[0]);
    if (s >= T[last]) return B[last] + (s - T[last]) / kEnd;
    const i = find(T, s); return B[i] + (s - T[i]) * (B[i + 1] - B[i]) / (T[i + 1] - T[i]);
  }
  // bars in beats: [{n, b, num, den, len}] (len in quarter-note beats)
  const bars = ((S && S.grid && S.grid.bars) || []).map((x) => ({ n: x.n, b: Math.round(beat(x.t) * 1000) / 1000, num: x.num, den: x.den }));
  bars.forEach((x, i) => { x.len = i + 1 < bars.length ? bars[i + 1].b - x.b : x.num * 4 / x.den; });
  function barAt(b) {
    if (!bars.length) { const bpb = 4; return { n: Math.floor(b / bpb) + 1, b: Math.floor(b / bpb) * bpb, num: 4, den: 4, len: bpb }; }
    if (b < bars[0].b) return bars[0];
    let lo = 0, hi = bars.length - 1;
    while (hi - lo > 1) { const m = (lo + hi) >> 1; if (bars[m].b <= b) lo = m; else hi = m; }
    const x = bars[hi].b <= b ? bars[hi] : bars[lo];
    if (b >= x.b + x.len && x === bars[bars.length - 1]) {      // past the last bar: keep counting in its meter
      const k = Math.floor((b - x.b) / x.len);
      return Object.assign({}, x, { n: x.n + k, b: x.b + k * x.len });
    }
    return x;
  }
  // "bar.beat.sixteenth" in the bar's own denominator (a 7/8 bar counts eighths)
  function label(b) {
    const x = barAt(b), unit = 4 / x.den, inBar = b - x.b, bt = Math.floor(inBar / unit + 1e-6);
    const six = Math.floor((inBar - bt * unit) / 0.25 + 1e-6);
    return `${x.n}.${bt + 1}.${six + 1}`;
  }
  return { sec, beat, bars, barAt, label };
}

export const SNAPS = [
  ['bar', 'Bar'], [1, '1/4'], [0.5, '1/8'], [0.25, '1/16'], [0.125, '1/32'], [1 / 3, '1/8 T'], [1 / 6, '1/16 T'], [0, 'Off'],
];

// snap a beat to the grid `step` (beats) or to the bar; step 0 leaves it
export function snapBeat(clock, b, step) {
  if (!step) return b;
  if (step === 'bar') { const x = clock.barAt(b); return b - x.b < x.len / 2 ? x.b : x.b + x.len; }
  return Math.round(b / step) * step;
}
export const stepOf = (clock, b, step) => (step === 'bar' ? clock.barAt(b).len : step || 0.25);

export const NOTE_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
export const pitchName = (p) => `${NOTE_NAMES[p % 12]}${Math.floor(p / 12) - 1}`;
