// tlkit.js - one small timeline the designer pages share: a ruler, lanes of blocks and lanes of curves, in seconds.
//   block lane  blocks to drag (move), pull by their right edge (length) or left edge (start, keeping the end), click to
//               select; a block may show fades, a mute, a label and a second line (a lyric, a source)
//   curve lane  a breakpoint curve: click empty space to add a point, drag a point, double-click a point to remove it
//               (two stay); values are clamped to the lane's [min, max]
//   ruler       click or drag to move the playhead (onSeek); Ctrl+wheel zooms, Shift+wheel (or wheel) scrolls
// Snap is the `snap` step in seconds; hold Alt while dragging to place freely. Nothing here knows what a block means:
// the page owns the data, the kit reports edits (onBlock with edge 'move' | 'start' | 'end', onCurve, onSelect, onSeek) and draws what the page gives it.
import { h } from './strip.js';

const HEAD = 112, RULER = 18;
const COLORS = ['#e0a458', '#6cb6ff', '#8bd17c', '#e27dd6', '#f07a6a', '#59d0c8', '#c9b458', '#a38cf0'];
export const laneColor = (i) => COLORS[((i % COLORS.length) + COLORS.length) % COLORS.length];

export function createTimeline(opt = {}) {
  let lanes = opt.lanes || [], seconds = Math.max(0.1, opt.seconds || 4), playhead = null, sel = opt.selected || null;
  let view0 = 0, span = seconds, W = opt.width || 640, drag = null, hover = null;
  const snap = () => (opt.snap ?? 0.01);
  const c = h('canvas', { class: 'tlk', tabindex: '0' });
  const el = h('div', { class: 'tlk-wrap' }, c);
  const g = c.getContext('2d');

  const laneH = (L) => L.height || (L.curve ? 46 : 26);
  const totalH = () => RULER + lanes.reduce((a, L) => a + laneH(L), 0) + 2;
  const xOf = (t) => HEAD + ((t - view0) / span) * (W - HEAD - 4);
  const tOf = (x) => view0 + ((x - HEAD) / (W - HEAD - 4)) * span;
  const q = (t, e) => (e && e.altKey ? t : Math.round(t / snap()) * snap());

  function laneAt(y) {
    let y0 = RULER;
    for (const L of lanes) { const hh = laneH(L); if (y >= y0 && y < y0 + hh) return { L, y0, hh }; y0 += hh; }
    return null;
  }
  const vy = (L, v, y0, hh) => y0 + hh - 4 - ((v - L.curve.min) / (L.curve.max - L.curve.min)) * (hh - 8);
  const yv = (L, y, y0, hh) => Math.max(L.curve.min, Math.min(L.curve.max, L.curve.min + ((y0 + hh - 4 - y) / (hh - 8)) * (L.curve.max - L.curve.min)));

  function draw() {
    W = Math.max(320, el.clientWidth || opt.width || 640);
    const H = totalH(), dpr = window.devicePixelRatio || 1;
    c.width = W * dpr; c.height = H * dpr; c.style.width = `${W}px`; c.style.height = `${H}px`;
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.fillStyle = '#111215'; g.fillRect(0, 0, W, H);
    // ruler
    g.font = '10px sans-serif'; g.fillStyle = '#1b1d22'; g.fillRect(HEAD, 0, W - HEAD, RULER);
    const step = [0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120].find((s) => (s / span) * (W - HEAD) > 46) || 300;
    for (let t = Math.ceil(view0 / step) * step; t <= view0 + span + 1e-9; t += step) {
      const x = xOf(t);
      g.fillStyle = '#2a2d34'; g.fillRect(x, RULER, 1, H - RULER);
      g.fillStyle = '#8b909b'; g.fillText(fmt(t), x + 2, 12);
    }
    if (seconds < view0 + span) { g.fillStyle = 'rgba(0,0,0,0.45)'; g.fillRect(xOf(seconds), RULER, W, H); }
    let y0 = RULER;
    lanes.forEach((L, li) => {
      const hh = laneH(L);
      g.fillStyle = li % 2 ? '#15161a' : '#131418'; g.fillRect(HEAD, y0, W - HEAD, hh);
      g.fillStyle = sel && sel.lane === L.id && !sel.block ? '#252a35' : '#1a1c21'; g.fillRect(0, y0, HEAD - 2, hh - 1);
      g.fillStyle = L.muted ? '#5a5e68' : '#c8ccd4'; g.font = '11px sans-serif';
      g.fillText(clip(L.label || L.id, 17), 6, y0 + 14);
      if (L.sub) { g.fillStyle = '#6f7480'; g.font = '9px sans-serif'; g.fillText(clip(L.sub, 20), 6, y0 + Math.min(hh - 4, 25)); }
      const col = L.color || laneColor(li);
      g.save(); g.beginPath(); g.rect(HEAD, y0, W - HEAD, hh); g.clip();
      if (L.curve) drawCurve(L, y0, hh, col);
      for (const b of L.blocks || []) drawBlock(L, b, y0, hh, col);
      g.restore();
      y0 += hh;
    });
    if (playhead != null && playhead >= view0 && playhead <= view0 + span) {
      g.fillStyle = '#ffffff'; g.fillRect(xOf(playhead), 0, 1, H);
    }
  }

  function drawBlock(L, b, y0, hh, col) {
    const x0 = xOf(b.start), x1 = Math.max(x0 + 3, xOf(b.start + Math.max(0, b.len || 0)));
    const on = sel && sel.lane === L.id && sel.block === b.id;
    g.globalAlpha = b.muted || L.muted ? 0.3 : 1;
    g.fillStyle = b.color || col; g.fillRect(x0, y0 + 3, x1 - x0, hh - 6);
    // fades as dark wedges
    g.fillStyle = 'rgba(0,0,0,0.35)';
    if (b.fadeIn > 0) { const fx = xOf(b.start + b.fadeIn) - x0; g.beginPath(); g.moveTo(x0, y0 + 3); g.lineTo(x0 + fx, y0 + 3); g.lineTo(x0, y0 + hh - 3); g.fill(); }
    if (b.fadeOut > 0) { const fx = x1 - xOf(b.start + b.len - b.fadeOut); g.beginPath(); g.moveTo(x1, y0 + 3); g.lineTo(x1 - fx, y0 + 3); g.lineTo(x1, y0 + hh - 3); g.fill(); }
    if (b.level != null) { g.fillStyle = 'rgba(255,255,255,0.25)'; g.fillRect(x0, y0 + 3 + (hh - 6) * (1 - b.level), x1 - x0, 1); }
    g.globalAlpha = 1;
    if (on) { g.strokeStyle = '#fff'; g.lineWidth = 1.5; g.strokeRect(x0 + 0.5, y0 + 3.5, x1 - x0 - 1, hh - 7); }
    g.fillStyle = '#101114'; g.font = '10px sans-serif';
    const room = (x1 - x0) / 6;
    if (b.label && room > 1) g.fillText(clip(b.label, Math.floor(room)), x0 + 3, y0 + 14);
    if (b.sub && hh > 30 && room > 1) { g.font = '9px sans-serif'; g.fillText(clip(b.sub, Math.floor(room)), x0 + 3, y0 + 25); }
  }

  function drawCurve(L, y0, hh, col) {
    const C = L.curve, pts = C.points || [];
    if (C.zero != null) { g.fillStyle = '#2a2d34'; g.fillRect(HEAD, vy(L, C.zero, y0, hh), W - HEAD, 1); }
    g.strokeStyle = col; g.lineWidth = 1.5; g.beginPath();
    if (!pts.length) { const y = vy(L, C.empty ?? C.max, y0, hh); g.moveTo(HEAD, y); g.lineTo(W, y); g.setLineDash([3, 3]); g.stroke(); g.setLineDash([]); return; }
    g.moveTo(HEAD, vy(L, pts[0][1], y0, hh));
    for (const [t, v] of pts) g.lineTo(xOf(t), vy(L, v, y0, hh));
    g.lineTo(W, vy(L, pts[pts.length - 1][1], y0, hh)); g.stroke();
    pts.forEach(([t, v], i) => {
      const on = hover && hover.lane === L.id && hover.point === i;
      g.fillStyle = on ? '#fff' : col; g.fillRect(xOf(t) - 3, vy(L, v, y0, hh) - 3, 6, 6);
    });
    g.fillStyle = '#6f7480'; g.font = '9px sans-serif';
    g.fillText(`${C.max}${C.unit || ''}`, W - 40, y0 + 10); g.fillText(`${C.min}${C.unit || ''}`, W - 40, y0 + hh - 3);
    if (hover && hover.lane === L.id && hover.point != null && pts[hover.point]) {
      const [t, v] = pts[hover.point]; g.fillStyle = '#e8eaee'; g.fillText(`${fmt(t)}  ${round(v)}${C.unit || ''}`, Math.min(W - 90, xOf(t) + 6), y0 + 10);
    }
  }

  function hitPoint(L, x, y, y0, hh) {
    const pts = L.curve.points || [];
    for (let i = 0; i < pts.length; i++) if (Math.abs(xOf(pts[i][0]) - x) < 6 && Math.abs(vy(L, pts[i][1], y0, hh) - y) < 6) return i;
    return -1;
  }
  function hitBlock(L, x) {
    const bs = L.blocks || [];
    for (let i = bs.length - 1; i >= 0; i--) {
      const b = bs[i], x0 = xOf(b.start), x1 = Math.max(x0 + 3, xOf(b.start + (b.len || 0)));
      if (x >= x0 - 2 && x <= x1 + 2) return { b, edge: x > x1 - 6 && !L.fixedLen ? 'end' : x < x0 + 5 && !L.fixedLen && x1 - x0 > 14 ? 'start' : 'move' };
    }
    return null;
  }

  const pos = (e) => { const r = c.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  c.addEventListener('pointerdown', (e) => {
    const [x, y] = pos(e);
    c.focus();
    if (y < RULER) { if (x >= HEAD) { drag = { kind: 'seek' }; seek(tOf(x)); } cap(e); return; }
    const hit = laneAt(y); if (!hit) return;
    const { L, y0, hh } = hit;
    if (x < HEAD) { sel = { lane: L.id, block: null }; opt.onSelect && opt.onSelect(L.id, null, e); draw(); return; }
    if (L.curve) {
      if (L.readOnly) return;
      const pts = L.curve.points = L.curve.points || [];
      let i = hitPoint(L, x, y, y0, hh);
      if (i < 0) {
        const t = clampT(q(tOf(x), e)), v = yv(L, y, y0, hh);
        pts.push([t, round(v)]); pts.sort((a, b) => a[0] - b[0]); i = pts.findIndex((p) => p[0] === t && p[1] === round(v));
        opt.onCurve && opt.onCurve(L.id, pts, false);
      }
      drag = { kind: 'point', L, i, y0, hh };
    } else {
      const hb = hitBlock(L, x);
      if (!hb) { sel = { lane: L.id, block: null }; opt.onSelect && opt.onSelect(L.id, null, e); if (opt.onEmpty) opt.onEmpty(L.id, clampT(q(tOf(x), e)), e); draw(); return; }
      sel = { lane: L.id, block: hb.b.id }; opt.onSelect && opt.onSelect(L.id, hb.b.id, e);
      if (!L.readOnly && !hb.b.locked) drag = { kind: hb.edge, L, b: hb.b, t0: tOf(x), start: hb.b.start, len: hb.b.len, moved: false };
    }
    cap(e); draw();
  });
  function cap(e) { try { if (c.isConnected) c.setPointerCapture(e.pointerId); } catch { /* the page redrew under the pointer */ } }
  c.addEventListener('pointermove', (e) => {
    const [x, y] = pos(e);
    if (!drag) {
      const hit = laneAt(y); let cur = 'default', hv = null;
      if (hit && x >= HEAD) {
        if (hit.L.curve) { const i = hitPoint(hit.L, x, y, hit.y0, hit.hh); hv = { lane: hit.L.id, point: i >= 0 ? i : null }; cur = i >= 0 ? 'grab' : 'crosshair'; }
        else { const hb = hitBlock(hit.L, x); cur = hb ? (hb.edge === 'move' ? 'grab' : 'ew-resize') : 'default'; }
      } else if (y < RULER && x >= HEAD) cur = 'text';
      c.style.cursor = cur;
      if (JSON.stringify(hv) !== JSON.stringify(hover)) { hover = hv; draw(); }
      return;
    }
    if (drag.kind === 'seek') { seek(tOf(x)); return; }
    if (drag.kind === 'point') {
      const pts = drag.L.curve.points, p = pts[drag.i];
      const lo = drag.i > 0 ? pts[drag.i - 1][0] : 0, hi = drag.i < pts.length - 1 ? pts[drag.i + 1][0] : seconds;
      p[0] = drag.L.curve.pinFirst && drag.i === 0 ? 0 : Math.max(lo, Math.min(hi, q(tOf(x), e)));
      p[1] = round(yv(drag.L, y, drag.y0, drag.hh));
      hover = { lane: drag.L.id, point: drag.i };
      opt.onCurve && opt.onCurve(drag.L.id, pts, true); draw(); return;
    }
    const dt = tOf(x) - drag.t0, b = drag.b, minLen = drag.L.minLen ?? 0.01;
    if (Math.abs(dt) > 0) drag.moved = true;
    if (drag.kind === 'move') b.start = Math.max(0, q(drag.start + dt, e));
    else if (drag.kind === 'end') b.len = Math.max(minLen, q(drag.start + drag.len + dt, e) - drag.start);
    else { const end = drag.start + drag.len; b.start = Math.max(0, Math.min(end - minLen, q(drag.start + dt, e))); b.len = end - b.start; }
    opt.onBlock && opt.onBlock(drag.L.id, b.id, { start: round(b.start), len: round(b.len), edge: drag.kind }, true);
    draw();
  });
  const up = () => {
    if (drag && (drag.kind === 'move' || drag.kind === 'end' || drag.kind === 'start') && drag.moved) {
      opt.onBlock && opt.onBlock(drag.L.id, drag.b.id, { start: round(drag.b.start), len: round(drag.b.len), edge: drag.kind }, false);
    }
    if (drag && drag.kind === 'point') opt.onCurve && opt.onCurve(drag.L.id, drag.L.curve.points, false);
    drag = null;
  };
  c.addEventListener('pointerup', up); c.addEventListener('pointercancel', up);
  c.addEventListener('dblclick', (e) => {
    const [x, y] = pos(e); const hit = laneAt(y); if (!hit || x < HEAD) return;
    const { L, y0, hh } = hit;
    if (L.curve && !L.readOnly) {
      const i = hitPoint(L, x, y, y0, hh), pts = L.curve.points || [];
      if (i >= 0 && pts.length > (L.curve.minPoints ?? 2) && !(L.curve.pinFirst && i === 0)) { pts.splice(i, 1); opt.onCurve && opt.onCurve(L.id, pts, false); draw(); }
    } else if (!L.curve) {
      const hb = hitBlock(L, x);
      opt.onDouble && opt.onDouble(L.id, hb ? hb.b.id : null, clampT(q(tOf(x), e)), e);
    }
  });
  c.addEventListener('wheel', (e) => {
    const [x] = pos(e);
    if (e.ctrlKey || e.metaKey) {
      e.preventDefault();
      const at = tOf(Math.max(HEAD, x)), k = e.deltaY > 0 ? 1.2 : 1 / 1.2;
      span = Math.max(0.05, Math.min(seconds * 1.05, span * k)); view0 = Math.max(0, Math.min(seconds - span * 0.5, at - (at - view0) * k));
      draw();
    } else if (span < seconds && (e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY))) {
      e.preventDefault();
      view0 = Math.max(0, Math.min(seconds - span * 0.2, view0 + ((e.deltaX || e.deltaY) / W) * span));
      draw();
    }
  }, { passive: false });
  c.addEventListener('keydown', (e) => {
    if ((e.key === 'Delete' || e.key === 'Backspace') && sel && sel.block != null && opt.onDelete) { e.preventDefault(); e.stopPropagation(); opt.onDelete(sel.lane, sel.block); }
  });
  function seek(t) { playhead = clampT(t); opt.onSeek && opt.onSeek(playhead); draw(); }
  const clampT = (t) => Math.max(0, Math.min(seconds, t));

  const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(() => draw()) : null;
  if (ro) ro.observe(el);
  requestAnimationFrame(draw);

  return {
    el,
    draw,
    set(nl, secs) { lanes = nl || []; if (secs != null) { const was = seconds; seconds = Math.max(0.1, secs); if (span >= was * 0.999 || span > seconds) { span = seconds; view0 = 0; } } draw(); },
    setPlayhead(t) { playhead = t; draw(); },
    select(lane, block) { sel = lane == null ? null : { lane, block }; draw(); },
    selected: () => sel,
    zoomAll() { view0 = 0; span = seconds; draw(); },
  };
}

function fmt(t) {
  if (t >= 60) { const m = Math.floor(t / 60), s = t - m * 60; return `${m}:${s < 10 ? '0' : ''}${s.toFixed(s % 1 ? 1 : 0)}`; }
  return `${round(t)}s`;
}
const round = (v) => Math.round(v * 1000) / 1000;
const clip = (s, n) => (String(s).length > n ? `${String(s).slice(0, Math.max(1, n - 1))}…` : String(s));
