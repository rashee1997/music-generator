// Track automation as the score holds it (scripts/automation.py): {track: {param: [[beat, value, shape?], ...]}}.
// The page draws and plays it in seconds through the session's clock; the render reads the same lanes, so a curve
// heard here is the curve the render plays. Shapes belong to the segment that leaves a point.

export const SHAPES = ['linear', 'exp', 'log', 's', 'step'];
export const SHAPE_LABEL = { linear: 'Linear', exp: 'Swell (slow start)', log: 'Fast start', s: 'Ease (S)', step: 'Step (hold)' };
// [low, high, neutral, unit] of each lane the page draws. The render takes any setting of scripts/params.py
// (fx.<i>.<value>, send.<bus>, mute, bus:<name> and master owners, inst.* on synth parts); the page plays level, pan
// and send, and draws any other lane by the range rangeOf() gives it.
export const RANGES = { gain_db: [-24, 12, 0, 'dB'], pan: [-1, 1, 0, ''], send: [0, 2, 1, '×'], mute: [0, 1, 0, ''] };
export const PLAYED = ['gain_db', 'pan', 'send'];
const SEND_RANGE = [-60, 12, 0, 'dB'];

// [low, high, neutral, unit] of any lane: `chain` is the owner's fx chain, `lib` the effect library (st.lib)
export function rangeOf(param, chain, lib) {
  if (RANGES[param]) return RANGES[param];
  if (/^send\./.test(param)) return SEND_RANGE;
  const m = /^fx\.(\d+)\.([A-Za-z_]\w*)$/.exec(param);
  if (m && chain && chain[+m[1]] && lib && lib.effects) {
    const step = chain[+m[1]], meta = ((lib.effects[step.type] || {}).params || {})[m[2]];
    if (meta && meta.min != null && meta.max != null) {
      const cur = step[m[2]] ?? meta.default;
      return [+meta.min, +meta.max, Number.isFinite(+cur) ? +cur : +meta.min, meta.unit || ''];
    }
  }
  return null;
}
const EXP_K = 3;

export function shape(u, kind) {
  const x = Math.max(0, Math.min(1, u));
  if (kind === 'exp') return Math.expm1(EXP_K * x) / Math.expm1(EXP_K);
  if (kind === 'log') return 1 - Math.expm1(EXP_K * (1 - x)) / Math.expm1(EXP_K);
  if (kind === 's') return 0.5 - 0.5 * Math.cos(Math.PI * x);
  if (kind === 'step') return x >= 1 ? 1 : 0;
  return x;
}

// the value of a lane [[t, value, shape?], ...] (sorted, any time unit) at t
export function valueAt(pts, t) {
  if (!pts || !pts.length) return null;
  if (t <= pts[0][0]) return pts[0][1];
  const last = pts[pts.length - 1];
  if (t >= last[0]) return last[1];
  // the segment holding t, by halving: a lane with modifiers folded in has a point every 20 ms
  let lo = 0, hi = pts.length - 1;
  while (hi - lo > 1) { const m = (lo + hi) >> 1; if (pts[m][0] <= t) lo = m; else hi = m; }
  const a = pts[lo], b = pts[hi];
  return a[1] + (b[1] - a[1]) * shape((t - a[0]) / Math.max(1e-12, b[0] - a[0]), a[2] || 'linear');
}

// a lane sampled at `hz` from `from` seconds for `dur` seconds (for AudioParam value curves)
export function sampled(ptsSec, from, dur, hz, map = (v) => v) {
  const n = Math.max(2, Math.ceil(dur * hz)), out = new Float32Array(n);
  for (let j = 0; j < n; j++) { const v = map(valueAt(ptsSec, from + j / hz)); out[j] = Number.isFinite(v) ? v : 0; }
  return out;
}

export const toSec = (pts, clock) => (pts || []).map((p) => [clock.sec(p[0]), p[1], p[2] || 'linear']);
export const toBeats = (pts, clock) => (pts || []).map((p) => [+clock.beat(p[0]).toFixed(4), +(+p[1]).toFixed(4), p[2] || 'linear']);

export const panGains = (pan) => {
  const th = (Math.max(-1, Math.min(1, pan)) + 1) * Math.PI / 4;
  return [Math.cos(th) * Math.SQRT2, Math.sin(th) * Math.SQRT2];
};

export function nextShape(kind) { return SHAPES[(SHAPES.indexOf(kind || 'linear') + 1) % SHAPES.length]; }

export function label(param, v) {
  if (param === 'gain_db') return `${v >= 0 ? '+' : ''}${v.toFixed(1)} dB`;
  if (param === 'pan') return Math.abs(v) < 0.005 ? 'C' : `${v < 0 ? 'L' : 'R'}${Math.round(Math.abs(v) * 100)}`;
  if (param === 'send') return `${v.toFixed(2)}×`;
  return `${v}`;
}
