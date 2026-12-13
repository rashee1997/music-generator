// timeline.js - the arrangement view, laid out like a DAW:
//
//   ┌ gutter ─────────┬ ruler: bar numbers + beats, time, markers, meter and tempo changes ──────────┐  pinned
//   │                 │ Structure: the score's sections (shade = energy), hits, the dynamics curve   │
//   │                 │ Room (when the space has scenes): which room is heard, its fade, its decay   │
//   │                 │ SFX: every hit of every effects part (sfx:<preset>) as a labelled block       │
//   │                 │ FX: every timed effect treatment of every part, as a span                    │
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
// empty space below becomes a recorded part starting where it was dropped; a MIDI file opens the import (transfer.js);
// a sound dragged from the Browser lands where it is dropped (browser.js).
// SFX lane: drag a hit to move it (the part's notes, the same edit as a lane), Del removes it, double-click a hit opens
// its effect in the SFX designer, double-click empty space places a hit there. FX lane: drag a span to move it, its
// edges to retime it (the part's own mix chain; an effect that comes from a preset is drawn dashed and is changed in
// the FX tab), double-click opens the part's rack. Both lanes can be hidden from the tool bar.
// Markers and the loop are the score's (`markers`, `loop`, in beats; scripts/score_ops.py): double-click the head adds a
// marker, right-click one renames or removes it, Alt+drag on the ruler sets the loop; Save writes them. Right-click a
// section in Structure to copy, move or delete it in every part (it saves at once, after showing the new form).

import { snapBeat } from './beats.js';
import { stemRgba } from './colors.js';
import { HOP } from './mess.js';
import { h } from './strip.js';
import { editedKeys } from './motion.js';
import { createMarkerStore } from './markers.js';
import { createLoopRegion } from './loop_region.js';
import { drawMinimap as drawMinimapMod } from './minimap.js';
import { RANGES as AUTO_RANGES, SHAPES, SHAPE_LABEL, label as autoLabel, nextShape, valueAt as autoValueAt } from './automation.js';

const KIND = [['clash', 'Fighting', '#ff6b6b'], ['crowd', 'Crowded', '#ffb84d'], ['bleed', 'Echo bleed', '#b38cff'], ['clutter', 'Too busy', '#4dd2ff']];
// Head rows (px from the top of the head drawing): bars+beats 0-16, time 18-28 (the sticky ruler, RULER_H), then
// meter/tempo 32-41, markers/hits 44-53, structure 58-88 and the room strip when the space has scenes. Below the lanes
// the optional foot: loudness, then one thin row per mess kind - both off until the user adds them.
const RULER_H = 30, STRUCT_Y = 58, STRUCT_H = 30, ROOM_Y = 94, ROOM_H = 18, SFX_H = 22, FX_ROW = 13, FX_MAX_ROWS = 5;
const LOUD_H = 44, MESS_H = 11, MESS_GAP = 13;
const PREFS_KEY = 'mixer.timeline';
const mmss = (t) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, '0')}`;

export function createTimeline(wrap, cb) {
  let S = null, F = null, M = null, valuesOf = null, colorOf = null, now = 0, selected = null, rowH = 34, follow = true, followMode = 'page', followPauseUntil = 0, TOP_H = 90;
  const prefs = Object.assign({ loud: false, mess: false, sfx: true, fx: true }, JSON.parse(localStorage.getItem(PREFS_KEY) || '{}'));
  let SFX_Y = 0, FX_Y = 0, FX_H = 0, fxDrag = null;                      // where the SFX and FX lanes sit in the head (0 = hidden)
  let botH = 0;
  const markStore = createMarkerStore(), loopReg = createLoopRegion();
  const loop = () => loopReg.loop, loopOnVal = () => loopReg.on;
  // the score's own markers come from the page (saved in the score, in beats); without it they live here only
  const userMarks = () => (cb.markersOf ? cb.markersOf() : markStore.all());
  let mode = 'edit', tsnap = 'beat', esel = null, edrag = null;          // esel: {name, idx: Set} of the working notes
  let autoOn = false, autoParam = 'gain_db', autoShape = 'linear';
  const autoRange = () => AUTO_RANGES[autoParam] || [0, 1];
  const meters = new Map();                                               // part -> {cv, m}
  const scenes = () => (cb.scenes ? cb.scenes() : ((S && S.space && S.space.scenes) || []));
  const view = { t0: 0, t1: 60 };

  // ------------------------------------------------------------------ DOM
  const ruler = h('canvas', { class: 'tl-c' }), top = h('canvas', { class: 'tl-c' }), lanes = h('canvas', { class: 'tl-c' }), bot = h('canvas', { class: 'tl-c' });
  const off = document.createElement('canvas');                          // the head is drawn once here, then split
  const phRuler = h('div', { class: 'tl-playhead' }), phAll = h('div', { class: 'tl-playhead' });
  const phMini = h('div', { class: 'tl-playhead mini' });
  const loopDiv = h('div', { class: 'tl-loop' });
  const mini = h('canvas', { class: 'tl-minimap', title: 'Overview: drag the frame to scroll, click to jump' });
  const names = h('div', { class: 'tl-names' });
  const loopBtn = h('button', { class: 'tl-tog', title: 'Loop on/off (Alt+drag on the ruler sets the range)', onclick: () => { const on = loopReg.toggle(); loopBtn.classList.toggle('on', on); draw(); } }, '⟳ Loop');
  const togBtn = (key, label, tip) => {
    const show = () => { b.classList.toggle('on', prefs[key]); b.textContent = `${prefs[key] ? '✓' : '+'} ${label}`; };
    const b = h('button', { class: 'tl-tog', title: tip, onclick: () => {
      prefs[key] = !prefs[key]; show(); localStorage.setItem(PREFS_KEY, JSON.stringify(prefs));
      if (key === 'sfx' || key === 'fx') { headLayout(); draw(); return; }
      buildFoot(); draw();
      if (prefs[key]) requestAnimationFrame(() => { mid.scrollTop = mid.scrollHeight; });
    } });
    show();
    return b;
  };
  const loudBtn = togBtn('loud', 'Loudness', 'Show or remove a row under the lanes: every part\'s share of the level over time');
  const messBtn = togBtn('mess', 'Mess', 'Show or remove rows under the lanes: where parts fight, crowd, ring into each other or get too busy');
  const sfxBtn = togBtn('sfx', 'SFX', 'Show or hide the SFX lane: every hit of every effects part');
  const fxBtn = togBtn('fx', 'FX', 'Show or hide the FX lane: every timed effect treatment of every part');
  const autoBtn = h('button', { class: 'tl-tog', title: 'Show and draw each part\'s automation: click adds a point, drag moves it, right-click deletes it, Alt+click changes the shape of the curve that leaves it. Saved in the score in beats; plays now and in the render', onclick: () => { autoOn = !autoOn; autoBtn.classList.toggle('on', autoOn); autoSel.hidden = !autoOn; shapeSel.hidden = !autoOn; drawLanes(); } }, '∿ Auto');
  const autoSel = h('select', { class: 'tl-snap', hidden: true, title: 'Which lane to show and draw', onchange: (e) => { autoParam = e.target.value; drawLanes(); } },
    h('option', { value: 'gain_db' }, 'Auto: Level (dB)'), h('option', { value: 'send' }, 'Auto: Room send'), h('option', { value: 'pan' }, 'Auto: Pan'));
  const shapeSel = h('select', { class: 'tl-snap', hidden: true, title: 'The curve a new point starts (Alt+click a point to change its own)', onchange: (e) => { autoShape = e.target.value; } },
    ...SHAPES.map((k) => h('option', { value: k }, `Curve: ${SHAPE_LABEL[k]}`)));
  const curvesBtn = h('button', { title: 'Edit tempo_points (rubato/accel) and dynamics curve', onclick: () => cb.onOpenCurves && cb.onOpenCurves() }, '〰 Curves');
  const tools = h('div', { class: 'tl-tools' },
    h('span', { class: 'tl-grp' },
      h('button', { class: 'tl-mode on', title: 'Edit: select, move and copy phrases and clips (drag), trim clips', onclick: () => setMode('edit') }, '↖'),
      h('button', { class: 'tl-mode', title: 'Pan: a drag scrolls in time', onclick: () => setMode('pan') }, '✋')),
    h('select', { class: 'tl-snap', title: 'Snap when moving in the timeline', onchange: (e) => { tsnap = e.target.value; } },
      h('option', { value: 'bar' }, 'Snap: bar'), h('option', { value: 'beat', selected: true }, 'Snap: beat'), h('option', { value: 'off' }, 'Snap: off')),
    h('span', { class: 'tl-grp' },
      h('button', { title: 'Zoom out (Ctrl+wheel)', onclick: () => zoomAt(null, 1.5) }, '−'),
      h('button', { title: 'Show the whole piece', onclick: () => fit() }, 'Fit'),
      h('button', { title: 'Zoom in (Ctrl+wheel)', onclick: () => zoomAt(null, 1 / 1.5) }, '+')),
    h('span', { class: 'tl-grp' },
      h('button', { title: 'Shorter lanes', onclick: () => { rowH = Math.max(18, rowH - 6); layout(); } }, '↕−'),
      h('button', { title: 'Taller lanes', onclick: () => { rowH = Math.min(80, rowH + 6); layout(); } }, '↕+')),
    h('select', { class: 'tl-snap', title: 'Follow the playhead while playing (scrolling by hand pauses it for 5 s)', onchange: (e) => { followMode = e.target.value; follow = followMode !== 'off'; } },
      h('option', { value: 'off' }, 'Follow: off'), h('option', { value: 'page', selected: true }, 'Follow: page'), h('option', { value: 'cont' }, 'Follow: centre')),
    loopBtn,
    h('button', { title: 'Add a marker at the playhead (or double-click the ruler)', onclick: () => addMark(now) }, '⚑ Marker'),
    h('button', { title: 'Place a sound effect at the playhead (or double-click the SFX lane)', onclick: () => cb.onSfxAdd && cb.onSfxAdd(now) }, '＋ SFX'),
    autoBtn, autoSel, shapeSel, curvesBtn,
    h('span', { class: 'grow' }),
    sfxBtn, fxBtn, loudBtn, messBtn);
  const gl = (txt, y) => h('div', { class: 'tl-gutlabel', style: `top:${y}px` }, txt);
  const gsep = (y) => h('div', { class: 'tl-gutsep', style: `top:${y}px` });
  const roomLab = gl('Room', ROOM_Y - RULER_H + 3);
  const roomSep = gsep(ROOM_Y - RULER_H - 3);
  const sfxLab = gl('SFX', 0), fxLab = gl('FX', 0);
  const sfxSep = gsep(0), fxSep = gsep(0);
  // one scrolling surface: the ruler sticks to the top, everything else (structure, room, lanes, loudness, mess) scrolls
  const rulerRow = h('div', { class: 'tl-ruler' }, h('div', { class: 'tl-gut abs' }, gl('Bar · time', 9)), ruler, phRuler);
  const head = h('div', { class: 'tl-head', style: `height:${TOP_H - RULER_H}px` },
    h('div', { class: 'tl-gut abs' },
      gl('Meter · tempo', 1), gsep(12),
      gl('Markers', 14), gsep(26),
      gl('Structure', STRUCT_Y - RULER_H + 8),
      roomSep, roomLab, sfxSep, sfxLab, fxSep, fxLab), top);
  const rows = h('div', { class: 'tl-rows' }, names, lanes);
  const footGut = h('div', { class: 'tl-gut abs' });
  const foot = h('div', { class: 'tl-foot' }, footGut, bot);
  const content = h('div', { class: 'tl-content' }, rulerRow, head, rows, foot, loopDiv, phAll);
  const mid = h('div', { class: 'tl-mid' }, content);
  const miniRow = h('div', { class: 'tl-band' }, h('div', { class: 'tl-gut' }, h('div', { class: 'tl-gutlabel' }, 'Overview')), h('div', { class: 'tl-mm' }, mini, phMini));
  const hsIn = h('div', { class: 'tl-hsin' }), hs = h('div', { class: 'tl-hs', title: 'Scroll in time (or Shift+wheel)' }, hsIn);
  const hsRow = h('div', { class: 'tl-band tl-hsrow' }, h('div', { class: 'tl-gut' }), hs);
  const root = h('div', { class: 'tl' }, tools, miniRow, mid, hsRow);
  wrap.replaceChildren(root);
  function buildFoot() {
    const lab = [];
    let y = 0;
    if (prefs.loud) { lab.push(h('div', { class: 'tl-gutlabel', style: 'top:4px' }, 'Loudness')); y = LOUD_H + 4; }
    if (prefs.mess) KIND.forEach(([, n, col], i) => lab.push(h('div', { class: 'tl-messlabel', style: `color:${col};top:${y + i * MESS_GAP - 1}px` }, n)));
    botH = (prefs.loud ? LOUD_H + 4 : 0) + (prefs.mess ? KIND.length * MESS_GAP + 4 : 0);
    footGut.replaceChildren(...lab); foot.style.height = `${botH}px`; foot.hidden = !botH; foot.style.display = botH ? '' : 'none';
  }
  buildFoot();
  // plain wheel scrolls the surface natively; Ctrl zooms; Shift, a sideways swipe, the overview, or a surface that
  // already fits scroll in time
  root.addEventListener('wheel', (ev) => {
    if (ev.target.closest && ev.target.closest('.tl-tools')) return;
    const r = lanes.getBoundingClientRect(), vOver = mid.scrollHeight - mid.clientHeight > 1;
    const sideways = Math.abs(ev.deltaX) > Math.abs(ev.deltaY) / 2;
    if (ev.ctrlKey || ev.metaKey) {
      ev.preventDefault(); zoomAt(T(ev.clientX - r.left), ev.deltaY > 0 ? 1.15 : 1 / 1.15);
    } else if (ev.shiftKey || sideways || !vOver || !mid.contains(ev.target)) {
      ev.preventDefault(); scrollBy((sideways ? ev.deltaX : ev.deltaY) / 600 * (view.t1 - view.t0));
    } else followPauseUntil = Date.now() + 5000;
  }, { passive: false });
  const span0 = () => Math.max(4, (S ? S.duration_s : 60) + 1);          // the length "Fit" shows; the scroll range
  hs.addEventListener('scroll', () => {
    if (!S) return;
    const D = span0(), span = view.t1 - view.t0, inner = hsIn.offsetWidth || 1;
    const t0 = Math.max(0, Math.min(Math.max(0, D - span), hs.scrollLeft / inner * D));
    if (Math.abs(t0 - view.t0) < span * 0.002) return;                   // our own sync, not the user
    followPauseUntil = Date.now() + 5000; view.t0 = t0; view.t1 = t0 + span; draw(true);
  }, { passive: true });
  function syncH() {
    if (!S) return;
    const D = span0(), span = view.t1 - view.t0, w = hs.clientWidth || W(), inner = Math.max(w, Math.round(w * D / span));
    if (Math.abs(hsIn.offsetWidth - inner) > 1) hsIn.style.width = `${inner}px`;
    const want = view.t0 / D * inner;
    if (Math.abs(hs.scrollLeft - want) > 1) hs.scrollLeft = want;
    hsRow.classList.toggle('off', inner <= w + 1);
  }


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
      const sp = (valuesOf && valuesOf(t).spatial) || t.spatial || {};
      const azTxt = sp.azimuth != null ? `${Math.round(sp.azimuth)}°` : '3D';
      return h('div', {
      class: `tl-name ${t.name === selected ? 'sel' : ''} ${t._mute ? 'muted' : ''}`, style: `height:${rowH}px`,
      title: `${t.name}\n${t.instrument} · ${t.role || '?'}${t.audio ? ' · recorded file' : t.stem ? '' : ' · no stem'}${edited ? '\nnotes edited: heard as a sketch until the next render' : ''}\nDouble-click lane: Editor (Shift+double-click or 3D pill: Spatial Quick-Edit)`,
      onclick: () => cb.onSelect && cb.onSelect(t),
      ondblclick: (e) => (e.shiftKey || /^(env|sfx):/.test(t.instrument || '')) ? (cb.onQuickSpatial && cb.onQuickSpatial(t, now)) : (cb.onOpenEditor && cb.onOpenEditor(t)),
      onmouseenter: () => hover(t), onmouseleave: () => hover(null),
    },
    h('span', { class: 'tl-dot', style: `background:${colorOf(t)}` }),
    h('span', { class: 'tl-nm' }, t.audio ? `🎙 ${t.name}` : t.name, edited ? h('span', { class: 'tl-edited', title: 'notes edited (sketch until render)' }, ' ✎') : ''),
    h('button', { class: 'tl-ms', title: 'Quick-edit spatial placement (azimuth, elevation, distance, gain)', onclick: (e) => { e.stopPropagation(); cb.onQuickSpatial && cb.onQuickSpatial(t, now); } }, azTxt),
    h('button', { class: `tl-ms ${t._mute ? 'on' : ''}`, title: 'Mute (preview)', onclick: (e) => { e.stopPropagation(); cb.onMute && cb.onMute(t); } }, 'M'),
    h('button', { class: `tl-ms ${t._solo ? 'on solo' : ''}`, title: 'Solo (preview)', onclick: (e) => { e.stopPropagation(); cb.onSolo && cb.onSolo(t); } }, 'S'),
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
    headLayout();                           // an edit can add an effect row or a hit: the head follows
    const w = W(), g = size(off, w, TOP_H);
    g.fillStyle = '#141518'; g.fillRect(0, 0, w, TOP_H);
    if (S) drawHead(g, w);
    const k = dpr(), split = (c, y, hh) => { const gc = size(c, w, hh); gc.drawImage(off, 0, Math.round(y * k), off.width, Math.round(hh * k), 0, 0, w, hh); };
    split(ruler, 0, RULER_H); split(top, RULER_H, TOP_H - RULER_H);
  }
  function drawHead(g, w) {
    const grid = S.grid || { bars: [], beats: [], markers: [], tempos: [], meters: [] };
    const px = pxPerBar(), every = barEvery(px, 34);
    // bar numbers and beat ticks
    g.font = '11px system-ui';
    for (const b of grid.bars) {
      if (b.t < view.t0 - 1 || b.t > view.t1) continue;
      const x = X(b.t);
      if ((b.n - 1) % every === 0) { g.fillStyle = '#969aa4'; g.fillRect(x, 0, 1, 16); g.fillStyle = '#e4e6ea'; g.fillText(String(b.n), x + 3, 11); }
      else if (px > 6) { g.fillStyle = '#4a5370'; g.fillRect(x, 8, 1, 8); }
    }
    if (px > 30) { g.fillStyle = '#3a3d44'; for (const t of grid.beats) if (t >= view.t0 && t <= view.t1) g.fillRect(X(t), 12, 1, 4); }
    // time row
    g.fillStyle = '#7d88a6'; g.font = '10px system-ui';
    const step = [0.5, 1, 2, 5, 10, 15, 30, 60, 120].find((s) => X(s) - X(0) >= 46) || 300;
    for (let t = Math.ceil(view.t0 / step) * step; t < view.t1; t += step) { const x = X(t); g.fillRect(x, 18, 1, 4); g.fillText(step < 1 ? t.toFixed(1) : mmss(t), x + 2, 28); }
    // meter and tempo changes
    for (const m of grid.meters || []) {
      if (m.t < view.t0 || m.t > view.t1) continue;
      g.fillStyle = '#5bd1ff'; g.font = 'bold 10px system-ui'; g.fillText(`${m.num}/${m.den}`, X(m.t) + 5, 40);
    }
    const tempos = grid.tempos || [];
    tempos.forEach((tp, i) => {
      if (tp.t < view.t0 || tp.t > view.t1) return;
      if (i > 0 && tempos[i - 1].bpm === tp.bpm) return;              // a point that only anchors a ramp
      g.fillStyle = '#ffd166'; g.font = '10px system-ui'; g.fillText(`♩=${Math.round(tp.bpm)}`, X(tp.t) + 29, 40);
    });
    // horizontal row dividers inside the head
    g.fillStyle = 'rgba(255,255,255,0.08)';
    g.fillRect(0, 42, w, 1);
    g.fillRect(0, 56, w, 1);
    // section markers (flags), the user's markers and hits (diamonds)
    const marks = [...(grid.markers || []).filter((m) => !m.user).map((m) => ({ t: m.t, name: m.name, col: '#9aa6ff' })),
      ...userMarks().map((m) => ({ t: m.t, name: m.name, col: '#ffd166' })),
      ...(S.hits || []).map((x) => ({ t: x.t, name: x.label || x.kind || 'hit', col: x.sync === 'hard' ? '#ff6b6b' : '#ffd166', hit: true }))]
      .sort((a, b) => a.t - b.t);
    let lastRight = -1e9;
    g.font = '10px system-ui';
    for (const m of marks) {
      if (m.t < view.t0 || m.t > view.t1) continue;
      const x = X(m.t);
      g.fillStyle = m.col; g.beginPath();
      if (m.hit) { g.moveTo(x, 44); g.lineTo(x + 4, 48); g.lineTo(x, 52); g.lineTo(x - 4, 48); }
      else { g.moveTo(x, 44); g.lineTo(x + 7, 44); g.lineTo(x + 7, 50); g.lineTo(x, 53); }
      g.fill();
      const tx = x + (m.hit ? 6 : 10);
      if (tx >= lastRight + 8) {
        const lbl = m.name.length > 24 ? m.name.slice(0, 23) + '…' : m.name;
        g.fillText(lbl, tx, 53);
        lastRight = tx + g.measureText(lbl).width;
      }
    }
    // loop region
    const L = loop(); if (L) { const a = X(L.a), b = X(L.b); g.fillStyle = loopOnVal() ? 'rgba(79,140,255,0.18)' : 'rgba(79,140,255,0.08)'; g.fillRect(a, 0, Math.max(1, b - a), TOP_H); }
    // structure
    const y0 = STRUCT_Y, yh = STRUCT_H;
    for (const s of S.sections || []) {
      const x0 = X(s.start_s), x1 = X(s.end_s ?? S.duration_s), e = s.energy ?? 0.5;
      g.fillStyle = `rgba(79,140,255,${0.12 + 0.5 * e})`; g.fillRect(x0, y0, Math.max(1, x1 - x0 - 1), yh);
      g.fillStyle = '#e4e6ea'; g.font = '11px system-ui'; g.fillText(s.name, x0 + 6, y0 + 13, Math.max(0, x1 - x0 - 8));
    }
    if ((S.dynamics || []).length) {
      g.strokeStyle = '#ffd166'; g.beginPath();
      S.dynamics.forEach(([t, v], i) => { const x = X(t), y = y0 + yh - 2 - v * (yh - 6); i ? g.lineTo(x, y) : g.moveTo(x, y); });
      g.stroke();
    }
    const sc = scenes();
    if (sc.length >= 1 && S.space && S.space.name) {   // which room is heard: a block per scene, its fade as a ramp (double-click: edit it)
      g.fillStyle = 'rgba(255,255,255,0.08)'; g.fillRect(0, ROOM_Y - 3, w, 1);
      const hoa = S.space.route && S.space.route.hoa, rtMax = Math.max(...sc.map((x) => x.rt60 || 0), 0.5);
      sc.forEach((x, i) => {
        const a = X(x.start_s), b = X(i + 1 < sc.length ? sc[i + 1].start_s : S.duration_s), f = X(x.start_s + (x.fade_s || 0)) - a;
        const shade = 0.15 + 0.55 * Math.min(1, (x.rt60 || 0) / rtMax);
        g.fillStyle = hoa ? `rgba(143,155,255,${shade})` : `rgba(120,120,140,${shade * 0.5})`;
        g.beginPath(); g.moveTo(a, ROOM_Y + ROOM_H); g.lineTo(a + f, ROOM_Y); g.lineTo(b, ROOM_Y); g.lineTo(b, ROOM_Y + ROOM_H); g.closePath(); g.fill();
        g.fillStyle = '#e4e6ea'; g.font = '10px system-ui';
        g.fillText(`${i === 0 ? 'Room: ' : ''}${x.label} · ${x.rt60 ?? '?'} s${x.geometry ? ` · ${x.geometry.width_m}×${x.geometry.depth_m} m` : ''}`, a + Math.max(6, f + 4), ROOM_Y + 12, Math.max(0, b - a - f - 8));
      });
    }
    if (SFX_Y) { g.fillStyle = 'rgba(255,255,255,0.08)'; g.fillRect(0, SFX_Y - 2, w, 1); drawSfxLane(g, w); }
    if (FX_Y) { g.fillStyle = 'rgba(255,255,255,0.08)'; g.fillRect(0, FX_Y - 2, w, 1); drawFxLane(g, w); }
    // playhead is an overlay div now (no 60fps canvas redraw)
  }

  // ------------------------------------------------------------------ the SFX and FX lanes
  const isSfx = (t) => /^sfx:/.test(t.instrument || '');
  const sfxTracks = () => (S ? S.tracks.filter(isSfx) : []);
  function sfxHits() {                      // [{t, i, s0, s1, label}] in time order
    const out = [];
    for (const t of sfxTracks()) notesSec(t).forEach((n, i) => out.push({ t, i, s0: n[0], s1: n[0] + Math.max(0.05, n[1]), label: t.instrument.slice(4) }));
    return out.sort((a, b) => a.s0 - b.s0);
  }
  function fxSpans() {                      // [{t, j, fx, own, row}]: timed effects, stacked so none overlaps
    const out = [];
    if (!S) return out;
    for (const t of S.tracks) {
      const v = valuesOf ? valuesOf(t) : {};
      (t.fx_preset || []).forEach((fx, j) => { if (fx.start_s != null || fx.end_s != null) out.push({ t, j, fx, own: false }); });
      (v.fx_mix || []).forEach((fx, j) => { if (fx.start_s != null || fx.end_s != null) out.push({ t, j, fx, own: true }); });
    }
    const ends = [];
    out.sort((a, b) => (a.fx.start_s || 0) - (b.fx.start_s || 0)).forEach((x) => {
      const a = x.fx.start_s || 0, b = x.fx.end_s ?? S.duration_s;
      let r = ends.findIndex((e) => e <= a); if (r < 0) { r = ends.length; ends.push(0); }
      ends[r] = b; x.row = Math.min(r, FX_MAX_ROWS - 1); x.a = a; x.b = b;
    });
    return out;
  }
  function headLayout() {                   // where the lanes sit; the head grows to hold them
    if (!S) return;
    const rooms = scenes().length >= 1 && !!(S.space && S.space.name);
    let y = rooms ? ROOM_Y + ROOM_H + 4 : STRUCT_Y + STRUCT_H + 4;
    SFX_Y = prefs.sfx ? y : 0; if (prefs.sfx) y += SFX_H + 4;
    const rowsN = Math.max(1, ...fxSpans().map((x) => x.row + 1));
    FX_H = rowsN * FX_ROW + 4; FX_Y = prefs.fx ? y : 0; if (prefs.fx) y += FX_H + 4;
    roomLab.hidden = !rooms; roomSep.hidden = !rooms;
    sfxLab.hidden = !prefs.sfx; sfxSep.hidden = !prefs.sfx;
    fxLab.hidden = !prefs.fx; fxSep.hidden = !prefs.fx;
    sfxLab.style.top = `${SFX_Y - RULER_H + 5}px`; fxLab.style.top = `${FX_Y - RULER_H + 2}px`;
    sfxSep.style.top = `${SFX_Y - RULER_H - 2}px`; fxSep.style.top = `${FX_Y - RULER_H - 2}px`;
    const want = y - 2;
    if (want !== TOP_H) { TOP_H = want; head.style.height = `${TOP_H - RULER_H}px`; }
  }
  function drawSfxLane(g, w) {
    g.fillStyle = '#141518'; g.fillRect(0, SFX_Y, w, SFX_H);
    const hits = sfxHits();
    if (!hits.length) { g.fillStyle = '#6b6f78'; g.font = '10px system-ui'; g.fillText('No sound effects: double-click here or ＋ SFX to place one', X(view.t0) + 6, SFX_Y + 14); return; }
    for (const x of hits) {
      if (x.s1 < view.t0 || x.s0 > view.t1) continue;
      const a = X(x.s0), b = Math.max(a + 6, X(x.s1)), on = esel && esel.name === x.t.name && esel.idx.has(x.i);
      g.globalAlpha = x.t._mute ? 0.35 : 1;
      g.fillStyle = colorOf(x.t); g.fillRect(a, SFX_Y + 2, b - a, SFX_H - 4);
      g.fillStyle = 'rgba(0,0,0,0.35)'; g.fillRect(a, SFX_Y + 2, 2, SFX_H - 4);
      if (on) { g.strokeStyle = '#ffffff'; g.lineWidth = 1.5; g.strokeRect(a + 0.5, SFX_Y + 2.5, b - a - 1, SFX_H - 5); g.lineWidth = 1; }
      g.fillStyle = '#141518'; g.font = 'bold 10px system-ui'; g.fillText(x.label, a + 5, SFX_Y + 15, Math.max(0, b - a - 7));
      g.globalAlpha = 1;
    }
  }
  function drawFxLane(g, w) {
    g.fillStyle = '#141518'; g.fillRect(0, FX_Y, w, FX_H);
    const spans = fxSpans();
    if (!spans.length) { g.fillStyle = '#6b6f78'; g.font = '10px system-ui'; g.fillText('No timed effects: give an effect a start and an end in the FX tab and it shows here', X(view.t0) + 6, FX_Y + 11); return; }
    for (const x of spans) {
      let a = x.a, b = x.b;
      if (fxDrag && fxDrag.x === x) { a = fxDrag.a; b = fxDrag.b; }
      if (b < view.t0 || a > view.t1) continue;
      const xa = X(a), xb = Math.max(xa + 4, X(b)), y = FX_Y + 2 + x.row * FX_ROW, col = colorOf(x.t);
      g.globalAlpha = x.fx._bypass || x.t._mute ? 0.3 : 0.85;
      g.fillStyle = col; g.fillRect(xa, y, xb - xa, FX_ROW - 2);
      if (!x.own) { g.strokeStyle = '#141518'; g.setLineDash([3, 2]); g.strokeRect(xa + 0.5, y + 0.5, xb - xa - 1, FX_ROW - 3); g.setLineDash([]); }
      g.globalAlpha = 1; g.fillStyle = '#141518'; g.font = '9px system-ui';
      g.fillText(`${x.t.name} · ${x.fx.type || x.fx.chain || 'fx'}`, xa + 4, y + 9, Math.max(0, xb - xa - 6));
    }
  }
  // what is under a point of the head: {lane: 'sfx', hit} | {lane: 'fx', span, edge} | null
  function headAt(ev) {
    const r = top.getBoundingClientRect(), y = ev.clientY - r.top + RULER_H, x = ev.clientX - r.left;
    if (SFX_Y && y >= SFX_Y && y <= SFX_Y + SFX_H) {
      const hit = sfxHits().reverse().find((h0) => x >= X(h0.s0) - 2 && x <= Math.max(X(h0.s0) + 6, X(h0.s1)) + 2);
      return { lane: 'sfx', hit, x, t: T(x) };
    }
    if (FX_Y && y >= FX_Y && y <= FX_Y + FX_H) {
      const row = Math.floor((y - FX_Y - 2) / FX_ROW), span = fxSpans().find((s0) => s0.row === row && x >= X(s0.a) - 3 && x <= X(s0.b) + 3);
      const edge = span && span.own ? (x - X(span.a) < 6 ? 'start' : X(span.b) - x < 6 ? 'end' : null) : null;
      return { lane: 'fx', span, edge, x, t: T(x) };
    }
    return null;
  }
  top.addEventListener('pointerdown', (ev) => {
    const at = headAt(ev);
    if (!at || ev.button !== 0) return;
    ev.stopImmediatePropagation(); ev.preventDefault();
    if (at.lane === 'sfx') {
      if (!at.hit) { cb.onSeek && cb.onSeek(Math.max(0, at.t)); return; }
      const t = at.hit.t; cb.onSelect && cb.onSelect(t);
      esel = { name: t.name, idx: new Set([at.hit.i]) };
      edrag = { kind: 'move', t, x0: at.x, s0: at.t, copy: ev.altKey, hit: { r: { s0: at.hit.s0, s1: at.hit.s1, idx: [at.hit.i] } } };
      const r0 = top.getBoundingClientRect();
      const mv = (e) => { editMove({ clientX: e.clientX - r0.left + lanes.getBoundingClientRect().left }); drawTop(); };
      const up = () => { window.removeEventListener('pointermove', mv); window.removeEventListener('pointerup', up); editUp(); drawTop(); lanes.focus({ preventScroll: true }); };
      window.addEventListener('pointermove', mv); window.addEventListener('pointerup', up);
      drawTop(); drawLanes();
      return;
    }
    if (!at.span) { cb.onSeek && cb.onSeek(Math.max(0, at.t)); return; }
    const sp = at.span; cb.onSelect && cb.onSelect(sp.t);
    if (!sp.own) return;                    // a preset's effect is retimed in the FX tab
    fxDrag = { x: sp, a: sp.a, b: sp.b, edge: at.edge, t0: at.t };
    const r0 = top.getBoundingClientRect();
    const mv = (e) => {
      const d = snapS(sp.a + (T(e.clientX - r0.left) - fxDrag.t0)) - sp.a;
      const tt = snapS(T(e.clientX - r0.left));
      if (fxDrag.edge === 'start') fxDrag.a = Math.max(0, Math.min(tt, sp.b - 0.05));
      else if (fxDrag.edge === 'end') fxDrag.b = Math.max(tt, sp.a + 0.05);
      else { fxDrag.a = Math.max(0, sp.a + d); fxDrag.b = fxDrag.a + (sp.b - sp.a); }
      fxDrag.moved = true; drawTop();
    };
    const up = () => {
      window.removeEventListener('pointermove', mv); window.removeEventListener('pointerup', up);
      const d = fxDrag; fxDrag = null;
      if (d && d.moved && cb.onFxRetime) cb.onFxRetime(sp.t, sp.j, +d.a.toFixed(3), +d.b.toFixed(3));
      drawTop();
    };
    window.addEventListener('pointermove', mv); window.addEventListener('pointerup', up);
  }, true);

  function drawLanes() {
    if (!S) return;
    const w = W(), H = Math.max(1, S.tracks.length * rowH), g = size(lanes, w, H);
    g.fillStyle = '#141518'; g.fillRect(0, 0, w, H);
    S.tracks.forEach((t, i) => {
      const y0 = i * rowH;
      g.fillStyle = t.name === selected ? 'rgba(79,140,255,0.12)' : (i % 2 ? '#10141f' : '#141518'); g.fillRect(0, y0, w, rowH);
      g.fillStyle = '#2e3035'; g.fillRect(0, y0 + rowH - 1, w, 1);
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
      if (t.components && t.components.length && !t.audio) {
        for (const cm of t.components) {
          const s0 = cm.start_s || 0, s1 = s0 + Math.max(0.2, cm.length_s || 1);
          if (s1 < view.t0 || s0 > view.t1) continue;
          const a = X(s0), b = Math.max(a + 6, X(s1));
          const ckey = cm.stem || `${t.name}__${cm.part}`;   // the component's own generated colour (its stem id)
          g.fillStyle = stemRgba(ckey, 0.16); g.fillRect(a, y0 + 2, b - a, hh - 2);
          g.strokeStyle = stemRgba(ckey, 0.55); g.strokeRect(a + 0.5, y0 + 2.5, b - a - 1, hh - 3);
          const spTxt = cm.spatial && cm.spatial.azimuth != null ? ` · ${Math.round(cm.spatial.azimuth)}°` : '';
          g.fillStyle = 'rgba(232,236,247,0.82)'; g.font = '10px system-ui';
          g.fillText(`${cm.part}${spTxt}`, a + 4, y0 + 13, Math.max(0, b - a - 6));
        }
      }
      if (ns.length && rowH >= 18 && !t.audio && !(t.components && t.components.length)) {   // the notes, scaled to the lane's own pitch range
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
          g.fillStyle = edited ? '#ffd166' : '#ffffff'; g.strokeStyle = '#141518';
          g.beginPath(); g.moveTo(x, ym - r); g.lineTo(x + r, ym); g.lineTo(x, ym + r); g.lineTo(x - r, ym); g.closePath(); g.fill(); g.stroke();
          if (rowH >= 26) { g.fillStyle = '#cfd6ea'; g.font = '9px system-ui'; g.fillText(`${Math.round(k.azimuth)}° ${k.distance.toFixed(1)}m`, x + r + 2, ym - 3); }
        }
      }
      if (autoOn && cb.automationOf) {
        const pts = cb.automationOf(t, autoParam) || [];
        const [lo, hi, mid] = autoRange();
        const ay = (val) => y0 + hh - 3 - Math.max(0, Math.min(1, (val - lo) / (hi - lo))) * (hh - 6);
        g.strokeStyle = 'rgba(62,224,161,0.25)'; g.setLineDash([2, 3]);           // where the lane leaves the mix as it is
        g.beginPath(); g.moveTo(0, ay(mid)); g.lineTo(w, ay(mid)); g.stroke(); g.setLineDash([]);
        g.strokeStyle = '#3ee0a1'; g.lineWidth = 1.6;
        if (pts.length) {
          g.beginPath();                                                           // the curve as it plays, shapes included
          for (let x = 0; x <= w; x += 2) { const py = ay(autoValueAt(pts, T(x))); x ? g.lineTo(x, py) : g.moveTo(x, py); }
          g.stroke();
          g.fillStyle = '#3ee0a1';
          for (const [pt, pv, sh] of pts) {
            g.beginPath();
            if (sh && sh !== 'linear') { g.rect(X(pt) - 3.5, ay(pv) - 3.5, 7, 7); } else g.arc(X(pt), ay(pv), 3.5, 0, 7);
            g.fill();
          }
          if (edrag && edrag.kind === 'auto' && edrag.t === t && pts[edrag.idx]) {
            const [pt, pv, sh] = pts[edrag.idx];
            g.fillStyle = '#e4e6ea'; g.font = '10px system-ui';
            g.fillText(`${autoLabel(autoParam, pv)}${sh && sh !== 'linear' ? ' · ' + sh : ''}`, X(pt) + 6, Math.max(y0 + 10, ay(pv) - 4));
          }
        }
        g.lineWidth = 1;
      }
    });
    if (edrag && edrag.kind === 'range') {
      const y0 = edrag.row * rowH, a = Math.min(edrag.x0, edrag.x1), b = Math.max(edrag.x0, edrag.x1);
      g.fillStyle = 'rgba(79,140,255,0.18)'; g.fillRect(a, y0, b - a, rowH); g.strokeStyle = '#4f8cff'; g.strokeRect(a + 0.5, y0 + 0.5, b - a, rowH - 1);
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
    const a = X(r.s0), b = X(r.s1);
    const fd = (cb.clipFadeOf && cb.clipFadeOf(t, r.idx[0])) || {};
    const fi = Math.max(0, Math.min((r.s1 - r.s0) * 0.48, fd.fade_in_s || 0));
    const fo = Math.max(0, Math.min((r.s1 - r.s0) * 0.48, fd.fade_out_s || 0));
    const fadeArea = (x0, x1, up) => {                    // the clip's fade in its shape (automation.clip_envelope)
      g.fillStyle = 'rgba(79,140,255,0.22)'; g.beginPath(); g.moveTo(x0, y0 + 1);
      const n = Math.max(2, Math.ceil(Math.abs(x1 - x0) / 2));
      for (let k = 0; k <= n; k++) {
        const u = k / n, g = autoValueAt([[0, 0, fd.shape || 'linear'], [1, 1]], up ? 1 - u : u), v = 1 - g;   // shaded above the gain
        g.lineTo(x0 + (x1 - x0) * u, y0 + 1 + (hh - 1) * v);
      }
      g.lineTo(x1, y0 + 1); g.closePath(); g.fill();
    };
    if (fi > 0) fadeArea(a, X(r.s0 + fi), false);
    if (fo > 0) fadeArea(X(r.s1 - fo), b, true);   // up: the fade-out, gain shape(1-u) as in automation.clip_envelope
    g.fillStyle = '#4f8cff';
    g.fillRect(X(r.s0 + fi) - 3, y0 + 2, 6, 6);
    g.fillRect(X(r.s1 - fo) - 3, y0 + 2, 6, 6);
    g.fillStyle = '#e4e6ea'; g.font = '10px system-ui'; g.fillText(t.name, a + 4, y0 + 11);
    if (!buf || !n) return;
    const d0 = buf.getChannelData(0), sr = buf.sampleRate, mid = y0 + hh / 2 + 4, amp = hh / 2 - 6, off = n[4] || 0;
    g.fillStyle = 'rgba(220,228,255,0.6)';
    const xa = Math.max(0, a), xb = Math.min(W(), b);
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
    if (autoOn && cb.automationOf) {
      const [lo, hi] = autoRange();
      const pts = (cb.automationOf(t, autoParam) || []).map((p) => p.slice());
      const y0 = row * rowH, hh = rowH - 2;
      const ay = (val) => y0 + hh - 3 - Math.max(0, Math.min(1, (val - lo) / (hi - lo))) * (hh - 6);
      const valAt = (yy) => +(lo + (1 - Math.max(0, Math.min(1, (yy - (y0 + 3)) / Math.max(1, hh - 6)))) * (hi - lo)).toFixed(autoParam === 'gain_db' ? 1 : 2);
      const hitIdx = pts.findIndex(([pt, pv]) => Math.hypot(X(pt) - x, ay(pv) - y) < 8);
      if (ev.button === 2 && hitIdx >= 0) {
        pts.splice(hitIdx, 1);
        cb.onAutomationChange && cb.onAutomationChange(t.name, autoParam, pts);
        drawLanes();
        return true;
      }
      if (ev.altKey && hitIdx >= 0) {                     // the curve that leaves this point: linear, swell, fast, ease, step
        pts[hitIdx][2] = nextShape(pts[hitIdx][2]);
        cb.onAutomationChange && cb.onAutomationChange(t.name, autoParam, pts);
        drawLanes();
        return true;
      }
      let idx = hitIdx;
      if (idx < 0) {
        const at = +Math.max(0, snapS(T(x))).toFixed(3);
        pts.push([at, valAt(y), autoShape]);
        pts.sort((a, b) => a[0] - b[0]);
        idx = pts.findIndex((p) => p[0] === at);
      }
      edrag = { kind: 'auto', t, row, pts, idx, valAt };
      cb.onAutomationChange && cb.onAutomationChange(t.name, autoParam, pts, true);
      drawLanes();
      return true;
    }
    const hit = laneHit(t, x);
    if (hit && t.audio && (y - row * rowH) <= 12 && cb.clipFadeOf) {
      const fd = cb.clipFadeOf(t, hit.r.idx[0]) || {};
      const fiX = X(hit.r.s0 + (fd.fade_in_s || 0)), foX = X(hit.r.s1 - (fd.fade_out_s || 0));
      if (ev.altKey && (Math.abs(x - fiX) < 8 || Math.abs(x - foX) < 8)) {   // Alt+click a fade handle: the next fade curve
        const order = ['linear', 'exp', 'log', 's'], cur = order.indexOf(fd.shape || 'linear');
        cb.onClipFadeChange && cb.onClipFadeChange(t.name, hit.r.idx[0], { shape: order[(cur + 1) % order.length] });
        drawLanes();
        return true;
      }
      if (Math.abs(x - fiX) < 8) { edrag = { kind: 'fade_in', t, hit }; return true; }
      if (Math.abs(x - foX) < 8) { edrag = { kind: 'fade_out', t, hit }; return true; }
    }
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
    const r = lanes.getBoundingClientRect(), x = ev.clientX - r.left, y = ev.clientY - r.top;
    if (edrag.kind === 'auto') {
      const pt = [+Math.max(0, ev.shiftKey ? T(x) : snapS(T(x))).toFixed(3), edrag.valAt(y), (edrag.pts[edrag.idx] || [])[2] || 'linear'];
      edrag.pts[edrag.idx] = pt;
      edrag.pts.sort((a, b) => a[0] - b[0]);
      edrag.idx = edrag.pts.indexOf(pt);
      cb.onAutomationChange && cb.onAutomationChange(edrag.t.name, autoParam, edrag.pts, true);
      drawLanes();
      return;
    }
    if (edrag.kind === 'fade_in' || edrag.kind === 'fade_out') {
      const hr = edrag.hit.r, maxF = Math.max(0, (hr.s1 - hr.s0) * 0.48);
      const val = edrag.kind === 'fade_in' ? Math.max(0, Math.min(maxF, T(x) - hr.s0)) : Math.max(0, Math.min(maxF, hr.s1 - T(x)));
      cb.onClipFadeChange && cb.onClipFadeChange(edrag.t.name, hr.idx[0], edrag.kind === 'fade_in' ? { fade_in_s: +val.toFixed(3) } : { fade_out_s: +val.toFixed(3) }, true);
      drawLanes();
      return;
    }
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
    if (d.kind === 'auto') {
      cb.onAutomationChange && cb.onAutomationChange(d.t.name, autoParam, d.pts, false);
      drawLanes(); return;
    }
    if (d.kind === 'fade_in' || d.kind === 'fade_out') {
      cb.onClipFadeChange && cb.onClipFadeChange(d.t.name, d.hit.r.idx[0], {}, false);
      drawLanes(); return;
    }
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
  lanes.addEventListener('contextmenu', (e) => { if (autoOn) e.preventDefault(); });
  lanes.addEventListener('dblclick', (ev) => {
    const r = lanes.getBoundingClientRect(), t = S && S.tracks[Math.floor((ev.clientY - r.top) / rowH)];
    if (!t) return;
    const at = T(ev.clientX - r.left);
    if (ev.shiftKey || /^(env|sfx):/.test(t.instrument || '')) {
      cb.onQuickSpatial && cb.onQuickSpatial(t, at);
    } else {
      cb.onOpenEditor && cb.onOpenEditor(t, at);
    }
  });
  lanes.tabIndex = 0;
  lanes.addEventListener('keydown', (e) => {
    const maxTop = Math.max(0, mid.scrollHeight - mid.clientHeight);
    if (e.key === 'Home') { e.preventDefault(); mid.scrollTop = 0; return; }
    if (e.key === 'End') { e.preventDefault(); mid.scrollTop = maxTop; return; }
    if (e.key === 'PageDown') { e.preventDefault(); mid.scrollTop = Math.min(maxTop, mid.scrollTop + mid.clientHeight * 0.8); return; }
    if (e.key === 'PageUp') { e.preventDefault(); mid.scrollTop = Math.max(0, mid.scrollTop - mid.clientHeight * 0.8); return; }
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
    const types = ev.dataTransfer ? [...ev.dataTransfer.types] : [];
    if (!types.includes('Files') && !types.includes('application/x-mixer-sound')) return;
    ev.preventDefault(); ev.dataTransfer.dropEffect = 'copy';
    const r = lanes.getBoundingClientRect();
    dropAt = { s: Math.max(0, snapS(T(ev.clientX - r.left))) }; drawLanes();
  });
  root.addEventListener('dragleave', (ev) => { if (!root.contains(ev.relatedTarget)) { dropAt = null; drawLanes(); } });
  root.addEventListener('drop', (ev) => {
    ev.preventDefault();
    const f = ev.dataTransfer && ev.dataTransfer.files && ev.dataTransfer.files[0], at = dropAt ? dropAt.s : now;
    dropAt = null; drawLanes();
    let sound = null;                                          // a row dragged from the Browser (browser.js)
    try { sound = JSON.parse((ev.dataTransfer && ev.dataTransfer.getData('application/x-mixer-sound')) || 'null'); } catch { sound = null; }
    if (sound && cb.onDropSound) cb.onDropSound(sound, at);
    else if (f && cb.onDropFile) cb.onDropFile(f, at);
  });

  function drawBot() {
    if (!botH) return;
    const w = W(), g = size(bot, w, botH);
    g.fillStyle = '#141518'; g.fillRect(0, 0, w, botH);
    if (!S) return;
    gridLines(g, botH, false);
    let y = 0;
    if (prefs.loud) {
      const LH = LOUD_H, lb = LH - 2;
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
      y = LOUD_H + 4;
    }
    if (prefs.mess) {
      KIND.forEach(([key, , col], i) => {
        const y0 = y + i * MESS_GAP, hm = M && M.heat[key];
        g.fillStyle = '#1a1b1e'; g.fillRect(0, y0, w, MESS_H);
        if (!hm) return;
        for (let f = Math.max(0, Math.floor(view.t0 / HOP)); f < Math.min(hm.length, Math.ceil(view.t1 / HOP)); f++) {
          if (hm[f] <= 0) continue;
          g.globalAlpha = 0.25 + 0.75 * hm[f]; g.fillStyle = col;
          g.fillRect(X(f * HOP), y0, Math.max(1, X((f + 1) * HOP) - X(f * HOP) + 0.5), MESS_H);
        }
        g.globalAlpha = 1;
      });
    }
    // playhead overlay div
  }

  // Per-tick: only move overlay divs (no canvas work). Full draw() only on scroll/zoom/data/resize.
  function updatePlayhead() {
    const x = X(now), gut = gutW(), on = x >= 0 && x <= W(), px = `${Math.round((gut + x) * 2) / 2}px`;
    for (const ph of [phRuler, phAll]) { ph.style.display = on ? 'block' : 'none'; ph.style.left = px; }
    phMini.style.left = `${now / span0() * (mini.clientWidth || 1)}px`;
    const L = loop();
    if (L) { loopDiv.style.display = 'block'; loopDiv.style.left = `${gut + X(L.a)}px`; loopDiv.style.width = `${Math.max(1, X(L.b) - X(L.a))}px`; }
    else loopDiv.style.display = 'none';
    if (loopOnVal() && L && L.b > L.a && now >= L.b - 0.02 && cb.onSeek && window.__mixer && window.__mixer.audio && window.__mixer.audio.playing) cb.onSeek(L.a);
  }
  function drawMini() { drawMinimapMod(mini, S, view, span0(), loop(), [...((S && S.grid && S.grid.markers) || []).filter((m) => !m.user), ...userMarks()]); }
  function addMark(t) {
    const name = prompt('Marker name:', `mark ${userMarks().length + 1}`);
    if (!name) return;
    if (cb.onMarkersChange) cb.onMarkersChange([...userMarks(), { t: Math.max(0, t), name: name.trim() }]);
    else { markStore.add(Math.max(0, t), name); draw(); }
  }
  // right-click on one of the score's markers: rename it, or empty the name to remove it
  function editMarkAt(x) {
    const list = userMarks(), i = list.findIndex((m) => Math.abs(X(m.t) - x) < 7);
    if (i < 0) return false;
    const name = prompt('Rename the marker (leave it empty to remove it):', list[i].name);
    if (name === null) return true;
    if (name.trim()) list[i] = Object.assign({}, list[i], { name: name.trim() }); else list.splice(i, 1);
    if (cb.onMarkersChange) cb.onMarkersChange(list);
    else { markStore.clear(); for (const m of list) markStore.add(m.t, m.name); draw(); }
    return true;
  }
  function draw(fromScroll) { drawTop(); drawLanes(); drawBot(); drawMini(); if (!fromScroll) syncH(); updatePlayhead(); cb.onView && cb.onView(view, gutW()); }
  function layout() { headLayout(); refreshRows(); draw(); }

  // ------------------------------------------------------------------ interaction
  function zoomAt(at, z) {
    const span = view.t1 - view.t0;
    at = at == null ? (view.t0 + view.t1) / 2 : at;
    const ns = Math.max(1, Math.min(span0(), span * z));
    view.t0 = Math.max(0, Math.min(span0() - ns, at - (at - view.t0) * ns / span)); view.t1 = view.t0 + ns; draw();
  }
  function scrollBy(dt) { followPauseUntil = Date.now() + 5000; const span = view.t1 - view.t0; const maxT0 = Math.max(0, span0() - span); view.t0 = Math.min(maxT0, Math.max(0, view.t0 + dt)); view.t1 = view.t0 + span; draw(); }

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
      const scrub = (c === ruler || c === top) && !ev.shiftKey && ev.button === 0;
      if (scrub) { cb.onSeek && cb.onSeek(Math.max(0, T(x)), { scrub: true }); }
      let lastX = x;
      const move = (e) => {
        lastX = e.clientX - r.left;
        const dx = e.clientX - st.x;
        if (Math.abs(dx) > 4) st.moved = true;
        if (!st.moved) return;
        if (scrub) { cb.onSeek && cb.onSeek(Math.max(0, Math.min(S ? S.duration_s : 1e9, T(e.clientX - r.left))), { scrub: true }); return; }
        const dt = dx / W() * (st.t1 - st.t0), sp = st.t1 - st.t0;
        view.t0 = Math.max(0, Math.min(Math.max(0, span0() - sp), st.t0 - dt)); view.t1 = view.t0 + sp; draw();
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
    // wheel is handled once on the root (below) so the side bar and gutters scroll too
  }
  // the overview: a press inside the frame drags it, a press outside centres the frame there and keeps dragging
  mini.addEventListener('pointerdown', (ev) => {
    if (!S) return;
    ev.preventDefault();
    const r = mini.getBoundingClientRect(), D = span0(), span = view.t1 - view.t0, tAt = (x) => (x - r.left) / (r.width || 1) * D;
    const t = tAt(ev.clientX), inside = t >= view.t0 && t <= view.t1, grab = inside ? t - view.t0 : span / 2;
    const go = (x) => { followPauseUntil = Date.now() + 5000; view.t0 = Math.max(0, Math.min(Math.max(0, D - span), tAt(x) - grab)); view.t1 = view.t0 + span; draw(); };
    go(ev.clientX);
    const mv = (e) => go(e.clientX), up = () => { window.removeEventListener('pointermove', mv); window.removeEventListener('pointerup', up); };
    window.addEventListener('pointermove', mv); window.addEventListener('pointerup', up);
  });
  // double-click ruler adds a marker at that time
  // ... except on the room strip, where a double-click opens that room in the Room designer
  const roomAt = (c, ev) => {
    if (c !== top || !S || !S.space || !S.space.name) return null;
    const r = c.getBoundingClientRect(), y = ev.clientY - r.top + RULER_H, t = T(ev.clientX - r.left), sc = scenes();
    if (y < ROOM_Y || y > ROOM_Y + ROOM_H || !sc.length) return null;
    let hit = sc[0]; for (const x of sc) if (x.start_s <= t) hit = x;
    return hit;
  };
  for (const c of [ruler, top]) c.addEventListener('dblclick', (ev) => {
    const at = c === top ? headAt(ev) : null;
    if (at && at.lane === 'sfx') { if (at.hit) cb.onSfxOpen && cb.onSfxOpen(at.hit.t); else cb.onSfxAdd && cb.onSfxAdd(Math.max(0, snapS(at.t))); return; }
    if (at && at.lane === 'fx') { if (at.span) cb.onOpenFx && cb.onOpenFx(at.span.t); return; }
    const room = roomAt(c, ev);
    if (room && cb.onRoomEdit) { cb.onRoomEdit(room); return; }
    const r = c.getBoundingClientRect(); addMark(T(ev.clientX - r.left));
  });
  top.addEventListener('pointermove', (ev) => {
    const at = headAt(ev);
    if (at && at.lane === 'sfx') {
      top.title = at.hit ? `${at.hit.t.name}: ${at.hit.label} at ${at.hit.s0.toFixed(2)} s\ndrag to move · Del removes · double-click opens the effect` : 'Double-click to place a sound effect here';
      top.style.cursor = at.hit ? 'grab' : 'copy'; return;
    }
    if (at && at.lane === 'fx') {
      const sp = at.span;
      top.title = sp ? `${sp.t.name} · ${sp.fx.type || sp.fx.chain || 'fx'}: ${sp.a.toFixed(2)}–${sp.b.toFixed(2)} s${sp.own ? '\ndrag to move, its edges to retime · double-click opens the FX rack' : '\nfrom the part\'s preset: retime it in the FX tab (double-click)'}` : '';
      top.style.cursor = at.edge ? 'col-resize' : sp && sp.own ? 'grab' : 'default'; return;
    }
    top.style.cursor = 'ew-resize';
    const yh = ev.clientY - top.getBoundingClientRect().top + RULER_H;
    top.title = roomAt(top, ev) ? 'Double-click to edit this room in the Room designer'
      : yh >= 40 && yh <= 56 ? 'Double-click adds a marker · right-click one of yours renames or removes it'
        : yh >= STRUCT_Y && yh <= STRUCT_Y + STRUCT_H && cb.onSectionMenu ? 'Right-click a section to copy, move or delete it in every part' : '';
  });
  top.addEventListener('contextmenu', (ev) => {
    if (!S) return;
    const r = top.getBoundingClientRect(), x = ev.clientX - r.left, y = ev.clientY - r.top + RULER_H;
    if (y >= 40 && y <= 56 && editMarkAt(x)) { ev.preventDefault(); return; }
    if (y >= STRUCT_Y && y <= STRUCT_Y + STRUCT_H && cb.onSectionMenu) {
      const t = T(x), sec = (S.sections || []).find((s0) => t >= s0.start_s && t < (s0.end_s ?? S.duration_s));
      if (sec) { ev.preventDefault(); cb.onSectionMenu(sec.name); }
    }
  });
  attach(ruler, null); attach(top, null); attach(bot, null);
  attach(lanes, (y) => (S ? S.tracks[Math.floor(y / rowH)] : null));
  lanes.addEventListener('pointermove', (ev) => { if (S && !ev.buttons) hover(S.tracks[Math.floor((ev.clientY - lanes.getBoundingClientRect().top) / rowH)] || null); });
  lanes.addEventListener('pointerleave', () => hover(null));
  ruler.addEventListener('pointerdown', (ev) => {
    if (!ev.altKey) return;
    ev.stopImmediatePropagation();
    const r = ruler.getBoundingClientRect(), a = T(ev.clientX - r.left);
    loopReg.set(a, a); loopReg.setOn(true); loopBtn.classList.toggle('on', true);
    const mv = (e) => { loopReg.set(a, T(e.clientX - r.left)); draw(); };
    const up = (e) => {
      loopReg.set(a, T(e.clientX - r.left)); draw(); window.removeEventListener('pointermove', mv); window.removeEventListener('pointerup', up);
      if (cb.onLoopChange) cb.onLoopChange(loop());               // the loop is saved in the score, in beats
    };
    window.addEventListener('pointermove', mv); window.addEventListener('pointerup', up);
  }, true);
  ruler.style.cursor = 'ew-resize'; top.style.cursor = 'ew-resize';

  let lastW = 0, lastH = 0;
  new ResizeObserver(() => {
    const w = root.clientWidth, hgt = root.clientHeight;
    if (Math.abs(w - lastW) < 2 && Math.abs(hgt - lastH) < 2) return;
    lastW = w; lastH = hgt; draw();
  }).observe(root);

  function fit() { if (S) { view.t0 = 0; view.t1 = span0(); draw(); } }

  return {
    setData(session, frames, mess, v, col) {
      const fresh = S !== session;
      S = session; F = frames; M = mess; valuesOf = v; colorOf = col;
      if (cb.loopOf) {                       // the score's loop region (an undo or a reload can change it)
        const l = cb.loopOf();
        if (l) loopReg.set(l.a, l.b);
        else if (loopReg.loop) { loopReg.clear(); loopBtn.classList.remove('on'); }
      }
      headLayout();
      if (fresh) refreshRows();
      draw();
    },
    fit,
    zoom(z) { zoomAt(null, z); },
    range() { return { from_s: +view.t0.toFixed(3), to_s: +view.t1.toFixed(3) }; },
    focus(t0, t1) { const pad = Math.max(1, (t1 - t0) * 0.3); view.t0 = Math.max(0, t0 - pad); view.t1 = t1 + pad; draw(); },
    setTime(t) {
      now = t;
      const paused = Date.now() < followPauseUntil;
      if (follow && !paused) {
        const s = view.t1 - view.t0, maxT0 = Math.max(0, span0() - s);
        if (followMode === 'cont') { const t0 = Math.min(maxT0, Math.max(0, t - s * 0.5)); if (Math.abs(t0 - view.t0) > s / 400) { view.t0 = t0; view.t1 = t0 + s; draw(); } }
        else if (followMode === 'page' && (t > view.t1 || t < view.t0)) { view.t0 = Math.min(maxT0, Math.max(0, t - s * 0.1)); view.t1 = view.t0 + s; draw(); }
      }
      updatePlayhead();
    },
    getLoop() { const L = loop(); return L && L.b > L.a ? { a: Math.min(L.a, L.b), b: Math.max(L.a, L.b) } : null; },
    setLoop(l) { if (l) { loopReg.set(l.a, l.b); loopReg.setOn(true); } else { loopReg.clear(); loopReg.setOn(false); } loopBtn.classList.toggle('on', !!l); draw(); if (cb.onLoopChange) cb.onLoopChange(l); },
    setSelected(n) {
      selected = n; refreshRows(); drawLanes();
      const i = S ? S.tracks.findIndex((t) => t.name === n) : -1;
      if (i >= 0) {                         // bring the selected lane into view
        const y = rows.offsetTop + i * rowH;
        if (y < mid.scrollTop + RULER_H || y + rowH > mid.scrollTop + mid.clientHeight) mid.scrollTop = Math.max(0, y - mid.clientHeight / 3);
      }
    },
    refreshRows: () => { refreshRows(); drawLanes(); },
    // live meters in the part headers: levelOf(name) -> {rms, peak}; step/draw come from mixerview.js
    meters(levelOf, step, drawFn) {
      if (root.offsetParent === null) return;
      const t = performance.now();
      for (const [n, x] of meters) { step(x.m, levelOf(n), t); drawFn(x.cv, x.m, false); }
    },
    clearSelection() { esel = null; drawLanes(); },
    draw,
  };
}
