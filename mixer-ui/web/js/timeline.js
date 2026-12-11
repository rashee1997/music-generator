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
// Mouse: the ruler scrubs; in the lanes (Edit, the default) a phrase is a region: click selects it, drag moves it on the
// snap (Alt copies), a recorded clip's edges trim it, an empty drag selects the notes in a time range, Del removes,
// double-click opens the part in the Editor. With Pan (the hand) a drag scrolls in time. Ctrl/Alt + wheel = zoom,
// Shift + wheel = scroll in time, plain wheel over the lanes = scroll the parts. An audio file dropped on a lane or the
// empty space below becomes a recorded part starting where it was dropped.

import { snapBeat } from './beats.js';
import { HOP } from './mess.js';
import { h } from './strip.js';
import { editedKeys } from './motion.js';
import { createMarkerStore } from './markers.js';
import { createLoopRegion } from './loop_region.js';
import { drawMinimap as drawMinimapMod } from './minimap.js';

const KIND = [['clash', 'Fighting', '#ff6b6b'], ['crowd', 'Crowded', '#ffb84d'], ['bleed', 'Echo bleed', '#b38cff'], ['clutter', 'Too busy', '#4dd2ff']];
const BOT_H = 132, ROOM_Y = 100, ROOM_H = 18;
const mmss = (t) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, '0')}`;

export function createTimeline(wrap, cb) {
  let S = null, F = null, M = null, valuesOf = null, colorOf = null, now = 0, selected = null, rowH = 34, punch = { a: null, b: null }, follow = true, followMode = 'page', followPauseUntil = 0, TOP_H = 92;
  const markStore = createMarkerStore(), loopReg = createLoopRegion();
  const loop = () => loopReg.loop, loopOnVal = () => loopReg.on;
  let mode = 'edit', tsnap = 'beat', esel = null, edrag = null;          // esel: {name, idx: Set} of the working notes
  const meters = new Map();                                               // part -> {cv, m}
  const scenes = () => (cb.scenes ? cb.scenes() : ((S && S.space && S.space.scenes) || []));
  const view = { t0: 0, t1: 60 };

  // ------------------------------------------------------------------ DOM
  const top = h('canvas', { class: 'tl-c' }), lanes = h('canvas', { class: 'tl-c' }), bot = h('canvas', { class: 'tl-c' });
  const phTop = h('div', { class: 'tl-playhead' }), phLanes = h('div', { class: 'tl-playhead' }), phBot = h('div', { class: 'tl-playhead' });
  const loopDiv = h('div', { class: 'tl-loop' });
  const mini = h('canvas', { class: 'tl-minimap' });
  const names = h('div', { class: 'tl-names' });
  const zoomBtns = h('div', { class: 'tl-tools' },
    h('button', { title: 'Zoom out (Ctrl+wheel)', onclick: () => zoomAt(null, 1.5) }, '−'),
    h('button', { title: 'Fit the piece', onclick: () => fit() }, 'Fit'),
    h('button', { title: 'Zoom in (Ctrl+wheel)', onclick: () => zoomAt(null, 1 / 1.5) }, '+'),
    h('button', { title: 'Taller lanes', onclick: () => { rowH = Math.min(80, rowH + 6); layout(); } }, '↕+'),
    h('button', { title: 'Shorter lanes', onclick: () => { rowH = Math.max(18, rowH - 6); layout(); } }, '↕−'),
    h('button', { class: 'tl-mode on', title: 'Edit: select, move and copy phrases and clips (drag), trim clips', onclick: () => setMode('edit') }, '↖'),
    h('button', { class: 'tl-mode', title: 'Pan: a drag scrolls in time', onclick: () => setMode('pan') }, '✋'),
    h('select', { class: 'tl-snap', title: 'Snap when moving in the timeline', onchange: (e) => { tsnap = e.target.value; } },
      h('option', { value: 'bar' }, 'Bar'), h('option', { value: 'beat', selected: true }, 'Beat'), h('option', { value: 'off' }, 'Off')),
    h('select', { class: 'tl-snap', title: 'Follow playhead: off, page, or centred. Manual scroll pauses follow for 5 s.', onchange: (e) => { followMode = e.target.value; follow = followMode !== 'off'; } },
      h('option', { value: 'off' }, 'follow: off'),
      h('option', { value: 'page', selected: true }, 'follow: page'),
      h('option', { value: 'cont' }, 'follow: centred')) ,
    h('button', { class: 'tl-mode', title: 'Loop: Alt+drag on the ruler sets it; click toggles', onclick: (e) => { const on = loopReg.toggle(); e.currentTarget.classList.toggle('on', on); draw(); } }, 'loop'),
    h('button', { title: 'Clear loop', onclick: () => { loopReg.clear(); draw(); } }, 'loop ✕'),
    h('button', { title: 'Add a marker at the playhead (double-click the ruler works too)', onclick: () => addMark(now) }, '⚑ marker'),
    h('button', { title: 'Punch in at the playhead (I)', onclick: () => { punch.a = now; draw(); } }, 'in'),
    h('button', { title: 'Punch out at the playhead (O)', onclick: () => { punch.b = now; draw(); } }, 'out'),
    h('button', { title: 'Clear punch range', onclick: () => { punch = { a: null, b: null }; draw(); } }, 'punch ✕'),
    h('button', { title: 'Cycle clip colour of the selected track', onclick: () => { const t = selected; if (!t) return; const cols = ['#6f7cff', '#ff8a5b', '#4dd2ff', '#ffd24d', '#ff6b9d', '#7dff6b']; t.clipColor = cols[(cols.indexOf(t.clipColor) + 1) % cols.length]; layout(); } }, '🎨'));
  const headGut = h('div', { class: 'tl-gut' }, h('div', { class: 'tl-gutlabel' }, 'Bars · time'),
    h('div', { class: 'tl-gutlabel', style: 'margin-top:4px' }, 'Markers · meter · tempo'),
    h('div', { class: 'tl-gutlabel', style: 'margin-top:14px' }, 'Structure'), zoomBtns);
  const footGut = h('div', { class: 'tl-gut' }, h('div', { class: 'tl-gutlabel' }, 'Loudness'),
    ...KIND.map(([, n, col]) => h('div', { class: 'tl-messlabel', style: `color:${col}` }, n)));
  const mid = h('div', { class: 'tl-mid' }, h('div', { class: 'tl-rows' }, names, lanes, phLanes));
  const head = h('div', { class: 'tl-head', style: `height:${TOP_H}px;position:relative` }, headGut, top, loopDiv, phTop);
  const foot = h('div', { class: 'tl-foot', style: `height:${BOT_H}px;position:relative` }, footGut, bot, phBot);
  const hRange = h('input', { type: 'range', class: 'tl-hrange', min: '0', max: '1000', value: '0', title: 'Scroll in time (drag) — vertical scroll is the wheel/trackpad over the lanes; side bar scrolls with the lanes' });
  const hScroll = h('div', { class: 'tl-hscroll' },
    h('button', { class: 'tl-hbtn', title: 'Scroll back in time', onclick: () => scrollBy(-(view.t1 - view.t0) / 3) }, '◀'),
    hRange,
    h('button', { class: 'tl-hbtn', title: 'Scroll forward in time', onclick: () => scrollBy((view.t1 - view.t0) / 3) }, '▶'),
    h('span', { class: 'tl-hlab' }, 'time ↔ · lanes ↕ (wheel/trackpad)'));
  hRange.addEventListener('input', () => {
    followPauseUntil = Date.now() + 5000;
    const D = Math.max(1, S ? S.duration_s : 60), span = view.t1 - view.t0;
    const maxT0 = Math.max(0, D - span);
    view.t0 = (+hRange.value / 1000) * maxT0; view.t1 = view.t0 + span; draw();
  });
  const root = h('div', { class: 'tl' },
    mini,
    head,
    mid,
    hScroll,
    foot);
  wrap.replaceChildren(root);

  const dpr = () => window.devicePixelRatio || 1;
  // gutter width follows the responsive CSS (190px desktop -> 110px tablet); measure it so lanes never
  // collapse to 50px on small screens or overlap the gutter on large ones.
  const gutW = () => { const g = root.querySelector('.tl-gut'); return Math.max(80, g ? g.offsetWidth : 140); };
  const W = () => Math.max(50, (top.parentElement.clientWidth || 600) - gutW());
  const X = (t) => (t - view.t0) / (view.t1 - view.t0) * W();
  const T = (x) => view.t0 + x / W() * (view.t1 - view.t0);
  const size = (c, w, hgt) => {
    const k = dpr(); c.width = Math.round(w * k); c.height = Math.round(hgt * k); c.style.width = `${w}px`; c.style.height = `${hgt}px`;
    const g = c.getContext('2d'); g.setTransform(k, 0, 0, k, 0, 0); return g;
  };

  // ------------------------------------------------------------------ rows (sidebar)
  function refreshRows() {
    if (!S) return;
    meters.clear();
    names.replaceChildren(...S.tracks.map((t) => {
      const cv = h('canvas', { class: 'tl-meter' });
      meters.set(t.name, { cv, m: { rms: -100, held: -100, heldAt: 0, max: -100 } });
      const edited = cb.isEdited && cb.isEdited(t);
      return h('div', {
      class: `tl-name ${t.name === selected ? 'sel' : ''} ${t._mute ? 'muted' : ''}`, style: `height:${rowH}px`,
      title: `${t.name}\n${t.instrument} · ${t.role || '?'}${t.audio ? ' · recorded file' : t.stem ? '' : ' · no stem'}${edited ? '\nnotes edited: heard as a sketch until the next render' : ''}`,
      onclick: () => cb.onSelect && cb.onSelect(t),
      ondblclick: () => cb.onOpenEditor && cb.onOpenEditor(t),
      onmouseenter: () => hover(t), onmouseleave: () => hover(null),
    },
    h('span', { class: 'tl-dot', style: `background:${colorOf(t)}` }),
    h('span', { class: 'tl-nm' }, t.audio ? `🎙 ${t.name}` : t.name, edited ? h('span', { class: 'tl-edited', title: 'notes edited (sketch until render)' }, ' ✎') : ''),
    rowH >= 24 ? h('span', { class: 'tl-role' }, t.role || '') : '',
    h('button', { class: `tl-ms ${t._mute ? 'on' : ''}`, title: 'Mute (preview)', onclick: (e) => { e.stopPropagation(); cb.onMute && cb.onMute(t); } }, 'M'),
    h('button', { class: `tl-ms ${t._solo ? 'on solo' : ''}`, title: 'Solo (preview)', onclick: (e) => { e.stopPropagation(); cb.onSolo && cb.onSolo(t); } }, 'S'),
    rowH >= 24 ? h('button', { class: `tl-ms ${t._freeze ? 'on' : ''}`, title: 'Freeze (preview state — render order)', onclick: (e) => { e.stopPropagation(); t._freeze = !t._freeze; refreshRows(); drawLanes(); } }, '❄') : '',
    rowH >= 24 ? h('button', { class: `tl-ms ${t._lock ? 'on' : ''}`, title: 'Lock (blocks edits)', onclick: (e) => { e.stopPropagation(); t._lock = !t._lock; refreshRows(); } }, '🔒') : '',
    rowH >= 24 ? h('button', { class: `tl-ms ${t._hide ? 'on' : ''}`, title: 'Hide track', onclick: (e) => { e.stopPropagation(); t._hide = !t._hide; refreshRows(); draw(); } }, '👁') : '',
    cv);
    }));
  }
  function setMode(m) { mode = m; root.querySelectorAll('.tl-mode').forEach((b, i) => b.classList.toggle('on', (i === 0) === (m === 'edit'))); lanes.style.cursor = m === 'pan' ? 'grab' : 'default'; }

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
    if (punch.a != null && punch.b != null) {
      const a = X(Math.min(punch.a, punch.b)), b = X(Math.max(punch.a, punch.b));
      g.fillStyle = 'rgba(255, 210, 77, 0.16)'; g.fillRect(a, 0, Math.max(1, b - a), TOP_H);
      g.fillStyle = '#ffd24d'; g.fillRect(a, 0, 1, TOP_H); if (b - a > 3) g.fillRect(b, 0, 1, TOP_H);
    }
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
    // user markers + score markers (flags row)
    const um = [...(grid.markers || []).map((m) => ({ t: m.t, name: m.name, col: '#9aa6ff' })), ...markStore.all().map((m) => ({ t: m.t, name: m.name, col: '#ffd166' }))];
    for (const m of um) { if (m.t < view.t0 || m.t > view.t1) continue; const x = X(m.t); g.fillStyle = m.col; g.fillRect(x, 44, 1, 10); }
    // loop region
    const L = loop(); if (L) { const a = X(L.a), b = X(L.b); g.fillStyle = loopOnVal() ? 'rgba(111,124,255,0.18)' : 'rgba(111,124,255,0.08)'; g.fillRect(a, 0, Math.max(1, b - a), TOP_H); }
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
        g.fillText(`${i === 0 ? 'Room: ' : ''}${x.label} · ${x.rt60 ?? '?'} s${x.geometry ? ` · ${x.geometry.width_m}×${x.geometry.depth_m} m` : ''}`, a + Math.max(4, f + 3), ROOM_Y + 12, Math.max(0, b - a - f - 6));
      });
    }
    // playhead is an overlay div now (no 60fps canvas redraw)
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
      const ns = notesSec(t), isSel = esel && esel.name === t.name;
      if (cb.isEdited && cb.isEdited(t) && !t.audio) {     // the stem holds the old notes: the lane says so
        g.fillStyle = 'rgba(255,209,102,0.06)'; g.fillRect(0, y0, w, rowH - 1);
      }
      for (const r of regions(t, ns)) {     // phrases (or clips) as regions, like a DAW's clips
        if (r.s1 < view.t0 || r.s0 > view.t1) continue;
        const a = X(r.s0), b = X(r.s1), on = isSel && r.idx.some((i) => esel.idx.has(i));
        g.fillStyle = on ? 'rgba(255,255,255,0.16)' : 'rgba(255,255,255,0.05)'; g.fillRect(a, y0 + 1, b - a, hh);
        g.strokeStyle = on ? '#ffffff' : 'rgba(255,255,255,0.22)'; g.lineWidth = on ? 1.5 : 1; g.strokeRect(a + 0.5, y0 + 1.5, b - a - 1, hh - 1); g.lineWidth = 1;
        if (t.audio) drawClip(g, t, r, y0, hh);
      }
      if (ns.length && rowH >= 18 && !t.audio) {   // the notes, scaled to the lane's own pitch range
        let lo = 127, hi = 0; for (const n of ns) { lo = Math.min(lo, n[2]); hi = Math.max(hi, n[2]); }
        const nh = Math.max(1.5, Math.min(4, hh / Math.max(6, hi - lo + 1)));
        ns.forEach(([st, d, p], i) => {
          if (st + d < view.t0 || st > view.t1) return;
          g.fillStyle = isSel && esel.idx.has(i) ? '#ffd166' : t._mute ? 'rgba(255,255,255,0.25)' : 'rgba(255,255,255,0.8)';
          const yy = y0 + 3 + (hh - 6 - nh) * (1 - (p - lo) / Math.max(1, hi - lo));
          g.fillRect(X(st), yy, Math.max(1.5, X(st + d) - X(st) - 0.5), nh);
        });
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
    if (edrag && edrag.kind === 'range') {
      const y0 = edrag.row * rowH, a = Math.min(edrag.x0, edrag.x1), b = Math.max(edrag.x0, edrag.x1);
      g.fillStyle = 'rgba(111,124,255,0.18)'; g.fillRect(a, y0, b - a, rowH); g.strokeStyle = '#6f7cff'; g.strokeRect(a + 0.5, y0 + 0.5, b - a, rowH - 1);
    }
    if (dropAt) { g.fillStyle = 'rgba(62,224,161,0.25)'; g.fillRect(X(dropAt.s), 0, 3, H); }
    // playhead overlay div
  }

  // ------------------------------------------------------------------ notes as the page edits them
  // [[s, d, p, v]] in seconds: the edited notes when there are, else the score's
  const notesSec = (t) => (cb.notesOf ? cb.notesOf(t) : t.notes);
  // phrases: notes closer than a gap (two beats, at least 0.5 s) belong together; a recorded part's clip is one region
  function regions(t, ns) {
    const out = [];
    if (t.audio) { ns.forEach((n, i) => out.push({ s0: n[0], s1: n[0] + n[1], idx: [i] })); return out; }
    const order = ns.map((n, i) => i).sort((a, b) => ns[a][0] - ns[b][0]);
    const gap = Math.max(0.5, 2 * 60 / ((S && S.bpm) || 120));
    for (const i of order) {
      const [st, d] = ns[i], r = out[out.length - 1];
      if (r && st - r.s1 <= gap) { r.s1 = Math.max(r.s1, st + d); r.idx.push(i); } else out.push({ s0: st, s1: st + d, idx: [i] });
    }
    return out;
  }
  function drawClip(g, t, r, y0, hh) {
    const buf = cb.bufferOf && cb.bufferOf(t), n = notesSec(t)[r.idx[0]];
    g.fillStyle = '#e8ecf7'; g.font = '10px system-ui'; g.fillText(t.name, X(r.s0) + 4, y0 + 11);
    if (!buf || !n) return;
    const d0 = buf.getChannelData(0), sr = buf.sampleRate, mid = y0 + hh / 2 + 4, amp = hh / 2 - 6, off = n[4] || 0;
    g.fillStyle = 'rgba(220,228,255,0.6)';
    const xa = Math.max(0, X(r.s0)), xb = Math.min(W(), X(r.s1));
    for (let x = Math.floor(xa); x < xb; x++) {
      const i0 = Math.floor((T(x) - r.s0 + off) * sr), i1 = Math.floor((T(x + 1) - r.s0 + off) * sr);
      let pk = 0; for (let j = Math.max(0, i0); j < Math.min(d0.length, i1); j += Math.max(1, (i1 - i0) >> 5)) pk = Math.max(pk, Math.abs(d0[j]));
      g.fillRect(x, mid - pk * amp, 1, Math.max(1, pk * amp * 2));
    }
  }

  // ------------------------------------------------------------------ editing in the lanes
  const clock = () => cb.clock();
  function snapS(sec) {                     // a time on the timeline's snap, in seconds
    if (tsnap === 'off') return sec;
    const k = clock(), b = k.beat(sec);
    return k.sec(tsnap === 'bar' ? snapBeat(k, b, 'bar') : snapBeat(k, b, 4 / k.barAt(b).den));
  }
  function laneHit(t, x) {                  // the region under x: {r, edge: 'start'|'end'|null}
    const ns = notesSec(t);
    for (const r of regions(t, ns)) {
      const a = X(r.s0), b = X(r.s1);
      if (x >= a - 2 && x <= b + 2) return { r, edge: t.audio && x - a < 6 ? 'start' : t.audio && b - x < 6 ? 'end' : null };
    }
    return null;
  }
  function editDown(ev) {
    const r = lanes.getBoundingClientRect(), x = ev.clientX - r.left, y = ev.clientY - r.top, row = Math.floor(y / rowH), t = S && S.tracks[row];
    if (!t) return false;
    cb.onSelect && cb.onSelect(t);
    const hit = laneHit(t, x);
    if (hit) {
      const inSel = esel && esel.name === t.name && hit.r.idx.some((i) => esel.idx.has(i));
      if (!inSel) esel = { name: t.name, idx: new Set(hit.r.idx) };
      else if (ev.shiftKey) { hit.r.idx.forEach((i) => esel.idx.add(i)); }
      edrag = { kind: hit.edge || 'move', t, x0: x, s0: T(x), copy: ev.altKey, hit };
    } else {
      esel = null;
      edrag = { kind: 'range', t, row, x0: x, x1: x };
      cb.onSeek && cb.onSeek(Math.max(0, T(x)));
    }
    drawLanes();
    return true;
  }
  function editMove(ev) {
    if (!edrag) return;
    const r = lanes.getBoundingClientRect(), x = ev.clientX - r.left;
    if (edrag.kind === 'range') { edrag.x1 = x; drawLanes(); return; }
    edrag.x1 = x; edrag.moved = Math.abs(x - edrag.x0) > 3;
    if (!edrag.moved) return;
    const base = edrag.hit.r.s0, want = snapS(base + (T(x) - edrag.s0));
    edrag.ds = want - base;
    cb.onLanePreview && cb.onLanePreview(edrag.t, esel.idx, edrag.kind, edrag.ds, edrag.copy);
  }
  function editUp() {
    const d = edrag; edrag = null;
    if (!d) return;
    if (d.kind === 'range') {
      const a = T(Math.min(d.x0, d.x1)), b = T(Math.max(d.x0, d.x1));
      if (Math.abs(d.x1 - d.x0) > 3) {
        const idx = new Set(); notesSec(d.t).forEach((n, i) => { if (n[0] < b && n[0] + n[1] > a) idx.add(i); });
        esel = idx.size ? { name: d.t.name, idx } : null;
      }
      drawLanes(); return;
    }
    if (d.moved && d.ds) esel = cb.onLaneEdit ? cb.onLaneEdit(d.t, esel.idx, d.kind, d.ds, d.copy) || esel : esel;
    else cb.onLanePreview && cb.onLanePreview(null);
    drawLanes();
  }
  lanes.addEventListener('dblclick', (ev) => {
    const r = lanes.getBoundingClientRect(), t = S && S.tracks[Math.floor((ev.clientY - r.top) / rowH)];
    if (t) cb.onOpenEditor && cb.onOpenEditor(t, T(ev.clientX - r.left));
  });
  lanes.tabIndex = 0;
  lanes.addEventListener('keydown', (e) => {
    if (!esel) return;
    const t = S.tracks.find((x) => x.name === esel.name);
    if (!t) return;
    if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); e.stopPropagation(); cb.onLaneDelete && cb.onLaneDelete(t, esel.idx); esel = null; drawLanes(); }
    else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'd') {
      e.preventDefault(); e.stopPropagation();
      const ns = notesSec(t), a = Math.min(...[...esel.idx].map((i) => ns[i][0])), b = Math.max(...[...esel.idx].map((i) => ns[i][0] + ns[i][1]));
      const len = snapS(b) - snapS(a) || (b - a);
      esel = cb.onLaneEdit ? cb.onLaneEdit(t, esel.idx, 'move', len, true) || esel : esel; drawLanes();
    } else if (e.key === 'Escape') { esel = null; drawLanes(); }
  });

  // ------------------------------------------------------------------ dropping a recorded part
  let dropAt = null;
  root.addEventListener('dragover', (ev) => {
    if (!ev.dataTransfer || ![...ev.dataTransfer.types].includes('Files')) return;
    ev.preventDefault(); ev.dataTransfer.dropEffect = 'copy';
    const r = lanes.getBoundingClientRect();
    dropAt = { s: Math.max(0, snapS(T(ev.clientX - r.left))) }; drawLanes();
  });
  root.addEventListener('dragleave', (ev) => { if (!root.contains(ev.relatedTarget)) { dropAt = null; drawLanes(); } });
  root.addEventListener('drop', (ev) => {
    ev.preventDefault();
    const f = ev.dataTransfer && ev.dataTransfer.files && ev.dataTransfer.files[0], at = dropAt ? dropAt.s : now;
    dropAt = null; drawLanes();
    if (f && cb.onDropFile) cb.onDropFile(f, at);
  });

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
    // playhead overlay div
  }

  // Per-tick: only move overlay divs (no canvas realloc). Full draw() only on scroll/zoom/data/resize.
  function syncHScroll() {
    const D = Math.max(1, S ? S.duration_s : 60), span = view.t1 - view.t0;
    const maxT0 = Math.max(0, D - span);
    const v = maxT0 ? Math.round((view.t0 / maxT0) * 1000) : 0;
    if (document.activeElement !== hRange && hRange.value !== String(v)) hRange.value = String(v);
  }
  function updatePlayhead() {
    const x = X(now), gut = gutW(), on = x >= 0 && x <= W();
    for (const ph of [phTop, phLanes, phBot]) { ph.style.display = on ? 'block' : 'none'; ph.style.left = `${gut + x}px`; }
    phLanes.style.top = `${mid.scrollTop}px`;
    const gut2 = gutW();
    const L2 = loop(); if (L2) { loopDiv.style.display = 'block'; loopDiv.style.left = `${gut2 + X(L2.a)}px`; loopDiv.style.width = `${Math.max(1, X(L2.b) - X(L2.a))}px`; }
    else loopDiv.style.display = 'none';
    drawMinimapMod(mini, S, view, now, L2, markStore.all());
    syncHScroll();
    const L3 = loop(); if (loopOnVal() && L3 && now >= L3.b - 0.02 && cb.onSeek) { cb.onSeek(L3.a, { scrub: true }); return; }
  }
  function addMark(t) {
    const name = prompt('Marker name:', `mark ${markStore.length + 1}`);
    if (!name) return;
    markStore.add(Math.max(0, t), name); draw();
  }
  function draw() { drawTop(); drawLanes(); drawBot(); updatePlayhead(); }
  function layout() { refreshRows(); draw(); }

  // ------------------------------------------------------------------ interaction
  function zoomAt(at, z) {
    const span = view.t1 - view.t0;
    at = at == null ? (view.t0 + view.t1) / 2 : at;
    const ns = Math.max(1, Math.min((S ? S.duration_s : 60) + 20, span * z));
    view.t0 = Math.max(0, at - (at - view.t0) * ns / span); view.t1 = view.t0 + ns; draw();
  }
  function scrollBy(dt) { followPauseUntil = Date.now() + 5000; const span = view.t1 - view.t0; view.t0 = Math.max(0, view.t0 + dt); view.t1 = view.t0 + span; draw(); }

  // hovering a part (its name or its lane) tells the page, which isolates it on the stage and in the issue list
  let hovered = null;
  function hover(t) { if (t !== hovered) { hovered = t; cb.onHover && cb.onHover(t); } }

  // the ruler and the room strip scrub: the playhead follows the pointer, so a room change is crossed at the speed of
  // the hand and the stage box and the room crossfade follow it. Shift+drag there pans; everywhere else a drag pans.
  function attach(c, rowOf) {
    c.addEventListener('pointerdown', (ev) => {
      if (c === lanes && mode === 'edit' && ev.button === 0 && !ev.shiftKey) {
        if (editDown(ev)) {
          lanes.focus();
          const mv = (e) => editMove(e), up = () => { window.removeEventListener('pointermove', mv); window.removeEventListener('pointerup', up); editUp(); };
          window.addEventListener('pointermove', mv); window.addEventListener('pointerup', up);
          return;
        }
      }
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
  mini.addEventListener('pointerdown', (ev) => {
    const r = mini.getBoundingClientRect(), D = Math.max(1, S ? S.duration_s : 60), span = view.t1 - view.t0;
    const t = (ev.clientX - r.left) / (r.width || 1) * D;
    if (ev.shiftKey) { view.t0 = Math.max(0, t - span / 2); view.t1 = view.t0 + span; }
    else { view.t0 = Math.max(0, Math.min(D - span, Math.max(0, t - span / 2))); view.t1 = view.t0 + span; }
    draw();
  });
  // double-click ruler adds a marker at that time
  top.addEventListener('dblclick', (ev) => { const r = top.getBoundingClientRect(); addMark(T(ev.clientX - r.left)); });
  attach(top, null); attach(bot, null);
  attach(lanes, (y) => (S ? S.tracks[Math.floor(y / rowH)] : null));
  lanes.addEventListener('pointermove', (ev) => { if (S && !ev.buttons) hover(S.tracks[Math.floor((ev.clientY - lanes.getBoundingClientRect().top) / rowH)] || null); });
  lanes.addEventListener('pointerleave', () => hover(null));
  mid.addEventListener('scroll', () => { followPauseUntil = Date.now() + 5000; updatePlayhead(); }, { passive: true });
  top.addEventListener('pointerdown', (ev) => {
    if (!ev.altKey) return;
    ev.stopImmediatePropagation();
    const r = top.getBoundingClientRect(), a = T(ev.clientX - r.left);
    loopReg.set(a, a); loopReg.setOn(true);
    const mv = (e) => { loopReg.set(a, T(e.clientX - r.left)); draw(); };
    const up = (e) => { loopReg.set(a, T(e.clientX - r.left)); draw(); window.removeEventListener('pointermove', mv); window.removeEventListener('pointerup', up); };
    window.addEventListener('pointermove', mv); window.addEventListener('pointerup', up);
  }, true);
  top.style.cursor = 'ew-resize';

  let lastW = 0, lastH = 0;
  new ResizeObserver(() => {
    const w = root.clientWidth, hgt = root.clientHeight;
    if (Math.abs(w - lastW) < 2 && Math.abs(hgt - lastH) < 2) return;
    lastW = w; lastH = hgt; draw();
  }).observe(root);

  function fit() { if (S) { view.t0 = 0; view.t1 = Math.max(4, S.duration_s + 1); draw(); } }

  return {
    setData(session, frames, mess, v, col) {
      const fresh = S !== session;
      S = session; F = frames; M = mess; valuesOf = v; colorOf = col;
      const want = scenes().length > 1 ? ROOM_Y + ROOM_H + 2 : 92;
      if (want !== TOP_H) { TOP_H = want; head.style.height = `${TOP_H}px`; }
      if (fresh) refreshRows();
      draw();
    },
    fit,
    focus(t0, t1) { const pad = Math.max(1, (t1 - t0) * 0.3); view.t0 = Math.max(0, t0 - pad); view.t1 = t1 + pad; draw(); },
    setTime(t) {
      now = t;
      const paused = Date.now() < followPauseUntil;
      if (follow && !paused) {
        if (followMode === 'cont') { const s = view.t1 - view.t0; view.t0 = Math.max(0, t - s * 0.5); view.t1 = view.t0 + s; draw(); }
        else if (followMode === 'page' && (t > view.t1 || t < view.t0)) { const s = view.t1 - view.t0; view.t0 = Math.max(0, t - s * 0.1); view.t1 = view.t0 + s; draw(); }
      }
      updatePlayhead();
    },
    setLoop(l) { if (l) loopReg.set(l.a, l.b); else loopReg.clear(); draw(); },
    setSelected(n) {
      selected = n; refreshRows(); drawLanes();
      const i = S ? S.tracks.findIndex((t) => t.name === n) : -1;
      if (i >= 0) {                         // bring the selected lane into view
        const y = i * rowH;
        if (y < mid.scrollTop || y + rowH > mid.scrollTop + mid.clientHeight) mid.scrollTop = Math.max(0, y - mid.clientHeight / 3);
      }
    },
    refreshRows: () => { refreshRows(); drawLanes(); },
    // live meters in the part headers: levelOf(name) -> {rms, peak}; step/draw come from mixerview.js
    meters(levelOf, step, drawFn) {
      const t = performance.now();
      for (const [n, x] of meters) { step(x.m, levelOf(n), t); drawFn(x.cv, x.m, false); }
    },
    clearSelection() { esel = null; drawLanes(); },
    draw,
  };
}
