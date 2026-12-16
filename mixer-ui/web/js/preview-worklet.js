// Pure ES module AudioWorkletProcessor for the WASM preview DSP (scripts/rust_engine/wasm_preview).
// No fetch(), TextDecoder, or URL inside the worklet; no allocations in process() beyond the telemetry message.
//
// Stems arrive whole (one transferred Int16Array each, interleaved, scaled by the stem's peak) and are copied into
// the engine a few chunks per render quantum, so loading 20 long stems never stalls the audio thread. The transport
// never holds for a copy: it used to stop (silence, playhead still) while any stem was being copied, so a stem that
// came in mid-play (a re-render, an effects print) froze every engine part while the Web Audio parts and the room
// ran on, and they came back out of step. The page plays a part live until its stem is complete ('stem-ready'), and
// the stem then fades in. The first block after Play skips to the exact song position of its start time, so the
// engine is sample-aligned with the Web Audio parts started at the same context time.
//
// Motion is driven here, by the engine's own playhead: a moving part's whole path arrives once as a pose track
// (azimuth / elevation / distance / send, and the score's gain lane as `gain`, sampled at `hz`), and every render quantum sets that part's pose for the
// sample about to be heard, so a part's sound moves exactly with the transport (no main-thread timer, no jitter).
// Telemetry reports the playhead at the start of a quantum with that quantum's context time, so the UI can map any
// context time (and the time the speakers are playing) to a song position exactly.

import { StemFeed } from './stem-feed.js';

const ABI = 13;           // 3: per-stem EQ bands and compressor ('chain'); 4: the send bus as a second output ('room-external');
                          // 5: the film program bus (program-worklet.js, its own instance of the same module);
                          // 6: the stereo height cue ('cues', mix preset stereo_cues);
                          // 7: the headphone monitor ('monitor', 'binaural-filters', 'rotation');
                          // 8: the music ducked under a recorded voice ('duck')
                          // 10: the routing graph ('graph': buses with their effects, sends and sidechain keys)
                          // 11: an SFZ part rendered in the browser (sfz-worker.js, its own instance; nothing here)
                          // 12: the field at the render's order 5, and speaker layouts ('monitor' mode 'layout',
                          //     'layout-decoder': the render's AllRAD matrix and the fold; speaker meters in telemetry)
                          // 13: long stems streamed through a window (stem-feed.js), and render-ahead helpers
                          //     ('helpers': Web Workers with a share of the parts, each writing its blocks into a
                          //     SharedArrayBuffer ring that this engine adds before its own decode, graph and room)
const RING = 32;                  // blocks per helper ring (render-worker.js writes them ahead of the playhead)

class MusicgenPreviewWorklet extends AudioWorkletProcessor {
  constructor() {
    super();
    this.wasm = null;
    this.mem = null;
    this.memBuf = null;
    this.outL = null;
    this.outR = null;
    this.meters = null;
    this.metersCopy = null;
    this.numStems = 0;
    this.chunkFrames = 0;
    this.staging = null;          // Int16Array view on the engine's staging buffer (rebuilt when memory grows)
    this.feed = null;             // StemFeed: stems being copied in, and long stems streamed around the playhead
    this.helpers = null;          // [{blocks: Float32Array, pos: Float64Array}] render-ahead rings (ABI 13)
    this.ctl = null;              // Int32Array [generation] + Float64Array [playhead]: what the helpers render toward
    this.underruns = 0;
    this.playing = false;
    this.disposed = false;
    this.telemTick = 0;
    this.startAt = 0;             // context time the transport starts at (so it lines up with Web Audio parts)
    this.align = false;           // the first running block lands on the song position of its own start time
    this.motion = [];             // stemIdx -> {hz, az, el, dist, send, n} or undefined
    this.base = [];               // stemIdx -> [gain, muted] from the last 'poses'
    this.motionCount = 0;

    this.port.onmessage = (ev) => this._onMessage(ev.data);
  }

  _syncViews() {
    if (!this.mem || !this.wasm) return;
    const buf = this.mem.buffer;
    if (buf !== this.memBuf) {
      this.memBuf = buf;
      const lp = this.wasm.out_left_ptr();
      const rp = this.wasm.out_right_ptr();
      const mp = this.wasm.stem_meters_ptr();
      this.outL = lp ? new Float32Array(buf, lp, 128) : null;
      this.outR = rp ? new Float32Array(buf, rp, 128) : null;
      const sl = this.wasm.send_left_ptr(), sr = this.wasm.send_right_ptr();
      this.sendL = sl ? new Float32Array(buf, sl, 128) : null;
      this.sendR = sr ? new Float32Array(buf, sr, 128) : null;
      this.meters = (mp && this.numStems > 0) ? new Float32Array(buf, mp, this.numStems) : null;
      const sp = this.wasm.stem_chunk_ptr();
      this.staging = sp ? new Int16Array(buf, sp, this.chunkFrames * 2) : null;
      this.spkView = null;
    }
    const n = this.wasm.speaker_count ? this.wasm.speaker_count() : 0;
    if (n > 0 && (!this.spkView || this.spkView.length !== n)) {
      const p = this.wasm.speaker_meters_ptr();
      this.spkView = p ? new Float32Array(buf, p, n) : null;
      this.spkCopy = new Float32Array(n);
    }
  }

  async _onMessage(msg) {
    if (!msg || !msg.type) return;
    if (msg.type === 'dispose') {
      if (this.wasm && this.wasm.dispose) {
        try { this.wasm.dispose(); } catch { /* */ }
      }
      this.wasm = null;
      this.mem = null;
      this.memBuf = null;
      this.outL = null;
      this.outR = null;
      this.meters = null;
      this.staging = null;
      this.feed = null;
      this.helpers = null;
      this.playing = false;
      this.motion = []; this.base = []; this.motionCount = 0;
      this.disposed = true;
      return;
    }
    if (msg.type === 'init') {
      try {
        const { instance } = await WebAssembly.instantiate(msg.wasmBytes, {});
        const ex = instance.exports;
        if (!ex.abi_version || ex.abi_version() !== ABI) {
          this.port.postMessage({ type: 'ready', ok: false,
            error: 'preview_dsp.wasm is out of date: run python scripts/setup_skill.py to rebuild it' });
          return;
        }
        const numStems = Math.min(msg.numStems | 0, ex.max_stems());
        const rc = ex.init(sampleRate | 0, numStems, msg.maxSamples | 0);
        if (rc !== 0) {
          this.port.postMessage({ type: 'ready', ok: false, error: 'wasm init returned ' + rc });
          return;
        }
        this.wasm = ex;
        this.mem = ex.memory;
        this.memBuf = null;
        this.numStems = numStems;
        this.chunkFrames = ex.chunk_frames();
        this.staging = null;
        this.metersCopy = new Float32Array(Math.max(1, numStems));
        this.feed = new StemFeed(ex, sampleRate, (m) => this.port.postMessage(m));
        this.disposed = false;
        this.telemTick = 0;
        this._syncViews();
        this.port.postMessage({ type: 'ready', ok: true });
      } catch (err) {
        this.port.postMessage({ type: 'ready', ok: false, error: String(err) });
      }
      return;
    }
    if (!this.wasm) return;

    switch (msg.type) {
      case 'stem': {
        this.feed.add(msg);
        break;
      }
      case 'clear': {
        this.feed.clear(msg.stemIdx | 0);
        break;
      }
      case 'helpers': {
        // ABI 13: the render-ahead workers' rings ([] turns them off); their blocks join this engine's before decode
        const rings = msg.rings || [];
        if (!rings.length || !msg.ctl) {
          this.helpers = null; this.ctl = null; this.wasm.set_import(0);
          break;
        }
        const xl = this.wasm.xport_len();
        this.helpers = rings.map((r) => ({ blocks: new Float32Array(r.blocks), pos: new Float64Array(r.pos) }))
          .filter((h) => h.blocks.length === RING * xl && h.pos.length === RING);
        this.ctl = { gen: new Int32Array(msg.ctl, 0, 2), pos: new Float64Array(msg.ctl, 8, 2) };
        this.xlen = xl;
        this.wasm.set_import(this.helpers.length ? 1 : 0);
        this.importView = null;
        break;
      }
      case 'poses': {
        const items = msg.items;
        for (let i = 0; i < items.length; i++) {
          const p = items[i];
          this.base[p[0] | 0] = [p[4], p[5] ? 1 : 0];
          if (this.motion[p[0] | 0]) continue;      // a moving part's pose comes from its track, each quantum
          this.wasm.set_stem_pose(p[0] | 0, p[1], p[2], p[3], p[4], p[5] ? 1 : 0, p[6] || 0);
        }
        if (this.motionCount) this._applyMotion();
        break;
      }
      case 'motion': {
        const idx = msg.stemIdx | 0;
        if (msg.clear) this.motion[idx] = undefined;
        else this.motion[idx] = { hz: msg.hz, az: msg.az, el: msg.el, dist: msg.dist, send: msg.send, gain: msg.gain || null, n: msg.az.length };
        this.motionCount = this.motion.filter(Boolean).length;
        if (this.motionCount) this._applyMotion();
        break;
      }
      case 'chain': {
        // a part's own EQ and compressor, replaced whole between two render quanta (never half-applied)
        const idx = msg.stemIdx | 0;
        this.wasm.stem_eq_clear(idx);
        for (const [kind, f, gain, q] of (msg.bands || [])) this.wasm.stem_eq_band(idx, kind >>> 0, f, gain, q);
        const c = msg.comp;
        if (c) this.wasm.set_stem_comp(idx, c.thr, c.ratio, c.attack, c.release, c.pre);
        else this.wasm.set_stem_comp(idx, 0, 1, 1, 1, 1);
        break;
      }
      case 'stemSwell': {
        if (typeof this.wasm.set_stem_swell === 'function') {
          this.wasm.set_stem_swell(msg.stemIdx | 0, +msg.tiltDb || 0, +msg.f0Hz || 220, +msg.expr ?? 0.5);
        }
        break;
      }
      case 'liveNoteOn': {
        if (typeof this.wasm.live_note_on === 'function') {
          this.wasm.live_note_on(msg.midi | 0, +msg.vel || 0.8, (msg.harmonics || 6) | 0, +msg.cutoffHz || 4000);
        }
        break;
      }
      case 'liveNoteOff': {
        if (typeof this.wasm.live_note_off === 'function') {
          this.wasm.live_note_off(msg.midi | 0);
        }
        break;
      }
      case 'graph': {
        // the whole routing graph, replaced between two render quanta: buses (index order; out -1 = the master), their
        // sends and effects, then each part's out and sends. A loop (the page refuses one first) leaves every part on
        // the master, and the page hears so.
        const w = this.wasm;
        w.graph_clear();
        const buses = msg.buses || [], parts = msg.parts || [];
        for (const b of buses) w.graph_bus(+b.gain || 0, b.mute ? 1 : 0, b.out | 0);
        buses.forEach((b, i) => {
          for (const sd of b.sends || []) w.graph_bus_send(i, sd.to >>> 0, +sd.level || 0, sd.pre ? 1 : 0);
          for (const f of b.fx || []) {
            const q = f.p || [];
            w.graph_fx(i, f.kind >>> 0, +q[0] || 0, +q[1] || 0, +q[2] || 0, +q[3] || 0, +q[4] || 0, +q[5] || 0,
              f.mix ?? 1, f.key ?? -1, f.duck ?? -12);
          }
        });
        for (const pt of parts) {
          w.graph_stem_out(pt.idx >>> 0, pt.out | 0);
          for (const sd of pt.sends || []) w.graph_stem_send(pt.idx >>> 0, sd.bus >>> 0, +sd.level || 0, sd.pre ? 1 : 0);
        }
        const rc = buses.length ? w.graph_commit() : 0;
        if (rc < 0) w.graph_clear();
        this.port.postMessage({ type: 'graph-status', ok: rc >= 0, buses: rc });
        break;
      }
      case 'duck': {
        // one gain curve (linear, msg.hz per second) and the stems it ducks; an empty curve turns ducking off
        const g = msg.gain || [];
        const rc = this.wasm.duck_alloc(g.length >>> 0, +msg.hz || 0);
        if (rc > 0) new Float32Array(this.mem.buffer, this.wasm.duck_ptr(), g.length).set(g);
        const on = new Set(rc > 0 ? (msg.stems || []) : []);
        for (let i = 0, n = this.wasm.max_stems(); i < n; i++) this.wasm.set_stem_ducked(i, on.has(i) ? 1 : 0);
        this._syncViews();
        break;
      }
      case 'law': {
        this.wasm.set_distance_law(msg.falloff, msg.ref, msg.damp, msg.minHz);
        break;
      }
      case 'cues': {
        this.wasm.set_height_cue(msg.db, msg.hz, msg.q);
        break;
      }
      case 'room': {
        this.wasm.set_room(msg.rt60, msg.wet);
        break;
      }
      case 'room-external': {
        // the page convolves the send bus (output 1) with the room's own impulse response; the FDN goes idle
        this.wasm.set_room_external(msg.on ? 1 : 0);
        break;
      }
      case 'monitor': {
        // 'layout' (ABI 12): sub 0 the room through the head filters, 1 the fold, 2 mono, 3 one speaker (solo)
        this.wasm.set_monitor(msg.mode === 'headphones' ? 1 : msg.mode === 'layout' ? 2 : 0);
        if (msg.mode === 'layout') this.wasm.set_layout_monitor((msg.sub | 0) >>> 0, (msg.solo | 0) >>> 0);
        break;
      }
      case 'layout-decoder': {
        // [spk][36] AllRAD rows (trims and polarity applied by the page), then [spk][2] fold coefficients
        const spk = msg.speakers | 0;
        let rc = spk > 0 && msg.data && msg.data.length === spk * (this.wasm.binaural_order() + 1) ** 2 + 2 * spk
          ? this.wasm.layout_begin(spk) : -1;
        if (rc === 0) {
          const ptr = this.wasm.layout_ptr();
          new Float32Array(this.mem.buffer, ptr, msg.data.length).set(msg.data);
          rc = this.wasm.layout_commit();
          this.spkView = null;
          this._syncViews();
        }
        this.port.postMessage({ type: 'layout-ready', ok: rc === 0, code: rc, key: msg.key });
        break;
      }
      case 'binaural-filters': {
        // the piece's MagLS decoder, [2][16][taps] f32: copied into the engine and built between two render quanta
        const taps = msg.taps | 0, k = this.wasm.binaural_order() + 1;
        let rc = (msg.channels | 0) === k * k && msg.data && msg.data.length === 2 * k * k * taps
          ? this.wasm.binaural_begin(taps) : -1;
        if (rc === 0) {
          const ptr = this.wasm.binaural_filter_ptr();
          new Float32Array(this.mem.buffer, ptr, msg.data.length).set(msg.data);   // memory may have grown: a fresh view
          rc = this.wasm.binaural_commit();
          this._syncViews();
        }
        this.port.postMessage({ type: 'binaural-ready', ok: rc === 0, code: rc, key: msg.key });
        break;
      }
      case 'rotation': {
        const r = Math.PI / 180;
        this.wasm.set_rotation((+msg.yaw || 0) * r, (+msg.pitch || 0) * r, (+msg.roll || 0) * r);
        break;
      }
      case 'seek': {
        this.wasm.seek(msg.samplePos >>> 0);
        if (this.motionCount) this._applyMotion();
        break;
      }
      case 'play': {
        if (msg.samplePos != null) this.wasm.seek(msg.samplePos >>> 0);
        this.playing = !!msg.playing;
        this.startAt = msg.at || 0;
        this.align = this.playing;
        this.telemTick = 0;
        if (this.motionCount) this._applyMotion();
        break;
      }
    }
  }

  // ABI 13: add every helper's block for this playhead into the engine's import buffer (a helper that has not got
  // there yet adds nothing this block), and tell the helpers where the playhead is.
  _importHelpers(run) {
    const pos = this.wasm.playhead_samples();
    this.ctl.pos[0] = pos;
    this.ctl.pos[1] = run ? 1 : 0;
    Atomics.add(this.ctl.gen, 0, 1);
    Atomics.notify(this.ctl.gen, 0);
    const buf = this.mem.buffer;
    if (!this.importView || this.importView.buffer !== buf) {
      this.importView = new Float32Array(buf, this.wasm.import_ptr(), this.xlen);
    }
    const imp = this.importView;
    imp.fill(0);
    if (!run) return;
    const slot = Math.floor(pos / 128) % RING, xl = this.xlen;
    for (const h of this.helpers) {
      if (h.pos[slot] !== pos) { this.underruns++; continue; }
      const src = h.blocks.subarray(slot * xl, slot * xl + xl);
      for (let i = 0; i < xl; i++) imp[i] += src[i];
    }
  }

  // Every moving part's pose at the playhead, a glide's time constant ahead (the engine glides each pose change with
  // a 15 ms time constant, so aiming that far ahead lands the heard position on the path, not 15 ms behind it).
  _applyMotion() {
    const t = (this.wasm.playhead_samples() + 64) / sampleRate + 0.015;
    for (let i = 0; i < this.motion.length; i++) {
      const m = this.motion[i];
      if (!m) continue;
      const b = this.base[i];
      if (!b) continue;
      const x = Math.max(0, Math.min(m.n - 1, t * m.hz)), j = Math.min(m.n - 2, x | 0), f = m.n > 1 ? x - j : 0;
      const k = m.n > 1 ? j : 0, k1 = m.n > 1 ? j + 1 : 0;
      let da = m.az[k1] - m.az[k];                  // azimuth in radians: the short way round
      if (da > Math.PI) da -= 2 * Math.PI; else if (da < -Math.PI) da += 2 * Math.PI;
      const g = m.gain ? m.gain[k] + (m.gain[k1] - m.gain[k]) * f : 1;     // the score's gain lane on the part's level
      this.wasm.set_stem_pose(i, m.az[k] + da * f, m.el[k] + (m.el[k1] - m.el[k]) * f,
        m.dist[k] + (m.dist[k1] - m.dist[k]) * f, b[0] * g, b[1], m.send[k] + (m.send[k1] - m.send[k]) * f);
    }
  }

  process(_inputs, outputs) {
    if (this.disposed) return false;
    const out = outputs[0];
    if (!out || !out.length) return true;
    const L = out[0];
    const R = out[1];
    if (!this.wasm) {
      L.fill(0);
      if (R) R.fill(0);
      return true;
    }
    if (this.feed.busy) this.feed.pump();
    const run = this.playing && currentTime >= this.startAt;
    if (run && this.align) {
      // this block starts up to a block after startAt: begin it where the song is at its own start time
      this.align = false;
      const late = Math.round((currentTime - this.startAt) * sampleRate);
      if (late > 0 && late < sampleRate) this.wasm.seek(this.wasm.playhead_samples() + late);
    }
    if (run && this.motionCount) this._applyMotion();
    const blockPos = this.wasm.playhead_samples(), blockAt = currentTime;
    if (this.helpers) this._importHelpers(run);
    this.wasm.render_128(run ? 1 : 0);
    this._syncViews();
    if (this.outL && this.outR) {
      L.set(this.outL);
      if (R) R.set(this.outR);
    } else {
      L.fill(0);
      if (R) R.fill(0);
    }
    const bus = outputs[1];
    if (bus && bus.length) {
      if (this.sendL && this.sendR) { bus[0].set(this.sendL); if (bus[1]) bus[1].set(this.sendR); }
      else { bus[0].fill(0); if (bus[1]) bus[1].fill(0); }
    }
    if (this.playing && (++this.telemTick % 8 === 0)) {
      let meters = null;
      if (this.meters && this.metersCopy) {
        this.metersCopy.set(this.meters);
        meters = this.metersCopy;
      }
      let speakers = null;
      if (this.spkView && this.spkCopy) { this.spkCopy.set(this.spkView); speakers = this.spkCopy; }
      this.port.postMessage({ type: 'telemetry', samplePos: blockPos, ctxTime: blockAt, running: run, meters, speakers,
        underruns: this.underruns });
    }
    return true;
  }
}

registerProcessor('musicgen-preview-worklet', MusicgenPreviewWorklet);
