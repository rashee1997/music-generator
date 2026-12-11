// minimap.js - the arrangement overview: sections (shade = energy), markers, the loop and the visible frame.
// The playhead is an overlay div in timeline.js, so this draws only when the view or the data changes.
export function drawMinimap(mini, S, view, D, loop, marks) {
  if (!S) return;
  const w = mini.clientWidth || 600, h = mini.clientHeight || 18, k = window.devicePixelRatio || 1;
  if (mini.width !== Math.round(w * k) || mini.height !== Math.round(h * k)) { mini.width = Math.round(w * k); mini.height = Math.round(h * k); }
  const g = mini.getContext('2d'); g.setTransform(k, 0, 0, k, 0, 0);
  g.fillStyle = '#0d1019'; g.fillRect(0, 0, w, h);
  const mx = (t) => t / Math.max(1, D) * w;
  for (const sc of S.sections || []) { const e = sc.energy ?? 0.5; g.fillStyle = `rgba(111,124,255,${0.18 + 0.4 * e})`; g.fillRect(mx(sc.start_s), 3, Math.max(1, mx(sc.end_s ?? S.duration_s) - mx(sc.start_s) - 1), h - 6); }
  g.fillStyle = '#ffd166'; for (const m of marks || []) g.fillRect(mx(m.t), 0, 1.5, 5);
  if (loop) { g.fillStyle = 'rgba(111,124,255,0.35)'; g.fillRect(mx(loop.a), 0, Math.max(1, mx(loop.b) - mx(loop.a)), h); }
  const a = mx(view.t0), b = mx(Math.min(D, view.t1));
  g.fillStyle = 'rgba(230,234,245,0.10)'; g.fillRect(a, 0, Math.max(2, b - a), h);
  g.strokeStyle = '#e6eaf5'; g.lineWidth = 1.5; g.strokeRect(a + 0.75, 0.75, Math.max(2, b - a - 1.5), h - 1.5);
}
