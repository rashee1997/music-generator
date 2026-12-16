// modelvoice.js - a modelled instrument's note played in the browser (model-worker.js, preview_dsp.wasm), so a key press in
// the designer or the piano roll answers at once instead of waiting for the engine. The note is the engine's own
// (render_note_v2 ported to Rust: the same voices, levels and velocity law), dry and centred; the preset's fx chain and a
// room stay with the engine's render. A preset that asks for what the port lacks answers null and the caller plays the
// engine's render as before.
import { api } from './api.js';

const SR = 44100;
let worker = null, seq = 0;
const waiting = new Map();
const buffers = new Map();       // preset key|pitch|dur|vel -> AudioBuffer
const unported = new Map();      // preset key -> why
const named = new Map();         // synth name -> Promise<preset text | null>

function hash(text) {             // FNV-1a: a short key for a preset's text
  let h = 0x811c9dc5;
  for (let i = 0; i < text.length; i++) { h ^= text.charCodeAt(i); h = Math.imul(h, 0x01000193); }
  return `${(h >>> 0).toString(36)}.${text.length}`;
}

function work() {
  if (worker) return worker;
  worker = new Worker(new URL('./model-worker.js', import.meta.url));
  worker.onmessage = (ev) => {
    const m = ev.data, w = waiting.get(m.id);
    if (!w) return;
    waiting.delete(m.id);
    w(m);
  };
  worker.onerror = () => { for (const w of waiting.values()) w({ type: 'error', error: 'model worker failed' }); waiting.clear(); };
  return worker;
}

function ask(msg) {
  return new Promise((resolve) => {
    const id = ++seq;
    waiting.set(id, resolve);
    const base = (typeof window !== 'undefined' && window.__apiBase) || '';
    work().postMessage({ ...msg, type: 'render', id, wasmUrl: new URL(base + '/wasm/preview_dsp.wasm', location.href).href });
  });
}

/** One note of `preset` (a dict, or its JSON text) as an AudioBuffer, or null when the browser engine cannot play it.
 *  midi may be fractional; dur is the held time in seconds; vel is MIDI velocity 1..127. */
export async function modelNote(ctx, preset, midi, dur, vel) {
  const text = typeof preset === 'string' ? preset : JSON.stringify(preset);
  const key = hash(text);
  if (unported.has(key)) return null;
  const v = Math.max(1, Math.min(127, Math.round(vel)));
  const d = Math.max(0.05, Math.round(dur * 20) / 20);
  const bk = `${key}|${midi}|${d}|${v}`;
  if (buffers.has(bk)) return buffers.get(bk);
  const m = await ask({ key, preset: text, midi: +midi, dur: d, vel: v, seed: 0 });
  if (m.type === 'unported') { unported.set(key, m.why); console.info(`[modelvoice] the engine plays this preset: ${m.why.replace(/\n/g, '; ')}`); return null; }
  if (m.type !== 'done') { console.warn('[modelvoice]', m.error); return null; }
  const buf = ctx.createBuffer(2, m.frames, SR);
  buf.copyToChannel(m.left, 0); buf.copyToChannel(m.right, 1);
  if (buffers.size > 400) buffers.delete(buffers.keys().next().value);
  buffers.set(bk, buf);
  return buf;
}

/** Why the browser engine leaves this preset to the engine's render ('' when it plays it). */
export function whyNot(preset) {
  return unported.get(hash(typeof preset === 'string' ? preset : JSON.stringify(preset))) || '';
}

/** The same for a `synth:<name>` part of the score: its preset is read once from the server (design/start reads, it writes nothing). */
export async function modelNoteNamed(ctx, pid, name, midi, dur, vel) {
  if (!named.has(name)) {
    named.set(name, api.design.start(pid, { kind: 'model', from: name })
      .then((r) => (r && r.preset && r.preset.engine === 'instrument/2' ? JSON.stringify(r.preset) : null))
      .catch(() => null));
  }
  const text = await named.get(name);
  return text ? modelNote(ctx, text, midi, dur, vel) : null;
}

/** Render these notes now so the first press of each is instant (the keys of the designer, a part's pitches). */
export async function warm(ctx, preset, pitches, dur, vel) {
  for (const p of pitches) {
    if (await modelNote(ctx, preset, p, dur, vel) == null) return;
  }
}
