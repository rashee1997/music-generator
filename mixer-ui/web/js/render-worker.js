// render-worker.js - a render-ahead helper for the preview (ABI 13): its own preview_dsp.wasm engine plays a share of
// the parts (the page sends it only their stems and settings) a few blocks ahead of the worklet's playhead, and writes
// each block (the order-5 field, the direct pair and the room send) into a SharedArrayBuffer ring. The worklet adds
// the block for its playhead to its own parts before it decodes, runs the routing graph and the room, so the parts
// sound exactly as if the worklet played them (the engine's own test checks that), while the work runs on more cores.
//
// An edit reaches a helper's parts up to LEAD blocks later (about 40 ms at 48 kHz). A seek or the first block after
// Play can find the ring empty for a block or two; the worklet then plays the block without this helper's parts.

import { StemFeed } from './stem-feed.js';

const ABI = 13;
const RING = 32;          // blocks in the ring (must match preview-worklet.js)
const LEAD = 16;          // blocks rendered ahead of the worklet's playhead

let wasm = null, feed = null, sr = 48000;
let blocks = null, pos = null, gen = null, ctlPos = null, xlen = 0, exportView = null, memBuf = null;
let own = -1;             // this engine's playhead
const motion = [], base = [];
let motionCount = 0, metersTick = 0, playing = false, playFrom = 0;

function exportOf() {
  const buf = wasm.memory.buffer;
  if (buf !== memBuf || !exportView) {
    memBuf = buf;
    exportView = new Float32Array(buf, wasm.export_ptr(), xlen);
  }
  return exportView;
}

function applyMotion() {
  const t = (wasm.playhead_samples() + 64) / sr + 0.015;
  for (let i = 0; i < motion.length; i++) {
    const m = motion[i], b = base[i];
    if (!m || !b) continue;
    const x = Math.max(0, Math.min(m.n - 1, t * m.hz)), j = Math.min(m.n - 2, x | 0), f = m.n > 1 ? x - j : 0;
    const k = m.n > 1 ? j : 0, k1 = m.n > 1 ? j + 1 : 0;
    let da = m.az[k1] - m.az[k];
    if (da > Math.PI) da -= 2 * Math.PI; else if (da < -Math.PI) da += 2 * Math.PI;
    const g = m.gain ? m.gain[k] + (m.gain[k1] - m.gain[k]) * f : 1;
    wasm.set_stem_pose(i, m.az[k] + da * f, m.el[k] + (m.el[k1] - m.el[k]) * f,
      m.dist[k] + (m.dist[k1] - m.dist[k]) * f, b[0] * g, b[1], m.send[k] + (m.send[k1] - m.send[k]) * f);
  }
}

function seekTo(p) {
  wasm.seek(p >>> 0);
  own = p;
  for (let i = 0; i < RING; i++) pos[i] = -1;
}

// Render toward the worklet's playhead + LEAD. A playhead off this engine's block grid (a seek, the start of play)
// moves this engine there first.
function tick() {
  if (!wasm) return;
  // before the worklet starts (Play is scheduled a little ahead), render from where Play starts
  const run = ctlPos[1] === 1, target = run ? ctlPos[0] : playFrom;
  if (playing) {
    if (own < target || (own - target) % 128 !== 0 || own - target > (RING - 1) * 128) seekTo(target);
    let n = 0;
    while (own < target + LEAD * 128 && n < LEAD) {
      if (feed.busy) feed.pump();
      if (motionCount) applyMotion();
      wasm.render_128(1);
      const slot = Math.floor(own / 128) % RING;
      blocks.set(exportOf(), slot * xlen);
      pos[slot] = own;
      own += 128;
      n++;
    }
    if (++metersTick % 8 === 0) {
      const mp = wasm.stem_meters_ptr(), ns = wasm.max_stems();
      if (mp) postMessage({ type: 'helper-meters', meters: new Float32Array(wasm.memory.buffer, mp, ns).slice() });
    }
  } else if (feed.busy) {
    feed.pump();
  }
  const g = Atomics.load(gen, 0);
  if (Atomics.waitAsync) {
    const w = Atomics.waitAsync(gen, 0, g, 5);
    if (w.async) w.value.then(tick); else setTimeout(tick, 0);
  } else {
    setTimeout(tick, 2);
  }
}

onmessage = async (ev) => {
  const msg = ev.data;
  if (!msg || !msg.type) return;
  if (msg.type === 'init') {
    try {
      const { instance } = await WebAssembly.instantiate(msg.wasmBytes, {});
      const ex = instance.exports;
      if (!ex.abi_version || ex.abi_version() !== ABI) throw new Error('preview_dsp.wasm is out of date');
      sr = msg.sr;
      if (ex.init(sr | 0, Math.min(msg.numStems | 0, ex.max_stems()), 0) !== 0) throw new Error('init failed');
      ex.set_helper(1);
      wasm = ex;
      xlen = ex.xport_len();
      blocks = new Float32Array(msg.ring.blocks);
      pos = new Float64Array(msg.ring.pos);
      gen = new Int32Array(msg.ctl, 0, 2);
      ctlPos = new Float64Array(msg.ctl, 8, 2);
      feed = new StemFeed(ex, sr, (m) => postMessage(m));
      for (let i = 0; i < RING; i++) pos[i] = -1;
      postMessage({ type: 'helper-ready', ok: true });
      tick();
    } catch (e) {
      postMessage({ type: 'helper-ready', ok: false, error: String(e) });
    }
    return;
  }
  if (!wasm) return;
  switch (msg.type) {
    case 'dispose': wasm = null; close(); break;
    case 'stem': feed.add(msg); break;
    case 'clear': feed.clear(msg.stemIdx | 0); break;
    case 'poses':
      for (const p of msg.items) {
        base[p[0] | 0] = [p[4], p[5] ? 1 : 0];
        if (!motion[p[0] | 0]) wasm.set_stem_pose(p[0] | 0, p[1], p[2], p[3], p[4], p[5] ? 1 : 0, p[6] || 0);
      }
      break;
    case 'motion': {
      const idx = msg.stemIdx | 0;
      motion[idx] = msg.clear ? undefined
        : { hz: msg.hz, az: msg.az, el: msg.el, dist: msg.dist, send: msg.send, gain: msg.gain || null, n: msg.az.length };
      motionCount = motion.filter(Boolean).length;
      break;
    }
    case 'chain': {
      const idx = msg.stemIdx | 0;
      wasm.stem_eq_clear(idx);
      for (const [kind, f, gain, q] of (msg.bands || [])) wasm.stem_eq_band(idx, kind >>> 0, f, gain, q);
      const c = msg.comp;
      if (c) wasm.set_stem_comp(idx, c.thr, c.ratio, c.attack, c.release, c.pre);
      else wasm.set_stem_comp(idx, 0, 1, 1, 1, 1);
      break;
    }
    case 'stemSwell':
      if (typeof wasm.set_stem_swell === 'function') wasm.set_stem_swell(msg.stemIdx | 0, +msg.tiltDb || 0, +msg.f0Hz || 220, +msg.expr ?? 0.5);
      break;
    case 'duck': {
      const g = msg.gain || [];
      const rc = wasm.duck_alloc(g.length >>> 0, +msg.hz || 0);
      if (rc > 0) new Float32Array(wasm.memory.buffer, wasm.duck_ptr(), g.length).set(g);
      const on = new Set(rc > 0 ? (msg.stems || []) : []);
      for (let i = 0, n = wasm.max_stems(); i < n; i++) wasm.set_stem_ducked(i, on.has(i) ? 1 : 0);
      break;
    }
    case 'law': wasm.set_distance_law(msg.falloff, msg.ref, msg.damp, msg.minHz); break;
    case 'cues': wasm.set_height_cue(msg.db, msg.hz, msg.q); break;
    case 'monitor': wasm.set_monitor(msg.mode === 'headphones' ? 1 : msg.mode === 'layout' ? 2 : 0); break;
    case 'rotation': {
      const r = Math.PI / 180;
      wasm.set_rotation((+msg.yaw || 0) * r, (+msg.pitch || 0) * r, (+msg.roll || 0) * r);
      break;
    }
    case 'seek': if (!playing) seekTo(msg.samplePos >>> 0); break;
    case 'play':
      playing = !!msg.playing;
      if (msg.samplePos != null) { playFrom = msg.samplePos >>> 0; seekTo(playFrom); }   // start rendering ahead before the worklet starts
      break;
  }
};
