// modifiers.js - track modifiers and mix macros as the score holds them (scripts/modifiers.py has the rules and the
// render's side; the two give the same curve, and test_mixer_modifiers.py holds them together).
//
// A modifier is a signal (an LFO, steps, seeded random, breakpoints, the level of a part, the part's own notes) that
// adds `w * depth * amount` to a part's level, pan or send, on top of its automation lane. A macro adds `value * amount`
// to each of its targets. The page folds both into the lanes it plays (app.js lanesSec), so the preview hears them.

import { shape as laneShape, valueAt as laneAt } from './automation.js';

export const TYPES = ['lfo', 'step', 'random', 'breakpoint', 'follower', 'tracker'];
export const TYPE_LABEL = { lfo: 'LFO', step: 'Step', random: 'Random', breakpoint: 'Breakpoint', follower: 'Envelope follower', tracker: 'Note tracker' };
export const TYPE_HELP = {
  lfo: 'A repeating wave locked to the beat (or to each note, or free in Hz)',
  step: 'A row of 2 to 64 values played one per step, looping',
  random: 'A new value every step, the same every render for the same seed',
  breakpoint: 'A shape you draw over one cycle, looping',
  follower: 'Follows the level of a part: duck a pad under the kick, open a send when a line gets loud',
  tracker: 'Follows the part\'s own notes: higher notes or harder hits move the setting',
};
export const WAVES = ['sine', 'triangle', 'saw', 'ramp', 'square'];
export const SYNCS = ['transport', 'note', 'free'];
export const RATES = ['4', '2', '1', '1/2', '1/2d', '1/4', '1/4d', '1/4t', '1/8', '1/8d', '1/8t', '1/16', '1/16t', '1/32'];
export const TARGET_RE = /^(mute|send\.[^.\s]+|fx\.\d+\.(params\.)?[A-Za-z_][\w]*)$/;
export const TARGETS = { gain_db: [-60, 12, 0, 'dB', 'Level'], pan: [-1, 1, 0, '', 'Pan'], send: [0, 2, 1, '×', 'Room send'] };
export const MAX_MODS = 8;          // the first row; more are allowed (scripts/render_budget.py counts them)
export const HOP_S = 0.02;

// a repeatable 0..1 for step i of a seed (murmur3's finaliser, as modifiers.py)
export function hash01(seed, i) {
  let h = (Math.imul(seed | 0, 0x9E3779B1) ^ Math.imul(i | 0, 0x85EBCA77)) >>> 0;
  h ^= h >>> 16; h = Math.imul(h, 0x85EBCA6B) >>> 0;
  h ^= h >>> 13; h = Math.imul(h, 0xC2B2AE35) >>> 0;
  h ^= h >>> 16;
  return (h >>> 0) / 4294967296;
}

// "1/4" -> 1 beat, "1/8d" -> 0.75, "1/8t" -> 1/3, "2" -> 8, a number -> that many beats
export function rateBeats(rate) {
  if (typeof rate === 'number') return rate;
  let s = String(rate || '1/4').trim().toLowerCase(), k = 1;
  if (s.endsWith('d')) { k = 1.5; s = s.slice(0, -1); } else if (s.endsWith('t')) { k = 2 / 3; s = s.slice(0, -1); }
  const [a, b] = s.includes('/') ? s.split('/') : [s, '1'];
  const v = 4 * (+a) / (+b) * k;
  if (!Number.isFinite(v) || v < 1 / 64 || v > 256) throw new Error(`rate "${rate}": a note length such as 1/4, 1/8d, 1/16t or 1`);
  return v;
}

export function rateLabel(m) {
  if (m.sync === 'free') return `${m.rate_hz ?? 1} Hz`;
  const r = String(m.rate ?? '1/4');
  return r.replace(/d$/, ' dotted').replace(/t$/, ' triplet');
}

// a modifier with its defaults filled in (the same defaults as modifiers.clean)
export function withDefaults(m) {
  const x = Object.assign({}, m);
  x.sync = x.sync || 'transport';
  if (x.sync === 'free') x.rate_hz = x.rate_hz ?? 1; else x.rate = x.rate ?? '1/4';
  x.depth = x.depth ?? 1; x.phase = x.phase ?? 0; x.seed = x.seed ?? 1;
  x.bipolar = x.bipolar ?? !(x.type === 'follower' || (x.type === 'tracker' && x.mode === 'velocity'));
  if (x.type === 'lfo') x.wave = x.wave || 'sine';
  if (x.type === 'step') x.steps = (x.steps && x.steps.length >= 2) ? x.steps : [1, -1, 0.5, -0.5];
  if (x.type === 'random') x.smooth = !!x.smooth;
  if (x.type === 'breakpoint') x.points = (x.points && x.points.length) ? x.points.slice().sort((a, b) => a[0] - b[0]) : [[0, -1], [0.5, 1]];
  if (x.type === 'follower') { x.attack_ms = x.attack_ms ?? 10; x.release_ms = x.release_ms ?? 200; x.gain_db = x.gain_db ?? 0; }
  if (x.type === 'tracker') { x.mode = x.mode || 'pitch'; x.low = x.low ?? 36; x.high = x.high ?? 96; }
  // any registry setting can be a target (scripts/params.py): mute, send.<bus>, fx.<i>.<value>; the preview plays the three below
  x.targets = (x.targets || []).filter((t) => t && (TARGETS[t.param] || TARGET_RE.test(String(t.param))));
  return x;
}

// a fresh modifier of a type, with a target that shows it working
export function fresh(type, id) {
  const base = { id, type, sync: 'transport', rate: type === 'step' || type === 'random' ? '1/8' : '1/4', depth: 1 };
  if (type === 'step') base.steps = [1, 0, 0.6, 0, 1, 0, 0.3, 0];
  if (type === 'step') base.bipolar = false;
  if (type === 'breakpoint') { base.points = [[0, -1], [0.25, 1], [1, -1]]; base.rate = '1'; }
  if (type === 'random') base.seed = Math.floor(Math.random() * 1e6);
  if (type === 'follower') Object.assign(base, { attack_ms: 5, release_ms: 180, bipolar: false });
  if (type === 'tracker') base.mode = 'pitch';
  base.targets = [{ param: type === 'tracker' || type === 'random' ? 'pan' : 'gain_db', amount: type === 'follower' ? -8 : type === 'step' ? -12 : type === 'tracker' || type === 'random' ? 0.4 : -4 }];
  return base;
}

function wave(kind, ph) {
  const fr = ph - Math.floor(ph);
  if (kind === 'triangle') return 1 - 4 * Math.abs(fr - 0.5);
  if (kind === 'saw') return 2 * fr - 1;
  if (kind === 'ramp') return 1 - 2 * fr;
  if (kind === 'square') return fr < 0.5 ? 1 : -1;
  return Math.sin(2 * Math.PI * ph);
}

// a sorted array's last index with a[i] <= x, -1 before the first
function lastAtOrBefore(a, x) {
  let lo = 0, hi = a.length - 1, r = -1;
  while (lo <= hi) { const m = (lo + hi) >> 1; if (a[m] <= x) { r = m; lo = m + 1; } else hi = m - 1; }
  return r;
}

// w(t) of one modifier (withDefaults) at piece seconds `t` (beat `b`), with its polarity and depth.
// ctx: { starts: sorted note-start beats, notes: [[beat, pitch, velocity 0..1]] sorted, env(t) -> 0..1 | null }
export function signal(m, t, b, ctx = {}) {
  let cyc;
  if (m.sync === 'free') cyc = t * m.rate_hz;
  else {
    let x = b;
    if (m.sync === 'note' && ctx.starts && ctx.starts.length) { const j = lastAtOrBefore(ctx.starts, b); if (j >= 0) x = b - ctx.starts[j]; }
    cyc = x / rateBeats(m.rate);
  }
  cyc += m.phase;
  let w, uni = false;
  if (m.type === 'lfo') w = wave(m.wave, cyc);
  else if (m.type === 'step') { const n = m.steps.length; w = m.steps[((Math.floor(cyc) % n) + n) % n]; }
  else if (m.type === 'random') {
    const k = Math.floor(cyc), v0 = hash01(m.seed, k) * 2 - 1;
    w = m.smooth ? v0 + (hash01(m.seed, k + 1) * 2 - 1 - v0) * laneShape(cyc - k, 's') : v0;
  } else if (m.type === 'breakpoint') {
    const u = cyc - Math.floor(cyc), P = m.points, xs = [P[P.length - 1][0] - 1, ...P.map((p) => p[0]), P[0][0] + 1], ys = [P[P.length - 1][1], ...P.map((p) => p[1]), P[0][1]];
    let i = 0; while (i < xs.length - 2 && xs[i + 1] < u) i++;
    const a = xs[i], c = xs[i + 1]; w = c > a ? ys[i] + (ys[i + 1] - ys[i]) * (u - a) / (c - a) : ys[i + 1];
  } else if (m.type === 'follower') { uni = true; w = ctx.env ? ctx.env(t) : 0; }
  else {
    const N = ctx.notes || [];
    const j = lastAtOrBefore(ctx.starts && ctx.starts.length === N.length ? ctx.starts : N.map((n) => n[0]), b);
    if (m.mode === 'velocity') { uni = true; w = j >= 0 ? N[j][2] : 0; }
    else w = j >= 0 ? Math.max(0, Math.min(1, (N[j][1] - m.low) / (m.high - m.low))) * 2 - 1 : 0;
  }
  if (uni && m.bipolar) w = 2 * w - 1; else if (!uni && !m.bipolar) w = 0.5 * (w + 1);
  return w * m.depth;
}

// the level of an AudioBuffer as a 0..1 envelope (200 a second), with the follower's attack, release and gain:
// the same blocks and time constants as modifiers.follower_envelope
export function followerEnvelope(buf, attackMs, releaseMs, gainDb = 0, rate = 200) {
  const sr = buf.sampleRate, hop = Math.max(1, Math.round(sr / rate)), n = Math.floor(buf.length / hop);
  const ch = []; for (let c = 0; c < buf.numberOfChannels; c++) ch.push(buf.getChannelData(c));
  const g = Math.pow(10, gainDb / 20), dt = hop / sr;
  const ka = 1 - Math.exp(-dt / Math.max(1e-4, attackMs / 1000)), kr = 1 - Math.exp(-dt / Math.max(1e-3, releaseMs / 1000));
  const env = new Float32Array(Math.max(1, n));
  let e = 0;
  for (let i = 0; i < n; i++) {
    let pk = 0;
    for (const d of ch) for (let j = i * hop, J = j + hop; j < J; j++) { const v = Math.abs(d[j]); if (v > pk) pk = v; }
    const v = Math.min(1, pk * g);
    e += (v - e) * (v > e ? ka : kr); env[i] = e;
  }
  return (t) => { const x = t / dt; if (x < 0) return env[0] || 0; const i = Math.floor(x); if (i >= n - 1) return i >= n ? 0 : env[n - 1]; return env[i] + (env[i + 1] - env[i]) * (x - i); };
}

// The lanes of one part ({param: [[s, v, shape], ...]}) with its modifiers and the macros that reach it added.
// o: { name, lanes, mods, macros, statics {param: value}, duration, beatOf(s), notes [[beat, pitch, vel]], env(mod) -> fn | null,
//      offsets {param: value} | null }
export function effectiveLanes(o) {
  const mods = (o.mods || []).filter((m) => !problem(m)).map(withDefaults);   // one the render would refuse plays as if it were not there
  const offs = {};
  for (const mc of o.macros || []) for (const t of mc.targets || []) if (t.track === o.name && TARGETS[t.param]) offs[t.param] = (offs[t.param] || 0) + (+mc.value || 0) * (+t.amount || 0);
  for (const [p, v] of Object.entries(o.offsets || {})) if (TARGETS[p] && v) offs[p] = (offs[p] || 0) + v;   // a fixed offset (routing.js: VCAs and groups)
  if (!mods.length && !Object.keys(offs).length) return o.lanes;
  const out = Object.assign({}, o.lanes), dur = Math.max(1, o.duration || 0), n = Math.floor(dur / HOP_S) + 1;
  const notes = (o.notes || []).slice().sort((a, b) => a[0] - b[0]), starts = notes.map((x) => x[0]);
  const params = new Set([...Object.keys(offs), ...mods.flatMap((m) => m.targets.map((t) => t.param))].filter((p) => TARGETS[p]));
  const ts = new Float64Array(n), bs = new Float64Array(n);
  for (let k = 0; k < n; k++) { ts[k] = +(k * HOP_S).toFixed(4); bs[k] = o.beatOf(ts[k]); }
  const add = {};
  for (const m of mods) {
    if (!m.targets.length) continue;
    const ctx = { starts, notes, env: m.type === 'follower' ? o.env && o.env(m) : null };
    const w = new Float64Array(n);
    for (let k = 0; k < n; k++) w[k] = signal(m, ts[k], bs[k], ctx);
    for (const t of m.targets) { const a = add[t.param] || (add[t.param] = new Float64Array(n)); for (let k = 0; k < n; k++) a[k] += w[k] * t.amount; }
  }
  for (const p of params) {
    const [lo, hi, neutral] = TARGETS[p], lane = o.lanes && o.lanes[p], off = offs[p] || 0;
    if (!add[p]) {                                        // a macro only: the lane moves as a whole
      out[p] = lane && lane.length ? lane.map((q) => [q[0], Math.max(lo, Math.min(hi, q[1] + off)), q[2] || 'linear'])
        : [[0, Math.max(lo, Math.min(hi, ((o.statics || {})[p] ?? neutral) + off)), 'linear'], [dur, Math.max(lo, Math.min(hi, ((o.statics || {})[p] ?? neutral) + off)), 'linear']];
      continue;
    }
    const base = lane && lane.length ? null : ((o.statics || {})[p] ?? neutral), a = add[p], pts = new Array(n);
    for (let k = 0; k < n; k++) pts[k] = [ts[k], Math.max(lo, Math.min(hi, (base ?? laneAt(lane, ts[k])) + a[k] + off)), 'linear'];
    out[p] = pts;
  }
  return out;
}

// one cycle (or a few) of a modifier drawn for the panel: [[x 0..1, y -1..1], ...] over `beats` beats
export function preview(m, beats = 4, n = 240, ctx = {}) {
  const x = withDefaults(m), pts = [];
  const spb = ctx.spb || 0.5;
  for (let i = 0; i <= n; i++) { const b = beats * i / n; pts.push([i / n, signal(x, b * spb, b, ctx)]); }
  return pts;
}

// a modifier's problems in a few words, or '' (the render checks the rest: modifiers.problems)
export function problem(m, trackNames) {
  try { if (m.sync !== 'free') rateBeats(m.rate); } catch (e) { return e.message; }
  if (!TYPES.includes(m.type)) return `type "${m.type}" is unknown`;
  if (m.type === 'follower' && m.source && trackNames && !trackNames.includes(m.source)) return `source "${m.source}" is not a part`;
  if (!(m.targets || []).length) return 'no target: it moves nothing yet';
  return '';
}
