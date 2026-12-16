// theme.js - the page's colours (style.css tokens) for the canvases, which can't use CSS. Read once per drawing.
// read once per drawing: the meters call it for every part on every frame, and each read is a computed-style lookup,
// so it is kept for a moment (a theme change shows within half a second, or at once through invalidatePalette)
let cached = null, cachedAt = 0;
export function invalidatePalette() { cached = null; }
export function palette() {
  const now = performance.now();
  if (cached && now - cachedAt < 500) return cached;
  cachedAt = now;
  return (cached = readPalette());
}
function readPalette() {
  const cs = getComputedStyle(document.documentElement), v = (k, d) => { const x = cs.getPropertyValue(k); return (typeof x === 'string' && x.trim()) || d; };
  return { well: v('--well', '#141518'), alt: v('--bg', '#121316'), panel: v('--panel', '#18191c'), panel2: v('--panel2', '#1f2024'),
    panel3: v('--panel3', '#26282d'), line: v('--line', '#2e3035'), line2: v('--line2', '#3a3d44'),
    text: v('--text', '#e4e6ea'), text2: v('--text2', '#c8cbd2'), sub: v('--sub', '#969aa4'), muted: v('--muted', '#6b6f78'),
    accent: v('--accent', '#4f8cff'), warn: v('--warn', '#e8a33d'), ok: v('--ok', '#3ccf8e'), bad: v('--bad', '#ef5b5b'),
    font: v('--font', 'system-ui'), mono: v('--mono', 'ui-monospace') };
}
