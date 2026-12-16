// peaks.js - a waveform's outline, worked out once per decoded buffer and drawn at any zoom.
//
// peaksOf(buf) keeps the largest |sample| of every block of BLOCK samples, over all channels (every other sample is
// read: an outline, not a meter). drawWave() draws it mirrored around a lane's centre, one column per pixel, from
// whichever block range a pixel covers. Both the timeline lanes and the clip view use it.
export const BLOCK = 256;
const cache = new WeakMap();

// A long buffer is scanned in slices of about SLICE_MS between frames, so opening a project never holds the page's
// thread for the whole stem: peaksOf() answers null until the outline is ready, then calls every onPeaks listener
// (the timeline redraws). A short buffer is still answered at once.
const SYNC_MAX = 1 << 19, SLICE_MS = 6, pending = new WeakSet(), listeners = new Set();
// The same outline from planar channel data, written so it can run in a worker (the packing worker already reads every
// sample): peakBlocks(channels) -> Float32Array, equal to what peaksOf computes.
export function peakBlocks(chans, BLOCK) {
  let len = 0; for (const d of chans) if (d && d.length > len) len = d.length;
  const n = Math.ceil(len / BLOCK), out = new Float32Array(n);
  for (const d of chans) {
    if (!d || !d.length) continue;
    for (let b = 0; b < n; b++) {
      let m = out[b];
      const e = Math.min(d.length, (b + 1) * BLOCK);
      for (let i = b * BLOCK; i < e; i += 2) { const v = d[i] < 0 ? -d[i] : d[i]; if (v > m) m = v; }
      out[b] = m;
    }
  }
  return out;
}

// An outline computed elsewhere (the packing worker) for this buffer: used unless one is already there.
export function setPeaks(buf, blocks) {
  if (!buf || cache.has(buf) || !blocks || blocks.length !== Math.ceil(buf.length / BLOCK)) return;
  finish(buf, blocks);
  for (const fn of listeners) { try { fn(); } catch { /* */ } }
}

// A released stem keeps its outline: the stand-in that replaces its decoded buffer (and the buffer decoded again later)
// shares the one already worked out.
export function hasPeaks(buf) { return cache.has(buf); }
export function carryPeaks(from, to) { const p = cache.get(from); if (p && !cache.has(to)) cache.set(to, p); return !!p; }

export function onPeaks(fn) { listeners.add(fn); return () => listeners.delete(fn); }

function scan(buf, out, c, b0, n, until) {
  const d = buf.getChannelData(c);
  if (!d || !d.length) return n;
  let b = b0;
  for (; b < n; b++) {
    let m = out[b];
    const e = Math.min(d.length, (b + 1) * BLOCK);
    for (let i = b * BLOCK; i < e; i += 2) { const v = d[i] < 0 ? -d[i] : d[i]; if (v > m) m = v; }
    out[b] = m;
    if (until && (b & 63) === 63 && performance.now() > until) return b + 1;
  }
  return n;
}

function finish(buf, out) {
  const p = { blocks: out, rate: buf.sampleRate / BLOCK, length_s: buf.length / buf.sampleRate };
  cache.set(buf, p);
  return p;
}

export function peaksOf(buf) {
  if (!buf || typeof buf.getChannelData !== 'function' || !buf.length) return null;
  const hit = cache.get(buf);
  if (hit) return hit;
  const n = Math.ceil(buf.length / BLOCK), out = new Float32Array(n), chans = buf.numberOfChannels || 1;
  if (buf.length <= SYNC_MAX || typeof setTimeout !== 'function') {
    for (let c = 0; c < chans; c++) scan(buf, out, c, 0, n, 0);
    return finish(buf, out);
  }
  if (pending.has(buf)) return null;
  pending.add(buf);
  let c = 0, b = 0;
  const step = () => {
    const until = performance.now() + SLICE_MS;
    if (cache.has(buf)) { pending.delete(buf); return; }      // the packing worker got there first
    while (c < chans && performance.now() < until) {
      b = scan(buf, out, c, b, n, until);
      if (b >= n) { c++; b = 0; }
    }
    if (c < chans) { setTimeout(step, 0); return; }
    pending.delete(buf);
    finish(buf, out);
    for (const fn of listeners) { try { fn(); } catch { /* a listener must not stop the others */ } }
  };
  setTimeout(step, 0);
  return null;
}

// The largest peak between two times in the buffer (seconds); 0 outside it.
export function peakIn(p, s0, s1) {
  if (!p) return 0;
  const n = p.blocks.length;
  let i0 = Math.floor(s0 * p.rate), i1 = Math.ceil(s1 * p.rate);
  if (i1 <= 0 || i0 >= n) return 0;
  i0 = Math.max(0, i0); i1 = Math.min(n, Math.max(i0 + 1, i1));
  let m = 0;
  for (let i = i0; i < i1; i++) if (p.blocks[i] > m) m = p.blocks[i];
  return m;
}

// Draw `p` between pixels x0..x1 of a lane (top y, height hh): pixel x plays buffer time T(x) - start + offset.
// Levels are shown on a gentle curve so quiet passages still read (a commercial DAW's "log" waveform view).
export function drawWave(g, p, { x0, x1, y, hh, T, start = 0, offset = 0, color = 'rgba(255,255,255,0.6)', alpha = 1 }) {
  if (!p || x1 <= x0 || hh < 4) return;
  const mid = y + hh / 2, amp = hh / 2 - 1;
  g.globalAlpha = alpha; g.fillStyle = color;
  for (let x = Math.floor(x0); x < x1; x++) {
    const a = T(x) - start + offset, b = T(x + 1) - start + offset;
    if (b <= 0 || a >= p.length_s) continue;
    const pk = peakIn(p, a, b);
    if (pk <= 0.0005) continue;
    const v = Math.min(1, Math.sqrt(pk));                     // 0.25 (-12 dB) draws at half the height
    g.fillRect(x, mid - v * amp, 1, Math.max(1, 2 * v * amp));
  }
  g.globalAlpha = 1;
}
