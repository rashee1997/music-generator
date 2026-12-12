// Pure ES module AudioWorkletProcessor for the WASM preview DSP (scripts/rust_engine/wasm_preview).
// No fetch(), TextDecoder, or URL inside the worklet; no allocations in process() beyond the telemetry message.
//
// Stems arrive whole (one transferred Int16Array each, interleaved, scaled by the stem's peak) and are copied into
// the engine a few chunks per render quantum, so loading 20 long stems never stalls the audio thread. While any stem
// is still being copied the transport holds (silence, playhead still), so pressing Play during a load never skips a
// stem's opening; a stem loaded mid-play (a re-render) fades in.

const ABI = 2;
const CHUNKS_PER_QUANTUM = 8;     // 8 x 16384 frames of i16 per 128-sample block: ~0.1 ms of copying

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
    this.pending = [];            // [{idx, data, channels, frames, done}] stems still being copied in
    this.playing = false;
    this.disposed = false;
    this.telemTick = 0;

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
      this.meters = (mp && this.numStems > 0) ? new Float32Array(buf, mp, this.numStems) : null;
      const sp = this.wasm.stem_chunk_ptr();
      this.staging = sp ? new Int16Array(buf, sp, this.chunkFrames * 2) : null;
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
      this.pending = [];
      this.playing = false;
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
        this.pending = [];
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
        const idx = msg.stemIdx | 0;
        const channels = msg.channels === 2 ? 2 : 1;
        const frames = (msg.data.length / channels) | 0;
        this.pending = this.pending.filter((p) => p.idx !== idx);   // a reload replaces a half-copied stem
        const rc = this.wasm.stem_begin(idx, msg.start >>> 0, frames, channels, msg.scale);
        if (rc !== 0) {
          this.port.postMessage({ type: 'stem-error', stemIdx: idx, code: rc });
          break;
        }
        this.pending.push({ idx, data: msg.data, channels, frames, done: 0 });
        break;
      }
      case 'clear': {
        const idx = msg.stemIdx | 0;
        this.pending = this.pending.filter((p) => p.idx !== idx);
        this.wasm.stem_clear(idx);
        break;
      }
      case 'poses': {
        const items = msg.items;
        for (let i = 0; i < items.length; i++) {
          const p = items[i];
          this.wasm.set_stem_pose(p[0] | 0, p[1], p[2], p[3], p[4], p[5] ? 1 : 0, p[6] || 0);
        }
        break;
      }
      case 'law': {
        this.wasm.set_distance_law(msg.falloff, msg.ref, msg.damp, msg.minHz);
        break;
      }
      case 'room': {
        this.wasm.set_room(msg.rt60, msg.wet);
        break;
      }
      case 'seek': {
        this.wasm.seek(msg.samplePos >>> 0);
        break;
      }
      case 'play': {
        if (msg.samplePos != null) this.wasm.seek(msg.samplePos >>> 0);
        this.playing = !!msg.playing;
        this.telemTick = 0;
        break;
      }
    }
  }

  // Copy up to CHUNKS_PER_QUANTUM chunks of the oldest pending stem(s) into the engine.
  _pump() {
    let budget = CHUNKS_PER_QUANTUM;
    while (budget > 0 && this.pending.length) {
      const p = this.pending[0];
      const n = Math.min(this.chunkFrames, p.frames - p.done);
      if (n > 0) {
        this._syncViews();
        this.staging.set(p.data.subarray(p.done * p.channels, (p.done + n) * p.channels));
        if (this.wasm.stem_append(p.idx, n) < 0) {
          this.pending.shift();
          this.port.postMessage({ type: 'stem-error', stemIdx: p.idx, code: -3 });
          continue;
        }
        p.done += n;
        budget--;
      }
      if (p.done >= p.frames) {
        this.wasm.stem_end(p.idx);
        this.pending.shift();
        this.port.postMessage({ type: 'stem-ready', stemIdx: p.idx });
      }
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
    const loading = this.pending.length > 0;
    if (loading) this._pump();
    const samplePos = this.wasm.render_128(this.playing && !loading ? 1 : 0);
    this._syncViews();
    if (this.outL && this.outR) {
      L.set(this.outL);
      if (R) R.set(this.outR);
    } else {
      L.fill(0);
      if (R) R.fill(0);
    }
    if (this.playing && (++this.telemTick % 16 === 0)) {
      let meters = null;
      if (this.meters && this.metersCopy) {
        this.metersCopy.set(this.meters);
        meters = this.metersCopy;
      }
      this.port.postMessage({ type: 'telemetry', samplePos, meters });
    }
    return true;
  }
}

registerProcessor('musicgen-preview-worklet', MusicgenPreviewWorklet);
