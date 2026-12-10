// audio.js - live preview. One chain per stem in the engine's order (mix_engine/chains.process_chain, then
// placement._place), one shared room bus, one master chain. Where the browser cannot match the engine the node is an
// approximation and the UI says so; the offline render stays the reference.
//
//   source (stem WAV, or a note sketch when the project has no stems)
//   -> stage gain (telemetry stage_gain_db: what chains.gain_stage would apply)
//   -> role chain EQ + mix inst_eq + preset EQ  (BiquadFilterNode)   -> compressor (DynamicsCompressorNode)
//   -> fx: preset chain, then mix '*', '@role', named                 (fx.js)
//   -> level gain_db -> mute/solo
//   -> distance: one-pole air low-pass  max(min_cut, min(0.45 sr, 22000 / (1 + damp (d - ref))))   (dsp_utils._air_absorb)
//                direct gain 1 / (1 + falloff (d - 1))                                                (dsp_utils._direct_gain)
//   -> speakers: balance pan = sin(az), L = cos(th) sqrt2, R = sin(th) sqrt2, th = (pan+1) pi/4      (_pan_inplace legacy)
//      headphones: PannerNode HRTF on the (az, el) direction (the engine's measured/analytic HRTF differs)
//   send: reverb x (1 - dryness for recorded_wet) x clip((d/ref)^0.65, 0.7, 2.2)                      (reverb_send_level)

import { buildEffect, dbToGain, makeIR } from './fx.js';

const EQ_TYPE = { peak: 'peaking', bell: 'peaking', notch: 'notch', hp: 'highpass', lp: 'lowpass',
  lowshelf: 'lowshelf', highshelf: 'highshelf' };

export function bandNode(ctx, b) {
  const f = ctx.createBiquadFilter();
  f.type = EQ_TYPE[b.type] || 'peaking';
  f.frequency.value = Math.min(ctx.sampleRate * 0.45, Math.max(10, b.f || b.freq || 1000));
  const peakish = f.type === 'peaking' || f.type === 'notch';
  f.Q.value = b.q != null ? b.q : (peakish ? 1.0 : 0.707);
  if (f.type === 'lowshelf' || f.type === 'highshelf') f.Q.value = 0.707;   // the shelf's slope is fixed in Web Audio
  f.gain.value = b.gain || 0;
  return f;
}

export function sendLevel(v, mix) {
  const dry = v.library_profile === 'recorded_wet' ? ((mix.recorded_wet || {}).input_dryness ?? 0.75) : 0;
  const law = mix.distance_law || {};
  const ref = law.air_absorption_ref_distance || 1.5;
  const d = Math.max(0.5, (v.spatial || {}).distance ?? 1.5);
  const scale = (v.spatial && Object.keys(v.spatial).length) ? Math.min(2.2, Math.max(0.7, Math.pow(d / ref, 0.65))) : 1;
  return (v.send || 0) * (1 - dry) * scale;
}

export function airCutoff(d, law, sr) {
  const ref = law.air_absorption_ref_distance ?? 1.5, damp = law.air_absorption_damping ?? 0.4;
  const minCut = law.min_air_cutoff_hz ?? 3200;
  if (d <= ref) return null;
  return Math.max(minCut, Math.min(sr * 0.45, 22000 / (1 + damp * (d - ref))));
}

export function directGain(d, law) {
  const fall = law.direct_falloff_scale ?? 0.18;
  return d > 1 ? 1 / (1 + fall * (d - 1)) : 1;
}

const ROLE_VOICE = {
  bass: 'sine', sub: 'sine', drone: 'sine', pad: 'sawtooth', chord: 'sawtooth', texture: 'sawtooth',
  melody: 'triangle', lead: 'triangle', vocal: 'triangle', counter: 'triangle', arp: 'square', ostinato: 'square',
};

export class AudioEngine {
  constructor() {
    this.ctx = null; this.session = null; this.library = null;
    this.chains = new Map(); this.buffers = new Map(); this.sources = [];
    this.playing = false; this.pos0 = 0; this.t0 = 0; this.mode = 'stems'; this.route = 'speakers';
    this.volume = 0.8; this.onEnded = null; this.timer = null; this.noteCursor = new Map();
  }

  ensure() {
    if (!this.ctx) this.ctx = new (window.AudioContext || window.webkitAudioContext)({ latencyHint: 'interactive' });
    return this.ctx;
  }

  position() {
    return this.playing ? this.pos0 + (this.ctx.currentTime - this.t0) : this.pos0;
  }

  async load(session, library, valuesOf) {
    this.stop();
    this.session = session; this.library = library; this.valuesOf = valuesOf;
    this.buffers.clear(); this.pos0 = 0;
    const ctx = this.ensure();
    this.buildMaster();
    for (const t of session.tracks) this.buildTrack(t);
    this.mode = session.tracks.some((t) => t.stem) ? 'stems' : 'notes';
    return ctx;
  }

  async loadStems(onProgress) {
    const withStem = this.session.tracks.filter((t) => t.stem);
    let done = 0;
    await Promise.all(withStem.map(async (t) => {
      try {
        const res = await fetch(t.stem.url.startsWith('http') ? t.stem.url : (window.__apiBase || '') + t.stem.url);
        const buf = await this.ctx.decodeAudioData(await res.arrayBuffer());
        this.buffers.set(t.name, buf);
      } catch (e) { console.warn('stem', t.name, e); }
      onProgress && onProgress(++done, withStem.length);
    }));
  }

  // ---------------------------------------------------------------- master and room
  buildMaster() {
    const ctx = this.ctx, s = this.session, mix = s.mix || {};
    if (this.master) { try { this.master.input.disconnect(); this.master.out.disconnect(); } catch { /* fresh */ } }
    const input = ctx.createGain();
    const ms = mix.mastering || {};
    let node = input;
    const chainTo = (n) => { node.connect(n); node = n; };
    const hp = ctx.createBiquadFilter(); hp.type = 'highpass'; hp.frequency.value = ms.highpass_hz || 24; chainTo(hp);
    const tone = ((ms.tones || {})[(s.master || {}).tone || 'neutral']) || [];
    for (const b of tone) chainTo(bandNode(ctx, b));
    const prof = (ms.profiles || {})[ms.profile || 'default'] || {};
    if (prof.glue !== false && ms.glue) {
      const g = ctx.createDynamicsCompressor();
      g.threshold.value = ms.glue.threshold_db; g.ratio.value = ms.glue.ratio; g.knee.value = 6;
      g.attack.value = ms.glue.attack_ms / 1000; g.release.value = ms.glue.release_ms / 1000; chainTo(g);
    }
    const fxIn = ctx.createGain(); chainTo(fxIn);
    this.masterFx = [];
    for (const fx of (this.masterChain || mix.master_fx || [])) {
      if (fx._bypass) continue;
      const e = buildEffect(ctx, fx, this.library); node.connect(e.input); node = e.output; this.masterFx.push(e);
    }
    const lim = ctx.createDynamicsCompressor();          // a stand-in for the brickwall limiter at the true-peak target
    lim.threshold.value = (s.master || {}).true_peak ?? -1.0; lim.ratio.value = 20; lim.knee.value = 0;
    lim.attack.value = 0.001; lim.release.value = 0.12; chainTo(lim);
    const vol = ctx.createGain(); vol.gain.value = this.volume; chainTo(vol);
    const an = ctx.createAnalyser(); an.fftSize = 2048; chainTo(an);
    an.connect(ctx.destination);
    // the shared room: one IR from the space preset, the return filtered as mix `space.return` says
    const sp = s.space || {}, ret = ((mix.space || {}).return) || {};
    const room = ctx.createConvolver();
    room.buffer = makeIR(ctx, { decay: sp.rt60 || 1.2, predelayMs: sp.pre_delay_ms || 10, dampHz: 9000, hfDecay: sp.hf_decay ?? 0.5 });
    const rhp = ctx.createBiquadFilter(); rhp.type = 'highpass'; rhp.frequency.value = ret.highpass_hz || 150;
    const rlp = ctx.createBiquadFilter(); rlp.type = 'lowpass'; rlp.frequency.value = ret.lowpass_hz || 7500;
    const rls = ctx.createBiquadFilter(); rls.type = 'lowshelf'; rls.frequency.value = 250; rls.gain.value = ret.low_gain_db ?? -3;
    const roomIn = ctx.createGain();
    roomIn.connect(room); room.connect(rhp); rhp.connect(rlp); rlp.connect(rls); rls.connect(input);
    this.master = { input, out: an, analyser: an, vol, roomIn };
  }

  setMasterChain(chain) { this.masterChain = chain; this.rebuildAll(); }

  setVolume(v) { this.volume = v; if (this.master) this.master.vol.gain.value = v; }

  setRoute(route) { this.route = route; this.rebuildAll(); }

  rebuildAll() {
    const pos = this.position(), was = this.playing;
    if (was) this.pause();
    this.buildMaster();
    for (const t of this.session.tracks) this.buildTrack(t);
    if (was) this.play(pos);
  }

  // ---------------------------------------------------------------- one stem's chain
  buildTrack(t) {
    const ctx = this.ctx, mix = this.session.mix || {};
    const old = this.chains.get(t.name);
    if (old) { old.effects.forEach((e) => e.stop()); try { old.input.disconnect(); old.out.disconnect(); old.send.disconnect(); } catch { /* */ } }
    const v = this.valuesOf(t);
    const input = ctx.createGain();
    const stage = ctx.createGain();
    stage.gain.value = this.mode === 'stems' ? dbToGain(v.stage_gain_db || 0) : 1;
    input.connect(stage);
    let node = stage;
    const to = (n) => { node.connect(n); node = n; };
    for (const b of [...((t.role_chain || {}).eq || []), ...(v.eq_mix || []), ...(t.eq_preset || [])]) {
      if (b._bypass) continue;
      to(bandNode(ctx, b));
    }
    const comp = t.comp || (t.role_chain || {}).comp;
    if (comp) {
      const c = ctx.createDynamicsCompressor();
      c.threshold.value = comp.thr ?? -22; c.ratio.value = Math.min(20, comp.ratio ?? 2.5); c.knee.value = 0;
      c.attack.value = (comp.attack ?? 15) / 1000; c.release.value = (comp.release ?? 150) / 1000; to(c);
    }
    const effects = [];
    const shared = (t.fx_shared || []).flatMap((s) => s.chain);
    for (const fx of [...(t.fx_preset || []), ...shared, ...(v.fx_mix || [])]) {
      if (fx._bypass) continue;
      const e = buildEffect(ctx, fx, this.library);
      node.connect(e.input); node = e.output; effects.push(e);
    }
    const level = ctx.createGain(); level.gain.value = dbToGain(v.gain_db); to(level);
    const mute = ctx.createGain(); mute.gain.value = this.audible(t) ? 1 : 0; to(mute);
    const meter = ctx.createAnalyser(); meter.fftSize = 1024; mute.connect(meter);
    // placement
    const law = mix.distance_law || {};
    const sp = v.spatial || {};
    const d = Math.max(0.5, sp.distance ?? 1.5), az = sp.azimuth ?? 0, el = sp.elevation ?? 0;
    const cut = airCutoff(d, law, ctx.sampleRate);
    if (cut) {
      const a = Math.exp(-2 * Math.PI * cut / ctx.sampleRate);      // one-pole low-pass, as the engine's butter(1)
      to(ctx.createIIRFilter([1 - a], [1, -a]));
    }
    const dg = ctx.createGain(); dg.gain.value = directGain(d, law); to(dg);
    if (this.route === 'headphones') {
      const p = ctx.createPanner();
      p.panningModel = 'HRTF'; p.distanceModel = 'linear'; p.rolloffFactor = 0;   // distance is the engine's law above
      const r = Math.PI / 180, ce = Math.cos(el * r);
      p.positionX.value = ce * Math.sin(az * r); p.positionY.value = Math.sin(el * r); p.positionZ.value = -ce * Math.cos(az * r);
      to(p);
    } else {
      const pan = Math.max(-1, Math.min(1, sp.pan ?? (Object.keys(sp).length ? Math.sin(az * Math.PI / 180) : (v.pan || 0))));
      const th = (pan + 1) * Math.PI / 4;
      const split = ctx.createChannelSplitter(2), merge = ctx.createChannelMerger(2);
      const gl = ctx.createGain(), gr = ctx.createGain();
      gl.gain.value = Math.cos(th) * Math.SQRT2; gr.gain.value = Math.sin(th) * Math.SQRT2;
      node.connect(split); split.connect(gl, 0); split.connect(gr, 1); gl.connect(merge, 0, 0); gr.connect(merge, 0, 1);
      node = merge;
    }
    node.connect(this.master.input);
    const send = ctx.createGain(); send.gain.value = sendLevel(v, mix);
    mute.connect(send); send.connect(this.master.roomIn);
    const chain = { input, out: node, send, meter, mute, level, effects, buf: new Float32Array(1024) };
    this.chains.set(t.name, chain);
    if (this.playing) effects.forEach((e) => e.schedule(this.position(), ctx.currentTime));
    return chain;
  }

  audible(t) {
    const solo = this.session.tracks.some((x) => x._solo);
    return !t._mute && (!solo || t._solo);
  }

  refreshMutes() {
    for (const t of this.session.tracks) {
      const c = this.chains.get(t.name);
      if (c) c.mute.gain.setTargetAtTime(this.audible(t) ? 1 : 0, this.ctx.currentTime, 0.01);
    }
  }

  // light updates that do not need a rebuild
  setLevel(t) {
    const c = this.chains.get(t.name), v = this.valuesOf(t);
    if (!c) return;
    c.level.gain.setTargetAtTime(dbToGain(v.gain_db), this.ctx.currentTime, 0.02);
    c.send.gain.setTargetAtTime(sendLevel(v, this.session.mix || {}), this.ctx.currentTime, 0.02);
  }

  levelDb(name) {
    const c = this.chains.get(name);
    if (!c) return -100;
    c.meter.getFloatTimeDomainData(c.buf);
    let s = 0;
    for (let i = 0; i < c.buf.length; i++) s += c.buf[i] * c.buf[i];
    return 10 * Math.log10(s / c.buf.length + 1e-12);
  }

  masterDb() {
    if (!this.master) return -100;
    const b = new Float32Array(this.master.analyser.fftSize);
    this.master.analyser.getFloatTimeDomainData(b);
    let s = 0, pk = 0;
    for (const x of b) { s += x * x; pk = Math.max(pk, Math.abs(x)); }
    return { rms: 10 * Math.log10(s / b.length + 1e-12), peak: 20 * Math.log10(pk + 1e-9) };
  }

  // ---------------------------------------------------------------- transport
  play(from = this.pos0) {
    const ctx = this.ensure();
    if (ctx.state === 'suspended') ctx.resume();
    this.stopSources();
    this.pos0 = Math.max(0, from); this.t0 = ctx.currentTime + 0.05; this.playing = true;
    for (const c of this.chains.values()) c.effects.forEach((e) => e.schedule(this.pos0, this.t0));
    if (this.mode === 'stems') {
      for (const t of this.session.tracks) {
        const buf = this.buffers.get(t.name), c = this.chains.get(t.name);
        if (!buf || !c) continue;
        const start = (t.stem && t.stem.start_s) || 0;
        const src = ctx.createBufferSource(); src.buffer = buf; src.connect(c.input);
        if (this.pos0 < start) src.start(this.t0 + (start - this.pos0), 0);
        else if (this.pos0 - start < buf.duration) src.start(this.t0, this.pos0 - start);
        else continue;
        this.sources.push(src);
      }
    } else {
      this.noteCursor.clear();
      for (const t of this.session.tracks) {
        let i = 0;
        while (i < t.notes.length && t.notes[i][0] + t.notes[i][1] < this.pos0) i++;
        this.noteCursor.set(t.name, i);
      }
      this.scheduleNotes();
      this.timer = setInterval(() => this.scheduleNotes(), 60);
    }
    this.endTimer = setInterval(() => {
      if (this.position() > (this.session.duration_s || 0) + 2) { this.pause(); this.pos0 = 0; this.onEnded && this.onEnded(); }
    }, 250);
  }

  // A sketch of each part from its notes, so a project with no stems can still be balanced and placed.
  scheduleNotes() {
    const ctx = this.ctx, horizon = this.position() + 0.3;
    for (const t of this.session.tracks) {
      const c = this.chains.get(t.name);
      if (!c) continue;
      let i = this.noteCursor.get(t.name) || 0;
      while (i < t.notes.length && t.notes[i][0] < horizon) {
        const [s, d, p, vel] = t.notes[i];
        const when = this.t0 + (s - this.pos0);
        if (when + d > ctx.currentTime) this.voice(t, c.input, Math.max(ctx.currentTime, when), d, p, vel);
        i++;
      }
      this.noteCursor.set(t.name, i);
    }
  }

  voice(t, dest, when, dur, pitch, vel) {
    const ctx = this.ctx, amp = 0.18 * Math.pow((vel || 80) / 127, 1.6);
    const role = t.role || 'chord';
    const g = ctx.createGain(); g.gain.value = 0; g.connect(dest);
    if (role === 'drum' || role === 'percussion' || role === 'environment' || role === 'sfx') {
      const n = Math.floor(ctx.sampleRate * Math.min(dur, role === 'environment' ? dur : 0.4) + 1);
      const b = ctx.createBuffer(1, n, ctx.sampleRate), x = b.getChannelData(0);
      for (let i = 0; i < n; i++) x[i] = Math.random() * 2 - 1;
      const src = ctx.createBufferSource(); src.buffer = b;
      const bp = ctx.createBiquadFilter(); bp.type = 'bandpass';
      bp.frequency.value = role === 'environment' ? 3000 : 220 * Math.pow(2, (pitch - 48) / 24); bp.Q.value = 0.8;
      src.connect(bp); bp.connect(g);
      g.gain.setValueAtTime(amp * 1.6, when); g.gain.exponentialRampToValueAtTime(0.0005, when + Math.min(0.4, dur) + 0.01);
      src.start(when); src.stop(when + n / ctx.sampleRate + 0.02); this.sources.push(src);
      return;
    }
    const o = ctx.createOscillator(); o.type = ROLE_VOICE[role] || 'triangle';
    o.frequency.value = 440 * Math.pow(2, (pitch - 69) / 12);
    const lp = ctx.createBiquadFilter(); lp.type = 'lowpass'; lp.frequency.value = 1200 + 30 * (vel || 80);
    o.connect(lp); lp.connect(g);
    const atk = role === 'pad' || role === 'drone' ? 0.25 : 0.01;
    g.gain.setValueAtTime(0, when); g.gain.linearRampToValueAtTime(amp, when + atk);
    g.gain.setTargetAtTime(0, when + Math.max(atk, dur), 0.08);
    o.start(when); o.stop(when + dur + 0.6); this.sources.push(o);
  }

  stopSources() {
    clearInterval(this.timer); clearInterval(this.endTimer);
    for (const s of this.sources) { try { s.stop(); } catch { /* not started */ } }
    this.sources = [];
  }

  pause() {
    if (!this.playing) return;
    this.pos0 = this.position(); this.playing = false; this.stopSources();
  }

  stop() { this.pause(); this.pos0 = 0; }

  seek(t) {
    const was = this.playing;
    this.pause(); this.pos0 = Math.max(0, t);
    if (was) this.play(this.pos0);
  }
}
