// clip_fades.js - modular clip fade in/out. Pure helpers; audio.js applies the gain curve.
export const FADE_DEFAULT = { inS: 0, outS: 0 };
export function fadeGain(t, start, dur, fade) {
  if (!fade) return 1;
  const { inS = 0, outS = 0 } = fade;
  const x = (t - start) / Math.max(0.001, dur);
  let g = 1;
  if (inS > 0) g = Math.min(g, (t - start) / inS);
  if (outS > 0) g = Math.min(g, (start + dur - t) / outS);
  return Math.max(0, Math.min(1, g));
}
export function fadeEnvelope(start, dur, fade, n = 128) {
  const a = new Float32Array(n);
  for (let i = 0; i < n; i++) a[i] = fadeGain(start + (i / (n - 1)) * dur, start, dur, fade);
  return a;
}
