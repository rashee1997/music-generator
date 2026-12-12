// colors.js - colours for ambience stems/components, GENERATED from each part's stable id, never a fixed list.
// A project can carry 100+ ambience stems, so there is no palette to run out of or wrap around: the id
// ("amazon_dawn__canopy_air") is hashed (FNV-1a + a splitmix-style scramble so similar names spread, not cluster)
// and the hash drives HSL: hue 0..360, saturation/lightness in bands readable on the dark UI. Deterministic:
// the same stem is the same colour in the timeline, the mixer, the stage and the Ambience designer, every reload.

function hashKey(key) {
  let h = 2166136261 >>> 0;                                  // FNV-1a offset basis
  const s = String(key || '');
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619) >>> 0;                        // FNV prime
  }
  h ^= h >>> 16; h = Math.imul(h, 2246822519) >>> 0;         // scramble: close names land far apart
  h ^= h >>> 13; h = Math.imul(h, 3266489917) >>> 0;
  h ^= h >>> 16;
  return h >>> 0;
}

function hslToHex(hue, sat, li) {                            // hue 0..360, sat/li 0..1 (standard HSL -> RGB)
  const c = (1 - Math.abs(2 * li - 1)) * sat, x = c * (1 - Math.abs((hue / 60) % 2 - 1)), m = li - c / 2;
  const [r, g, b] = hue < 60 ? [c, x, 0] : hue < 120 ? [x, c, 0] : hue < 180 ? [0, c, x]
    : hue < 240 ? [0, x, c] : hue < 300 ? [x, 0, c] : [c, 0, x];
  const px = (v) => Math.round((v + m) * 255).toString(16).padStart(2, '0');
  return `#${px(r)}${px(g)}${px(b)}`;
}

// The colour for one ambience stem/component id (or track name when there is no component id).
export function stemColor(key) {
  const h = hashKey(key);
  const hue = h % 360;
  const sat = 0.55 + ((h >>> 9) % 30) / 100;                 // 55..84%: vivid on dark, never washed out
  const li = 0.52 + ((h >>> 15) % 20) / 100;                 // 52..71%: stays readable for dots, blocks and text accents
  return hslToHex(hue, sat, li);
}

// stemColor as an rgba() fill at a given alpha (for lane/block translucent fills).
export function stemRgba(key, alpha) {
  const hex = stemColor(key);
  const r = parseInt(hex.slice(1, 3), 16), g = parseInt(hex.slice(3, 5), 16), b = parseInt(hex.slice(5, 7), 16);
  return `rgba(${r},${g},${b},${alpha})`;
}
