// sfz-worker.js - an SFZ part rendered in the browser (Web Worker) from the saved score, with no engine render or
// stem on disk: its own instance of preview_dsp.wasm (scripts/rust_engine/wasm_preview/src/sfz_preview.rs, sfz_core), apart
// from the worklet's. One render at a time, in the order asked.
//
// in:  {type: 'render', id, wasmUrl, sampleUrl, answer, budgetMb}
//        answer is POST /api/project/<p>/sfz/preview (mixer-ui/api/sfzpreview.py): {parts: [{library, patch, text,
//        spec, dyn_hop, dyn, rand}], gain}; sampleUrl is GET /api/project/<p>/sfz/sample (?lib=&path=)
//      {type: 'decoded', reqId, pcm (Float32Array interleaved), channels, fs} or {type: 'decoded', reqId, error}:
//        the page's answer to a 'decode' (the worker has no decodeAudioData)
//      {type: 'forget'}: drop every decoded sample
// out: {type: 'done', id, frames, data (Float32Array, stereo interleaved, transferred)}
//      {type: 'error', id, error}
//      {type: 'decode', reqId, bytes}: a FLAC/OGG/AIFF sample for the page to decode (a WAV is decoded here)
//      {type: 'progress', id, done, total}: samples fetched
'use strict';

let wasm = null, wasmFrom = '';
let queue = Promise.resolve();
const pending = new Map();
let reqSeq = 0;
const FETCH_POOL = 6;
const enc = new TextEncoder(), dec = new TextDecoder();

async function instance(url) {
  if (wasm && wasmFrom === url) return wasm;
  const res = await fetch(url);
  if (!res.ok) throw new Error(`preview_dsp.wasm: HTTP ${res.status}`);
  const { instance: inst } = await WebAssembly.instantiate(await res.arrayBuffer(), {});
  if (!inst.exports.sfz_plan) throw new Error('preview_dsp.wasm has no SFZ renderer: rebuild it (python scripts/setup_skill.py)');
  wasm = inst.exports; wasmFrom = url;
  return wasm;
}

const u8 = () => new Uint8Array(wasm.memory.buffer);   // a fresh view after every call: memory may have grown

function lastText() {
  const p = wasm.sfz_text_out_ptr(), n = wasm.sfz_text_out_len();
  return n ? dec.decode(u8().slice(p, p + n)) : '';
}

function putBytes(bytes) {
  const p = wasm.sfz_text_buf(bytes.length);
  u8().set(bytes, p);
  return bytes.length;
}

function setText(slot, s) {
  if (wasm.sfz_set_text(slot, putBytes(enc.encode(s))) < 0) throw new Error(`text slot ${slot}`);
}

function setF64(slot, b64) {
  const bin = atob(b64 || '');
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const n = bytes.length >> 3;
  const p = wasm.sfz_f64_buf(slot, n);
  u8().set(bytes.subarray(0, n * 8), p);      // little-endian <f8, the layout wasm reads
}

function decodeOnPage(bytes) {
  const reqId = ++reqSeq;
  return new Promise((resolve, reject) => {
    pending.set(reqId, { resolve, reject });
    self.postMessage({ type: 'decode', reqId, bytes }, [bytes.buffer]);
  });
}

async function loadSample(sampleUrl, lib, path) {
  const q = new URLSearchParams({ lib, path });
  const res = await fetch(`${sampleUrl}?${q}`);
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try { msg = (await res.json()).error || msg; } catch { /* */ }
    throw new Error(`${path}: ${msg}`);
  }
  const bytes = new Uint8Array(await res.arrayBuffer());
  const wav = bytes.length > 12 && dec.decode(bytes.subarray(0, 4)) === 'RIFF' && dec.decode(bytes.subarray(8, 12)) === 'WAVE';
  return wav ? { path, wav: bytes } : { path, pcm: await decodeOnPage(bytes) };
}

// hand one fetched sample to wasm (one at a time: slot 3 and the text buffer are shared)
function keep(got) {
  setText(3, got.path);
  let r;
  if (got.wav) {
    r = wasm.sfz_sample_wav(putBytes(got.wav));
  } else {
    const { pcm, channels, fs } = got.pcm;
    const frames = Math.floor(pcm.length / Math.max(1, channels));
    const p = wasm.sfz_sample_pcm(frames, channels, fs);
    new Float32Array(wasm.memory.buffer, p, frames * channels).set(pcm.subarray(0, frames * channels));
    r = wasm.sfz_sample_commit(-1, -1);
  }
  if (r < 0) throw new Error(`${got.path}: ${lastText()}`);
}

async function renderPart(part, sampleUrl, id, progress) {
  setText(0, part.text);
  setText(1, part.patch);
  setText(2, part.spec);
  setF64(0, part.dyn);
  setF64(1, part.rand);
  wasm.sfz_set_dyn_hop(part.dyn_hop | 0);
  const missing = wasm.sfz_plan();
  if (missing < 0) throw new Error(lastText() || 'the SFZ part could not be planned');
  const paths = missing ? lastText().split('\n').filter(Boolean) : [];
  progress.total += paths.length;
  // fetch over a pool, but hand each to wasm as it lands (decoded PCM never waits in JS for the whole set)
  let next = 0;
  const one = async () => {
    while (next < paths.length) {
      const got = await loadSample(sampleUrl, part.library, paths[next++]);
      keep(got);
      progress.done++;
      self.postMessage({ type: 'progress', id, done: progress.done, total: progress.total });
    }
  };
  await Promise.all(Array.from({ length: Math.min(FETCH_POOL, paths.length) }, one));
  // the plan is made again by sfz_render with every sample in: the inputs (slots 0-2, dyn, rand) are still set
  const frames = wasm.sfz_render();
  if (frames < 0) throw new Error(lastText() || 'the SFZ part could not be rendered');
  const out = new Float32Array(wasm.memory.buffer, wasm.sfz_out_ptr(), frames * 2).slice();
  wasm.sfz_release();
  return out;
}

async function render(msg) {
  const { id } = msg;
  const answer = msg.answer !== undefined ? msg.answer : JSON.parse(msg.answerText);      // the page hands the response text over unparsed
  try {
    await instance(msg.wasmUrl);
    if (msg.budgetMb) wasm.sfz_set_budget_mb(msg.budgetMb | 0);
    const parts = (answer && answer.parts) || [];
    if (!parts.length) throw new Error('the part has no SFZ notes');
    const gain = Number.isFinite(+answer.gain) ? +answer.gain : 1;
    const progress = { done: 0, total: 0 };
    let mix = null;
    for (const part of parts) {                 // divisi and articulations: one render each, summed
      const y = await renderPart(part, msg.sampleUrl, id, progress);
      if (!mix || y.length > mix.length) { const m = new Float32Array(y.length); if (mix) m.set(mix); mix = m; }
      for (let i = 0; i < y.length; i++) mix[i] += y[i] * gain;
    }
    const frames = mix.length >> 1, l = new Float32Array(frames), r = new Float32Array(frames);
    for (let i = 0; i < frames; i++) { l[i] = mix[2 * i]; r[i] = mix[2 * i + 1]; }      // planar here, so the page only copies into the buffer
    self.postMessage({ type: 'done', id, frames, l, r }, [l.buffer, r.buffer]);
  } catch (e) {
    try { wasm && wasm.sfz_release(); } catch { /* */ }
    self.postMessage({ type: 'error', id, error: String((e && e.message) || e) });
  }
}

self.onmessage = (ev) => {
  const msg = ev.data || {};
  if (msg.type === 'decoded') {
    const p = pending.get(msg.reqId);
    if (!p) return;
    pending.delete(msg.reqId);
    if (msg.error) p.reject(new Error(msg.error));
    else p.resolve({ pcm: msg.pcm, channels: msg.channels, fs: msg.fs });
  } else if (msg.type === 'render') {
    queue = queue.then(() => render(msg));      // sequential: one instance, one set of input slots
  } else if (msg.type === 'forget') {
    queue = queue.then(() => { if (wasm) wasm.sfz_forget(); });
  }
};
