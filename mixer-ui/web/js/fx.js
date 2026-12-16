// fx.js - a Web Audio stand-in for each effect of references/data/presets/fx/effects.json.
// SUPPORT says how faithful the preview is: 'live' (same algorithm family, same parameters), 'approx' (audible shape is
// right, the engine's DSP differs), 'offline' (passes dry in the browser; only a render plays it). The render is the truth.

export const SUPPORT = {
  delay: 'live', tremolo: 'live', autopan: 'live', ring_mod: 'live', compressor: 'live', stereo_width: 'live',
  chorus: 'approx', flanger: 'approx', phaser: 'approx', ping_delay: 'approx', reverb: 'approx', distortion: 'approx',
  saturator: 'approx', bitcrush: 'approx', gate_pulse: 'approx', tilt_eq: 'approx', filter_sweep: 'approx',
  exciter: 'approx', air: 'approx', parallel_comp: 'approx', band_width: 'approx', tape_wobble: 'approx',
  resonator_bank: 'approx',
  // no faithful browser equivalent: passed dry in preview
  transient: 'approx', gate: 'offline', de_esser: 'approx', upward_comp: 'offline', shimmer: 'offline',
  freeze: 'offline', grain_cloud: 'offline', tape_stop: 'offline', pitch_glide: 'offline', pitch_correct: 'offline', doppler: 'offline',
  stutter: 'offline', reverse_swell: 'offline', freq_shift: 'offline', pedalboard: 'offline', external: 'offline',
  custom: 'offline',
};

export const dbToGain = (db) => Math.pow(10, (db || 0) / 20);

// A DynamicsCompressorNode adds its own make-up gain ((1/full-range gain)^0.6, about +7 dB at -18 dB 3:1); the engine's
// compressors add none, so every browser compressor takes it back off (the same law as audio.js compMakeupUndo; exact at
// knee 0, within a dB with a soft knee). Without it a compressed part played up to 16 dB louder than the render.
export function makeupUndo(thrDb, ratio) {
  const thr = Math.min(0, Number(thrDb) || 0), r = Math.max(1, Number(ratio) || 1);
  return Math.pow(10, ((thr - thr / r) / 20) * 0.6);
}

// An exponentially decaying stereo noise tail: rt60 seconds to -60 dB, with the top end decaying faster.
// Cached + precomputed once per context: same seed noise, exponential decay as a post-multiply pass,
// so rebuilding the graph (tab switch, A/B, route) reuses the tail instead of regenerating it.
const _irCache = new Map();
export function makeIR(ctx, { decay = 1.8, predelayMs = 0, dampHz = 9000, hfDecay = 0.5 } = {}) {
  const sr = ctx.sampleRate;
  const key = ctx.sampleRate + '|' + decay + '|' + predelayMs + '|' + dampHz + '|' + hfDecay;
  let buf = _irCache.get(key);
  if (buf) return buf;
  const len = Math.max(1, Math.floor(sr * (decay * 1.15 + predelayMs / 1000 + 0.05)));
  buf = ctx.createBuffer(2, len, sr);
  const pre = Math.floor(sr * predelayMs / 1000);
  const k = Math.log(1000) / Math.max(0.05, decay);
  const a = Math.exp(-2 * Math.PI * Math.min(dampHz, sr * 0.45) / sr);
  const noise = new Float32Array(len);
  for (let i = pre; i < len; i++) noise[i] = Math.random() * 2 - 1;
  const closeStep = 1 + 4 * hfDecay;
  for (let c = 0; c < 2; c++) {
    const d = buf.getChannelData(c);
    let lp = 0;
    for (let i = pre; i < len; i++) {
      const t = (i - pre) / sr;
      const close = Math.min(0.995, a + (1 - a) * (1 - Math.exp(-t * closeStep)));
      lp = (1 - close) * noise[i] + close * lp;
      d[i] = lp * Math.exp(-k * t);
    }
  }
  if (_irCache.size > 24) _irCache.clear();
  _irCache.set(key, buf);
  return buf;
}

function lfo(ctx, rate, depth, type = 'sine') {
  const o = ctx.createOscillator(); o.type = type; o.frequency.value = rate;
  const g = ctx.createGain(); g.gain.value = depth;
  o.connect(g);
  let started = false;
  const start = () => { if (started) return; started = true; try { o.start(); } catch { /* already */ } };
  if (ctx.state === 'running') start();
  else if (ctx.addEventListener) ctx.addEventListener('statechange', function onSt() { if (ctx.state === 'running') { start(); ctx.removeEventListener('statechange', onSt); } });
  else start();
  return { osc: o, out: g, stop: () => { try { o.stop(); } catch { /* already */ } } };
}

function shaper(ctx, fn, n = 2048) {
  const ws = ctx.createWaveShaper();
  const c = new Float32Array(n);
  for (let i = 0; i < n; i++) c[i] = fn((i / (n - 1)) * 2 - 1);
  ws.curve = c; ws.oversample = '2x';
  return ws;
}

// Each builder wires `inp` -> ... -> `out` (wet path for effects that add a return) and returns cleanup handles.
const BUILD = {
  delay(ctx, p, inp, out) {
    const d = ctx.createDelay(4.5); d.delayTime.value = p.time_s;
    const fb = ctx.createGain(); fb.gain.value = p.feedback;
    const lp = ctx.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.value = p.damp_hz;
    const wet = ctx.createGain(); wet.gain.value = dbToGain(p.wet_db);
    inp.connect(out); inp.connect(d); d.connect(lp); lp.connect(fb); fb.connect(d); lp.connect(wet); wet.connect(out);
  },
  ping_delay(ctx, p, inp, out) {
    const hp = ctx.createBiquadFilter(); hp.type = 'highpass'; hp.frequency.value = p.hp_hz;
    const lp = ctx.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.value = p.lp_hz;
    const dl = ctx.createDelay(2.5), dr = ctx.createDelay(2.5);
    dl.delayTime.value = dr.delayTime.value = p.time_ms / 1000;
    const fb = ctx.createGain(); fb.gain.value = p.feedback;
    const merge = ctx.createChannelMerger(2);
    const wet = ctx.createGain(); wet.gain.value = dbToGain(p.wet_db);
    inp.connect(out); inp.connect(hp); hp.connect(lp); lp.connect(dl);
    dl.connect(dr); dr.connect(fb); fb.connect(dl);
    dl.connect(merge, 0, 0); dr.connect(merge, 0, 1); merge.connect(wet); wet.connect(out);
  },
  reverb(ctx, p, inp, out) {
    const cv = ctx.createConvolver();
    cv.buffer = makeIR(ctx, { decay: p.decay_s, predelayMs: p.predelay_ms, dampHz: p.damp_hz });
    const wet = ctx.createGain(); wet.gain.value = dbToGain(p.wet_db);
    inp.connect(out); inp.connect(cv); cv.connect(wet); wet.connect(out);
  },
  chorus(ctx, p, inp, out) {
    const d = ctx.createDelay(0.1); d.delayTime.value = p.base_ms / 1000;
    const l = lfo(ctx, p.rate_hz, p.depth_ms / 1000); l.out.connect(d.delayTime);
    const wet = ctx.createGain(); wet.gain.value = dbToGain(p.wet_db);
    inp.connect(out); inp.connect(d); d.connect(wet); wet.connect(out);
    return [l.stop];
  },
  flanger(ctx, p, inp, out) {
    const d = ctx.createDelay(0.05); d.delayTime.value = p.base_ms / 1000;
    const l = lfo(ctx, p.rate_hz, p.depth_ms / 1000); l.out.connect(d.delayTime);
    const fb = ctx.createGain(); fb.gain.value = p.feedback;
    const wet = ctx.createGain(); wet.gain.value = dbToGain(p.wet_db);
    inp.connect(out); inp.connect(d); d.connect(fb); fb.connect(d); d.connect(wet); wet.connect(out);
    return [l.stop];
  },
  phaser(ctx, p, inp, out) {
    let node = inp; const stops = [];
    const l = lfo(ctx, p.rate_hz, 600); stops.push(l.stop);
    for (let i = 0; i < Math.round(p.stages); i++) {
      const ap = ctx.createBiquadFilter(); ap.type = 'allpass'; ap.frequency.value = 900 + i * 150;
      l.out.connect(ap.frequency); node.connect(ap); node = ap;
    }
    const half = ctx.createGain(); half.gain.value = 0.5;
    inp.connect(half); node.connect(half); half.connect(out);
    return stops;
  },
  tremolo(ctx, p, inp, out) {
    const g = ctx.createGain(); g.gain.value = 1 - p.depth / 2;
    const l = lfo(ctx, p.rate_hz, p.depth / 2); l.out.connect(g.gain);
    inp.connect(g); g.connect(out);
    return [l.stop];
  },
  gate_pulse(ctx, p, inp, out) {
    const floor = dbToGain(p.floor_db);
    const g = ctx.createGain(); g.gain.value = (1 + floor) / 2;
    const l = lfo(ctx, p.rate_hz, (1 - floor) / 2, 'square'); l.out.connect(g.gain);
    inp.connect(g); g.connect(out);
    return [l.stop];
  },
  transient(ctx, p, inp, out) {
    const c = ctx.createDynamicsCompressor();
    c.threshold.value = p.threshold_db ?? -30; c.ratio.value = Math.min(20, p.ratio ?? 2);
    c.attack.value = (p.attack_ms ?? 3) / 1000; c.release.value = (p.release_ms ?? 120) / 1000; c.knee.value = 0;
    const mk = ctx.createGain(); mk.gain.value = makeupUndo(c.threshold.value, c.ratio.value);
    inp.connect(c); c.connect(mk); mk.connect(out);
  },
  // gate: Web Audio has no expander. The old stand-in compressed and then multiplied by range_db as a gain (+40 dB at
  // the default). It now passes at unity and SUPPORT says 'offline': the engine print (or a render) plays the gate.
  de_esser(ctx, p, inp, out) {
    // out = x + (C(hp(x)) - hp(x)): exactly the dry signal while the sibilance band is under the threshold, and only that
    // band turned down above it (the old wiring added the low band twice and let the compressor's make-up lift the band)
    const hp = ctx.createBiquadFilter(); hp.type = 'highpass'; hp.frequency.value = Math.max(1000, p.freq_hz ?? 6500);
    const c = ctx.createDynamicsCompressor();
    c.threshold.value = p.threshold_db ?? -30; c.ratio.value = Math.min(20, p.ratio ?? 3); c.knee.value = 0;
    c.attack.value = 0.002; c.release.value = (p.release_ms ?? 40) / 1000;
    const mk = ctx.createGain(); mk.gain.value = makeupUndo(c.threshold.value, c.ratio.value);
    const neg = ctx.createGain(); neg.gain.value = -1;
    inp.connect(out);
    inp.connect(hp); hp.connect(c); c.connect(mk); mk.connect(out); hp.connect(neg); neg.connect(out);
  },
  autopan(ctx, p, inp, out) {
    const pan = ctx.createStereoPanner(); pan.pan.value = 0;
    const l = lfo(ctx, p.rate_hz, p.depth); l.out.connect(pan.pan);
    inp.connect(pan); pan.connect(out);
    return [l.stop];
  },
  ring_mod(ctx, p, inp, out) {
    const g = ctx.createGain(); g.gain.value = 0;
    const l = lfo(ctx, p.freq_hz, 1); l.out.connect(g.gain);
    inp.connect(g); g.connect(out);
    return [l.stop];
  },
  distortion(ctx, p, inp, out) {
    const ws = shaper(ctx, (x) => Math.tanh(p.drive * x) / Math.tanh(p.drive));
    const lp = ctx.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.value = p.tone_hz;
    const g = ctx.createGain(); g.gain.value = dbToGain(p.level_db);
    inp.connect(ws); ws.connect(lp); lp.connect(g); g.connect(out);
  },
  saturator(ctx, p, inp, out) {
    const k = dbToGain(p.drive_db), b = p.bias, ceil = dbToGain(p.ceiling_db);
    const curves = {
      tube: (x) => Math.tanh(k * (x + b)) - Math.tanh(k * b),
      tape: (x) => Math.tanh(k * x) * 0.9 + 0.1 * Math.sin(k * x) / k,
      soft_clip: (x) => Math.max(-1, Math.min(1, 1.5 * k * x - 0.5 * Math.pow(k * x, 3))),
      hard_clip: (x) => Math.max(-1, Math.min(1, k * x)),
      fold: (x) => Math.sin(k * x),
      diode: (x) => (x > 0 ? Math.tanh(k * x) : 0.6 * Math.tanh(k * x)),
    };
    const ws = shaper(ctx, (x) => ceil * (curves[p.mode] || curves.tube)(x));
    const lp = ctx.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.value = p.tone_hz;
    const g = ctx.createGain(); g.gain.value = p.match_level === 'yes' ? 1 / Math.max(1, Math.sqrt(k)) : 1;
    inp.connect(ws); ws.connect(lp); lp.connect(g); g.connect(out);
  },
  bitcrush(ctx, p, inp, out) {
    const steps = Math.pow(2, Math.round(p.bits) - 1);
    const ws = shaper(ctx, (x) => Math.round(x * steps) / steps, 8192);
    ws.oversample = 'none';
    inp.connect(ws); ws.connect(out);
  },
  compressor(ctx, p, inp, out) {
    const c = ctx.createDynamicsCompressor();
    c.threshold.value = p.threshold_db; c.ratio.value = Math.min(20, p.ratio); c.knee.value = 0;
    c.attack.value = p.attack_ms / 1000; c.release.value = p.release_ms / 1000;
    const g = ctx.createGain(); g.gain.value = dbToGain(p.makeup_db) * makeupUndo(c.threshold.value, c.ratio.value);
    inp.connect(c); c.connect(g); g.connect(out);
  },
  parallel_comp(ctx, p, inp, out) {
    const hp = ctx.createBiquadFilter(); hp.type = 'highpass'; hp.frequency.value = Math.max(10, p.hp_hz);
    const c = ctx.createDynamicsCompressor();
    c.threshold.value = p.threshold_db; c.ratio.value = Math.min(20, p.ratio); c.knee.value = p.knee_db;
    c.attack.value = p.attack_ms / 1000; c.release.value = p.release_ms / 1000;
    const g = ctx.createGain(); g.gain.value = dbToGain(p.makeup_db) * 0.5 * makeupUndo(c.threshold.value, c.ratio.value, c.knee.value);
    inp.connect(out); inp.connect(hp); hp.connect(c); c.connect(g); g.connect(out);
  },
  stereo_width(ctx, p, inp, out) { msWidth(ctx, inp, out, p.width); },
  band_width(ctx, p, inp, out) {
    const lo = ctx.createBiquadFilter(); lo.type = 'lowpass'; lo.frequency.value = p.mono_below_hz;
    const hi = ctx.createBiquadFilter(); hi.type = 'highpass'; hi.frequency.value = p.mono_below_hz;
    const mono = ctx.createGain(); mono.channelCount = 1; mono.channelCountMode = 'explicit'; mono.channelInterpretation = 'speakers';
    inp.connect(lo); lo.connect(mono); mono.connect(out);
    inp.connect(hi); msWidth(ctx, hi, out, p.width);
  },
  tilt_eq(ctx, p, inp, out) {
    const ls = ctx.createBiquadFilter(); ls.type = 'lowshelf'; ls.frequency.value = p.pivot_hz; ls.gain.value = -p.tilt_db / 2;
    const hs = ctx.createBiquadFilter(); hs.type = 'highshelf'; hs.frequency.value = p.pivot_hz; hs.gain.value = p.tilt_db / 2;
    inp.connect(ls); ls.connect(hs); hs.connect(out);
  },
  exciter(ctx, p, inp, out) { exciter(ctx, inp, out, p.corner_hz, p.drive, p.amount_db); },
  air(ctx, p, inp, out) { exciter(ctx, inp, out, p.corner_hz, p.drive, p.amount_db); },
  tape_wobble(ctx, p, inp, out) {
    const d = ctx.createDelay(0.1); d.delayTime.value = 0.02;
    const cents = (c, hz) => (Math.pow(2, c / 1200) - 1) / (2 * Math.PI * hz);   // delay swing for a pitch swing
    const w = lfo(ctx, p.wow_hz, cents(p.wow_cents, p.wow_hz)); w.out.connect(d.delayTime);
    const f = lfo(ctx, p.flutter_hz, cents(p.flutter_cents, p.flutter_hz)); f.out.connect(d.delayTime);
    inp.connect(d); d.connect(out);
    return [w.stop, f.stop];
  },
  resonator_bank(ctx, p, inp, out) {
    const pitches = Array.isArray(p.pitches) ? p.pitches : [p.pitches];
    const g = ctx.createGain(); g.gain.value = dbToGain(p.level_db);
    inp.connect(out);
    for (const m of pitches) for (let k = 1; k <= Math.round(p.partials); k++) {
      const bp = ctx.createBiquadFilter(); bp.type = 'bandpass'; bp.Q.value = p.q;
      bp.frequency.value = Math.min(ctx.sampleRate * 0.45, 440 * Math.pow(2, (m - 69) / 12) * k);
      inp.connect(bp); bp.connect(g);
    }
    g.connect(out);
  },
};

function msWidth(ctx, inp, out, width) {
  const sp = ctx.createChannelSplitter(2), mg = ctx.createChannelMerger(2);
  const m = (1 + width) / 2, s = (1 - width) / 2;           // L' = mL + sR, R' = sL + mR (mid kept, side x width)
  const ll = ctx.createGain(), lr = ctx.createGain(), rl = ctx.createGain(), rr = ctx.createGain();
  ll.gain.value = rr.gain.value = m; lr.gain.value = rl.gain.value = s;
  inp.connect(sp);
  sp.connect(ll, 0); sp.connect(lr, 0); sp.connect(rl, 1); sp.connect(rr, 1);
  ll.connect(mg, 0, 0); rl.connect(mg, 0, 0); lr.connect(mg, 0, 1); rr.connect(mg, 0, 1);
  mg.connect(out);
}

function exciter(ctx, inp, out, corner, drive, amountDb) {
  const hp = ctx.createBiquadFilter(); hp.type = 'highpass'; hp.frequency.value = corner;
  const ws = shaper(ctx, (x) => Math.tanh(drive * x));
  const g = ctx.createGain(); g.gain.value = dbToGain(amountDb);
  inp.connect(out); inp.connect(hp); hp.connect(ws); ws.connect(g); g.connect(out);
}

// Fill a chain entry with the library defaults so every parameter has a value.
// A plugin's effect (plugins.js): `build(ctx, p, wetIn, wetOut)` wires its wet path like the builders above, and
// `support` badges it ('live' for a WebAssembly build the preview runs, 'offline' for a Python-only plugin).
export function registerEffect(type, support, build) {
  SUPPORT[type] = support;
  if (build) BUILD[type] = build; else delete BUILD[type];
}

export function withDefaults(fx, library) {
  const meta = (library.effects[fx.type] || {}).params || {};
  const p = {};
  for (const [k, m] of Object.entries(meta)) p[k] = m.default;
  for (const [k, m] of Object.entries(library.common || {})) p[k] = m.default;
  return Object.assign(p, fx);
}

// One effect, wrapped: dry/wet `mix` and the [start_s, end_s] range (outside it the effect is bypassed).
// Returns {input, output, support, schedule(t0, now), stop()}.
export function buildEffect(ctx, fx, library) {
  const p = withDefaults(fx, library);
  const support = SUPPORT[fx.type] || 'offline';
  const input = ctx.createGain(), output = ctx.createGain();
  const dry = ctx.createGain(), wetIn = ctx.createGain(), wetOut = ctx.createGain();
  input.connect(dry); dry.connect(output);
  input.connect(wetIn); wetOut.connect(output);
  let stops = [], sweep = null;
  const b = BUILD[fx.type];
  if (support !== 'offline' && b) {
    const r = b(ctx, p, wetIn, wetOut);
    if (Array.isArray(r)) stops = r;
  } else if (fx.type !== 'filter_sweep' || support === 'offline') {
    wetIn.connect(wetOut);                     // offline-only: the preview passes it dry
  }
  if (fx.type === 'filter_sweep' && support !== 'offline') {
    // the sweep is the one effect whose parameter follows the transport, so it is built here with its scheduler
    const f = ctx.createBiquadFilter(); f.type = p.kind; f.Q.value = p.q; f.frequency.value = p.f_start_hz;
    wetIn.connect(f); f.connect(wetOut);
    // `frac` of the sweep has already gone by (the playhead is inside it): start from where the sweep is now
    sweep = (when, span, frac = 0) => {
      const a = Math.max(20, p.f_start_hz), z = Math.max(20, p.f_end_hz);
      const at = p.curve === 'linear' ? a + frac * (z - a) : a * Math.pow(z / a, frac);
      f.frequency.cancelScheduledValues(0);
      f.frequency.setValueAtTime(at, when);
      const left = span * (1 - frac);
      if (left <= 0) return;
      if (p.curve === 'linear') f.frequency.linearRampToValueAtTime(z, when + Math.max(0.01, left));
      else f.frequency.exponentialRampToValueAtTime(z, when + Math.max(0.01, left));
    };
  }
  const mix = p.mix == null ? 1 : p.mix;
  const start = p.start_s || 0, end = p.end_s == null ? Infinity : p.end_s;
  const edge = Math.max(0.001, (p.edge_ms == null ? 20 : p.edge_ms) / 1000);
  // Schedule the range against the transport: `pos` is the playhead at audio time `now`.
  function schedule(pos, now) {
    for (const [node, inside, outside] of [[dry.gain, 1 - mix, 1], [wetIn.gain, 1, 0], [wetOut.gain, mix, 0]]) {
      node.cancelScheduledValues(0);
      const isIn = pos >= start && pos < end;
      const target = isIn ? inside : outside;
      node.setValueAtTime(node.value, now);
      node.linearRampToValueAtTime(target, now + Math.min(0.012, edge));
      if (pos < start) {
        node.setValueAtTime(outside, now + (start - pos));
        node.linearRampToValueAtTime(inside, now + (start - pos) + edge);
      }
      if (pos < end && isFinite(end)) {
        node.setValueAtTime(inside, now + (end - pos));
        node.linearRampToValueAtTime(outside, now + (end - pos) + edge);
      }
    }
    if (sweep) {
      const span = (isFinite(end) ? end : start + 8) - start;
      if (pos <= start) sweep(now + (start - pos), span, 0);
      else sweep(now, span, Math.min(1, (pos - start) / Math.max(1e-6, span)));
    }
  }
  schedule(0, ctx.currentTime);
  return { input, output, support, schedule, stop: () => stops.forEach((s) => s()) };
}
