// model-worker.js - one note of a modelled instrument (instrument/2) rendered in the browser, for live play: the designer's
// keys and the piano roll. Its own instance of preview_dsp.wasm (scripts/rust_engine/wasm_preview/src/model_voice.rs, the
// port of instrument_engine.render.render_note_v2), apart from the worklet's and the SFZ worker's. One render at a time.
//
// in:  {type: 'render', id, wasmUrl, key, preset (JSON text), midi, dur (s), vel (1..127), seed}
//        `key` names the preset: the same key twice reads its text once
// out: {type: 'done', id, frames, left, right (Float32Array at 44.1 kHz, transferred)}
//      {type: 'unported', id, why}: the preset asks for what the browser engine does not do (the page plays the engine's render)
//      {type: 'error', id, error}
'use strict';

let wasm = null, wasmFrom = '', loadedKey = null, loadedOk = 0, loadedWhy = '';
const enc = new TextEncoder(), dec = new TextDecoder();

async function instance(url) {
  if (wasm && wasmFrom === url) return wasm;
  const res = await fetch(url);
  if (!res.ok) throw new Error(`preview_dsp.wasm: HTTP ${res.status}`);
  const { instance: inst } = await WebAssembly.instantiate(await res.arrayBuffer(), {});
  if (!inst.exports.model_render) throw new Error('preview_dsp.wasm has no model renderer: rebuild it (python scripts/setup_skill.py)');
  wasm = inst.exports; wasmFrom = url; loadedKey = null;
  return wasm;
}

function message(ex) {
  const n = ex.model_msg_len();
  const ptr = ex.model_msg_ptr();
  return n ? dec.decode(new Uint8Array(ex.memory.buffer, ptr, n).slice()) : '';
}

function load(ex, key, text) {
  if (key === loadedKey) return;
  const bytes = enc.encode(text);
  const ptr = ex.model_text_buf(bytes.length);                // may grow the memory: take the view after it
  new Uint8Array(ex.memory.buffer, ptr, bytes.length).set(bytes);
  loadedOk = ex.model_set_preset(bytes.length);
  loadedWhy = loadedOk ? message(ex) : '';
  loadedKey = key;
}

let queue = Promise.resolve();
self.onmessage = (ev) => {
  const m = ev.data;
  if (!m || m.type !== 'render') return;
  queue = queue.then(async () => {
    try {
      const ex = await instance(m.wasmUrl);
      load(ex, m.key, m.preset);
      if (loadedOk === -2) { self.postMessage({ type: 'unported', id: m.id, why: loadedWhy }); return; }
      if (loadedOk !== 0) throw new Error(loadedWhy || 'the preset could not be read');
      const frames = ex.model_render(m.midi, m.dur, m.vel, m.seed >>> 0);
      if (frames < 0) throw new Error('no preset');
      const pl = ex.model_out_ptr(0), pr = ex.model_out_ptr(1);
      const left = new Float32Array(ex.memory.buffer, pl, frames).slice();
      const right = new Float32Array(ex.memory.buffer, pr, frames).slice();
      self.postMessage({ type: 'done', id: m.id, frames, left, right }, [left.buffer, right.buffer]);
    } catch (e) {
      self.postMessage({ type: 'error', id: m.id, error: String((e && e.message) || e) });
    }
  });
};
