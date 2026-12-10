// motion.js - what moves over time: a source's path and the room's scenes, as the engine computes them.
//
//   path    spatial_engine/trajectory.path: keyframes joined by a PCHIP curve (scipy's PchipInterpolator: it passes
//           through every key and never overshoots one), held outside the first and last key; an axis a key does not
//           name keeps the previous key's value. trajectory.anchor holds a bass/drum or "anchor" part within
//           +-anchor_max_span_deg/2 of its place at its own distance. Sway and line paths come from the API as they are.
//   scenes  spatial_engine/hoa.HoaBus._states: each scene rises over its fade with sin^2, and room i is heard as
//           rise_i - rise_{i+1}, renormalised (hoa.scene_weights), so two overlapping transitions never add level.
// The API sends the engine's own sampled path (t.motion.path); this file rebuilds it only when a key is edited here.

const STEP = 0.1;

function pchipSlopes(x, y) {
  const n = x.length, h = [], m = [], d = new Array(n).fill(0);
  for (let k = 0; k < n - 1; k++) { h.push(x[k + 1] - x[k]); m.push((y[k + 1] - y[k]) / h[k]); }
  if (n === 2) return [m[0], m[0]];
  for (let k = 1; k < n - 1; k++) {
    if (m[k - 1] * m[k] <= 0) continue;
    const w1 = 2 * h[k] + h[k - 1], w2 = h[k] + 2 * h[k - 1];
    d[k] = (w1 + w2) / (w1 / m[k - 1] + w2 / m[k]);
  }
  const edge = (h0, h1, m0, m1) => {                 // scipy PchipInterpolator._edge_case
    let e = ((2 * h0 + h1) * m0 - h0 * m1) / (h0 + h1);
    if (Math.sign(e) !== Math.sign(m0)) e = 0;
    else if (Math.sign(m0) !== Math.sign(m1) && Math.abs(e) > Math.abs(3 * m0)) e = 3 * m0;
    return e;
  };
  d[0] = edge(h[0], h[1], m[0], m[1]);
  d[n - 1] = edge(h[n - 2], h[n - 3], m[n - 2], m[n - 3]);
  return d;
}

function pchip(x, y) {
  if (x.length === 1) return () => y[0];
  const d = pchipSlopes(x, y);
  return (t) => {
    t = Math.min(x[x.length - 1], Math.max(x[0], t));
    let k = 0;
    while (k < x.length - 2 && t > x[k + 1]) k++;
    const hh = x[k + 1] - x[k], s = (t - x[k]) / hh, s2 = s * s, s3 = s2 * s;
    return (2 * s3 - 3 * s2 + 1) * y[k] + (s3 - 2 * s2 + s) * hh * d[k] + (-2 * s3 + 3 * s2) * y[k + 1] + (s3 - s2) * hh * d[k + 1];
  };
}

// The keys with the page's edits applied: [{index, t, azimuth, elevation, distance, own}], held values filled in.
export function editedKeys(motion, edits) {
  if (!motion || !motion.keys || !motion.keys.length) return [];
  const held = Object.assign({}, motion.base);
  const out = [];
  for (const k of motion.keys) {
    const e = (edits || {})[k.index] || {};
    const own = new Set([...(k.own || []), ...Object.keys(e)]);
    for (const ax of ['azimuth', 'elevation', 'distance']) {
      if (ax in e) held[ax] = e[ax];
      else if ((k.own || []).includes(ax)) held[ax] = k[ax];
    }
    out.push(Object.assign({}, k, held, { own: [...own] }));
  }
  return out;
}

// path(t) -> {azimuth, elevation, distance} for a moving track (null for one that stays put).
export function pathOf(motion, edits, imm) {
  if (!motion) return null;
  const edited = edits && Object.keys(edits).length;
  if (!edited) {                                      // the engine's own samples, linear between them
    const P = motion.path;
    return (t) => {
      const f = Math.min(P.length - 1, Math.max(0, t / STEP)), i = Math.floor(f), a = f - i, q = P[Math.min(P.length - 1, i + 1)], p = P[i];
      return { azimuth: p[1] + a * (q[1] - p[1]), elevation: p[2] + a * (q[2] - p[2]), distance: p[3] + a * (q[3] - p[3]) };
    };
  }
  const keys = editedKeys(motion, edits), x = keys.map((k) => k.t);
  const f = {};
  for (const ax of ['azimuth', 'elevation', 'distance']) f[ax] = pchip(x, keys.map((k) => k[ax]));
  const b = motion.base, half = 0.5 * ((imm || {}).anchor_max_span_deg ?? 6);
  return (t) => {
    let az = f.azimuth(t), el = Math.max(-90, Math.min(90, f.elevation(t))), d = Math.max(0.2, f.distance(t));
    if (motion.anchored) {
      az = b.azimuth + Math.max(-half, Math.min(half, az - b.azimuth));
      el = b.elevation + Math.max(-half, Math.min(half, el - b.elevation));
      d = b.distance;
    }
    return { azimuth: az, elevation: el, distance: d };
  };
}

// Room weights at time t: [w0, w1, ...] over space.scenes (the base room first). They always sum to one.
export function sceneWeights(scenes, t) {
  if (!scenes || scenes.length < 2) return [1];
  const rise = scenes.map((s, i) => {
    if (i === 0) return 1;
    const x = Math.min(1, Math.max(0, (t - s.start_s) / Math.max(1e-3, s.fade_s)));
    return Math.sin(0.5 * Math.PI * x) ** 2;
  });
  const w = rise.map((r, i) => (i < rise.length - 1 ? Math.max(r - rise[i + 1], 0) : r));
  const tot = w.reduce((a, b) => a + b, 0) || 1;
  return w.map((x) => x / tot);
}

// The scene that is heard most at t (its index into space.scenes).
export function sceneAt(scenes, t) {
  const w = sceneWeights(scenes, t);
  return w.indexOf(Math.max(...w));
}

// The scenes with the page's edits applied (edits: {"base"|index: {...}}); geometry and late values only.
export function editedScenes(scenes, edits) {
  return (scenes || []).map((s) => {
    const e = (edits || {})[s.index == null ? 'base' : s.index];
    if (!e) return s;
    const o = Object.assign({}, s);
    if ('transition_s' in e) o.fade_s = e.transition_s;
    if ('level_db' in e) o.level_db = e.level_db;
    if ('hf_decay' in e) o.hf_decay = e.hf_decay;
    if (s.geometry && ('width_m' in e || 'depth_m' in e || 'height_m' in e)) {
      o.geometry = Object.assign({}, s.geometry, ...['width_m', 'depth_m', 'height_m'].filter((k) => k in e).map((k) => ({ [k]: e[k] })));
      o.resized = true;                               // its decay is worked out again by the engine on save
    }
    return o;
  });
}

// One time grid of positions for a whole track (for the mess checks and the timeline): [{t, azimuth, ...}] every hop.
export function sampled(fn, duration, hop) {
  const out = [];
  for (let t = 0; t <= duration + 1e-9; t += hop) out.push(fn(t));
  return out;
}

// The room as it is heard at t: every scene's box and decay weighted by sceneWeights (what the audio crossfade does),
// so a fade between a 5 m tunnel and a 40 m straight is drawn as a box that widens with the sound.
export function blendScene(scenes, t) {
  if (!scenes || !scenes.length) return null;
  const w = sceneWeights(scenes, t), withGeo = scenes.map((s, i) => [s, w[i] || 0]).filter(([s, x]) => s.geometry && x > 0);
  const top = scenes[w.indexOf(Math.max(...w))];
  if (!withGeo.length) return top;
  const tot = withGeo.reduce((a, [, x]) => a + x, 0) || 1, mix = (f) => withGeo.reduce((a, [s, x]) => a + f(s) * x, 0) / tot;
  const fading = withGeo.length > 1;
  return Object.assign({}, top, {
    label: fading ? withGeo.map(([s]) => s.label).join(' → ') : top.label,
    rt60: mix((s) => s.rt60 || 0),
    geometry: { width_m: mix((s) => s.geometry.width_m), depth_m: mix((s) => s.geometry.depth_m), height_m: mix((s) => s.geometry.height_m),
      listener: { x: mix((s) => s.geometry.listener.x), y: mix((s) => s.geometry.listener.y), z: mix((s) => s.geometry.listener.z) } },
  });
}
