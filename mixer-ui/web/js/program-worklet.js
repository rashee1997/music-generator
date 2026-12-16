// The film cue's program bus as an AudioWorkletProcessor: its own instance of preview_dsp.wasm (ABI 7), the
// `program_*` calls of scripts/rust_engine/wasm_preview/src/program.rs.
//
// Input 0 is the mixer's whole output (after its master chain). The engine carves and splits it, ducks each part by
// the render's own curves at the playhead, adds the guide voice and meters the result (BS.1770). The transport is
// the page's: 'play' and 'seek' carry the same sample position and start time the preview worklet gets.
// No allocations in process() beyond the telemetry message.

const ABI = 11;
const CHUNKS_PER_QUANTUM = 8;

class MusicgenProgramWorklet extends AudioWorkletProcessor {
  constructor() {
    super();
    this.wasm = null; this.memBuf = null;
    this.inL = null; this.inR = null; this.outL = null; this.outR = null; this.meters = null; this.staging = null;
    this.copy = new Float32Array(8);
    this.pending = null;          // {data, channels, frames, done} the guide while it is copied in
    this.playing = false; this.startAt = 0; this.tick = 0; this.disposed = false;
    this.port.onmessage = (ev) => this._onMessage(ev.data);
  }

  _views() {
    const buf = this.wasm.memory.buffer;
    if (buf === this.memBuf) return;
    this.memBuf = buf;
    const w = this.wasm;
    this.inL = new Float32Array(buf, w.program_in_left_ptr(), 128);
    this.inR = new Float32Array(buf, w.program_in_right_ptr(), 128);
    this.outL = new Float32Array(buf, w.program_out_left_ptr(), 128);
    this.outR = new Float32Array(buf, w.program_out_right_ptr(), 128);
    this.meters = new Float32Array(buf, w.program_meters_ptr(), 8);
    this.staging = new Int16Array(buf, w.program_chunk_ptr(), 16384 * 2);
  }

  async _onMessage(msg) {
    if (!msg || !msg.type) return;
    if (msg.type === 'dispose') { this.wasm = null; this.disposed = true; return; }
    if (msg.type === 'init') {
      try {
        const { instance } = await WebAssembly.instantiate(msg.wasmBytes, {});
        const ex = instance.exports;
        if (!ex.abi_version || ex.abi_version() !== ABI || !ex.program_init) {
          this.port.postMessage({ type: 'ready', ok: false,
            error: 'preview_dsp.wasm has no program bus: run python scripts/setup_skill.py to rebuild it' });
          return;
        }
        if (ex.program_init(sampleRate | 0) !== 0) {
          this.port.postMessage({ type: 'ready', ok: false, error: 'program bus init failed' });
          return;
        }
        this.wasm = ex; this.memBuf = null; this._views();
        this.port.postMessage({ type: 'ready', ok: true });
      } catch (err) {
        this.port.postMessage({ type: 'ready', ok: false, error: String(err) });
      }
      return;
    }
    const w = this.wasm;
    if (!w) return;
    switch (msg.type) {
      case 'curves': {          // {hz, rest, band, shape, pre: [[b0,b1,b2,a0,a1,a2]], split: [...]}
        for (const [which, list] of [[0, msg.pre || []], [1, msg.split || []]]) {
          w.program_sos_clear(which);
          for (const s of list) w.program_sos_push(which, s[0] / s[3], s[1] / s[3], s[2] / s[3], s[4] / s[3], s[5] / s[3]);
        }
        const n = Math.min(msg.rest.length, msg.band.length, msg.shape.length);
        w.program_curves_alloc(n, msg.hz);
        this.memBuf = null; this._views();
        [msg.rest, msg.band, msg.shape].forEach((c, k) => {
          const p = w.program_curve_ptr(k);
          if (p) new Float32Array(this.memBuf, p, n).set(c.subarray ? c.subarray(0, n) : c.slice(0, n));
        });
        break;
      }
      case 'guide': {           // {data: Int16Array interleaved, channels, frames, scale}
        w.program_guide_begin(msg.frames >>> 0, msg.channels | 0, msg.scale);
        this.memBuf = null; this._views();
        this.pending = { data: msg.data, channels: msg.channels | 0, frames: msg.frames >>> 0, done: 0 };
        break;
      }
      case 'set': w.program_set(msg.duck ? 1 : 0, msg.bed, msg.guide); break;
      case 'seek': w.program_seek(msg.samplePos >>> 0); break;
      case 'play': {
        if (msg.samplePos != null) w.program_seek(msg.samplePos >>> 0);
        this.playing = !!msg.playing; this.startAt = msg.at || 0; this.tick = 0;
        break;
      }
    }
  }

  _pump() {
    const p = this.pending;
    for (let k = 0; k < CHUNKS_PER_QUANTUM && p.done < p.frames; k++) {
      const n = Math.min(16384, p.frames - p.done);
      this._views();
      this.staging.set(p.data.subarray(p.done * p.channels, (p.done + n) * p.channels));
      this.wasm.program_guide_append(n);
      p.done += n;
    }
    if (p.done >= p.frames) {
      this.wasm.program_guide_end();
      this.pending = null;
      this.port.postMessage({ type: 'guide-ready' });
    }
  }

  process(inputs, outputs) {
    if (this.disposed) return false;
    const out = outputs[0], inp = inputs[0];
    const L = out[0], R = out[1] || out[0];
    if (!this.wasm) {          // not ready: a wire, so the mix is never cut off
      if (inp && inp[0]) { L.set(inp[0]); R.set(inp[1] || inp[0]); } else { L.fill(0); R.fill(0); }
      return true;
    }
    if (this.pending) this._pump();
    this._views();
    if (inp && inp[0]) { this.inL.set(inp[0]); this.inR.set(inp[1] || inp[0]); } else { this.inL.fill(0); this.inR.fill(0); }
    const run = this.playing && currentTime >= this.startAt;     // never holds for the guide's copy: the mix runs on
    this.wasm.program_render_128(run ? 1 : 0);
    this._views();
    L.set(this.outL); R.set(this.outR);
    if (++this.tick % 8 === 0) {
      this.copy.set(this.meters);
      this.port.postMessage({ type: 'meters', m: this.copy, running: run });
    }
    return true;
  }
}

registerProcessor('musicgen-program-worklet', MusicgenProgramWorklet);
