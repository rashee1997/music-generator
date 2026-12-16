// stem-feed.js - loads stems into a preview_dsp.wasm engine a few chunks per render block, shared by the worklet
// (preview-worklet.js) and the render-ahead workers (render-worker.js).
//
// A short stem is copied in whole. A long one (ABI 13) is streamed: the engine holds a window of WINDOW_S around the
// playhead (LAG_S behind it, the rest ahead), and the window slides as the song plays, so the engine's memory (which a
// WebAssembly instance can never give back) stays a few MB per part however long the song is. The stem's 16-bit
// frames stay here, in JavaScript, where a replaced stem is freed. A seek outside the window refills it within a few
// blocks (8 chunks of 16384 frames per block).

export const STREAM_MIN_S = 30;   // a stem longer than this is streamed
export const WINDOW_S = 12;       // frames the engine holds per streamed stem
export const LAG_S = 1;           // of which this much behind the playhead
const CHUNKS_PER_BLOCK = 8;

export class StemFeed {
  // wasm: the engine's exports; sr: the sample rate; post(msg): to the page ('stem-ready', 'stem-error')
  constructor(wasm, sr, post) {
    this.wasm = wasm;
    this.sr = sr;
    this.post = post;
    this.chunkFrames = wasm.chunk_frames();
    this.items = [];               // [{idx, data, channels, frames, start, stream, win0, have, ready}]
    this.memBuf = null;
    this.staging = null;
  }

  _view() {
    const buf = this.wasm.memory.buffer;
    if (buf !== this.memBuf) {
      this.memBuf = buf;
      this.staging = new Int16Array(buf, this.wasm.stem_chunk_ptr(), this.chunkFrames * 2);
    }
    return this.staging;
  }

  add(msg) {
    const idx = msg.stemIdx | 0;
    const channels = msg.channels === 2 ? 2 : 1;
    const frames = (msg.data.length / channels) | 0;
    const start = msg.start >>> 0;
    this.items = this.items.filter((p) => p.idx !== idx);       // a reload replaces a half-copied or streamed stem
    const stream = frames > STREAM_MIN_S * this.sr && typeof this.wasm.stem_stream_begin === 'function';
    const win = Math.round(WINDOW_S * this.sr);
    const rc = stream
      ? this.wasm.stem_stream_begin(idx, start, frames, channels, msg.scale, win)
      : this.wasm.stem_begin(idx, start, frames, channels, msg.scale);
    if (rc !== 0) { this.post({ type: 'stem-error', stemIdx: idx, code: rc }); return; }
    // a streamed stem starts its window where the playhead is now
    const win0 = stream ? this._want0(start) : 0;
    if (stream && win0 > 0) this.wasm.stem_window(idx, win0);
    this.items.push({ idx, data: msg.data, channels, frames, start, stream, win0, have: win0, ready: false, win });
  }

  clear(idx) {
    this.items = this.items.filter((p) => p.idx !== idx);
    this.wasm.stem_clear(idx);
  }

  _want0(start) {
    const rel = Math.max(0, this.wasm.playhead_samples() - start);
    return Math.max(0, rel - Math.round(LAG_S * this.sr));
  }

  // Once per render block: finish copies, then keep every streamed window around the playhead.
  pump() {
    let budget = CHUNKS_PER_BLOCK;
    for (let i = 0; i < this.items.length && budget > 0; i++) {
      const p = this.items[i];
      if (p.stream && p.ready) {
        const rel = Math.max(0, this.wasm.playhead_samples() - p.start);
        const want0 = Math.min(p.frames, this._want0(p.start));
        if (rel < p.win0 || rel > p.have || want0 - p.win0 > p.win / 4) {
          const n = this.wasm.stem_window(p.idx, want0);
          p.win0 = want0;
          p.have = want0 + Math.max(0, n);
        }
      }
      const end = p.stream ? Math.min(p.frames, p.win0 + p.win) : p.frames;
      let failed = false;
      while (budget > 0 && p.have < end) {
        const n = Math.min(this.chunkFrames, end - p.have);
        this._view().set(p.data.subarray(p.have * p.channels, (p.have + n) * p.channels));
        if (this.wasm.stem_append(p.idx, n) < 0) { failed = true; break; }
        p.have += n;
        budget--;
      }
      if (failed) {
        this.items.splice(i--, 1);
        this.post({ type: 'stem-error', stemIdx: p.idx, code: -3 });
        continue;
      }
      if (!p.ready && p.have >= end) {
        this.wasm.stem_end(p.idx);
        p.ready = true;
        this.post({ type: 'stem-ready', stemIdx: p.idx });
        if (!p.stream) { this.items.splice(i--, 1); }   // a whole stem is in: its frames are no longer needed here
      }
    }
  }

  get busy() { return this.items.length > 0; }
}
