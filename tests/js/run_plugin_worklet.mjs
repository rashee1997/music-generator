// run_plugin_worklet.mjs - runs mixer-ui/web/js/plugin-worklet.js in Node with a stand-in for the AudioWorklet
// globals, so a plugin's WebAssembly build is heard exactly as the page plays it.
// usage: node run_plugin_worklet.mjs plugin.wasm in.f32 out.f32 sampleRate frames params-json
// in.f32 / out.f32: interleaved stereo float32. Prints {errors: [...]} as JSON.
import { readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import path from 'node:path';

const [wasmPath, inPath, outPath, sr, frames, params] = process.argv.slice(2);
const errors = [];
let Processor = null;
globalThis.sampleRate = +sr;
globalThis.AudioWorkletProcessor = class { constructor() { this.port = { postMessage: (m) => errors.push(m), onmessage: null }; } };
globalThis.registerProcessor = (name, cls) => { if (name === 'mgp-plugin') Processor = cls; };
const here = path.dirname(fileURLToPath(import.meta.url));
await import(pathToFileURL(path.join(here, '..', '..', 'mixer-ui', 'web', 'js', 'plugin-worklet.js')).href);

const bytes = readFileSync(wasmPath);
const node = new Processor({ processorOptions: { bytes: bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.length), id: 'test', params: JSON.parse(params) } });
const raw = readFileSync(inPath);
const x = new Float32Array(raw.buffer, raw.byteOffset, raw.length / 4);
const n = +frames, y = new Float32Array(2 * n);
for (let a = 0; a < n; a += 128) {
  const m = Math.min(128, n - a);
  const ins = [new Float32Array(m), new Float32Array(m)], outs = [new Float32Array(m), new Float32Array(m)];
  for (let i = 0; i < m; i++) { ins[0][i] = x[2 * (a + i)]; ins[1][i] = x[2 * (a + i) + 1]; }
  node.process([ins], [outs]);
  for (let i = 0; i < m; i++) { y[2 * (a + i)] = outs[0][i]; y[2 * (a + i) + 1] = outs[1][i]; }
}
writeFileSync(outPath, Buffer.from(y.buffer));
console.log(JSON.stringify({ errors }));
