// rig.js - the preview's virtual loudspeakers: what spatial_engine/render.LayoutBus does, then the room it is played in.
//
//   per speaker:  the parts' VBAP feeds (+ the shared reverb return at the layout's front/surround/height level)
//                 -> all-pass decorrelation for every channel the layout does not exempt (and never the LFE)
//   LFE:          the low-passed sends of the LFE roles (LR4 at lfe.lowpass_hz, lfe.send_db)
//   the room:     each speaker's own delay (distance / c), level (1/r from the layout radius, trim), polarity, mute
//   monitor:      'room'  every speaker through the browser's HRTF from where it stands, seen from the seat
//                 'fold'  the layout's own stereo fold-down (`downmix`), as a stereo listener gets it
//                 'mono'  that fold summed to one channel (a phone, a mono speaker)
//                 'solo:<name>' one speaker alone
// The decorrelation all-pass uses the engine's coefficient range but not its seeded values; the HRTF is the browser's.

import { group, installed, lfeSpeakers } from './layouts.js';

const dB = (x) => Math.pow(10, x / 20);

export function lr4(ctx, kind, hz) {        // two cascaded 2nd-order Butterworth sections (bass.lr4)
  const a = ctx.createBiquadFilter(), b = ctx.createBiquadFilter();
  for (const f of [a, b]) { f.type = kind === 'low' ? 'lowpass' : 'highpass'; f.frequency.value = hz; f.Q.value = Math.SQRT1_2; }
  a.connect(b);
  return { input: a, output: b };
}

function allpassCoeff(i, maxDelayMs, sr) {   // decorrelate._coefficient's range, a fixed value per channel
  const nMax = Math.max(2, maxDelayMs * sr / 1000), maxA = Math.min(0.95, Math.max(0, (nMax - 1) / (nMax + 1)));
  const u = ((i * 0.6180339887) % 1);
  return 0.2 + u * (Math.max(0.25, maxA) - 0.2);
}

export function buildRig(ctx, L, I, dest, c) {
  const inst = installed(L, I, c), nodes = {}, meters = {}, stops = [];
  const dec = L.decorrelation || {}, exempt = new Set(dec.exempt || ['L', 'R', 'FL', 'FR', 'FC', 'C']);
  const mon = I.monitor || 'room';
  const foldL = ctx.createGain(), foldR = ctx.createGain(), merge = ctx.createChannelMerger(2);
  foldL.connect(merge, 0, 0); foldR.connect(merge, 0, 1);
  if (mon === 'mono') {
    const m = ctx.createGain(); m.channelCount = 1; m.channelCountMode = 'explicit'; m.channelInterpretation = 'speakers';
    merge.connect(m); m.connect(dest);
  } else merge.connect(dest);
  L.speakers.forEach((s, i) => {
    const q = inst[s.name], input = ctx.createGain(); input.channelCount = 1; input.channelCountMode = 'explicit';
    let node = input;
    if (!s.lfe && dec.enabled && !exempt.has(s.name) && dec.amount > 0) {
      const a = allpassCoeff(i + 1, dec.max_delay_ms || 0, ctx.sampleRate);
      const ap = ctx.createIIRFilter([-a, 1], [1, -a]), wet = ctx.createGain(), dry = ctx.createGain(), sum = ctx.createGain();
      wet.gain.value = dec.amount; dry.gain.value = 1 - dec.amount;
      node.connect(ap); ap.connect(wet); node.connect(dry); wet.connect(sum); dry.connect(sum); node = sum;
    }
    const room = ctx.createGain(); room.gain.value = q.amp * q.sign; node.connect(room); node = room;
    if (q.delay_s > 0) { const d = ctx.createDelay(0.1); d.delayTime.value = Math.min(0.1, q.delay_s); node.connect(d); node = d; }
    const meter = ctx.createAnalyser(); meter.fftSize = 512; node.connect(meter); meters[s.name] = meter;
    const solo = mon.startsWith('solo:');
    if (solo) {
      if (mon.slice(5) === s.name) node.connect(dest);
    } else if (mon === 'room') {
      if (s.lfe) node.connect(dest);                    // a sub has no direction worth rendering
      else {
        const p = ctx.createPanner();
        p.panningModel = 'HRTF'; p.distanceModel = 'linear'; p.rolloffFactor = 0;   // distance is in `room` above
        p.positionX.value = q.dir[0]; p.positionY.value = q.dir[2]; p.positionZ.value = -q.dir[1];
        node.connect(p); p.connect(dest);
      }
    } else {
      const cf = (L.downmix || {})[s.name] || [0, 0];
      if (cf[0]) { const g = ctx.createGain(); g.gain.value = cf[0]; node.connect(g); g.connect(foldL); }
      if (cf[1]) { const g = ctx.createGain(); g.gain.value = cf[1]; node.connect(g); g.connect(foldR); }
    }
    nodes[s.name] = input;
  });
  // the shared reverb return, spread as LayoutBus.add_reverb does
  const reverbIn = ctx.createGain(); reverbIn.channelCount = 1; reverbIn.channelCountMode = 'explicit';
  const rv = L.reverb || {};
  for (const s of L.speakers) {
    if (s.lfe) continue;
    const gdb = { front: rv.front_db, surround: rv.surround_db, height: rv.height_db }[group(L, s)];
    if (gdb == null) continue;
    const g = ctx.createGain(); g.gain.value = dB(gdb); reverbIn.connect(g); g.connect(nodes[s.name]);
  }
  // the low-frequency channel(s): the LFE roles' low band, at the send level, shared over the LFE speakers
  const lfeIn = ctx.createGain(), cfg = L.lfe || {}, ls = lfeSpeakers(L);
  if (cfg.lowpass_hz && ls.length) {
    const lp = lr4(ctx, 'low', cfg.lowpass_hz), g = ctx.createGain();
    g.gain.value = dB(cfg.send_db ?? 0) / Math.sqrt(ls.length);
    lfeIn.connect(lp.input); lp.output.connect(g);
    for (const s of ls) g.connect(nodes[s.name]);
  }
  return {
    L, I, inst, inputs: nodes, reverbIn, lfeIn, meters, roles: new Set(cfg.roles || []), crossover: cfg.lowpass_hz,
    level(name) {
      const m = meters[name]; if (!m) return -100;
      const b = new Float32Array(m.fftSize); m.getFloatTimeDomainData(b);
      let s = 0; for (const x of b) s += x * x;
      return 10 * Math.log10(s / b.length + 1e-12);
    },
    dispose() { stops.forEach((f) => f()); try { merge.disconnect(); } catch { /* */ } },
  };
}
