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
// SFX lane (shown once the piece has a hit; hidden while it has none): drag a hit to move it (the part's notes, the same edit as a lane), Del removes it, double-click a hit opens
// its effect in the SFX designer, double-click empty space places a hit there. FX lane: drag a span to move it, its
// edges to retime it (the part's own mix chain; an effect that comes from a preset is drawn dashed and is changed in
// the FX tab), double-click opens the part's rack. Both lanes can be hidden from the tool bar.
// Markers and the loop are the score's (`markers`, `loop`, in beats; scripts/score_ops.py): double-click the head adds a
// marker, right-click one renames or removes it, Alt+drag on the ruler sets the loop; Save writes them. Right-click a
// section in Structure to copy, move or delete it in every part (it saves at once, after showing the new form).
// Groups: a group bus (routing.js) with parts in it gets a header row, its parts indented under it. ▾/▸ on the header
// (or a click on its name) folds the group to the header alone, whose lane then shows where its parts play; M mutes
// the group bus, FX opens its effects in the mixer. Which groups are folded is a view setting kept per project.

import { snapBeat } from './beats.js';
import { stemRgba } from './colors.js';
import { HOP } from './mess.js';
import { h } from './strip.js';
import { editedKeys } from './motion.js';
import { createMarkerStore } from './markers.js';
import { createLoopRegion } from './loop_region.js';
import { drawMinimap as drawMinimapMod } from './minimap.js';
import { peaksOf, drawWave, onPeaks } from './peaks.js';
import { palette } from './theme.js';
import { RANGES as AUTO_RANGES, SHAPES, SHAPE_LABEL, label as autoLabel, nextShape, valueAt as autoValueAt } from './automation.js';
import { badge as layerBadge, gainAt } from './cliplayers.js';
import { groupLayout } from './routing.js';

const KIND = [['clash', 'Fighting', '#ff6b6b'], ['crowd', 'Crowded', '#ffb84d'], ['bleed', 'Echo bleed', '#b38cff'], ['clutter', 'Too busy', '#4dd2ff']];
// Head rows (px from the top of the head drawing): bars+beats 0-16, time 18-28 (the sticky ruler, RULER_H), then
// meter/tempo 32-41, markers/hits 44-53, structure 58-88 and the room strip when the space has scenes. Below the lanes
// the optional foot: loudness, then one thin row per mess kind - both off until the user adds them.
const RULER_H = 30, STRUCT_Y = 58, STRUCT_H = 30, ROOM_Y = 94, ROOM_H = 18, SFX_H = 22, FX_ROW = 13, FX_MAX_ROWS = 5;
const LOUD_H = 44, MESS_H = 11, MESS_GAP = 13, GROUP_H = 24, INDENT = 10, ZONE_H = 20;
const PREFS_KEY = 'mixer.timeline';
const mmss = (t) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, '0')}`;

export function createTimeline(wrap, cb) {
  let S = null, F = null, M = null, valuesOf = null, colorOf = null, now = 0, selected = null, rowH = 34, follow = true, followMode = 'page', followPauseUntil = 0, TOP_H = 90;
  const prefs = Object.assign({ loud: false, mess: false, sfx: true, fx: true, view: 'auto', heights: {}, autoLanes: {}, folded: {}, zonesOpen: {} }, JSON.parse(localStorage.getItem(PREFS_KEY) || '{}'));
  const savePrefs = () => localStorage.setItem(PREFS_KEY, JSON.stringify(prefs));
  // Each part's row: its clip lane (its own height, dragged at the header's bottom edge) and, when opened from the
  // header's ∿, an automation lane of one parameter under it. R is worked out before every draw and hit test.
  const AUTO_H = 52, AUTO_PARAMS = [['gain_db', 'Level (dB)'], ['pan', 'Pan'], ['send', 'Room send']];
  // Group headers (GR) sit between them, from the group buses; a folded group's parts have no row.
  let R = [], GR = [], lanesH = 1, rowSig = '', namesSig = null;
  const foldKey = () => (cb.projectKey ? cb.projectKey() : '') || '_';
  const foldedSet = () => new Set(prefs.folded[foldKey()] || []);
  function layoutRows() {
    let y = 0, i = 0, hideBelow = Infinity;
    const tracks = S ? S.tracks : [], byName = new Map(tracks.map((t) => [t.name, t]));
    const items = cb.buses && S ? groupLayout(cb.buses(), cb.routing(), tracks.map((t) => t.name)) : tracks.map((t) => ({ kind: 'part', name: t.name, depth: 0, group: null }));
    const folded = foldedSet();
    R = []; GR = [];
    for (const it of items) {
      if (it.depth > hideBelow) continue;                                  // inside a folded group
      hideBelow = Infinity;
      if (it.kind === 'group') {
        const fold = folded.has(it.name);
        GR.push({ group: it.name, depth: it.depth, parts: it.parts, folded: fold, y, h: GROUP_H, H: GROUP_H });
        y += GROUP_H; if (fold) hideBelow = it.depth;
        continue;
      }
      const t = byName.get(it.name); if (!t) continue;
      const hh = Math.max(18, Math.min(240, prefs.heights[t.name] || rowH)), param = prefs.autoLanes[t.name] || null, ah = param ? AUTO_H : 0;
      // a hybrid's layers or a model's voices, opened from the header: one thin lane each, under the part (and its automation)
      const zs = (t.preset && t.preset.zones) || null, zh = zs && prefs.zonesOpen[t.name] ? zs.length * ZONE_H : 0;
      R.push({ t, i: i++, y, h: hh, ah, param, zs, zh, H: hh + ah + zh, depth: it.depth, group: it.group }); y += hh + ah + zh;
    }
    lanesH = Math.max(1, y);
    rowSig = JSON.stringify([GR.map((g) => [g.group, g.depth, g.folded, g.parts.length]), R.map((r) => [r.t.name, r.depth, r.zh])]);
  }
  function setFold(name, folded) {
    const k = foldKey(), set = foldedSet(), on = folded ?? !set.has(name);
    if (on) set.add(name); else set.delete(name);
    if (set.size) prefs.folded[k] = [...set]; else delete prefs.folded[k];
    savePrefs(); layout();
    return on;
  }
  function groupRows() { layoutRows(); return GR.map((g) => ({ group: g.group, parts: g.parts.slice(), folded: g.folded, depth: g.depth, top: g.y, height: g.h })); }
  const rowAtY = (y) => { for (const r of R) if (y >= r.y && y < r.y + r.H) return r; return null; };
  const rowOf = (t) => R.find((r) => r.t === t || r.t.name === (t && t.name)) || null;
  let SFX_Y = 0, FX_Y = 0, FX_H = 0, fxDrag = null;                      // where the SFX and FX lanes sit in the head (0 = hidden)
  let botH = 0;
  const markStore = createMarkerStore(), loopReg = createLoopRegion();
  const loop = () => loopReg.loop, loopOnVal = () => loopReg.on;
  // the score's own markers come from the page (saved in the score, in beats); without it they live here only
  const userMarks = () => (cb.markersOf ? cb.markersOf() : markStore.all());
  let mode = 'edit', tsnap = 'beat', esel = null, edrag = null;          // esel: {name, idx: Set} of the working notes
  let autoOn = false, autoParam = 'gain_db', autoShape = 'linear';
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
    h('option', { value: 'gain_db' }, 'Auto: Level (dB)'), h('option', { value: 'send' }, 'Auto: Room send'), h('option', { value: 'pan' }, 'Auto: Pan'), h('option', { value: 'mute' }, 'Auto: Mute (render)'));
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
      h('button', { title: 'Shorter lanes (each lane\'s own height is dragged at the bottom of its header)', onclick: () => { rowH = Math.max(18, rowH - 6); layout(); } }, '↕−'),
      h('button', { title: 'Taller lanes', onclick: () => { rowH = Math.min(120, rowH + 6); layout(); } }, '↕+')),
    h('select', { class: 'tl-snap', title: 'What a part\'s lane shows: the rendered sound\'s waveform, its notes, or the waveform until the notes are edited', onchange: (e) => { prefs.view = e.target.value; savePrefs(); drawLanes(); } },
      ...[['auto', 'Lanes: auto'], ['wave', 'Lanes: waveform'], ['notes', 'Lanes: notes']].map(([v, l]) => h('option', { value: v, selected: prefs.view === v || undefined }, l))),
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
  // The track headers' width: drag the gutter's right edge (double-click: the layout's default). Kept with the other
  // timeline prefs, so long part names stay readable across reloads.
  const GUT = [90, 520];
  const setGut = (px) => {
    if (px == null) root.style.removeProperty('--gut');
    else root.style.setProperty('--gut', `${Math.round(Math.max(GUT[0], Math.min(GUT[1], px)))}px`);
  };
  if (prefs.gut) setGut(prefs.gut);
  const gutGrip = h('div', { class: 'tl-gutgrip', title: 'Drag to widen the track names (double-click: the default width)',
    onpointerdown: (ev) => {
      ev.preventDefault(); ev.stopPropagation();
      const x0 = ev.clientX, w0 = gutW();
      let raf = 0, w = w0;
      gutGrip.classList.add('on');
      const mv = (e) => {
        w = Math.min(w0 + e.clientX - x0, Math.max(GUT[0], root.clientWidth - 200));
        setGut(w);
        if (!raf) raf = requestAnimationFrame(() => { raf = 0; draw(); });
      };
      const up = () => {
        window.removeEventListener('pointermove', mv); window.removeEventListener('pointerup', up);
        gutGrip.classList.remove('on');
        prefs.gut = Math.round(Math.max(GUT[0], Math.min(GUT[1], w))); savePrefs(); draw();
      };
      window.addEventListener('pointermove', mv); window.addEventListener('pointerup', up);
    },
    onclick: (e) => e.stopPropagation(),
    ondblclick: (e) => { e.stopPropagation(); delete prefs.gut; savePrefs(); setGut(null); draw(); } });
  content.appendChild(gutGrip);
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
  // Both are read several times a frame by the playhead and the canvases, and each read of a width forces a layout: they
  // are measured once and again only when what they measure is resized (the observer below), or on a full draw().
  let gutC = -1, widC = -1, gutEl = null;
  let miniC = -1;
  const dropSizes = () => { gutC = -1; widC = -1; miniC = -1; };
  const sizeRO = new ResizeObserver(dropSizes);
  const gutW = () => {
    if (gutC >= 0) return gutC;
    const g = root.querySelector('.tl-gut');
    if (g && g !== gutEl) { gutEl = g; sizeRO.observe(g); }
    return (gutC = Math.max(80, g ? g.offsetWidth : 140));
  };
  const W = () => {
    if (widC >= 0) return widC;
    if (top.parentElement && !W.obs) { W.obs = true; sizeRO.observe(top.parentElement); }
    return (widC = Math.max(50, (top.parentElement.clientWidth || 600) - gutW()));
  };
  const miniWidth = () => { if (miniC < 0) { if (!miniWidth.obs) { miniWidth.obs = true; sizeRO.observe(mini); } miniC = mini.clientWidth || 1; } return miniC; };
  const X = (t) => (t - view.t0) / (view.t1 - view.t0) * W();
  const T = (x) => view.t0 + x / W() * (view.t1 - view.t0);
  const size = (c, w, hgt) => {
    const k = dpr(); c.width = Math.round(w * k); c.height = Math.round(hgt * k); c.style.width = `${w}px`; c.style.height = `${hgt}px`;
    const g = c.getContext('2d'); g.setTransform(k, 0, 0, k, 0, 0); return g;
  };

  // ------------------------------------------------------------------ rows (sidebar)
  function groupHead(g) {
    const bus = (cb.buses ? cb.buses() : []).find((b) => b.name === g.group) || {};
    const label = `${g.parts.length} part${g.parts.length === 1 ? '' : 's'}`;
    const toggle = (e) => { e.stopPropagation(); setFold(g.group); };
    return h('div', { class: `tl-group ${g.folded ? 'folded' : ''} ${bus.mute ? 'muted' : ''}`, style: `height:${g.H}px;--d:${g.depth * INDENT}px`, 'data-group': g.group,
      title: `Group ${g.group}: ${g.parts.join(', ')}\nClick to ${g.folded ? 'open' : 'fold'} it`, onclick: toggle },
    h('button', { class: 'tl-fold', 'aria-expanded': String(!g.folded), 'aria-label': `${g.folded ? 'Open' : 'Fold'} the group ${g.group}`, onclick: toggle }, g.folded ? '▸' : '▾'),
    h('span', { class: 'tl-gname' }, g.group), h('span', { class: 'tl-gcount' }, label),
    h('span', { class: 'tl-btns' },
      cb.onGroupOpen ? h('button', { class: `tl-ms ${(bus.fx || []).length ? 'on' : ''}`, title: 'Effects on this group (opens the mixer)', onclick: (e) => { e.stopPropagation(); cb.onGroupOpen(g.group); } }, 'FX') : '',
      cb.onGroupMute ? h('button', { class: `tl-ms ${bus.mute ? 'on' : ''}`, title: 'Mute the group (its bus, one undo step)', 'aria-pressed': String(!!bus.mute), onclick: (e) => { e.stopPropagation(); cb.onGroupMute(g.group); } }, 'M') : ''));
  }
  function refreshRows() {
    if (!S) return;
    layoutRows();
    namesSig = rowSig;
    meters.clear();
    const partEls = R.map((r) => {
      const t = r.t;
      const cv = h('canvas', { class: 'tl-meter' });
      meters.set(t.name, { cv, m: { rms: -100, held: -100, heldAt: 0, max: -100 } });
      const edited = cb.isEdited && cb.isEdited(t);
      const sp = (valuesOf && valuesOf(t).spatial) || t.spatial || {};
      const azTxt = sp.azimuth != null ? `${Math.round(sp.azimuth)}°` : '3D';
      const kind = t.audio ? 'audio' : /^sfx:/.test(t.instrument || '') ? 'sfx' : /^env:/.test(t.instrument || '') ? 'ambience' : (t.role || '');
      const head = h('div', { class: 'tl-hrow', style: `height:${r.h}px` },
        h('span', { class: 'tl-cbar' }),
        h('span', { class: 'tl-nm' }, h('span', { class: 'tl-nmt' }, t.name, edited ? h('span', { class: 'tl-edited', title: 'notes edited (sketch until render)' }, ' ✎') : '',
            cb.frozenOf && cb.frozenOf(t.name) ? h('span', { class: 'tl-frozen', title: 'Frozen: a render plays its kept stem until it is unfrozen' }, 'Frozen') : ''),
          r.h >= 40 ? h('span', { class: 'tl-role' }, kind) : ''),
        h('span', { class: 'tl-btns' },
          h('button', { class: 'tl-ms', title: 'Quick-edit spatial placement (azimuth, elevation, distance, gain)', onclick: (e) => { e.stopPropagation(); cb.onQuickSpatial && cb.onQuickSpatial(t, now); } }, azTxt),
          h('button', { class: `tl-ms ${t._mute ? 'on' : ''}`, title: 'Mute (preview)', 'aria-pressed': String(!!t._mute), onclick: (e) => { e.stopPropagation(); cb.onMute && cb.onMute(t); } }, 'M'),
          h('button', { class: `tl-ms ${t._solo ? 'on solo' : ''}`, title: 'Solo (preview)', 'aria-pressed': String(!!t._solo), onclick: (e) => { e.stopPropagation(); cb.onSolo && cb.onSolo(t); } }, 'S'),
          r.zs ? h('button', { class: `tl-ms ${r.zh ? 'on' : ''}`, title: `${r.zh ? 'Fold' : 'Show'} its ${r.t.preset.zones[0].source === 'voice' ? 'voices' : 'layers'} (${r.zs.map((z) => z.name).join(', ')})`,
            'aria-expanded': String(!!r.zh), onclick: (e) => { e.stopPropagation(); if (prefs.zonesOpen[t.name]) delete prefs.zonesOpen[t.name]; else prefs.zonesOpen[t.name] = true; savePrefs(); layout(); } }, `${r.zh ? '▾' : '▸'}${r.zs.length}`) : '',
          h('button', { class: `tl-ms tl-autob ${r.param ? 'on auto' : ''}`, title: r.param ? 'Hide this part\'s automation lane' : 'Show an automation lane under this part', 'aria-pressed': String(!!r.param), onclick: (e) => { e.stopPropagation(); toggleAutoLane(t.name); } }, '∿')),
        cv);
      const kids = [head];
      if (r.ah) {
        kids.push(h('div', { class: 'tl-autohead', style: `height:${r.ah}px`, onclick: (e) => e.stopPropagation() },
          h('select', { class: 'tl-autosel', title: 'Which parameter this lane draws: click adds a point, drag moves it, right-click removes it, Alt+click changes its curve',
            onchange: (e) => { prefs.autoLanes[t.name] = e.target.value; savePrefs(); drawLanes(); } },
          ...AUTO_PARAMS.map(([k, l]) => h('option', { value: k, selected: r.param === k || undefined }, l))),
          h('button', { class: 'pclose', title: 'Hide this automation lane', 'aria-label': 'Hide this automation lane', onclick: () => toggleAutoLane(t.name) }, '×')));
      }
      if (r.zh) r.zs.forEach((z, zi) => kids.push(h('div', { class: `tl-zone ${z.mute ? 'muted' : ''}`, style: `height:${ZONE_H}px`,
        onclick: (e) => { e.stopPropagation(); cb.onZoneEdit && cb.onZoneEdit(t, zi); },
        title: `${z.name}${z.what ? ` · ${z.what}` : ''}${z.keys ? `\nkeys ${z.keys[0]}–${z.keys[1]}` : ''}${z.vels ? `\nvelocity ${z.vels[0]}–${z.vels[1]}` : ''}${z.exprs ? `\nexpression ${z.exprs[0]}–${z.exprs[1]}` : ''}${z.mute ? '\nmuted in the preset' : ''}\nClick to edit it (level, pan, zones)` },
        h('span', { class: 'tl-zn' }, z.name), z.what ? h('span', { class: 'tl-zw' }, z.what) : '')));
      kids.push(h('div', { class: 'tl-resize', title: 'Drag to change this lane\'s height (double-click: the default height)',
        onpointerdown: (e) => startResize(e, t.name), onclick: (e) => e.stopPropagation(),
        ondblclick: (e) => { e.stopPropagation(); delete prefs.heights[t.name]; savePrefs(); layout(); } }));
      return h('div', {
        class: `tl-name ${t.name === selected ? 'sel' : ''} ${t._mute ? 'muted' : ''} ${r.group ? 'ingroup' : ''}`, style: `height:${r.H}px;--c:${colorOf(t)};--d:${r.depth * INDENT}px`,
        title: `${t.name}\n${t.instrument} · ${t.role || '?'}${t.audio ? ' · recorded file' : t.stem ? '' : ' · no stem'}${edited ? '\nnotes edited: heard as a sketch until the next render' : ''}\nDouble-click lane: Editor (Shift+double-click or 3D pill: Spatial Quick-Edit)`,
        onclick: () => cb.onSelect && cb.onSelect(t),
        ondblclick: (e) => (e.shiftKey || /^(env|sfx):/.test(t.instrument || '')) ? (cb.onQuickSpatial && cb.onQuickSpatial(t, now)) : (cb.onOpenEditor && cb.onOpenEditor(t)),
        onmouseenter: () => hover(t), onmouseleave: () => hover(null),
      }, ...kids);
    });
    const all = [...GR.map((g) => ({ y: g.y, el: groupHead(g) })), ...R.map((r, k) => ({ y: r.y, el: partEls[k] }))].sort((a, b) => a.y - b.y);
    names.replaceChildren(...all.map((x) => x.el));
  }
  function toggleAutoLane(name, param) {
    if (param === 'off' || (prefs.autoLanes[name] && !param)) delete prefs.autoLanes[name];
    else prefs.autoLanes[name] = param || autoParam || 'gain_db';
    savePrefs(); layout();
    return prefs.autoLanes[name] || null;
  }
  function setLaneHeight(name, px) {
    if (px == null) delete prefs.heights[name]; else prefs.heights[name] = Math.max(18, Math.min(240, Math.round(px)));
    savePrefs(); layout();
  }
  function startResize(ev, name) {
    ev.preventDefault(); ev.stopPropagation();
    const r0 = rowOf(S.tracks.find((t) => t.name === name)), y0 = ev.clientY, h0 = r0 ? r0.h : rowH;
    let raf = 0;
    const mv = (e) => {
      prefs.heights[name] = Math.max(18, Math.min(240, Math.round(h0 + e.clientY - y0)));
      if (!raf) raf = requestAnimationFrame(() => { raf = 0; refreshRows(); drawLanes(); });
    };
    const up = () => { window.removeEventListener('pointermove', mv); window.removeEventListener('pointerup', up); savePrefs(); layout(); };
    window.addEventListener('pointermove', mv); window.addEventListener('pointerup', up);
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
    // the chord lane: each chord's name along the foot of the structure row (amber when it leaves the key)
    const chords = cb.chordsOf ? cb.chordsOf() : [];
    if (chords.length) {
      let right = -1e9;
      g.font = '10px system-ui';
      for (const ch of chords) {
        if (ch.end_s < view.t0 || ch.t_s > view.t1) continue;
        const x = X(ch.t_s), x1 = X(ch.end_s);
        g.fillStyle = 'rgba(255,255,255,0.25)'; g.fillRect(x, y0 + yh - 11, 1, 11);
        if (x + 3 < right + 4) continue;
        g.fillStyle = ch.in_key ? '#c8cbd2' : '#e8a33d';
        g.fillText(ch.chord, x + 3, y0 + yh - 2, Math.max(0, x1 - x - 5));
        right = x + 3 + Math.min(g.measureText(ch.chord).width, Math.max(0, x1 - x - 5));
      }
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
    // the SFX lane shows only once the piece has an effect in it (an empty lane is only clutter); ＋ SFX, a dragged
    // SFX preset or a new sfx: part brings it back
    const sfxOn = prefs.sfx && sfxHits().length > 0;
    SFX_Y = sfxOn ? y : 0; if (sfxOn) y += SFX_H + 4;
    const rowsN = Math.max(1, ...fxSpans().map((x) => x.row + 1));
    FX_H = rowsN * FX_ROW + 4; FX_Y = prefs.fx ? y : 0; if (prefs.fx) y += FX_H + 4;
    roomLab.hidden = !rooms; roomSep.hidden = !rooms;
    sfxLab.hidden = !sfxOn; sfxSep.hidden = !sfxOn;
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

  const pal = palette;
  // a part's lane shows the rendered sound when it has one and its notes are as rendered (or always, or never)
  function waveOf(t) {
    if (t.audio || prefs.view === 'notes' || !cb.bufferOf) return null;
    if (prefs.view !== 'wave' && cb.isEdited && cb.isEdited(t)) return null;
    return peaksOf(cb.bufferOf(t));
  }
  function drawLanes() {
    if (!S) return;
    layoutRows();
    if (rowSig !== namesSig) refreshRows();                                 // the groups changed (an edit, an undo)
    const w = W(), H = lanesH, g = size(lanes, w, H), P = pal();
    g.fillStyle = P.well; g.fillRect(0, 0, w, H);
    for (const gr of GR) drawGroupRow(g, gr, w, P);
    for (const r of R) {
      g.fillStyle = r.t.name === selected ? 'rgba(79,140,255,0.10)' : (r.i % 2 ? P.alt : P.well); g.fillRect(0, r.y, w, r.h);
      if (r.ah) { g.fillStyle = P.panel; g.fillRect(0, r.y + r.h, w, r.ah); g.fillStyle = P.line; g.fillRect(0, r.y + r.h, w, 1); }
      if (r.zh) { g.fillStyle = P.panel; g.fillRect(0, r.y + r.h + r.ah, w, r.zh); }
      g.fillStyle = P.line; g.fillRect(0, r.y + r.H - 1, w, 1);
    }
    gridLines(g, H, true);
    const f0 = Math.max(0, Math.floor(view.t0 / HOP)), f1 = F ? Math.min(F.n, Math.ceil(view.t1 / HOP)) : 0;
    for (const r of R) drawRow(g, r, w, P, f0, f1);
    if (edrag && edrag.kind === 'range') {
      const rr = rowOf(edrag.t), y0 = rr ? rr.y : 0, hh = rr ? rr.h : rowH, a = Math.min(edrag.x0, edrag.x1), b = Math.max(edrag.x0, edrag.x1);
      g.fillStyle = 'rgba(79,140,255,0.18)'; g.fillRect(a, y0, b - a, hh); g.strokeStyle = P.accent; g.strokeRect(a + 0.5, y0 + 0.5, b - a, hh - 1);
    }
    if (dropAt) { g.fillStyle = 'rgba(62,224,161,0.35)'; g.fillRect(X(dropAt.s), 0, 3, H); }
    if (dropOn) { const rr = R.find((x) => x.t === dropOn); if (rr) { g.strokeStyle = 'rgba(62,224,161,0.8)'; g.lineWidth = 2; g.strokeRect(1, rr.y + 1, w - 2, rr.H - 2); } }
  }
  // a group's header lane: where its parts play, as one strip (a folded group shows nothing else)
  function drawGroupRow(g, gr, w, P) {
    g.fillStyle = P.panel; g.fillRect(0, gr.y, w, gr.h);
    g.fillStyle = P.line; g.fillRect(0, gr.y + gr.h - 1, w, 1);
    const spans = [];
    for (const n of gr.parts) {
      const t = S.tracks.find((x) => x.name === n); if (!t || t._mute) continue;
      for (const x of regions(t, notesSec(t))) if (x.s1 >= view.t0 && x.s0 <= view.t1) spans.push([x.s0, x.s1, t]);
    }
    const y0 = gr.y + 4, hh = gr.h - 9, lane = Math.max(2, hh / Math.max(1, gr.parts.length));
    gr.parts.forEach((n, k) => {
      const t = S.tracks.find((x) => x.name === n); if (!t) return;
      g.fillStyle = colorOf(t); g.globalAlpha = gr.folded ? 0.55 : 0.3;
      for (const [a, b, tt] of spans) if (tt === t) g.fillRect(X(a), y0 + k * lane, Math.max(1, X(b) - X(a)), Math.max(1, lane - 1));
    });
    g.globalAlpha = 1;
  }
  function drawRow(g, r, w, P, f0, f1) {
    const t = r.t, y0 = r.y, hh = r.h - 2, col = colorOf(t), s = F && F.stems.get(t.name);
    const strip = r.h >= 34 ? 12 : 0;                         // the clip's name strip, when the lane is tall enough
    const ns = notesSec(t), isSel = esel && esel.name === t.name, regs = regions(t, ns).filter((x) => x.s1 >= view.t0 && x.s0 <= view.t1);
    if (cb.isEdited && cb.isEdited(t) && !t.audio) {         // the stem holds the old notes: the lane says so
      g.fillStyle = 'rgba(232,163,61,0.06)'; g.fillRect(0, y0, w, r.h - 1);
    }
    for (const x of regs) {                                  // phrases (or clips) as regions, like a DAW's clips
      const a = X(x.s0), b = X(x.s1), on = isSel && x.idx.some((i) => esel.idx.has(i));
      g.fillStyle = col; g.globalAlpha = t._mute ? 0.06 : on ? 0.30 : 0.14; g.fillRect(a, y0 + 1, b - a, hh); g.globalAlpha = 1;
    }
    const wave = waveOf(t);
    if (wave) drawWave(g, wave, { x0: 0, x1: w, y: y0 + 1 + strip, hh: hh - strip, T, color: col, alpha: t._mute ? 0.25 : 0.9 });
    else if (s && !t.audio) {                                // no waveform yet: where it plays, its opacity following the level
      for (let f = f0; f < f1; f++) {
        const a = Math.max(0, Math.min(1, (s.lvl[f] + 60) / 50));
        if (a <= 0) continue;
        g.globalAlpha = t._mute ? 0.06 : 0.06 + 0.22 * a; g.fillStyle = col;
        g.fillRect(X(f * HOP), y0 + 1 + strip, Math.max(1, X((f + 1) * HOP) - X(f * HOP) + 0.5), hh - strip);
      }
      g.globalAlpha = 1;
    }
    for (const x of regs) {
      const a = X(x.s0), b = X(x.s1), on = isSel && x.idx.some((i) => esel.idx.has(i));
      if (strip && b - a > 6) {
        g.fillStyle = col; g.globalAlpha = t._mute ? 0.25 : on ? 0.95 : 0.6; g.fillRect(a, y0 + 1, b - a, strip); g.globalAlpha = 1;
        if (b - a > 30 && !t.audio) { g.fillStyle = '#0d0e10'; g.font = '600 10px system-ui'; g.fillText(t.name, Math.max(a, 0) + 4, y0 + 10, Math.max(0, Math.min(b, w) - Math.max(a, 0) - 8)); }
      }
      g.strokeStyle = on ? '#ffffff' : col; g.globalAlpha = on ? 1 : 0.55; g.lineWidth = on ? 1.5 : 1;
      g.strokeRect(a + 0.5, y0 + 1.5, b - a - 1, hh - 1); g.globalAlpha = 1; g.lineWidth = 1;
      if (t.audio) drawClip(g, t, x, y0, hh, strip);
    }
    if (t.components && t.components.length && !t.audio) {
      for (const cm of t.components) {
        const s0 = cm.start_s || 0, s1 = s0 + Math.max(0.2, cm.length_s || 1);
        if (s1 < view.t0 || s0 > view.t1) continue;
        const a = X(s0), b = Math.max(a + 6, X(s1));
        const ckey = cm.stem || `${t.name}__${cm.part}`;   // the component's own generated colour (its stem id)
        const ce = t.compEdits && t.compEdits[cm.part], muted = !!(ce && ce.mute);
        g.fillStyle = stemRgba(ckey, muted ? 0.04 : 0.16); g.fillRect(a, y0 + 2, b - a, hh - 2);
        g.strokeStyle = stemRgba(ckey, 0.55); g.strokeRect(a + 0.5, y0 + 2.5, b - a - 1, hh - 3);
        const spTxt = cm.spatial && cm.spatial.azimuth != null ? ` · ${Math.round(cm.spatial.azimuth)}°` : '';
        g.fillStyle = P.text; g.font = '10px system-ui';
        const gTxt = ce && ce.gain_db && !muted ? ` · ${ce.gain_db > 0 ? '+' : ''}${ce.gain_db} dB` : '';
        g.fillText(`${muted ? '(muted) ' : ''}${cm.part}${spTxt}${gTxt}`, a + 4, y0 + 13, Math.max(0, b - a - 6));
      }
    }
    if (!wave && ns.length && r.h >= 18 && !t.audio && !(t.components && t.components.length)) {   // the notes, scaled to the lane's own pitch range
      let lo = 127, hi = 0; for (const n of ns) { lo = Math.min(lo, n[2]); hi = Math.max(hi, n[2]); }
      const top0 = y0 + 3 + strip, room = hh - 6 - strip, nh = Math.max(1.5, Math.min(5, room / Math.max(6, hi - lo + 1)));
      ns.forEach(([st, d, p], i) => {
        if (st + d < view.t0 || st > view.t1) return;
        g.fillStyle = isSel && esel.idx.has(i) ? P.warn : t._mute ? 'rgba(255,255,255,0.25)' : 'rgba(255,255,255,0.85)';
        const yy = top0 + (room - nh) * (1 - (p - lo) / Math.max(1, hi - lo));
        g.fillRect(X(st), yy, Math.max(1.5, X(st + d) - X(st) - 0.5), nh);
      });
    }
    const v = valuesOf(t);                // effects with a time span
    for (const fx of [...(t.fx_preset || []), ...(v.fx_mix || [])]) {
      if (fx.start_s == null && fx.end_s == null) continue;
      const a = X(fx.start_s || 0), b = X(fx.end_s ?? S.duration_s);
      g.strokeStyle = fx._bypass ? '#555c70' : P.warn; g.lineWidth = 1.5;
      g.beginPath(); g.moveTo(a, y0 + hh); g.lineTo(a, y0 + 2); g.lineTo(b, y0 + 2); g.lineTo(b, y0 + hh); g.stroke(); g.lineWidth = 1;
      g.fillStyle = P.warn; g.font = '9px system-ui'; g.fillText(fx.type, a + 3, y0 + 11 + strip);
    }
    if (t.motion) {                       // where the part's path has a key (a moving part)
      const keys = editedKeys(t.motion, v.keys), ym = y0 + r.h / 2;
      g.strokeStyle = 'rgba(255,255,255,0.35)'; g.setLineDash([3, 3]); g.beginPath(); g.moveTo(0, ym); g.lineTo(w, ym); g.stroke(); g.setLineDash([]);
      for (const k of keys) {
        const x = X(k.t), rr = Math.min(6, r.h / 3), edited = v.keys && v.keys[k.index];
        g.fillStyle = edited ? P.warn : '#ffffff'; g.strokeStyle = P.well;
        g.beginPath(); g.moveTo(x, ym - rr); g.lineTo(x + rr, ym); g.lineTo(x, ym + rr); g.lineTo(x - rr, ym); g.closePath(); g.fill(); g.stroke();
        if (r.h >= 26) { g.fillStyle = P.text; g.font = '9px system-ui'; g.fillText(`${Math.round(k.azimuth)}° ${k.distance.toFixed(1)}m`, x + rr + 2, ym - 3); }
      }
    }
    if (autoOn && cb.automationOf) drawAuto(g, t, autoParam, y0, hh, w, P);         // the overlay on every lane
    if (r.ah && cb.automationOf) drawAuto(g, t, r.param, y0 + r.h + 2, r.ah - 4, w, P, true);
    if (r.zh) drawZones(g, r, w, P, ns, col);
  }
  // each layer or voice: the part's notes that it plays (inside its key and velocity zones), on its own thin lane
  function drawZones(g, r, w, P, ns, col) {
    r.zs.forEach((z, k) => {
      const y = r.y + r.h + r.ah + k * ZONE_H;
      g.fillStyle = P.line; g.fillRect(0, y + ZONE_H - 1, w, 1);
      g.fillStyle = col; g.globalAlpha = z.mute || r.t._mute ? 0.2 : 0.7;
      for (const [st, d, p, v] of ns || []) {
        if (st + d < view.t0 || st > view.t1) continue;
        if (z.keys && (p < z.keys[0] || p > z.keys[1])) continue;
        if (z.vels && v != null && (v < z.vels[0] || v > z.vels[1])) continue;
        g.fillRect(X(st), y + 5, Math.max(1.5, X(st + d) - X(st) - 0.5), ZONE_H - 10);
      }
      g.globalAlpha = 1;
    });
  }
  // one automation curve of `param` drawn in the band y0..y0+hh (an overlay on the clip lane, or its own lane)
  function drawAuto(g, t, param, y0, hh, w, P, own) {
    const pts = cb.automationOf(t, param) || [];
    const [lo, hi, mid] = (cb.rangeOf && cb.rangeOf(t, param)) || AUTO_RANGES[param] || [0, 1, 0.5];
    const ay = (val) => y0 + hh - 3 - Math.max(0, Math.min(1, (val - lo) / (hi - lo))) * (hh - 6);
    g.strokeStyle = 'rgba(62,224,161,0.25)'; g.setLineDash([2, 3]);           // where the lane leaves the mix as it is
    g.beginPath(); g.moveTo(0, ay(mid)); g.lineTo(w, ay(mid)); g.stroke(); g.setLineDash([]);
    if (own && !pts.length) { g.fillStyle = P.sub; g.font = '10px system-ui'; g.fillText(`${autoLabel(param, mid)}: click to add the first point`, 8, y0 + hh / 2 + 3); }
    g.strokeStyle = P.ok; g.lineWidth = 1.6;
    if (pts.length) {
      if (own) {                                                              // the area under the curve, on its own lane
        g.beginPath(); g.moveTo(0, y0 + hh);
        for (let x = 0; x <= w; x += 2) g.lineTo(x, ay(autoValueAt(pts, T(x))));
        g.lineTo(w, y0 + hh); g.closePath(); g.fillStyle = 'rgba(60,207,142,0.12)'; g.fill();
      }
      g.beginPath();                                                           // the curve as it plays, shapes included
      for (let x = 0; x <= w; x += 2) { const py = ay(autoValueAt(pts, T(x))); x ? g.lineTo(x, py) : g.moveTo(x, py); }
      g.stroke();
      g.fillStyle = P.ok;
      for (const [pt, pv, sh] of pts) {
        g.beginPath();
        if (sh && sh !== 'linear') { g.rect(X(pt) - 3.5, ay(pv) - 3.5, 7, 7); } else g.arc(X(pt), ay(pv), 3.5, 0, 7);
        g.fill();
      }
      if (edrag && edrag.kind === 'auto' && edrag.t === t && edrag.param === param && pts[edrag.idx]) {
        const [pt, pv, sh] = pts[edrag.idx];
        g.fillStyle = P.text; g.font = '10px system-ui';
        g.fillText(`${autoLabel(param, pv)}${sh && sh !== 'linear' ? ' · ' + sh : ''}`, X(pt) + 6, Math.max(y0 + 10, ay(pv) - 4));
      }
    }
    g.lineWidth = 1;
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
  function drawClip(g, t, r, y0, hh, strip = 0) {
    const buf = cb.bufferOf && cb.bufferOf(t), n = notesSec(t)[r.idx[0]];
    const a = X(r.s0), b = X(r.s1);
    const fd = (cb.clipFadeOf && cb.clipFadeOf(t, r.idx[0])) || {};
    const fi = Math.max(0, Math.min((r.s1 - r.s0) * 0.48, fd.fade_in_s || 0));
    const fo = Math.max(0, Math.min((r.s1 - r.s0) * 0.48, fd.fade_out_s || 0));
    if (buf && n) {                                       // the clip's own audio from its offset into the file
      const xa = Math.max(0, a), xb = Math.min(W(), b);
      drawWave(g, peaksOf(buf), { x0: xa, x1: xb, y: y0 + 1 + strip, hh: hh - strip, T, start: r.s0, offset: n[4] || 0, color: colorOf(t), alpha: t._mute ? 0.3 : 0.9 });
    }
    const fadeArea = (x0, x1, up) => {                    // the clip's fade in its shape (automation.clip_envelope)
      g.fillStyle = 'rgba(0,0,0,0.35)'; g.beginPath(); g.moveTo(x0, y0 + 1);
      const k = Math.max(2, Math.ceil(Math.abs(x1 - x0) / 2));
      for (let j = 0; j <= k; j++) {
        const u = j / k, gv = autoValueAt([[0, 0, fd.shape || 'linear'], [1, 1]], up ? 1 - u : u), v = 1 - gv;   // shaded above the gain
        g.lineTo(x0 + (x1 - x0) * u, y0 + 1 + (hh - 1) * v);
      }
      g.lineTo(x1, y0 + 1); g.closePath(); g.fill();
    };
    if (fi > 0) fadeArea(a, X(r.s0 + fi), false);
    if (fo > 0) fadeArea(X(r.s1 - fo), b, true);   // up: the fade-out, gain shape(1-u) as in automation.clip_envelope
    g.fillStyle = '#ffffff';
    g.fillRect(X(r.s0 + fi) - 3, y0 + 2, 6, 6);
    g.fillRect(X(r.s1 - fo) - 3, y0 + 2, 6, 6);
    const ly = (cb.clipLayersOf && cb.clipLayersOf(t, r.idx[0])) || [], warn = pal().warn;
    for (const e of ly.filter((x) => x.type === 'gain')) {     // the gain envelope over the clip, 0 dB at the middle line
      const k = Math.max(2, Math.ceil((b - a) / 3)), yOf = (db) => y0 + 1 + (hh - 1) * (0.5 - Math.max(-24, Math.min(24, db)) / 48);
      g.strokeStyle = warn; g.lineWidth = 1.5; g.beginPath();
      for (let j = 0; j <= k; j++) { const u = j / k, db = 20 * Math.log10(gainAt(e.points, u)); const px = a + (b - a) * u; j ? g.lineTo(px, yOf(db)) : g.moveTo(px, yOf(db)); }
      g.stroke(); g.lineWidth = 1;
    }
    if (ly.length && b - a > 18) {                              // what the clip carries: G gain, R reverse, N normalise, V varispeed, Ø polarity
      const txt = layerBadge(ly);
      g.font = '600 9px system-ui'; const w = g.measureText(txt).width + 8, bx = Math.min(b, W()) - w - 4;
      g.fillStyle = 'rgba(0,0,0,0.55)'; g.fillRect(bx, y0 + hh - 13, w, 11);
      g.fillStyle = warn; g.fillText(txt, bx + 4, y0 + hh - 4);
    }
    if (b - a > 30) { g.fillStyle = strip ? '#0d0e10' : '#e4e6ea'; g.font = '600 10px system-ui'; g.fillText(t.name, Math.max(a, 0) + 8, y0 + 10, Math.max(0, Math.min(b, W()) - Math.max(a, 0) - 16)); }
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
    const r = lanes.getBoundingClientRect(), x = ev.clientX - r.left, y = ev.clientY - r.top, rr = rowAtY(y), t = rr && rr.t;
    if (!t) return false;
    cb.onSelect && cb.onSelect(t);
    if (rr.zh && y >= rr.y + rr.h + rr.ah) return false;                      // its layer / voice lanes only show
    if (rr.ah && y >= rr.y + rr.h) return autoDown(ev, t, rr.param, rr.y + rr.h + 2, rr.ah - 4, x, y);   // its own automation lane
    if (autoOn && cb.automationOf) return autoDown(ev, t, autoParam, rr.y, rr.h - 2, x, y);
    const hit = laneHit(t, x);
    if (hit && t.audio && (y - rr.y) <= 12 && cb.clipFadeOf) {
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
      edrag = { kind: 'range', t, x0: x, x1: x };
      cb.onSeek && cb.onSeek(Math.max(0, T(x)));
    }
    drawLanes();
    return true;
  }
  // a press on an automation curve of `param` drawn in the band y0..y0+hh: add, drag, remove (right) or reshape (Alt)
  function autoDown(ev, t, param, y0, hh, x, y) {
    if (!cb.automationOf) return false;
    const [lo, hi] = (cb.rangeOf && cb.rangeOf(t, param)) || AUTO_RANGES[param] || [0, 1];
    const pts = (cb.automationOf(t, param) || []).map((p) => p.slice());
    const ay = (val) => y0 + hh - 3 - Math.max(0, Math.min(1, (val - lo) / (hi - lo))) * (hh - 6);
    const valAt = (yy) => +(lo + (1 - Math.max(0, Math.min(1, (yy - (y0 + 3)) / Math.max(1, hh - 6)))) * (hi - lo)).toFixed(param === 'gain_db' ? 1 : 2);
    const hitIdx = pts.findIndex(([pt, pv]) => Math.hypot(X(pt) - x, ay(pv) - y) < 8);
    if (ev.button === 2 && hitIdx >= 0) {
      pts.splice(hitIdx, 1);
      cb.onAutomationChange && cb.onAutomationChange(t.name, param, pts);
      drawLanes();
      return true;
    }
    if (ev.button === 2) return true;
    if (ev.altKey && hitIdx >= 0) {                     // the curve that leaves this point: linear, swell, fast, ease, step
      pts[hitIdx][2] = nextShape(pts[hitIdx][2]);
      cb.onAutomationChange && cb.onAutomationChange(t.name, param, pts);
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
    edrag = { kind: 'auto', t, param, pts, idx, valAt };
    cb.onAutomationChange && cb.onAutomationChange(t.name, param, pts, true);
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
      cb.onAutomationChange && cb.onAutomationChange(edrag.t.name, edrag.param, edrag.pts, true);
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
      cb.onAutomationChange && cb.onAutomationChange(d.t.name, d.param, d.pts, false);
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
  lanes.addEventListener('contextmenu', (e) => {
    const lr = lanes.getBoundingClientRect(), rr = rowAtY(e.clientY - lr.top);
    if (autoOn || (rr && rr.ah && e.clientY - lr.top >= rr.y + rr.h)) { e.preventDefault(); return; }
    const t = rr && rr.t, hit = t && t.audio && laneHit(t, e.clientX - lr.left);       // a recorded clip: its own editor
    if (hit && cb.onClipMenu) { e.preventDefault(); cb.onClipMenu(t, hit.r.idx[0]); }
  });
  lanes.addEventListener('dblclick', (ev) => {
    const r = lanes.getBoundingClientRect(), rr = rowAtY(ev.clientY - r.top), t = rr && rr.t;
    if (!t || ev.clientY - r.top >= rr.y + rr.h) return;      // a double-click in an automation lane adds a point, nothing more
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
  let dropAt = null, dropOn = null;
  root.addEventListener('dragover', (ev) => {
    const types = ev.dataTransfer ? [...ev.dataTransfer.types] : [];
    const r = lanes.getBoundingClientRect();
    if (types.includes('application/x-mixer-voice')) {           // a voice preset: only onto a recorded part
      const rr = S && rowAtY(ev.clientY - r.top);
      const ok = rr && rr.t && (rr.t.audio || /^voice:/.test(rr.t.instrument || ''));
      if (!ok) { if (dropOn) { dropOn = null; drawLanes(); } return; }
      ev.preventDefault(); ev.dataTransfer.dropEffect = 'copy';
      if (dropOn !== rr.t) { dropOn = rr.t; drawLanes(); }
      return;
    }
    if (types.includes('application/x-mixer-instrument')) {      // an instrument from the Browser: the part under the pointer
      const rr = S && rowAtY(ev.clientY - r.top);
      if (!rr || !rr.t || rr.t.audio) { if (dropOn) { dropOn = null; drawLanes(); } return; }
      ev.preventDefault(); ev.dataTransfer.dropEffect = 'copy';
      if (dropOn !== rr.t) { dropOn = rr.t; drawLanes(); }
      return;
    }
    if (!types.includes('Files') && !types.includes('application/x-mixer-sound')) return;
    ev.preventDefault(); ev.dataTransfer.dropEffect = 'copy';
    dropAt = { s: Math.max(0, snapS(T(ev.clientX - r.left))) }; drawLanes();
  });
  root.addEventListener('dragleave', (ev) => { if (!root.contains(ev.relatedTarget)) { dropAt = null; dropOn = null; drawLanes(); } });
  root.addEventListener('drop', (ev) => {
    ev.preventDefault();
    if (dropOn) {
      const t = dropOn; dropOn = null; drawLanes();
      let voice = null;
      try { voice = JSON.parse((ev.dataTransfer && ev.dataTransfer.getData('application/x-mixer-voice')) || 'null'); } catch { voice = null; }
      if (voice && cb.onDropVoice) { cb.onDropVoice(t, voice.name); return; }
      let inst = null;
      try { inst = JSON.parse((ev.dataTransfer && ev.dataTransfer.getData('application/x-mixer-instrument')) || 'null'); } catch { inst = null; }
      if (inst && cb.onDropInstrument) cb.onDropInstrument(t, inst);
      return;
    }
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
    // reads first, writes after: a width read after a style write forces a layout, once a frame while playing. The
    // playheads move by transform (the compositor), not by `left`, so a frame costs no layout at all.
    const x = X(now), gut = gutW(), on = x >= 0 && x <= W(), px = Math.round((gut + x) * 2) / 2;
    const miniW = miniWidth(), L = loop();
    for (const ph of [phRuler, phAll]) { ph.style.display = on ? 'block' : 'none'; ph.style.transform = `translateX(${px}px)`; }
    phMini.style.transform = `translateX(${now / span0() * miniW}px)`;
    if (L) { loopDiv.style.display = 'block'; loopDiv.style.transform = `translateX(${gut + X(L.a)}px)`; loopDiv.style.width = `${Math.max(1, X(L.b) - X(L.a))}px`; }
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
  let peaksRaf = 0;
  onPeaks(() => { if (!peaksRaf) peaksRaf = requestAnimationFrame(() => { peaksRaf = 0; drawLanes(); }); });   // a long stem's outline arrives in slices
  function draw(fromScroll) { if (!fromScroll) dropSizes(); drawTop(); drawLanes(); drawBot(); drawMini(); if (!fromScroll) syncH(); updatePlayhead(); cb.onView && cb.onView(view, gutW()); }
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
  attach(lanes, (y) => { const rr = S && rowAtY(y); return rr ? rr.t : null; });
  lanes.addEventListener('pointermove', (ev) => { if (S && !ev.buttons) { const rr = rowAtY(ev.clientY - lanes.getBoundingClientRect().top); hover(rr ? rr.t : null); } });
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
      const rr = S ? R.find((x) => x.t.name === n) : null;
      if (rr) {                             // bring the selected lane into view
        const y = rows.offsetTop + rr.y;
        if (y < mid.scrollTop + RULER_H || y + rr.h > mid.scrollTop + mid.clientHeight) mid.scrollTop = Math.max(0, y - mid.clientHeight / 3);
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
    // each part's lane as the page lays it out, and the controls on it (the control API's timeline.lanes / lane.*)
    lanes: () => { layoutRows(); return R.map((r) => ({ track: r.t.name, height: r.h, automation: r.param, top: r.y, group: r.group || null })); },
    setLaneHeight, toggleAutoLane,
    groups: groupRows, setFold,
    setView(v) { if (!['auto', 'wave', 'notes'].includes(v)) throw new Error('a lane view is auto, wave or notes'); prefs.view = v; savePrefs(); const sel = root.querySelector('.tl-tools select[title^="What a part"]'); if (sel) sel.value = v; drawLanes(); return v; },
    view: () => prefs.view,
    draw,
  };
}
