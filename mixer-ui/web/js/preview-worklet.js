// Pure ES module AudioWorkletProcessor for WASM preview DSP.
// No fetch(), TextDecoder, or URL inside the worklet; no allocations in process().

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
      const mp = this.wasm.stem_meters_ptr ? this.wasm.stem_meters_ptr() : 0;
      this.outL = lp ? new Float32Array(buf, lp, 128) : null;
      this.outR = rp ? new Float32Array(buf, rp, 128) : null;
      this.meters = (mp && this.numStems > 0) ? new Float32Array(buf, mp, this.numStems) : null;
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
      this.playing = false;
      this.disposed = true;
      return;
    }
    if (msg.type === 'init') {
      try {
        const { instance } = await WebAssembly.instantiate(msg.wasmBytes, {});
        const ex = instance.exports;
        const numStems = msg.numStems | 0;
        const rc = ex.init(sampleRate | 0, numStems, msg.maxSamples | 0);
        if (rc !== 0) {
          this.port.postMessage({ type: 'ready', ok: false, error: 'wasm init returned ' + rc });
          return;
        }
        this.wasm = ex;
        this.mem = ex.memory;
        this.memBuf = null;
        this.numStems = numStems;
        this.metersCopy = new Float32Array(Math.max(1, numStems));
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
        const pcm = msg.pcm;
        const off = msg.offset | 0;
        const total = off + pcm.length;
        const ptr = this.wasm.stem_buf_ptr(msg.stemIdx | 0, total);
        if (!ptr) return;
        this._syncViews();
        const dst = new Float32Array(this.mem.buffer, ptr, total);
        if (off > 0) dst.fill(0, 0, off);
        dst.set(pcm, off);
        break;
      }
      case 'pose': {
        this.wasm.set_stem_pose(
          msg.stemIdx | 0,
          msg.az,
          msg.el,
          msg.dist,
          msg.gain,
          msg.muted ? 1 : 0
        );
        break;
      }
      case 'poses': {
        const items = msg.items;
        for (let i = 0; i < items.length; i++) {
          const p = items[i];
          this.wasm.set_stem_pose(p[0] | 0, p[1], p[2], p[3], p[4], p[5] ? 1 : 0);
        }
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
    const samplePos = this.wasm.render_128(this.playing ? 1 : 0);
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
