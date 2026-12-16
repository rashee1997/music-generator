// master-worklet.js - the end of the preview's master, as the render's mastering.master_chain ends it:
//   width (mid/side, width_ms) -> mono_below (the side signal under the crossover is removed) -> the loudness gain
//   (target LUFS minus the measured loudness of the mix) -> a look-ahead brickwall limiter at the ceiling.
// It meters BS.1770 loudness (K-weighting, 400 ms blocks every 100 ms, absolute gate -70 LUFS, relative gate -10 LU)
// of what goes in (that sets the gain) and of what comes out (what is heard), and posts both about ten times a second.
// The render measures the whole piece before it sets the gain; the preview learns it as it plays, so the gain settles
// over the first seconds of a play and is kept for the project (audio.js passes the last value back in on load).
// Not the render's limiter: sample peak with 5 ms look-ahead, not oversampled true peak.

function biquad(b0, b1, b2, a1, a2) { return { b0, b1, b2, a1, a2, z1: [0, 0], z2: [0, 0] }; }
function run(f, c, x) {
  const y = f.b0 * x + f.z1[c];
  f.z1[c] = f.b1 * x - f.a1 * y + f.z2[c];
  f.z2[c] = f.b2 * x - f.a2 * y;
  return y;
}
function kWeight(fs) {
  // ITU-R BS.1770-4 stage 1 (high shelf) and stage 2 (high-pass), designed for any sample rate
  let K = Math.tan(Math.PI * 1681.974450955533 / fs);
  const Q1 = 0.7071752369554196, Vh = Math.pow(10, 3.999843853973347 / 20), Vb = Math.pow(Vh, 0.4996667741545416);
  let a0 = 1 + K / Q1 + K * K;
  const s1 = biquad((Vh + Vb * K / Q1 + K * K) / a0, 2 * (K * K - Vh) / a0, (Vh - Vb * K / Q1 + K * K) / a0,
    2 * (K * K - 1) / a0, (1 - K / Q1 + K * K) / a0);
  K = Math.tan(Math.PI * 38.13547087602444 / fs);
  const Q2 = 0.5003270373238773;
  a0 = 1 + K / Q2 + K * K;
  const s2 = biquad(1, -2, 1, 2 * (K * K - 1) / a0, (1 - K / Q2 + K * K) / a0);
  return [s1, s2];
}
function butterLow(fs, hz, q) {
  const w = 2 * Math.PI * Math.min(hz, fs * 0.45) / fs, al = Math.sin(w) / (2 * q), cw = Math.cos(w), a0 = 1 + al;
  return biquad((1 - cw) / 2 / a0, (1 - cw) / a0, (1 - cw) / 2 / a0, -2 * cw / a0, (1 - al) / a0);
}

// a loudness meter: 100 ms sub-blocks, momentary over 4, short-term over 30, integrated by a 0.1 LU histogram
class Meter {
  constructor(fs) {
    this.k = kWeight(fs); this.hop = Math.round(fs * 0.1); this.n = 0; this.acc = 0;
    this.subs = new Float64Array(30); this.si = 0; this.filled = 0;
    this.pow = new Float64Array(1000); this.cnt = new Uint32Array(1000);       // bins from -70 to +30 LUFS
    this.m = -120; this.s = -120; this.i = -120; this.blocks = 0;
  }
  reset() { this.pow.fill(0); this.cnt.fill(0); this.i = -120; this.blocks = 0; }
  push(l, r) {
    let a = run(this.k[1], 0, run(this.k[0], 0, l)), b = run(this.k[1], 1, run(this.k[0], 1, r));
    this.acc += a * a + b * b;
    if (++this.n < this.hop) return;
    this.subs[this.si] = this.acc / this.hop; this.si = (this.si + 1) % 30; this.filled = Math.min(30, this.filled + 1);
    this.n = 0; this.acc = 0;
    const mean = (k) => { let s = 0; const c = Math.min(k, this.filled); for (let j = 1; j <= c; j++) s += this.subs[(this.si - j + 30) % 30]; return c ? s / c : 0; };
    const lu = (p) => (p > 0 ? -0.691 + 10 * Math.log10(p) : -120);
    const pm = mean(4); this.m = lu(pm); this.s = lu(mean(30));
    if (this.filled >= 4 && this.m > -70) {
      const bin = Math.min(999, Math.floor((this.m + 70) * 10));
      this.pow[bin] += pm; this.cnt[bin]++; this.blocks++;
      let p = 0, c = 0;
      for (let j = 0; j < 1000; j++) { p += this.pow[j]; c += this.cnt[j]; }
      const rel = lu(p / c) - 10, from = Math.max(0, Math.floor((rel + 70) * 10));
      p = 0; c = 0;
      for (let j = from; j < 1000; j++) { p += this.pow[j]; c += this.cnt[j]; }
      this.i = c ? lu(p / c) : -120;
    }
  }
}

class MasterProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    const fs = sampleRate;
    this.inM = new Meter(fs); this.outM = new Meter(fs);
    this.target = -16; this.ceiling = Math.pow(10, -1.5 / 20); this.match = true;
    this.width = 1; this.mono = null;
    this.gainDb = null; this.g = 1;                         // the loudness gain now (linear), moving toward gainDb
    this.L = Math.max(16, Math.round(fs * 0.005));          // 5 ms look-ahead
    const n = this.L + 1;
    this.dl = new Float32Array(n); this.dr = new Float32Array(n); this.di = 0;
    this.req = new Float32Array(n); this.box = new Float32Array(this.L); this.bi = 0; this.bsum = this.L;
    this.box.fill(1);
    this.rel = Math.exp(-1 / (fs * 0.06)); this.env = 1;
    this.glide = Math.exp(-1 / (fs * 0.8));
    this.tick = 0; this.reduction = 0;
    this.port.onmessage = (e) => this._msg(e.data);
  }
  _msg(d) {
    if (d.type === 'config') {
      if (d.target != null) this.target = d.target;
      if (d.ceiling_db != null) this.ceiling = Math.pow(10, d.ceiling_db / 20);
      if (d.match != null) this.match = !!d.match;
      this.width = d.width == null ? 1 : +d.width;
      this.mono = d.mono_below ? [butterLow(sampleRate, d.mono_below, 0.5412), butterLow(sampleRate, d.mono_below, 1.3066)] : null;
      if (d.gain_db != null && this.gainDb == null) { this.gainDb = d.gain_db; this.g = Math.pow(10, d.gain_db / 20); }
    } else if (d.type === 'reset') { this.inM.reset(); this.outM.reset(); }
    else if (d.type === 'dispose') this.dead = true;
  }
  process(ins, outs) {
    if (this.dead) return false;
    const i = ins[0], o = outs[0];
    if (!o || !o.length) return true;
    const xl = i && i[0], xr = i && (i[1] || i[0]), yl = o[0], yr = o[1] || o[0], N = yl.length;
    for (let n = 0; n < N; n++) {
      let l = xl ? xl[n] : 0, r = xr ? xr[n] : 0;
      if (this.width !== 1) { const m = (l + r) / 2, s = (l - r) / 2 * this.width; l = m + s; r = m - s; }
      if (this.mono) { const s = run(this.mono[1], 0, run(this.mono[0], 0, (l - r) / 2)); l -= s; r += s; }
      this.inM.push(l, r);
      // gain toward the target, slowly (0.8 s) so a settling measurement never pumps
      const want = this.match && this.gainDb != null ? Math.pow(10, Math.max(-30, Math.min(30, this.gainDb)) / 20) : (this.match ? this.g : 1);
      this.g = want + (this.g - want) * this.glide;
      l *= this.g; r *= this.g;
      // look-ahead limiter: the gain each sample needs, its minimum over the look-ahead, released, then box-smoothed
      const pk = Math.max(Math.abs(l), Math.abs(r));
      this.req[this.di] = pk > this.ceiling ? this.ceiling / pk : 1;
      this.dl[this.di] = l; this.dr[this.di] = r;
      let mn = 1; for (let k = 0; k < this.req.length; k++) if (this.req[k] < mn) mn = this.req[k];
      this.env = mn < this.env ? mn : mn + (this.env - mn) * this.rel;
      this.bsum += this.env - this.box[this.bi]; this.box[this.bi] = this.env; this.bi = (this.bi + 1) % this.L;
      const gl = Math.min(1, this.bsum / this.L);       // reaches the needed gain by the time the peak comes out
      this.di = (this.di + 1) % this.req.length;
      const ol = this.dl[this.di] * gl, or = this.dr[this.di] * gl;       // the oldest sample: L samples late
      yl[n] = ol; if (o[1]) yr[n] = or;
      this.outM.push(ol, or);
      if (gl < 1) this.reduction = Math.max(this.reduction, -20 * Math.log10(gl));
    }
    let b = 0; for (let k = 0; k < this.L; k++) b += this.box[k]; this.bsum = b;     // no drift in the running sum
    // the gain the render would set: target minus the mix's integrated loudness, once 3 s of it is measured
    if (this.inM.blocks >= 30 && this.inM.i > -70) this.gainDb = this.target - this.inM.i;
    if (++this.tick >= Math.round(sampleRate / 128 / 10)) {
      this.tick = 0;
      this.port.postMessage({ type: 'meters', m: this.outM.m, s: this.outM.s, i: this.outM.i, in_i: this.inM.i,
        gain_db: this.gainDb, applied_db: 20 * Math.log10(this.g || 1e-9), limit_db: this.reduction, target: this.target });
      this.reduction = 0;
    }
    return true;
  }
}
registerProcessor('musicgen-master', MasterProcessor);
