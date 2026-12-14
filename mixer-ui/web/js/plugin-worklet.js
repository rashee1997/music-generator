// plugin-worklet.js - runs one MGP plugin's WebAssembly build (docs/PLUGINS.md, WASM ABI 1) in the audio thread.
//
// processorOptions: {bytes: ArrayBuffer of the .wasm, id, params: [numbers in manifest order]}. The module is
// instantiated with no imports; mgp_init(sampleRate, 128, 2) once, then every render quantum the two channels are
// copied into the plugin's planar buffer, mgp_process(frames) runs in place, and the result is copied out.
// A failing plugin passes its input through and says why once ({type: 'error', message}).
// port messages: {type: 'params', values: [numbers]} sets every parameter; {type: 'reset'} clears its state.

const ABI = 1;
const BLOCK = 128;

class MgpPlugin extends AudioWorkletProcessor {
  constructor(options) {
    super();
    const o = options.processorOptions || {};
    this.id = o.id || '?';
    this.ex = null;
    this.view = null;
    try {
      const inst = new WebAssembly.Instance(new WebAssembly.Module(o.bytes), {});
      const ex = inst.exports;
      for (const k of ['memory', 'mgp_abi_version', 'mgp_init', 'mgp_buffer', 'mgp_set_param', 'mgp_process', 'mgp_reset']) {
        if (!(k in ex)) throw new Error(`missing export ${k}`);
      }
      if (ex.mgp_abi_version() !== ABI) throw new Error(`WASM ABI ${ex.mgp_abi_version()}, the page speaks ${ABI}`);
      if (ex.mgp_init(sampleRate, BLOCK, 2) !== 0) throw new Error(`refused 2 channels at ${sampleRate} Hz`);
      this.ex = ex;
      this._params(o.params || []);
    } catch (e) {
      this._fail(e);
    }
    this.port.onmessage = (ev) => {
      const d = ev.data || {};
      if (!this.ex) return;
      if (d.type === 'params') this._params(d.values || []);
      else if (d.type === 'reset') this.ex.mgp_reset();
    };
  }

  _fail(e) {
    this.ex = null;
    this.port.postMessage({ type: 'error', id: this.id, message: String((e && e.message) || e) });
  }

  _params(values) {
    try { values.forEach((v, i) => this.ex.mgp_set_param(i, +v)); } catch (e) { this._fail(e); }
  }

  _buffer() {
    const mem = this.ex.memory.buffer, ptr = this.ex.mgp_buffer();
    if (!this.view || this.view.buffer !== mem || this.view.byteOffset !== ptr) this.view = new Float32Array(mem, ptr, 2 * BLOCK);
    return this.view;
  }

  process(inputs, outputs) {
    const inp = inputs[0] || [], out = outputs[0] || [];
    const n = (out[0] || inp[0] || { length: 0 }).length;
    const l = inp[0], r = inp[1] || inp[0];
    if (!this.ex || !n) {
      for (let c = 0; c < out.length; c++) { if (inp[c] || l) out[c].set(inp[c] || l); }
      return true;
    }
    try {
      let buf = this._buffer();
      if (l) { buf.set(l, 0); buf.set(r, BLOCK); } else buf.fill(0);
      if (this.ex.mgp_process(n) !== 0) throw new Error('mgp_process failed');
      buf = this._buffer();                       // the plugin may have grown its memory
      if (out[0]) out[0].set(buf.subarray(0, n));
      if (out[1]) out[1].set(buf.subarray(BLOCK, BLOCK + n));
    } catch (e) {
      this._fail(e);
    }
    return true;
  }
}

registerProcessor('mgp-plugin', MgpPlugin);
