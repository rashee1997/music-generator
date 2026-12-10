// timeline.js - the arrangement view, laid out like a DAW:
//
//   ┌ gutter ─────────┬ ruler: bar numbers + beats, time, markers, meter and tempo changes ──────────┐  pinned
//   │                 │ Structure: the score's sections (shade = energy), hits, the dynamics curve   │
//   │                 │ Room (when the space has scenes): which room is heard, its fade, its decay   │
//   ├ part names ─────┼ one lane per part: where it plays, its notes, each effect's time span        ┤  scrolls
//   │ (M / S, colour) │ ... (the names and the lanes scroll together)                                │  vertically
//   ├─────────────────┼ Loudness: every part's share of the level, coloured by role                  ┤  pinned
//   └─────────────────┴ Mess: fighting, crowded, echo bleed, too busy                                ┘
//
// The bar/beat grid, the markers and the tempo/meter marks are the session's `grid` (mixer-ui/api/session._grid): the
// same meter plan, tempo points and markers daw_session hands to the .dawproject export, placed by the engine's TempoMap.
// Mouse: click = move the playhead (and select the lane's part), drag = scroll in time, Ctrl/Alt + wheel = zoom,
// Shift + wheel = scroll in time, plain wheel over the lanes = scroll the parts.

import { HOP } from './mess.js';
import { h } from './strip.js';
import { editedKeys } from './motion.js';

const KIND = [['clash', 'Fighting', '#ff6b6b'], ['crowd', 'Crowded', '#ffb84d'], ['bleed', 'Echo bleed', '#b38cff'], ['clutter', 'Too busy', '#4dd2ff']];
const BOT_H = 132, ROOM_Y = 100, ROOM_H = 18;
const mmss = (t) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, '0')}`;

export function createTimeline(wrap, cb) {
  let S = null, F = null, M = null, valuesOf = null, colorOf = null, now = 0, selected = null, rowH = 30, follow = true, TOP_H = 92;
  const scenes = () => (cb.scenes ? cb.scenes() : ((S && S.space && S.space.scenes) || []));
  const view = { t0: 0, t1: 60 };

  // ------------------------------------------------------------------ DOM
  const top = h('canvas', { class: 'tl-c' }), lanes = h('canvas', { class: 'tl-c' }), bot = h('canvas', { class: 'tl-c' });
  const names = h('div', { class: 'tl-names' });
  const zoomBtns = h('div', { class: 'tl-tools' },
    h('button', { title: 'Zoom out (Ctrl+wheel)', onclick: () => zoomAt(null, 1.5) }, '−'),
    h('button', { title: 'Fit the piece', onclick: () => fit() }, 'Fit'),
    h('button', { title: 'Zoom in (Ctrl+wheel)', onclick: () => zoomAt(null, 1 / 1.5) }, '+'),
    h('button', { title: 'Taller lanes', onclick: () => { rowH = Math.min(80, rowH + 6); layout(); } }, '↕+'),
    h('button', { title: 'Shorter lanes', onclick: () => { rowH = Math.max(18, rowH - 6); layout(); } }, '↕−'),
    h('label', { class: 'tl-follow', title: 'Keep the playhead in view' },
      h('input', { type: 'checkbox', checked: true, onchange: (e) => { follow = e.target.checked; } }), 'follow'));
  const headGut = h('div', { class: 'tl-gut' }, h('div', { class: 'tl-gutlabel' }, 'Bars · time'),
    h('div', { class: 'tl-gutlabel', style: 'margin-top:4px' }, 'Markers · meter · tempo'),
    h('div', { class: 'tl-gutlabel', style: 'margin-top:14px' }, 'Structure'), zoomBtns);
  const roomLabel = h('div', { class: 'tl-gutlabel tl-roomlabel', hidden: true }, 'Room');
  headGut.append(roomLabel);
  const footGut = h('div', { class: 'tl-gut' }, h('div', { class: 'tl-gutlabel' }, 'Loudness'),
    ...KIND.map(([, n, col]) => h('div', { class: 'tl-messlabel', style: `color:${col}` }, n)));
  const mid = h('div', { class: 'tl-mid' }, h('div', { class: 'tl-rows' }, names, lanes));
  const head = h('div', { class: 'tl-head', style: `height:${TOP_H}px` }, headGut, top);
  const root = h('div', { class: 'tl' },
    head,
    mid,
    h('div', { class: 'tl-foot', style: `height:${BOT_H}px` }, footGut, bot));
  wrap.replaceChildren(root);

  const dpr = () => window.devicePixelRatio || 1;
  const W = () => Math.max(50, top.parentElement.clientWidth - 190);
  const X = (t) => (t - view.t0) / (view.t1 - view.t0) * W();
  const T = (x) => view.t0 + x / W() * (view.t1 - view.t0);
  const size = (c, w, hgt) => {
    const k = dpr(); c.width = Math.round(w * k); c.height = Math.round(hgt * k); c.style.width = `${w}px`; c.style.height = `${hgt}px`;
    const g = c.getContext('2d'); g.setTransform(k, 0, 0, k, 0, 0); return g;
  };

  // ------------------------------------------------------------------ rows (sidebar)
  function refreshRows() {
    if (!S) return;
    names.replaceChildren(...S.tracks.map((t) => h('div', {
      class: `tl-name ${t.name === selected ? 'sel' : ''} ${t._mute ? 'muted' : ''}`, style: `height:${rowH}px`,
      title: `${t.name}\n${t.instrument} · ${t.role || '?'}${t.stem ? '' : ' · no stem'}`,
      onclick: () => cb.onSelect && cb.onSelect(t),
      onmouseenter: () => hover(t), onmouseleave: () => hover(null),
    },
    h('span', { class: 'tl-dot', style: `background:${colorOf(t)}` }),
    h('span', { class: 'tl-nm' }, t.name),
    rowH >= 24 ? h('span', { class: 'tl-role' }, t.role || '') : '',
    h('button', { class: `tl-ms ${t._mute ? 'on' : ''}`, title: 'Mute (preview)', onclick: (e) => { e.stopPropagation(); cb.onMute && cb.onMute(t); } }, 'M'),
    h('button', { class: `tl-ms ${t._solo ? 'on solo' : ''}`, title: 'Solo (preview)', onclick: (e) => { e.stopPropagation(); cb.onSolo && cb.onSolo(t); } }, 'S'))));
  }

  // ------------------------------------------------------------------ drawing
  const barEvery = (px, min) => [1, 2, 4, 8, 16, 32, 64].find((k) => px * k >= min) || 128;
  const pxPerBar = () => { const b = (S && S.grid && S.grid.bars) || []; return b.length > 1 ? X(b[1].t) - X(b[0].t) : 100; };

  function gridLines(g, height, strong) {
    const grid = (S && S.grid) || { bars: [], beats: [] }, px = pxPerBar();
    if (px > 24) { g.fillStyle = 'rgba(255,255,255,0.035)'; for (const t of grid.beats) if (t >= view.t0 && t <= view.t1) g.fillRect(X(t), 0, 1, height); }
    g.fillStyle = strong ? 'rgba(255,255,255,0.10)' : 'rgba(255,255,255,0.07)';
    const every = barEvery(px, 8);
    for (const b of grid.bars) if (b.t >= view.t0 && b.t <= view.t1 && (b.n - 1) % every === 0) g.fillRect(X(b.t), 0, 1, height);
  }

  function drawTop() {
    const w = W(), g = size(top, w, TOP_H);
    g.fillStyle = '#0f1320'; g.fillRect(0, 0, w, TOP_H);
    if (!S) return;
    const grid = S.grid || { bars: [], beats: [], markers: [], tempos: [], meters: [] };
    const px = pxPerBar(), every = barEvery(px, 34);
    // bar numbers and beat ticks
    g.font = '11px system-ui';
    for (const b of grid.bars) {
      if (b.t < view.t0 - 1 || b.t > view.t1) continue;
      const x = X(b.t);
      if ((b.n - 1) % every === 0) { g.fillStyle = '#8f99b5'; g.fillRect(x, 0, 1, 16); g.fillStyle = '#e8ecf7'; g.fillText(String(b.n), x + 3, 11); }
      else if (px > 6) { g.fillStyle = '#4a5370'; g.fillRect(x, 8, 1, 8); }
    }
    if (px > 30) { g.fillStyle = '#3a4258'; for (const t of grid.beats) if (t >= view.t0 && t <= view.t1) g.fillRect(X(t), 12, 1, 4); }
    // time row
    g.fillStyle = '#7d88a6'; g.font = '10px system-ui';
    const step = [0.5, 1, 2, 5, 10, 15, 30, 60, 120].find((s) => X(s) - X(0) >= 46) || 300;
    for (let t = Math.ceil(view.t0 / step) * step; t < view.t1; t += step) { const x = X(t); g.fillRect(x, 18, 1, 4); g.fillText(step < 1 ? t.toFixed(1) : mmss(t), x + 2, 28); }
    // meter and tempo changes
    for (const m of grid.meters || []) {
      if (m.t < view.t0 || m.t > view.t1) continue;
      g.fillStyle = '#5bd1ff'; g.font = 'bold 10px system-ui'; g.fillText(`${m.num}/${m.den}`, X(m.t) + 2, 41);
    }
    const tempos = grid.tempos || [];
    tempos.forEach((tp, i) => {
      if (tp.t < view.t0 || tp.t > view.t1) return;
      if (i > 0 && tempos[i - 1].bpm === tp.bpm) return;              // a point that only anchors a ramp
      g.fillStyle = '#ffd166'; g.font = '10px system-ui'; g.fillText(`♩=${Math.round(tp.bpm)}`, X(tp.t) + 26, 41);
    });
    // section markers (flags) and hits (diamonds)
    const marks = [...(grid.markers || []).map((m) => ({ t: m.t, name: m.name, col: '#9aa6ff' })),
      ...(S.hits || []).map((x) => ({ t: x.t, name: x.label || x.kind || 'hit', col: x.sync === 'hard' ? '#ff6b6b' : '#ffd166', hit: true }))]
      .sort((a, b) => a.t - b.t);
    let lastX = -1e9;
    for (const m of marks) {
      if (m.t < view.t0 || m.t > view.t1) continue;
      const x = X(m.t);
      g.fillStyle = m.col; g.beginPath();
      if (m.hit) { g.moveTo(x, 44); g.lineTo(x + 4, 48); g.lineTo(x, 52); g.lineTo(x - 4, 48); }
      else { g.moveTo(x, 44); g.lineTo(x + 7, 44); g.lineTo(x + 7, 50); g.lineTo(x, 53); }
      g.fill();
      if (x - lastX > 70) { g.font = '10px system-ui'; g.fillText(m.name.length > 24 ? m.name.slice(0, 23) + '…' : m.name, x + (m.hit ? 6 : 10), 53); lastX = x; }
    }
    // structure
    const y0 = 58, yh = 30;
    for (const s of S.sections || []) {
      const x0 = X(s.start_s), x1 = X(s.end_s ?? S.duration_s), e = s.energy ?? 0.5;
      g.fillStyle = `rgba(111,124,255,${0.12 + 0.5 * e})`; g.fillRect(x0, y0, Math.max(1, x1 - x0 - 1), yh);
      g.fillStyle = '#e8ecf7'; g.font = '11px system-ui'; g.fillText(s.name, x0 + 4, y0 + 13, Math.max(0, x1 - x0 - 6));
    }
    if ((S.dynamics || []).length) {
      g.strokeStyle = '#ffd166'; g.beginPath();
      S.dynamics.forEach(([t, v], i) => { const x = X(t), y = y0 + yh - 2 - v * (yh - 6); i ? g.lineTo(x, y) : g.moveTo(x, y); });
      g.stroke();
    }
    const sc = scenes();
    if (sc.length > 1) {                      // which room is heard: a block per scene, its fade as a ramp
      const hoa = S.space.route && S.space.route.hoa, rtMax = Math.max(...sc.map((x) => x.rt60 || 0), 0.5);
      sc.forEach((x, i) => {
        const a = X(x.start_s), b = X(i + 1 < sc.length ? sc[i + 1].start_s : S.duration_s), f = X(x.start_s + (x.fade_s || 0)) - a;
        const shade = 0.15 + 0.55 * Math.min(1, (x.rt60 || 0) / rtMax);
        g.fillStyle = hoa ? `rgba(143,155,255,${shade})` : `rgba(120,120,140,${shade * 0.5})`;
        g.beginPath(); g.moveTo(a, ROOM_Y + ROOM_H); g.lineTo(a + f, ROOM_Y); g.lineTo(b, ROOM_Y); g.lineTo(b, ROOM_Y + ROOM_H); g.closePath(); g.fill();
        g.fillStyle = '#e8ecf7'; g.font = '10px system-ui';
        g.fillText(`${x.label} · ${x.rt60 ?? '?'} s${x.geometry ? ` · ${x.geometry.width_m}×${x.geometry.depth_m} m` : ''}`, a + Math.max(4, f + 3), ROOM_Y + 12, Math.max(0, b - a - f - 6));
      });
    }
    playhead(g, TOP_H);
  }

  function drawLanes() {
    if (!S) return;
    const w = W(), H = Math.max(1, S.tracks.length * rowH), g = size(lanes, w, H);
    g.fillStyle = '#0d1019'; g.fillRect(0, 0, w, H);
    S.tracks.forEach((t, i) => {
      const y0 = i * rowH;
      g.fillStyle = t.name === selected ? 'rgba(111,124,255,0.12)' : (i % 2 ? '#10141f' : '#0d1019'); g.fillRect(0, y0, w, rowH);
      g.fillStyle = '#1b2031'; g.fillRect(0, y0 + rowH - 1, w, 1);
    });
    gridLines(g, H, true);
    const f0 = Math.max(0, Math.floor(view.t0 / HOP)), f1 = F ? Math.min(F.n, Math.ceil(view.t1 / HOP)) : 0;
    S.tracks.forEach((t, i) => {
      const y0 = i * rowH, hh = rowH - 2, col = colorOf(t), s = F && F.stems.get(t.name);
      if (s) {                              // where it plays: a clip-like block whose opacity follows the level
        for (let f = f0; f < f1; f++) {
          const a = Math.max(0, Math.min(1, (s.lvl[f] + 60) / 50));
          if (a <= 0) continue;
          g.globalAlpha = t._mute ? 0.12 : 0.18 + 0.5 * a; g.fillStyle = col;
          g.fillRect(X(f * HOP), y0 + 1, Math.max(1, X((f + 1) * HOP) - X(f * HOP) + 0.5), hh);
        }
        g.globalAlpha = 1;
      }
      if (t.notes.length && rowH >= 18) {   // the notes, scaled to the lane's own pitch range
        let lo = 127, hi = 0; for (const n of t.notes) { lo = Math.min(lo, n[2]); hi = Math.max(hi, n[2]); }
        g.fillStyle = t._mute ? 'rgba(255,255,255,0.25)' : 'rgba(255,255,255,0.8)';
        const nh = Math.max(1.5, Math.min(4, hh / Math.max(6, hi - lo + 1)));
        for (const [st, d, p] of t.notes) {
          if (st + d < view.t0 || st > view.t1) continue;
          const yy = y0 + 3 + (hh - 6 - nh) * (1 - (p - lo) / Math.max(1, hi - lo));
          g.fillRect(X(st), yy, Math.max(1.5, X(st + d) - X(st) - 0.5), nh);
        }
      }
      const v = valuesOf(t);                // effects with a time span
      for (const fx of [...(t.fx_preset || []), ...(v.fx_mix || [])]) {
        if (fx.start_s == null && fx.end_s == null) continue;
        const a = X(fx.start_s || 0), b = X(fx.end_s ?? S.duration_s);
        g.strokeStyle = fx._bypass ? '#555c70' : '#ffd166'; g.lineWidth = 1.5;
        g.beginPath(); g.moveTo(a, y0 + hh); g.lineTo(a, y0 + 2); g.lineTo(b, y0 + 2); g.lineTo(b, y0 + hh); g.stroke(); g.lineWidth = 1;
        g.fillStyle = '#ffd166'; g.font = '9px system-ui'; g.fillText(fx.type, a + 3, y0 + 11);
      }
      if (t.motion) {                       // where the part's path has a key (a moving part)
        const keys = editedKeys(t.motion, v.keys), ym = y0 + rowH / 2;
        g.strokeStyle = 'rgba(255,255,255,0.35)'; g.setLineDash([3, 3]); g.beginPath(); g.moveTo(0, ym); g.lineTo(w, ym); g.stroke(); g.setLineDash([]);
        for (const k of keys) {
          const x = X(k.t), r = Math.min(6, rowH / 3), edited = v.keys && v.keys[k.index];
          g.fillStyle = edited ? '#ffd166' : '#ffffff'; g.strokeStyle = '#0d1019';
          g.beginPath(); g.moveTo(x, ym - r); g.lineTo(x + r, ym); g.lineTo(x, ym + r); g.lineTo(x - r, ym); g.closePath(); g.fill(); g.stroke();
          if (rowH >= 26) { g.fillStyle = '#cfd6ea'; g.font = '9px system-ui'; g.fillText(`${Math.round(k.azimuth)}° ${k.distance.toFixed(1)}m`, x + r + 2, ym - 3); }
        }
      }
    });
    playhead(g, H);
  }

  function drawBot() {
    const w = W(), g = size(bot, w, BOT_H);
    g.fillStyle = '#0f1320'; g.fillRect(0, 0, w, BOT_H);
    if (!S) return;
    gridLines(g, BOT_H, false);
    const LH = 60, lb = LH - 2;
    if (F) {                                // the column is the total level; each part's colour is its share of the power
      const f0 = Math.max(0, Math.floor(view.t0 / HOP)), f1 = Math.min(F.n, Math.ceil(view.t1 / HOP));
      const live = S.tracks.filter((t) => !t._mute && F.stems.get(t.name));
      const tot = new Float32Array(F.n), base = new Float32Array(F.n);
      for (const t of live) { const s = F.stems.get(t.name); for (let f = f0; f < f1; f++) tot[f] += Math.pow(10, s.lvl[f] / 10); }
      for (const t of live) {
        const s = F.stems.get(t.name);
        g.fillStyle = colorOf(t); g.globalAlpha = 0.8;
        for (let f = f0; f < f1; f++) {
          if (tot[f] <= 0) continue;
          const col = Math.max(0, Math.min(1, (10 * Math.log10(tot[f] + 1e-12) + 60) / 60)) * (LH - 6);
          const share = Math.pow(10, s.lvl[f] / 10) / tot[f];
          const y1 = lb - base[f] * col, y0 = y1 - share * col;
          if (y1 - y0 > 0.2) g.fillRect(X(f * HOP), y0, Math.max(1, X((f + 1) * HOP) - X(f * HOP) + 0.5), y1 - y0);
          base[f] += share;
        }
      }
      g.globalAlpha = 1;
    }
    KIND.forEach(([key, , col], i) => {
      const y0 = LH + 4 + i * 17, hm = M && M.heat[key];
      g.fillStyle = '#151a29'; g.fillRect(0, y0, w, 14);
      if (!hm) return;
      for (let f = Math.max(0, Math.floor(view.t0 / HOP)); f < Math.min(hm.length, Math.ceil(view.t1 / HOP)); f++) {
        if (hm[f] <= 0) continue;
        g.globalAlpha = 0.25 + 0.75 * hm[f]; g.fillStyle = col;
        g.fillRect(X(f * HOP), y0, Math.max(1, X((f + 1) * HOP) - X(f * HOP) + 0.5), 14);
      }
      g.globalAlpha = 1;
    });
    playhead(g, BOT_H);
  }

  function playhead(g, height) {
    const x = X(now);
    if (x >= 0 && x <= W()) { g.fillStyle = '#ffffff'; g.fillRect(x, 0, 1.5, height); }
  }

  function draw() { drawTop(); drawLanes(); drawBot(); }
  function layout() { refreshRows(); draw(); }

  // ------------------------------------------------------------------ interaction
  function zoomAt(at, z) {
    const span = view.t1 - view.t0;
    at = at == null ? (view.t0 + view.t1) / 2 : at;
    const ns = Math.max(1, Math.min((S ? S.duration_s : 60) + 20, span * z));
    view.t0 = Math.max(0, at - (at - view.t0) * ns / span); view.t1 = view.t0 + ns; draw();
  }
  function scrollBy(dt) { const span = view.t1 - view.t0; view.t0 = Math.max(0, view.t0 + dt); view.t1 = view.t0 + span; draw(); }

  // hovering a part (its name or its lane) tells the page, which isolates it on the stage and in the issue list
  let hovered = null;
  function hover(t) { if (t !== hovered) { hovered = t; cb.onHover && cb.onHover(t); } }

  // the ruler and the room strip scrub: the playhead follows the pointer, so a room change is crossed at the speed of
  // the hand and the stage box and the room crossfade follow it. Shift+drag there pans; everywhere else a drag pans.
  function attach(c, rowOf) {
    c.addEventListener('pointerdown', (ev) => {
      const r = c.getBoundingClientRect(), x = ev.clientX - r.left, y = ev.clientY - r.top;
      const st = { x: ev.clientX, t0: view.t0, t1: view.t1, moved: false };
      const scrub = c === top && !ev.shiftKey && ev.button === 0;
      if (scrub) { cb.onSeek && cb.onSeek(Math.max(0, T(x)), { scrub: true }); }
      let lastX = x;
      const move = (e) => {
        lastX = e.clientX - r.left;
        const dx = e.clientX - st.x;
        if (Math.abs(dx) > 4) st.moved = true;
        if (!st.moved) return;
        if (scrub) { cb.onSeek && cb.onSeek(Math.max(0, Math.min(S ? S.duration_s : 1e9, T(e.clientX - r.left))), { scrub: true }); return; }
        const dt = dx / W() * (st.t1 - st.t0);
        view.t0 = Math.max(0, st.t0 - dt); view.t1 = view.t0 + (st.t1 - st.t0); draw();
      };
      const up = () => {
        window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up);
        if (scrub) { cb.onSeek && cb.onSeek(Math.max(0, Math.min(S ? S.duration_s : 1e9, T(st.moved ? lastX : x))), { scrub: false }); return; }
        if (st.moved) return;
        cb.onSeek && cb.onSeek(Math.max(0, T(x)));
        if (rowOf) { const t = rowOf(y); if (t) cb.onSelect && cb.onSelect(t); }
      };
      window.addEventListener('pointermove', move); window.addEventListener('pointerup', up);
    });
    c.addEventListener('wheel', (ev) => {
      const r = c.getBoundingClientRect();
      if (ev.ctrlKey || ev.altKey || ev.metaKey || (!rowOf && !ev.shiftKey && Math.abs(ev.deltaY) > Math.abs(ev.deltaX))) {
        ev.preventDefault(); zoomAt(T(ev.clientX - r.left), ev.deltaY > 0 ? 1.15 : 1 / 1.15);
      } else if (ev.shiftKey || Math.abs(ev.deltaX) > Math.abs(ev.deltaY)) {
        ev.preventDefault(); scrollBy((ev.deltaX || ev.deltaY) / 600 * (view.t1 - view.t0));
      }                                     // a plain vertical wheel over the lanes scrolls the parts (native)
    }, { passive: false });
  }
  attach(top, null); attach(bot, null);
  attach(lanes, (y) => (S ? S.tracks[Math.floor(y / rowH)] : null));
  lanes.addEventListener('pointermove', (ev) => { if (S && !ev.buttons) hover(S.tracks[Math.floor((ev.clientY - lanes.getBoundingClientRect().top) / rowH)] || null); });
  lanes.addEventListener('pointerleave', () => hover(null));
  top.style.cursor = 'ew-resize';

  new ResizeObserver(() => draw()).observe(root);

  function fit() { if (S) { view.t0 = 0; view.t1 = Math.max(4, S.duration_s + 1); draw(); } }

  return {
    setData(session, frames, mess, v, col) {
      const fresh = S !== session;
      S = session; F = frames; M = mess; valuesOf = v; colorOf = col;
      const want = scenes().length > 1 ? ROOM_Y + ROOM_H + 2 : 92;
      if (want !== TOP_H) { TOP_H = want; head.style.height = `${TOP_H}px`; }
      roomLabel.hidden = scenes().length <= 1;
      if (fresh) refreshRows();
      draw();
    },
    fit,
    focus(t0, t1) { const pad = Math.max(1, (t1 - t0) * 0.3); view.t0 = Math.max(0, t0 - pad); view.t1 = t1 + pad; draw(); },
    setTime(t) {
      now = t;
      if (follow && (t > view.t1 || t < view.t0)) { const s = view.t1 - view.t0; view.t0 = Math.max(0, t - s * 0.1); view.t1 = view.t0 + s; }
      draw();
    },
    setSelected(n) {
      selected = n; refreshRows(); drawLanes();
      const i = S ? S.tracks.findIndex((t) => t.name === n) : -1;
      if (i >= 0) {                         // bring the selected lane into view
        const y = i * rowH;
        if (y < mid.scrollTop || y + rowH > mid.scrollTop + mid.clientHeight) mid.scrollTop = Math.max(0, y - mid.clientHeight / 3);
      }
    },
    refreshRows: () => { refreshRows(); drawLanes(); },
    draw,
  };
}
