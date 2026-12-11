// minimap.js - modular overview minimap (full arrangement navigator).
export function drawMinimap(mini, S, view, now, loop, marks) {
  if (!S) return;
  const w = mini.clientWidth || mini.parentElement.clientWidth || 600, h = 22, k = window.devicePixelRatio || 1;
  mini.width = Math.round(w * k); mini.height = Math.round(h * k); mini.style.width = `${w}px`; mini.style.height = `${h}px`;
  const g = mini.getContext('2d'); g.setTransform(k, 0, 0, k, 0, 0);
  g.fillStyle = '#0d1019'; g.fillRect(0, 0, w, h);
  const D = Math.max(1, S.duration_s), mx = (t) => t / D * w;
  for (const sc of S.sections || []) { const e = sc.energy ?? 0.5; g.fillStyle = `rgba(111,124,255,${0.25 + 0.5 * e})`; g.fillRect(mx(sc.start_s), 3, Math.max(1, mx(sc.end_s ?? D) - mx(sc.start_s)), h - 6); }
  g.fillStyle = '#ffd166'; for (const m of marks || []) g.fillRect(mx(m.t), 0, 2, 6);
  if (loop) { g.fillStyle = 'rgba(111,124,255,0.35)'; g.fillRect(mx(loop.a), 0, Math.max(1, mx(loop.b) - mx(loop.a)), h); }
  g.strokeStyle = '#e6eaf5'; g.lineWidth = 1.5; g.strokeRect(mx(view.t0), 1, Math.max(2, mx(view.t1) - mx(view.t0)), h - 2);
  g.fillStyle = '#fff'; g.fillRect(mx(now), 0, 1.5, h);
}
