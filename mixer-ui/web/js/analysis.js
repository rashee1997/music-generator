// analysis.js - what an audition looks like: a level envelope, a spectrogram and four numbers, computed in the page
// from the decoded samples (pure functions; no audio is changed).
//   peak / rms   dBFS of the whole render
//   attack       ms from 10 % to 90 % of the first onset's peak envelope
//   centroid     the spectral centre of mass in Hz, averaged over frames that carry sound (a brightness measure)
//   decay        s from the loudest point until the envelope has fallen 40 dB (or the end: "rings past the end")

function fftInPlace(re, im) {
  const n = re.length;
  for (let i = 1, j = 0; i < n; i++) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) { [re[i], re[j]] = [re[j], re[i]]; [im[i], im[j]] = [im[j], im[i]]; }
  }
  for (let len = 2; len <= n; len <<= 1) {
    const ang = -2 * Math.PI / len, wr = Math.cos(ang), wi = Math.sin(ang);
    for (let i = 0; i < n; i += len) {
      let cr = 1, ci = 0;
      for (let k = 0; k < len / 2; k++) {
        const a = i + k, b = a + len / 2;
        const tr = re[b] * cr - im[b] * ci, ti = re[b] * ci + im[b] * cr;
        re[b] = re[a] - tr; im[b] = im[a] - ti; re[a] += tr; im[a] += ti;
        const nr = cr * wr - ci * wi; ci = cr * wi + ci * wr; cr = nr;
      }
    }
  }
}

export function mono(buf) {
  const n = buf.length, out = new Float32Array(n), ch = buf.numberOfChannels;
  for (let c = 0; c < ch; c++) { const d = buf.getChannelData(c); for (let i = 0; i < n; i++) out[i] += d[i] / ch; }
  return out;
}

// frames x bins of dB magnitudes (Hann window, hop = size / 2), at most `maxFrames` frames
export function spectrogram(x, sr, size = 1024, maxFrames = 320) {
  const hop = Math.max(size / 2, Math.ceil((x.length - size) / maxFrames));
  const win = new Float32Array(size).map((_, i) => 0.5 - 0.5 * Math.cos(2 * Math.PI * i / (size - 1)));
  const frames = [];
  const re = new Float64Array(size), im = new Float64Array(size);
  for (let s = 0; s + size <= x.length; s += hop) {
    for (let i = 0; i < size; i++) { re[i] = x[s + i] * win[i]; im[i] = 0; }
    fftInPlace(re, im);
    const mag = new Float32Array(size / 2);
    for (let k = 0; k < size / 2; k++) mag[k] = 10 * Math.log10((re[k] * re[k] + im[k] * im[k]) / (size * size / 4) + 1e-14);
    frames.push(mag);
  }
  return { frames, hop, size, sr };
}

export function stats(buf) {
  const x = mono(buf), sr = buf.sampleRate;
  let peak = 0, acc = 0;
  for (let i = 0; i < x.length; i++) { const a = Math.abs(x[i]); if (a > peak) peak = a; acc += x[i] * x[i]; }
  const db = (v) => 20 * Math.log10(v + 1e-12);
  // a 5 ms envelope
  const w = Math.max(1, Math.round(sr * 0.005)), env = new Float32Array(Math.ceil(x.length / w));
  for (let j = 0; j < env.length; j++) { let m = 0; for (let i = j * w; i < Math.min(x.length, (j + 1) * w); i++) m = Math.max(m, Math.abs(x[i])); env[j] = m; }
  let top = 0; for (let j = 0; j < env.length; j++) if (env[j] > env[top]) top = j;
  // the first onset: the first frame above 10 % of the peak, then its rise to 90 % of the local peak
  let a10 = 0; while (a10 < env.length && env[a10] < 0.1 * env[top]) a10++;
  let lp = a10; for (let j = a10; j < Math.min(env.length, a10 + Math.round(0.3 / 0.005)); j++) if (env[j] > env[lp]) lp = j;
  let a90 = a10; while (a90 < lp && env[a90] < 0.9 * env[lp]) a90++;
  let d40 = top; while (d40 < env.length && env[d40] > env[top] * 0.01) d40++;
  const sp = spectrogram(x, sr, 2048, 120);
  let cn = 0, cd = 0;
  const loud = Math.max(...sp.frames.map((f) => Math.max(...f)));
  for (const f of sp.frames) {
    if (Math.max(...f) < loud - 40) continue;
    for (let k = 1; k < f.length; k++) { const p = Math.pow(10, f[k] / 10), hz = k * sr / sp.size; cn += p * hz; cd += p; }
  }
  return {
    peakDb: db(peak), rmsDb: 10 * Math.log10(acc / Math.max(1, x.length) + 1e-12),
    attackMs: Math.max(0, (a90 - a10) * 5), centroidHz: cd ? cn / cd : 0,
    decayS: d40 >= env.length ? null : (d40 - top) * 0.005, seconds: x.length / sr,
  };
}

// waveform (top third) and spectrogram (log frequency, below) of `buf` into canvas `cv`; `color` for the waveform
export function drawAudition(cv, buf, color = '#8f9bff') {
  const k = devicePixelRatio || 1, W = Math.max(10, cv.clientWidth), H = Math.max(10, cv.clientHeight);
  cv.width = Math.round(W * k); cv.height = Math.round(H * k);
  const g = cv.getContext('2d'); g.setTransform(k, 0, 0, k, 0, 0);
  g.fillStyle = '#0b0e1a'; g.fillRect(0, 0, W, H);
  if (!buf) return;
  const x = mono(buf), sr = buf.sampleRate, wh = Math.round(H * 0.3);
  g.fillStyle = color;
  const step = Math.max(1, Math.floor(x.length / W));
  for (let px = 0; px < W; px++) {
    let lo = 0, hi = 0; for (let i = px * step; i < Math.min(x.length, (px + 1) * step); i += 2) { if (x[i] < lo) lo = x[i]; if (x[i] > hi) hi = x[i]; }
    g.fillRect(px, wh / 2 - hi * (wh / 2 - 2), 1, Math.max(1, (hi - lo) * (wh / 2 - 2)));
  }
  const sp = spectrogram(x, sr, 1024, Math.min(400, W));
  const top = wh + 2, sh = H - top, fmin = 40, fmax = Math.min(20000, sr / 2);
  const img = g.createImageData(Math.max(1, sp.frames.length), sh);
  const rowBin = new Int32Array(sh);
  for (let r = 0; r < sh; r++) { const f = fmin * Math.pow(fmax / fmin, 1 - r / (sh - 1)); rowBin[r] = Math.min(sp.size / 2 - 1, Math.round(f * sp.size / sr)); }
  sp.frames.forEach((fr, c) => {
    for (let r = 0; r < sh; r++) {
      const v = Math.max(0, Math.min(1, (fr[rowBin[r]] + 100) / 80));          // -100..-20 dB onto 0..1
      const o = (r * img.width + c) * 4;
      img.data[o] = Math.round(255 * Math.min(1, v * 1.6 - 0.3)); img.data[o + 1] = Math.round(255 * v * v * 0.9); img.data[o + 2] = Math.round(255 * Math.min(1, 0.25 + v * 0.9)); img.data[o + 3] = 255;
    }
  });
  const tmp = document.createElement('canvas'); tmp.width = img.width; tmp.height = sh; tmp.getContext('2d').putImageData(img, 0, 0);
  g.imageSmoothingEnabled = true; g.drawImage(tmp, 0, top, W, sh);
  g.fillStyle = 'rgba(230,234,245,.55)'; g.font = '9px system-ui';
  for (const f of [100, 1000, 10000]) { const r = (1 - Math.log(f / fmin) / Math.log(fmax / fmin)) * (sh - 1); g.fillRect(0, top + r, 4, 1); g.fillText(f >= 1000 ? `${f / 1000}k` : String(f), 6, top + r + 3); }
}
