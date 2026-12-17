// roomdesigner.js - the Room designer (a full-screen studio view): a space preset as a box you can see and drag, its
// physics worked out by the engine after every change (rooms.py), and heard through the engine's own impulse response.
//
//   plan / section   the shoebox to scale, each surface coloured by its material; drag the listener, the source and the
//                    walls (the right wall sets the width, the front wall the depth, the ceiling the height). The image
//                    sources the binaural route places are drawn as rays from the listener (darker = quieter).
//   decay            Eyring per octave band over box + materials + absorbers, the declared room.rt60, and T20 measured
//                    back from the IR the mix bus builds of this preset; the energy decay curve; the early echogram
//   modes            the room's eigenfrequencies below the Schroeder frequency (where the noise tail is not the room)
//   absorption       sabins per surface and band: what makes the room as dead or as live as it is
// A room on the physical engine (any convex shape, per-face built materials, coupled volumes, surreal physics) is
// drawn in 3-D and edited as rack modules (roomrack.js): its decay is ray-traced, and every face, material curve
// and reflection comes from scripts/room_engine (rooms_physical.py). A shoebox on the legacy engine keeps its plan
// and section views; one click moves it to the physical engine.
// Every number is the engine's; the page only draws them. A save writes presets/spaces/<name>.json in the project.
import { api } from './api.js';
import { h } from './strip.js';
import { jsonBox } from './jsonbox.js';
import { fixRow } from './fixkit.js';
import { card, check, num, sel, text } from './formkit.js';
import { treeForm } from './treeform.js';
import { choose } from './ui.js';
import { downloadWav, wavBytes } from './wavfile.js';
import * as RR from './roomrack.js';
import { ensureName, suggestName } from './naming.js';

const MAT_COLOR = { wood: '#b0793f', plaster: '#cfd3dc', concrete: '#8d8d8d', glass: '#7fd3ff', carpet: '#b04a6b', curtain: '#8a4fbf',
  audience: '#e0a84b', foliage: '#4caf50', metal: '#9fb3c8', water: '#3d7bd9', earth: '#7a5a3a', snow: '#f0f6ff', open: 'transparent' };
const matColor = (m) => MAT_COLOR[String(m || '').toLowerCase()] || '#c9a0ff';
const MODE_COLOR = { axial: '#ff8a5b', tangential: '#7aa2ff', oblique: '#8f9bb3' };
const clone = (x) => JSON.parse(JSON.stringify(x));
const f1 = (x, n = 1) => (x == null ? '—' : (+x).toFixed(n));

export function createRoomDesigner(cb) {
  const el = h('div', { class: 'rd' });
  const left = h('div', { class: 'rd-left' }), mid = h('div', { class: 'rd-mid' }), right = h('div', { class: 'rd-right' });
  el.append(left, mid, right);
  let focusScene = null, isNew = false, cat = null, P = null, saved = null, openedAs = null, A = null, note = '', busy = false, timer = null, seq = 0;
  const src = { azimuth: 25, elevation: 0, distance: 4 };
  let useInScore = false, playing = null, sig = 'clap', send = 0.5, stemTrack = '', drag = null;
  let instName = '', instNames = null, upload = null;            // the signal: an engine instrument, or the person's own file {name, buf}
  let selFace = null, overlay = null;                         // the face picked in the 3-D view; the material browser / lab
  const engineOpt = { rays: 20000 }, outdoorCfg = {};
  const isPhys = (G) => !!G && (String(G.engine || '').toLowerCase() === 'physical' || String(G.shape || 'box').toLowerCase() !== 'box' || !!G.physics || !!G.coupled);
  const PG = () => (A && A.geometry && A.geometry.engine === 'physical' ? A.geometry : null);

  const deepMerge = (base, ov) => {
    const out = clone(base);
    for (const [k, v] of Object.entries(ov || {})) {
      if (v && typeof v === 'object' && !Array.isArray(v) && out[k] && typeof out[k] === 'object' && !Array.isArray(out[k])) out[k] = deepMerge(out[k], v);
      else out[k] = clone(v);
    }
    return out;
  };
  // A scene's room is the room before it with the scene's space_overrides on top, scene after scene, exactly as
  // hoa.HoaBus._states builds it (its overrides are reflections-level: geometry, late, ...). Scenes are taken in
  // the order they are listed, which is their order in time in every shipped space.
  const reflAt = (upto) => {
    let r = clone((P && P.reflections) || {});
    for (let i = 0; i <= upto; i++) r = deepMerge(r, ((P.scenes || [])[i] || {}).space_overrides || {});
    return r;
  };
  const effectivePreset = () => {
    if (!P || focusScene == null || !P.scenes || !P.scenes[focusScene]) return P;
    const merged = clone(P);
    merged.reflections = reflAt(focusScene);
    return merged;
  };
  // the geometry the panels edit: the base room's, or (in a scene the user opened for editing) the scene's own copy
  const sceneOwn = new Set();
  const sceneGeom = () => (focusScene != null && sceneOwn.has(focusScene) ? ((P.scenes[focusScene] || {}).space_overrides || {}).geometry || null : null);
  const geom = () => {
    if (focusScene != null) return sceneGeom() || ((effectivePreset() || {}).reflections || {}).geometry || null;
    return (P && P.reflections && P.reflections.geometry) || null;
  };
  // give scene i a room of its own to edit: the room it hears now, written whole into its space_overrides.geometry
  // (idempotent: a full copy merged over the room before it is the same room)
  const ownScene = (i) => {
    const sc = P.scenes[i], ov = sc.space_overrides || (sc.space_overrides = {});
    const before = i > 0 ? reflAt(i - 1).geometry : (P.reflections || {}).geometry;
    ov.geometry = deepMerge(before || {}, ov.geometry || {});
    sceneOwn.add(i);
  };
  const view = {
    el, label: 'Room', noun: 'Room', hint: 'Design a space: its box, materials and decay, worked out and heard through the engine',
    title: () => (P ? P.name || 'new room' : ''),
    dirty: () => !!P && JSON.stringify(P) !== saved,
    isNew: () => !!P && isNew,
    status: () => ({ problems: A ? A.problems.length : 0, warnings: A ? A.warnings.length : 0 }),
    // what the co-pilot and the control API read and write (wiring/studiocmds.js): the design open now, as JSON
    design: { get: () => P, set(d) { P = d; changed(true); }, problems: () => (A ? { problems: A.problems, warnings: A.warnings } : null) },
    async show(arg) {
      await ensure();
      if (arg && arg.from && (!P || (arg.from !== openedAs && arg.from !== P.name))) await begin({ from: arg.from }, true);
      focusScene = arg && arg.scene != null ? arg.scene : null;
      if (arg && arg.label) note = arg.scene != null ? `From the timeline: scene "${arg.label}". Its overrides of this room are in the Scenes card; the box below is the room it starts from.` : `From the timeline: ${arg.label}, the room before any scene.`;
      drawAll();
    },
    hide() { stop(); liveOff(); },
    revert() { if (saved) { P = JSON.parse(saved); changed(true); } },
    reset() { sceneOwn.clear(); stop(); liveOff(); cat = null; P = null; saved = null; A = null; openedAs = null; focusScene = null; sig = 'clap'; stemTrack = ''; selFace = null; overlay = null; },
    save,
    onKey(e) { if (e.code === 'Space') { e.preventDefault(); playing ? stop() : hear(); } },
  };

  async function ensure() {
    if (cat && cat.pid === cb.pid()) return;
    cat = await api.room.catalog(cb.pid()); cat.pid = cb.pid();
    const target = (cat.score_space && cat.spaces.some((s) => s.name === cat.score_space))
      ? cat.score_space
      : (cat.spaces.find((s) => s.origin === 'project') || {}).name;
    if (!P && target) await begin({ from: target }, true);
  }

  // ------------------------------------------------------------------ open a room
  async function begin(body, quiet) {
    if (!quiet && !(await cb.guard('Open another room anyway?'))) return;
    const r = await api.room.start(cb.pid(), body);
    sceneOwn.clear();
    P = r.preset; note = r.note || '';
    const s = cat.spaces.find((x) => x.name === body.from);
    if (s && s.origin === 'shipped') {                          // a shipped room is copied under a name of its own
      P.name = suggestName(P, 'room', cat.spaces.map((x) => x.name)); openedAs = body.from; isNew = true;
    } else { openedAs = body.from || null; isNew = !!body.blank; }
    saved = JSON.stringify(P);
    useInScore = !!(s && s.name === cat.score_space);
    A = null; drawAll();
    saved = JSON.stringify(P);       // the panels fill in empty blocks (scenes: [], distance: {}): opening a room is not an edit
    cb.update(); analyze();
  }

  function changed(redraw) {
    if (redraw) drawAll(); else { drawPlan(); drawSection(); draw3d(); }
    cb.update(); clearTimeout(timer); timer = setTimeout(analyze, 220);
  }

  async function analyze() {
    if (!P) return;
    const my = ++seq; busy = true; drawSummary();
    try {
      const r = await api.room.analyze(cb.pid(), { preset: effectivePreset(), source: src, rays: isPhys(geom()) ? engineOpt.rays : undefined });
      if (my !== seq) return;
      A = r;
      if (!(r.problems || []).length) liveFollow();
    } catch (e) { if (my === seq) A = { problems: [e.message], warnings: [] }; }
    busy = false; drawSummary(); drawCharts(); drawPlan(); drawSection(); drawStatus(); cb.update();
    if (isPhys(geom())) { draw3d(); drawRight(); }
  }

  // ------------------------------------------------------------------ left: what to start from
  function drawLeft() {
    if (!cat) { left.replaceChildren(h('div', { class: 'sub' }, 'Loading…')); return; }
    const item = (s) => h('button', { class: `rd-item${P && (openedAs === s.name) ? ' on' : ''}`, title: s.character, onclick: () => begin({ from: s.name }) },
      h('b', {}, s.name, s.name === cat.score_space ? h('span', { class: 'rd-star', title: 'The space this score uses' }, ' ★') : ''),
      h('span', { class: 'sub' }, [s.rt60 != null && `${s.rt60} s`, s.geometry ? (s.physical ? `${s.shape} · physical` : 'box') : s.ir ? 'measured IR' : 'taps only', s.scenes && `${s.scenes} scenes`].filter(Boolean).join(' · ')));
    const mine = cat.spaces.filter((s) => s.origin === 'project'), shipped = cat.spaces.filter((s) => s.origin !== 'project');
    const irList = cat.ir_catalog || [];
    const irSearch = h('input', { placeholder: 'Filter 134 measured IRs…', style: 'width:100%;margin:4px 0;' });
    const irBox = h('div', {});
    const renderIrs = () => {
      const q = irSearch.value.trim().toLowerCase();
      const hits = (q ? irList.filter((x) => x.file.toLowerCase().includes(q) || (x.category || '').toLowerCase().includes(q)) : irList).slice(0, 40);
      irBox.replaceChildren(...hits.map((ir) => h('button', {
        class: `rd-item${P && P.room && P.room.ir && P.room.ir.file === ir.file ? ' on' : ''}`,
        title: `${ir.file} (${ir.category}, T30 ${ir.t30}s)`,
        onclick: () => {
          if (!P) return;
          P.room = Object.assign({}, P.room || {}, { ir: { file: ir.file, source: "Conner's IR Library (MIT)" }, ...(ir.t30 ? { rt60: ir.t30 } : {}) });
          if (P.reflections) delete P.reflections.geometry;
          drawAll(); changed(true);
        },
      }, h('b', {}, ir.file.split('/').pop().replace(/\.wav$/i, '')),
      h('span', { class: 'sub' }, `${ir.category || ''} · T30 ${ir.t30 ?? '?'} s · ${ir.channels || 2}ch`))));
    };
    irSearch.oninput = renderIrs;
    renderIrs();
    left.replaceChildren(
      h('button', { class: 'primary', onclick: () => begin({ blank: true }) }, '＋ New room (a shoebox)'),
      h('details', { class: 'rr-new' }, h('summary', {}, '＋ New room of any shape (physical engine)'),
        h('div', { class: 'rr-shapes' }, ...Object.entries((cat.physical || {}).shapes || {}).map(([k, v]) => h('button', { class: 'rr-shape', title: v.note, onclick: () => begin({ blank: true, shape: k, physical: true }) }, h('span', {}, v.label))))),
      h('div', { class: 'ds-h' }, "This project's rooms"), ...(mine.length ? mine.map(item) : [h('div', { class: 'sub' }, 'None yet: start from a shipped one.')]),
      h('div', { class: 'ds-h' }, 'Shipped (opened as a copy)'), ...shipped.map(item),
      h('details', { style: 'margin-top:8px;' },
        h('summary', { class: 'ds-h', style: 'cursor:pointer;' }, `Measured IRs (${irList.length})`),
        irSearch, irBox),
      h('div', { class: 'note' }, 'Saved to presets/spaces/<name>.json in this project. A shipped room is never changed: it is copied under a new name.'));
  }

  // ------------------------------------------------------------------ middle: the room drawn, its numbers, the audition
  const summary = h('div', { class: 'rd-sum' });
  const plan = h('canvas', { class: 'rd-plan' }), section = h('canvas', { class: 'rd-sec' });
  const cRt = h('canvas', { class: 'rd-chart' }), cEdc = h('canvas', { class: 'rd-chart' }), cEcho = h('canvas', { class: 'rd-chart' }), cModes = h('canvas', { class: 'rd-chart' });
  const absBox = h('div', { class: 'rd-abs' }), tapsBox = h('div', { class: 'rd-taps' });
  const statusBox = h('div', { class: 'rd-status' });
  const hearInfo = h('span', { class: 'sub' });
  const cv3 = h('canvas', { class: 'rr-3d' }), polarBox = h('div', { class: 'rr-polarbox' });
  const v3 = RR.view3d({ canvas: cv3, onPick: (i) => { selFace = i; draw3d(); drawRight(); },
    get: () => { const g = PG(); return g && { faces: g.faces, coupled: g.coupled, listener: g.listener, source: g.source, taps: Array.isArray(g.taps) ? g.taps : [], dirs: g.late_directions, selected: selFace, bounds: g.bounds }; } });
  function draw3d() {
    if (!cv3.isConnected) return;
    v3.draw();
    const g = PG();
    polarBox.replaceChildren(g ? RR.polarDirections(g.late_directions) : h('div', { class: 'sub' }, '…'));
  }

  function drawAll() { drawLeft(); drawMid(); drawRight(); }

  function drawMid() {
    if (!P) {
      mid.replaceChildren(h('div', { class: 'ds-empty' }, h('b', {}, 'Design a room'),
        h('p', {}, 'Start from one of the rooms on the left or a blank shoebox. Drag its walls, the listener and a source; choose what the floor, ceiling and walls are made of; add an audience or a carpet. The engine works out the decay per band, the modes and the early reflections after every change, and you hear it through the same impulse response the mix uses.'),
        h('p', { class: 'sub' }, 'Nothing is written until you Save.')));
      return;
    }
    const stems = (cb.tracks() || []).map((t) => h('option', { value: `stem:${t.name}` }, `${t.name} (its stem, from the playhead)`));
    const sigSel = h('select', { title: 'What the room is heard with: a test signal, a part of this project, an instrument of the engine played dry, or your own recording' },
      h('optgroup', { label: 'Test signals' }, h('option', { value: 'clap' }, 'A hand clap'), h('option', { value: 'ir' }, 'The impulse response alone')),
      h('optgroup', { label: 'Your own recording' }, h('option', { value: 'upload' }, upload ? `${upload.name} (${upload.buf.duration.toFixed(1)} s)` : 'Load an audio file…')),
      stems.length ? h('optgroup', { label: 'This project' }, ...stems) : '',
      h('optgroup', { label: 'An instrument of the engine, dry' }, ...(instNames || []).map((n) => h('option', { value: `inst:${n}` }, n)),
        instNames ? '' : h('option', { value: 'inst:', disabled: true }, 'loading…')));
    sigSel.value = sig === 'stem' ? `stem:${stemTrack}` : sig === 'instrument' ? `inst:${instName}` : sig;
    if (!instNames) api.design.catalog(cb.pid()).then((c) => {
      instNames = [...new Set([...(c.models || []), ...(c.hybrids || [])].map((x) => x.name))].sort();
      if (P && !el.hidden) drawMid();
    }).catch(() => { instNames = []; });
    const fileIn = h('input', { type: 'file', accept: 'audio/*', style: 'display:none' });
    fileIn.addEventListener('change', async () => {
      const f = fileIn.files && fileIn.files[0]; if (!f) return;
      try {
        const buf = await (await cb.ctx()).decodeAudioData(await f.arrayBuffer());
        upload = { name: f.name, buf }; sig = 'upload'; drawMid(); hear(); if (live) liveOn();
      } catch (e) { cb.toast(`${f.name}: not an audio file the browser can read (${e.message})`, true); }
    });
    sigSel.addEventListener('change', () => {
      const v = sigSel.value;
      if (v.startsWith('stem:')) { sig = 'stem'; stemTrack = v.slice(5); }
      else if (v.startsWith('inst:')) { sig = 'instrument'; instName = v.slice(5); }
      else if (v === 'upload' && !upload) { sigSel.value = sig === 'stem' ? `stem:${stemTrack}` : sig === 'instrument' ? `inst:${instName}` : sig; fileIn.click(); }
      else sig = v;
      if (live && liveFrom === 'file' && sig === 'upload') liveOn();
    });
    const sendIn = h('input', { type: 'range', min: 0, max: 1.5, step: 0.05, value: send, title: 'How much of the room' });
    const sendLbl = h('span', { class: 'sub mono' }, `room ${send.toFixed(2)}`);
    sendIn.addEventListener('input', () => { send = +sendIn.value; sendLbl.textContent = `room ${send.toFixed(2)}`; if (live) live.wet.gain.value = send; });
    const liveSel = h('select', { title: 'What plays live through the room: your microphone, or your loaded file on a loop' },
      h('option', { value: 'mic' }, 'microphone'), h('option', { value: 'file' }, 'my file, looped'));
    liveSel.value = liveFrom;
    liveSel.addEventListener('change', () => { liveFrom = liveSel.value; if (live) liveOn(); });
    const liveBtn = h('button', { class: live ? 'on' : '', title: 'Live: the sound goes through the engine\'s impulse response of this room as you play it, and every change to the room is heard within a moment. Use headphones with a microphone.',
      onclick: () => (live ? liveOff() : liveOn()) }, live ? '● Live (stop)' : '● Live');
    const hearBar = h('div', { class: 'rd-hear' }, h('b', {}, 'Hear'), sigSel, fileIn,
      upload ? h('button', { title: 'Load another audio file', onclick: () => fileIn.click() }, '⇧ File') : '', sendIn, sendLbl,
      h('button', { class: 'primary', title: 'Render through this room (Space)', onclick: () => hear() }, '▶ This room'),
      h('button', { title: 'The same sound through the room as it was opened or last saved', disabled: !saved || undefined, onclick: () => hear(true) }, '▶ Saved (B)'),
      h('button', { onclick: stop }, '■'),
      h('button', { title: 'Save the last thing you heard through the room (the engine\'s render) as a 24-bit WAV', onclick: () => { if (lastHeard) downloadWav(lastHeard, `${(P && P.name) || 'room'}_${sig}`); else cb.toast('Press Hear first, then Export WAV saves what you heard.', true); } }, '⇩ Export WAV'), liveBtn, liveSel, hearInfo);
    const legend = h('div', { class: 'rd-legend' }, ...Object.entries(MAT_COLOR).filter(([k]) => k !== 'open').map(([k, c]) => h('span', {}, h('i', { style: `background:${c}` }), k)));
    const scenesList = P.scenes || [];
    const sceneBar = h('div', { class: 'rd-hear' },
      h('b', {}, 'Scene'),
      h('button', { class: `ds-x${focusScene == null ? ' on' : ''}`, onclick: () => { focusScene = null; drawAll(); analyze(); } }, 'Base room'),
      ...scenesList.map((sc, idx) => h('button', {
        class: `ds-x${focusScene === idx ? ' on' : ''}`,
        onclick: () => { focusScene = idx; drawAll(); analyze(); },
      }, `${idx + 1}: ${(sc.anchor && sc.anchor.section) || sc.label || `scene ${idx + 1}`}`)),
      h('button', { class: 'ds-x', title: 'Add a dynamic room scene for a section', onclick: () => {
        if (!P.scenes) P.scenes = [];
        P.scenes.push({ anchor: { section: `scene_${P.scenes.length + 1}` }, transition_s: 2.0, space_overrides: {} });
        focusScene = P.scenes.length - 1;
        ownScene(focusScene);                     // a new scene starts as a copy of the room before it, ready to change
        changed(true);
      } }, '+ Add scene'));
    const phys = isPhys(geom());
    const views = phys
      ? h('div', { class: 'rr-views' },
        h('div', { class: 'rd-vw rr-3dw' }, h('div', { class: 'rd-vt' }, 'The room in 3-D', h('span', { class: 'sub' }, ' drag to orbit · wheel to zoom · double-click to reset · click a face to give it its own material'),
          h('span', { class: 'rr-views-btn' }, ...[['3/4', -0.65, 0.55], ['plan', 0, 1.5], ['front', 0, 0], ['side', -1.5708, 0]].map(([t, y, p]) => h('button', { class: 'ds-x', onclick: () => v3 && v3.view(y, p) }, t)))), cv3),
        h('div', { class: 'rd-vw rr-side' }, h('div', { class: 'rd-vt' }, 'Where the late field comes from', h('span', { class: 'sub' }, ' traced, seen from above')), polarBox,
          h('div', { class: 'rr-scale' }, h('span', { class: 'sub' }, 'faces: α at 1 kHz'), h('i', { class: 'rr-grad' }), h('span', { class: 'sub' }, '0 → 1'))))
      : h('div', { class: 'rd-views' },
        h('div', { class: 'rd-vw' }, h('div', { class: 'rd-vt' }, 'Plan (from above)', h('span', { class: 'sub' }, ' drag the listener ◉, the source ●, the right and front walls')), plan),
        h('div', { class: 'rd-vw' }, h('div', { class: 'rd-vt' }, 'Section (from the side)', h('span', { class: 'sub' }, ' drag heights and the ceiling')), section));
    mid.replaceChildren(
      note ? h('div', { class: 'ds-note' }, note) : '', sceneBar, summary, statusBox, views,
      phys ? '' : legend, hearBar,
      h('div', { class: 'rd-charts' },
        h('div', { class: 'rd-cw' }, h('div', { class: 'rd-vt' }, 'Decay per band', h('span', { class: 'sub' }, phys ? ' traced (bars) · Eyring (ticks) · declared (line) · measured from the IR (dots)' : ' Eyring (bars) · declared (line) · measured from the IR (dots)')), cRt),
        h('div', { class: 'rd-cw' }, h('div', { class: 'rd-vt' }, phys ? 'Energy decay per band (traced)' : 'Energy decay of the IR', h('span', { class: 'sub' }, phys ? ' white: the IR the mix builds · dashed: the declared rt60' : ' dashed: the declared rt60')), cEdc),
        h('div', { class: 'rd-cw' }, h('div', { class: 'rd-vt' }, 'Early response (200 ms)', h('span', { class: 'sub' }, ' IR envelope · image sources below')), cEcho),
        phys ? '' : h('div', { class: 'rd-cw' }, h('div', { class: 'rd-vt' }, 'Room modes', h('span', { class: 'sub' }, ' below the Schroeder frequency')), cModes)),
      h('div', { class: 'rd-tables' }, h('div', {}, h('div', { class: 'rd-vt' }, phys ? 'Faces (absorption α per octave)' : 'Absorption (sabins, m²)'), absBox), h('div', {}, h('div', { class: 'rd-vt' }, 'Early reflections at this source'), tapsBox)));
    bindDrag(plan, 'plan'); bindDrag(section, 'section');
    requestAnimationFrame(() => { drawSummary(); drawStatus(); drawPlan(); drawSection(); drawCharts(); draw3d(); });
  }

  function drawSummary() {
    if (!P) return;
    const g = A && A.geometry, ir = A && A.ir, chip = (k, v, t, cls) => h('span', { class: `rd-chip ${cls || ''}`, title: t }, h('i', {}, k), h('b', {}, v));
    const decl = (P.room || {}).rt60, ag = g && g.agreement;
    summary.replaceChildren(
      busy ? h('span', { class: 'rd-chip busy' }, 'working out…') : '',
      chip('declared rt60', `${f1(decl, 2)} s`, 'room.rt60: the decay the stereo bus\'s tail is built from'),
      g && g.engine === 'physical' ? chip('traced (500–1k)', `${f1(g.traced_mid, 2)} s`, 'Ray-traced T30 of this room with its coupled / surreal layers: what the render builds', ag && Math.abs(ag - 1) > 0.3 ? 'bad' : ag && Math.abs(ag - 1) > 0.15 ? 'warn' : 'ok') : '',
      g ? chip('Eyring (500–1k)', `${f1(g.eyring_mid, 2)} s`, g.engine === 'physical' ? 'Eyring on the same faces: a diffuse-field estimate, for comparison (a non-diffuse room departs from it)' : 'Eyring over the box, the materials, the absorbers and the air', g.engine === 'physical' ? '' : ag && Math.abs(ag - 1) > 0.3 ? 'bad' : ag && Math.abs(ag - 1) > 0.15 ? 'warn' : 'ok') : chip('geometry', 'none', 'No box: four fixed taps and a noise tail'),
      g && g.engine === 'physical' ? chip('shape', `${((cat.physical || {}).shapes || {})[g.shape] ? cat.physical.shapes[g.shape].label : g.shape}`, `${g.faces.length} faces${g.coupled.length ? `, ${g.coupled.length + 1} volumes` : ''}`) : '',
      ir ? chip('T20 of the IR', `${f1(ir.t20, 2)} s`, 'Measured back from the impulse response the mix bus builds of this preset') : '',
      g ? chip('volume', `${f1(g.volume_m3, 0)} m³`, '') : '', g ? chip('surface', `${f1(g.surface_m2, 0)} m²`, 'walls + absorbers') : '',
      g ? chip('Schroeder', `${f1(g.schroeder_hz, 0)} Hz`, 'Below it the room is a set of modes, above it a diffuse field') : '',
      g ? chip('critical distance', `${f1(g.critical_m, 2)} m`, 'Where direct and reverberant sound are equal: a part further away is heard through the room') : '',
      g ? chip('mixing time', `${f1(g.mixing_ms, 0)} ms`, 'When the reflections have become a diffuse field (Lindau et al. 2012): where an "auto" tail starts') : '',
      g && g.scattered_share != null ? chip('scattered', `${Math.round(g.scattered_share * 100)} %`, 'Share of the early energy that leaves diffuse (ISO 17497-1) and feeds the late field') : '');
  }

  function drawStatus() {
    if (!A) { statusBox.replaceChildren(); return; }
    statusBox.replaceChildren(
      ...A.problems.map((p) => h('div', { class: 'ds-p' }, '✗ ', p, fixRow(p, () => P, (c) => { P = c; changed(true); }))),
      ...A.warnings.map((w) => h('div', { class: 'ds-r' }, '⚠ ', w, /declares .* but Eyring/.test(w) && (A.geometry || {}).eyring_mid
        ? h('button', { class: 'ds-x', title: 'Write the room\'s own decay into room.rt60', onclick: () => { (P.room || (P.room = {})).rt60 = +(PG() ? A.geometry.traced_mid : A.geometry.eyring_mid).toFixed(2); changed(true); } }, PG() ? 'Use the traced value' : 'Use the Eyring value') : '')),
      focusScene == null && PG() && A.geometry.agreement && Math.abs(A.geometry.agreement - 1) > 0.15 && !A.warnings.some((w) => /declares .* but Eyring/.test(w)) ? h('div', { class: 'ds-r' }, `⚠ room.rt60 (${(P.room || {}).rt60} s) is not the traced ${A.geometry.traced_mid} s of this room`,
        h('button', { class: 'ds-x', onclick: () => { (P.room || (P.room = {})).rt60 = +A.geometry.traced_mid.toFixed(2); changed(true); } }, 'Use the traced value')) : '',
      !A.problems.length && !A.warnings.length ? h('div', { class: 'ds-ok' }, '✓ One room: the declared decay agrees with its own box') : '');
  }

  // ---- the box to scale
  function fit(cv, wM, hM, pad) {
    const r = cv.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    cv.width = Math.max(10, r.width * dpr); cv.height = Math.max(10, r.height * dpr);
    const g = cv.getContext('2d'); g.setTransform(dpr, 0, 0, dpr, 0, 0);
    const s = Math.max(0.1, Math.min((r.width - 2 * pad) / wM, (r.height - 2 * pad) / hM));
    const ox = (r.width - wM * s) / 2, oy = (r.height - hM * s) / 2;
    return { g, s, ox, oy, W: r.width, H: r.height };
  }
  const srcPos = (G) => {
    const lis = G.listener || {}, lx = lis.x ?? G.width_m / 2, ly = lis.y ?? 0.3 * G.depth_m, lz = lis.z ?? 1.5;
    const az = src.azimuth * Math.PI / 180, el = src.elevation * Math.PI / 180, d = Math.max(0.2, src.distance);
    const cl = (v, hi) => Math.max(0.05, Math.min(hi - 0.05, v));
    return { lx, ly, lz, sx: cl(lx + d * Math.cos(el) * Math.sin(az), G.width_m), sy: cl(ly + d * Math.cos(el) * Math.cos(az), G.depth_m), sz: cl(lz + d * Math.sin(el), G.height_m) };
  };

  let planT = null, secT = null;
  function drawPlan() {
    const G = geom();
    if (!G || !plan.isConnected) { if (plan.isConnected) noBox(plan); return; }
    const W = G.width_m, D = G.depth_m, t = fit(plan, W * 1.6, D * 1.6, 14), { g, s } = t;
    const X = (x) => t.ox + (x + 0.3 * W) * s, Y = (y) => t.oy + (D * 1.3 - y) * s;
    planT = { X, Y, s, W, D };
    g.clearRect(0, 0, t.W, t.H);
    const m = G.materials || {}, p = srcPos(G);
    // first-order images, faint, outside the walls (the mirror sources the early reflections come from)
    g.fillStyle = 'rgba(255,138,91,.25)';
    for (const [ix, iy] of [[-p.sx, p.sy], [2 * W - p.sx, p.sy], [p.sx, -p.sy], [p.sx, 2 * D - p.sy]]) { g.beginPath(); g.arc(X(ix), Y(iy), 3, 0, 7); g.fill(); }
    g.fillStyle = hexA(matColor(m.floor || 'wood'), 0.18); g.fillRect(X(0), Y(D), W * s, D * s);
    const wall = matColor(m.walls || 'plaster');
    g.lineWidth = 5; g.strokeStyle = wall; if (String(m.walls) === 'open') g.setLineDash([4, 4]);
    g.strokeRect(X(0), Y(D), W * s, D * s); g.setLineDash([]);
    // absorbers as a patch on the floor (area to scale, placed at the far side)
    let ay = D;
    for (const a of G.absorbers || []) {
      const area = Math.max(0, +a.area_m2 || 0), dd = Math.min(D * 0.9, area / W);
      g.fillStyle = hexA(matColor(a.surface), 0.45); g.fillRect(X(0) + 3, Y(ay), W * s - 6, dd * s); ay -= dd;
      g.fillStyle = '#fff'; g.font = '10px system-ui'; g.fillText(`${a.surface} ${area} m²`, X(0) + 8, Y(ay + dd) + 12);
    }
    // the image-source taps as rays from the listener: angle = their direction, darker = quieter
    for (const tp of (A && A.geometry && A.geometry.taps) || []) {
      const a = tp.azimuth * Math.PI / 180, len = Math.min(tp.distance_m, Math.max(W, D)) * s * 0.5;
      g.strokeStyle = `rgba(122,162,255,${Math.max(0.12, Math.min(0.9, 1 + tp.level_db / 30))})`; g.lineWidth = 1.5;
      g.beginPath(); g.moveTo(X(p.lx), Y(p.ly)); g.lineTo(X(p.lx) + Math.sin(a) * len, Y(p.ly) - Math.cos(a) * len); g.stroke();
    }
    // the critical distance around the listener
    if (A && A.geometry) { g.strokeStyle = 'rgba(62,224,161,.5)'; g.setLineDash([3, 4]); g.lineWidth = 1; g.beginPath(); g.arc(X(p.lx), Y(p.ly), A.geometry.critical_m * s, 0, 7); g.stroke(); g.setLineDash([]); }
    g.strokeStyle = 'rgba(255,255,255,.35)'; g.beginPath(); g.moveTo(X(p.lx), Y(p.ly)); g.lineTo(X(p.sx), Y(p.sy)); g.stroke();
    dot(g, X(p.sx), Y(p.sy), 7, '#ff8a5b'); head(g, X(p.lx), Y(p.ly));
    g.fillStyle = '#969aa4'; g.font = '11px system-ui';
    g.fillText(`front (az 0°) · ${f1(W)} × ${f1(D)} m`, X(0), Y(D) - 8);
    g.fillText(`walls: ${m.walls || 'plaster'} · floor: ${m.floor || 'wood'}`, X(0), Y(0) + 16);
    handle(g, X(W), Y(D / 2)); handle(g, X(W / 2), Y(D));
  }
  function drawSection() {
    const G = geom();
    if (!G || !section.isConnected) { if (section.isConnected) noBox(section); return; }
    const D = G.depth_m, Hh = G.height_m, t = fit(section, D * 1.15, Hh * 1.5, 14), { g, s } = t;
    const X = (y) => t.ox + (y + 0.075 * D) * s, Y = (z) => t.oy + (Hh * 1.25 - z) * s;
    secT = { X, Y, s, D, H: Hh };
    g.clearRect(0, 0, t.W, t.H);
    const m = G.materials || {}, p = srcPos(G);
    g.lineWidth = 6;
    g.strokeStyle = matColor(m.floor || 'wood'); g.beginPath(); g.moveTo(X(0), Y(0)); g.lineTo(X(D), Y(0)); g.stroke();
    g.strokeStyle = matColor(m.ceiling || 'plaster'); if (String(m.ceiling) === 'open') g.setLineDash([4, 4]);
    g.beginPath(); g.moveTo(X(0), Y(Hh)); g.lineTo(X(D), Y(Hh)); g.stroke(); g.setLineDash([]);
    g.strokeStyle = matColor(m.walls || 'plaster'); g.lineWidth = 3;
    g.beginPath(); g.moveTo(X(0), Y(0)); g.lineTo(X(0), Y(Hh)); g.moveTo(X(D), Y(0)); g.lineTo(X(D), Y(Hh)); g.stroke();
    for (const tp of (A && A.geometry && A.geometry.taps) || []) {
      if (Math.abs(Math.abs(tp.azimuth) - 90) < 30) continue;          // side reflections do not show from the side
      const a = tp.elevation * Math.PI / 180, fw = Math.abs(tp.azimuth) < 90 ? 1 : -1, len = Math.min(tp.distance_m, D) * s * 0.4;
      g.strokeStyle = `rgba(122,162,255,${Math.max(0.12, Math.min(0.9, 1 + tp.level_db / 30))})`; g.lineWidth = 1.5;
      g.beginPath(); g.moveTo(X(p.ly), Y(p.lz)); g.lineTo(X(p.ly) + fw * Math.cos(a) * len, Y(p.lz) - Math.sin(a) * len); g.stroke();
    }
    g.strokeStyle = 'rgba(255,255,255,.35)'; g.lineWidth = 1; g.beginPath(); g.moveTo(X(p.ly), Y(p.lz)); g.lineTo(X(p.sy), Y(p.sz)); g.stroke();
    dot(g, X(p.sy), Y(p.sz), 7, '#ff8a5b'); head(g, X(p.ly), Y(p.lz));
    g.fillStyle = '#969aa4'; g.font = '11px system-ui';
    g.fillText(`height ${f1(Hh)} m · ceiling: ${m.ceiling || 'plaster'} · ear at ${f1(p.lz, 2)} m`, X(0), Y(Hh) - 9);
    handle(g, X(D / 2), Y(Hh));
  }
  function noBox(cv) {
    const t = fit(cv, 1, 1, 0), g = t.g; g.clearRect(0, 0, t.W, t.H);
    g.fillStyle = '#969aa4'; g.font = '12px system-ui'; g.textAlign = 'center';
    g.fillText((P.room || {}).ir ? 'A measured room: its IR is the room (no box to draw)' : 'No geometry: give the room a box (right panel)', t.W / 2, t.H / 2); g.textAlign = 'start';
  }
  const dot = (g, x, y, r, c) => { g.fillStyle = c; g.beginPath(); g.arc(x, y, r, 0, 7); g.fill(); g.strokeStyle = '#141518'; g.lineWidth = 2; g.stroke(); };
  const head = (g, x, y) => { dot(g, x, y, 8, '#e4e6ea'); g.fillStyle = '#141518'; g.beginPath(); g.moveTo(x - 4, y - 5); g.lineTo(x + 4, y - 5); g.lineTo(x, y - 12); g.fill(); };
  const handle = (g, x, y) => { g.fillStyle = '#4f8cff'; g.fillRect(x - 5, y - 5, 10, 10); };
  const hexA = (c, a) => (c.startsWith('#') && c.length === 7 ? `rgba(${parseInt(c.slice(1, 3), 16)},${parseInt(c.slice(3, 5), 16)},${parseInt(c.slice(5, 7), 16)},${a})` : 'rgba(0,0,0,0)');

  function bindDrag(cv, which) {
    cv.addEventListener('pointerdown', (e) => {
      const G = geom(), T = which === 'plan' ? planT : secT;
      if (!G || !T || (focusScene != null && !sceneOwn.has(focusScene))) return;   // a scene's room is edited once opened
      const r = cv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top, p = srcPos(G);
      const near = (px, py, d = 11) => Math.hypot(px - x, py - y) < d;
      if (which === 'plan') {
        if (near(T.X(p.lx), T.Y(p.ly))) drag = 'lis';
        else if (near(T.X(p.sx), T.Y(p.sy))) drag = 'src';
        else if (near(T.X(T.W), T.Y(T.D / 2), 9)) drag = 'w';
        else if (near(T.X(T.W / 2), T.Y(T.D), 9)) drag = 'd';
        else return;
      } else {
        if (near(T.X(p.ly), T.Y(p.lz))) drag = 'lisz';
        else if (near(T.X(p.sy), T.Y(p.sz))) drag = 'srcz';
        else if (near(T.X(T.D / 2), T.Y(T.H), 9)) drag = 'h';
        else return;
      }
      e.preventDefault(); cv.setPointerCapture(e.pointerId);
      const T0 = { ...T };                                          // the scale stays put while a wall moves
      const move = (ev) => {
        const mx = ev.clientX - r.left, my = ev.clientY - r.top, lis = G.listener || (G.listener = {});
        const rx = (mx - T0.X(0)) / T0.s, ry = which === 'plan' ? (T0.Y(0) - my) / T0.s : (T0.Y(0) - my) / T0.s;
        const q = (v) => Math.round(v * 10) / 10;
        if (drag === 'lis') { lis.x = q(Math.max(0.2, Math.min(G.width_m - 0.2, rx))); lis.y = q(Math.max(0.2, Math.min(G.depth_m - 0.2, ry))); lis.z = lis.z ?? 1.5; }
        else if (drag === 'src') { const dx = rx - p.lx, dy = ry - p.ly; src.azimuth = Math.round(Math.atan2(dx, dy) * 180 / Math.PI); src.distance = q(Math.max(0.3, Math.hypot(dx, dy) / Math.cos(src.elevation * Math.PI / 180))); }
        else if (drag === 'w') { G.width_m = q(Math.max(1, rx)); if (lis.x != null) lis.x = Math.min(lis.x, G.width_m - 0.2); }
        else if (drag === 'd') { G.depth_m = q(Math.max(1, ry)); if (lis.y != null) lis.y = Math.min(lis.y, G.depth_m - 0.2); }
        else if (drag === 'h') { G.height_m = q(Math.max(1.8, ry)); if (lis.z != null) lis.z = Math.min(lis.z, G.height_m - 0.1); }
        else if (drag === 'lisz') { lis.y = q(Math.max(0.2, Math.min(G.depth_m - 0.2, rx))); lis.x = lis.x ?? G.width_m / 2; lis.z = q(Math.max(0.2, Math.min(G.height_m - 0.1, ry))); }
        else if (drag === 'srcz') { const dz = ry - p.lz, dh = Math.hypot(p.sx - p.lx, p.sy - p.ly); src.elevation = Math.round(Math.atan2(dz, Math.max(0.1, dh)) * 180 / Math.PI); src.distance = q(Math.hypot(dz, dh)); }
        changed(); syncRight();
      };
      const up = () => { cv.removeEventListener('pointermove', move); cv.removeEventListener('pointerup', up); cv.removeEventListener('pointercancel', up); drag = null; drawAll(); };
      cv.addEventListener('pointermove', move); cv.addEventListener('pointerup', up); cv.addEventListener('pointercancel', up);
    });
  }

  // ---- charts
  function frame(cv) { const t = fit(cv, 1, 1, 0); t.g.clearRect(0, 0, t.W, t.H); return t; }
  function axes(g, L, T, R, B, yTicks, fmtY) {
    g.strokeStyle = '#2e3035'; g.fillStyle = '#969aa4'; g.font = '10px system-ui'; g.lineWidth = 1;
    for (const [v, y] of yTicks) { g.beginPath(); g.moveTo(L, y); g.lineTo(R, y); g.stroke(); g.fillText(fmtY(v), 2, y + 3); }
    g.beginPath(); g.moveTo(L, T); g.lineTo(L, B); g.lineTo(R, B); g.stroke();
  }
  function drawCharts() {
    if (!P || !cRt.isConnected) return;
    const g0 = A && A.geometry, ir = A && A.ir;
    if (g0 && g0.engine === 'physical') { drawPhysCharts(g0, ir); return; }
    { // decay per band
      const t = frame(cRt), { g } = t, L = 34, R = t.W - 6, T = 8, B = t.H - 18;
      const bands = (g0 && g0.bands_hz) || [125, 250, 500, 1000, 2000, 4000, 8000];
      const vals = [...((g0 && g0.eyring) || []), ...((ir && ir.t20_bands.map((b) => b[1]).filter((x) => x != null)) || []), (P.room || {}).rt60 || 0];
      const ymax = Math.max(0.5, ...vals) * 1.15, Y = (v) => B - (v / ymax) * (B - T), bw = (R - L) / bands.length;
      const step = ymax > 6 ? 2 : ymax > 2.5 ? 1 : 0.5;
      axes(g, L, T, R, B, Array.from({ length: Math.floor(ymax / step) + 1 }, (_, i) => [i * step, Y(i * step)]), (v) => `${v}s`);
      bands.forEach((b, i) => {
        const x = L + i * bw;
        if (g0) { g.fillStyle = 'rgba(79,140,255,.75)'; g.fillRect(x + bw * 0.2, Y(g0.eyring[i]), bw * 0.6, B - Y(g0.eyring[i])); }
        g.fillStyle = '#969aa4'; g.fillText(b >= 1000 ? `${b / 1000}k` : String(b), x + bw / 2 - 8, t.H - 5);
        const m = ir && ir.t20_bands[i] && ir.t20_bands[i][1];
        if (m != null) dot(g, x + bw / 2, Y(m), 4, '#3ee0a1');
      });
      const d = (P.room || {}).rt60;
      if (d) { g.strokeStyle = '#ffb84d'; g.lineWidth = 2; g.beginPath(); g.moveTo(L, Y(d)); g.lineTo(R, Y(d)); g.stroke(); }
    }
    { // energy decay curve
      const t = frame(cEdc), { g } = t, L = 34, R = t.W - 6, T = 6, B = t.H - 16;
      const pts = (ir && ir.edc) || [], tmax = Math.max(0.3, pts.length ? pts[pts.length - 1][0] : 1);
      const X = (s) => L + s / tmax * (R - L), Y = (d) => T + (-d / 70) * (B - T);
      axes(g, L, T, R, B, [0, -20, -40, -60].map((d) => [d, Y(d)]), (v) => `${v}`);
      g.fillStyle = '#969aa4'; g.fillText(`${tmax.toFixed(1)} s`, R - 26, t.H - 3);
      g.strokeStyle = '#3ee0a1'; g.lineWidth = 2; g.beginPath(); pts.forEach(([s, d], i) => (i ? g.lineTo(X(s), Y(Math.max(-70, d))) : g.moveTo(X(s), Y(d)))); g.stroke();
      const d = (P.room || {}).rt60;
      if (d) { g.strokeStyle = '#ffb84d'; g.setLineDash([4, 4]); g.lineWidth = 1.5; const on = ir ? ir.onset_ms / 1000 : 0; g.beginPath(); g.moveTo(X(on), Y(0)); g.lineTo(X(Math.min(tmax, on + d * 70 / 60)), Y(Math.max(-70, -60 * Math.min(tmax - on, d * 70 / 60) / d))); g.stroke(); g.setLineDash([]); }
    }
    { // early echogram + image taps
      const t = frame(cEcho), { g } = t, L = 34, R = t.W - 6, T = 6, mid2 = t.H * 0.62, B = t.H - 14;
      const env = (ir && ir.early_db) || [], n = Math.max(1, env.length), X = (ms) => L + ms / 200 * (R - L);
      const pk = Math.max(-120, ...env);
      axes(g, L, T, R, mid2, [[0, T], [-40, mid2]], (v) => `${v}`);
      g.fillStyle = 'rgba(62,224,161,.8)';
      env.forEach((d, i) => { const y = T + Math.min(1, (pk - d) / 40) * (mid2 - T); g.fillRect(X(i), y, Math.max(1, (R - L) / n), mid2 - y); });
      const on = ir ? ir.onset_ms : 0;
      for (const tp of (g0 && g0.taps) || []) {
        const x = X(on + tp.delay_ms), y = mid2 + 4 + Math.min(1, -tp.level_db / 30) * (B - mid2 - 6);
        g.strokeStyle = '#7aa2ff'; g.lineWidth = 2; g.beginPath(); g.moveTo(x, B); g.lineTo(x, y); g.stroke();
      }
      if (g0) { g.strokeStyle = '#ffb84d'; g.setLineDash([3, 3]); g.beginPath(); g.moveTo(X(g0.mixing_ms), T); g.lineTo(X(g0.mixing_ms), B); g.stroke(); g.setLineDash([]); g.fillStyle = '#ffb84d'; g.fillText('mixing time', X(g0.mixing_ms) + 3, T + 10); }
      g.fillStyle = '#969aa4'; [0, 50, 100, 150, 200].forEach((ms) => g.fillText(`${ms}`, X(ms) - 6, t.H - 2));
    }
    { // modes
      const t = frame(cModes), { g } = t, L = 10, R = t.W - 6, T = 8, B = t.H - 16;
      const ms = (g0 && g0.modes) || [], fmax = Math.max(40, Math.min(400, Math.max((g0 ? g0.schroeder_hz : 100) * 1.25, ...ms.map((m) => m.f + 5))));
      const X = (f) => L + f / fmax * (R - L);
      g.strokeStyle = '#2e3035'; g.beginPath(); g.moveTo(L, B); g.lineTo(R, B); g.stroke();
      for (const m of ms) { g.strokeStyle = MODE_COLOR[m.type]; g.lineWidth = m.type === 'axial' ? 2.5 : 1.5; const hh = m.type === 'axial' ? 1 : m.type === 'tangential' ? 0.7 : 0.45; g.beginPath(); g.moveTo(X(m.f), B); g.lineTo(X(m.f), B - hh * (B - T)); g.stroke(); }
      if (g0) { g.strokeStyle = '#ffb84d'; g.setLineDash([4, 4]); g.beginPath(); g.moveTo(X(g0.schroeder_hz), T); g.lineTo(X(g0.schroeder_hz), B); g.stroke(); g.setLineDash([]); }
      g.fillStyle = '#969aa4'; g.font = '10px system-ui';
      const step = fmax > 200 ? 50 : fmax > 80 ? 20 : 10; for (let f = 0; f <= fmax; f += step) g.fillText(`${f}`, X(f) - 6, t.H - 3);
      g.fillText(`${ms.filter((m) => m.type === 'axial').length} axial · ${ms.filter((m) => m.type === 'tangential').length} tangential · ${ms.filter((m) => m.type === 'oblique').length} oblique`, L + 4, T + 8);
    }
    // absorption table and taps list
    if (g0) {
      const bands = g0.bands_hz, tot = bands.map((_, i) => g0.absorption.reduce((s, a) => s + a.sabins[i], 0));
      absBox.replaceChildren(h('table', { class: 'rd-tbl' },
        h('tr', {}, h('th', {}, 'surface'), h('th', {}, 'm²'), ...bands.map((b) => h('th', {}, b >= 1000 ? `${b / 1000}k` : b))),
        ...g0.absorption.map((a) => h('tr', {}, h('td', {}, h('i', { class: 'sw', style: `background:${matColor(a.material)}` }), `${a.surface}: ${a.material}`), h('td', {}, a.area_m2), ...a.sabins.map((v) => h('td', {}, v)))),
        h('tr', { class: 'tot' }, h('td', {}, 'total'), h('td', {}, f1(g0.surface_m2, 0)), ...tot.map((v) => h('td', {}, f1(v, 0)))),
        h('tr', {}, h('td', {}, 'mean α'), h('td', {}, ''), ...tot.map((v) => h('td', {}, (v / g0.surface_m2).toFixed(2))))));
      tapsBox.replaceChildren(h('table', { class: 'rd-tbl' },
        h('tr', {}, h('th', {}, 'after direct'), h('th', {}, 'from'), h('th', {}, 'level'), h('th', {}, 'scattered'), h('th', {}, 'image')),
        ...g0.taps.map((tp) => h('tr', {}, h('td', {}, `${tp.delay_ms} ms`), h('td', {}, `${tp.azimuth}° / ${tp.elevation}°`), h('td', {}, `${tp.level_db} dB`), h('td', {}, `${Math.round(tp.scatter * 100)} %`), h('td', { class: 'sub' }, tp.image.join(', '))))),
        h('div', { class: 'note' }, `Source at ${src.azimuth}°, ${src.elevation}° elevation, ${src.distance} m. Late field: ${g0.late ? `${f1(g0.late.rt60_s, 2)} s from ${f1(g0.late.pre_delay_ms, 0)} ms, ${g0.late.level_db != null ? `${g0.late.level_db} dB` : 'level as set'}${g0.late.auto.length ? ` (auto: ${g0.late.auto.join(', ')})` : ''}` : 'none (the shared return only)'}. Reverb return high-pass ${g0.return_hp_hz} Hz.`));
    } else { absBox.replaceChildren(h('div', { class: 'sub' }, P && !geom() ? 'No box, no surfaces.' : '…')); tapsBox.replaceChildren(); }
  }

  const BAND_COL = ['#6b5bff', '#7a7dff', '#5ad7ff', '#3ee0a1', '#9be35a', '#ffcf7a', '#ff9f5a', '#ff7ab8', '#c08bff'];
  const kHz = (b) => (b >= 1000 ? `${b / 1000}k` : String(b));
  function drawPhysCharts(g0, ir) {
    const decl = (P.room || {}).rt60;
    { // traced decay per band, Eyring ticks, IR T20 dots, the declared line
      const t = frame(cRt), { g } = t, L = 34, R = t.W - 6, T = 8, B = t.H - 18, bands = g0.bands_hz;
      const vals = [...g0.traced, ...g0.eyring, decl || 0, ...((ir && ir.t20_bands.map((b) => b[1]).filter((x) => x != null)) || [])].filter((x) => x != null && isFinite(x));
      const ymax = Math.max(0.5, ...vals) * 1.15, Y = (v) => B - (Math.min(v, ymax) / ymax) * (B - T), bw = (R - L) / bands.length;
      const step = ymax > 12 ? 4 : ymax > 6 ? 2 : ymax > 2.5 ? 1 : 0.5;
      axes(g, L, T, R, B, Array.from({ length: Math.floor(ymax / step) + 1 }, (_, i) => [i * step, Y(i * step)]), (v) => `${v}s`);
      bands.forEach((b, i) => {
        const x = L + i * bw;
        if (g0.traced[i] != null) { g.fillStyle = BAND_COL[i % BAND_COL.length]; g.globalAlpha = 0.8; g.fillRect(x + bw * 0.2, Y(g0.traced[i]), bw * 0.6, B - Y(g0.traced[i])); g.globalAlpha = 1; }
        if (g0.eyring[i] != null) { g.strokeStyle = '#e4e6ea'; g.lineWidth = 2; g.beginPath(); g.moveTo(x + bw * 0.12, Y(g0.eyring[i])); g.lineTo(x + bw * 0.88, Y(g0.eyring[i])); g.stroke(); }
        g.fillStyle = '#969aa4'; g.font = '10px system-ui'; g.fillText(kHz(b), x + bw / 2 - 7, t.H - 5);
        const m = ir && (ir.t20_bands.find((q) => q[0] === b) || [])[1];
        if (m != null) dot(g, x + bw / 2, Y(m), 4, '#3ee0a1');
      });
      if (decl) { g.strokeStyle = '#ffb84d'; g.lineWidth = 2; g.beginPath(); g.moveTo(L, Y(decl)); g.lineTo(R, Y(decl)); g.stroke(); }
    }
    { // EDC per band (traced), the IR's broadband EDC in white
      const t = frame(cEdc), { g } = t, L = 34, R = t.W - 6, T = 6, B = t.H - 16;
      const dt = g0.edc.step_s, curves = g0.edc.bands;
      const irPts = (ir && ir.edc) || [];
      const tmax = Math.max(0.3, ...curves.map((c) => c.length * dt), irPts.length ? irPts[irPts.length - 1][0] : 0);
      const X = (s2) => L + s2 / tmax * (R - L), Y = (d) => T + (Math.min(70, -d) / 70) * (B - T);
      axes(g, L, T, R, B, [0, -20, -40, -60].map((d) => [d, Y(d)]), (v) => `${v}`);
      g.fillStyle = '#969aa4'; g.fillText(`${tmax.toFixed(1)} s`, R - 26, t.H - 3);
      curves.forEach((c, b) => {
        g.strokeStyle = BAND_COL[b % BAND_COL.length]; g.lineWidth = 1.4; g.beginPath();
        c.forEach((d, i) => { if (d == null) return; const x = X(i * dt), y = Y(Math.max(-70, d)); i ? g.lineTo(x, y) : g.moveTo(x, y); }); g.stroke();
      });
      if (irPts.length) { g.strokeStyle = 'rgba(255,255,255,.85)'; g.lineWidth = 2; g.beginPath(); irPts.forEach(([s2, d], i) => (i ? g.lineTo(X(s2), Y(Math.max(-70, d))) : g.moveTo(X(s2), Y(d)))); g.stroke(); }
      if (decl) { g.strokeStyle = '#ffb84d'; g.setLineDash([4, 4]); g.lineWidth = 1.5; g.beginPath(); g.moveTo(X(0), Y(0)); const te = Math.min(tmax, decl * 70 / 60); g.lineTo(X(te), Y(-60 * te / decl)); g.stroke(); g.setLineDash([]); }
      g.font = '10px system-ui'; g0.bands_hz.forEach((b, i) => { g.fillStyle = BAND_COL[i % BAND_COL.length]; g.fillText(kHz(b), R - 30, T + 10 + i * 11); });
    }
    { // early echogram + image taps (as for the box)
      const t = frame(cEcho), { g } = t, L = 34, R = t.W - 6, T = 6, mid2 = t.H * 0.62, B = t.H - 14;
      const env = (ir && ir.early_db) || [], n = Math.max(1, env.length), X = (ms) => L + ms / 200 * (R - L), pk = Math.max(-120, ...env);
      axes(g, L, T, R, mid2, [[0, T], [-40, mid2]], (v) => `${v}`);
      g.fillStyle = 'rgba(62,224,161,.8)';
      env.forEach((d, i) => { const y = T + Math.min(1, (pk - d) / 40) * (mid2 - T); g.fillRect(X(i), y, Math.max(1, (R - L) / n), mid2 - y); });
      const on = ir ? ir.onset_ms : 0;
      for (const tp of Array.isArray(g0.taps) ? g0.taps : []) { const x = X(on + tp.delay_ms), y = mid2 + 4 + Math.min(1, -tp.level_db / 30) * (B - mid2 - 6); g.strokeStyle = '#7aa2ff'; g.lineWidth = 2; g.beginPath(); g.moveTo(x, B); g.lineTo(x, y); g.stroke(); }
      g.strokeStyle = '#ffb84d'; g.setLineDash([3, 3]); g.beginPath(); g.moveTo(X(g0.mixing_ms), T); g.lineTo(X(g0.mixing_ms), B); g.stroke(); g.setLineDash([]); g.fillStyle = '#ffb84d'; g.fillText('mixing time', X(g0.mixing_ms) + 3, T + 10);
      g.fillStyle = '#969aa4'; [0, 50, 100, 150, 200].forEach((ms) => g.fillText(`${ms}`, X(ms) - 6, t.H - 2));
    }
    const nm = (m) => (typeof m === 'string' ? m : m.name || (m.base ? `${m.base}*` : `custom ${m.kind}`));
    absBox.replaceChildren(h('table', { class: 'rd-tbl rr-ftbl' },
      h('tr', {}, h('th', {}, 'face'), h('th', {}, 'm²'), ...g0.bands_hz.map((b) => h('th', {}, kHz(b))), h('th', {}, 'scat.')),
      ...g0.faces.map((f) => h('tr', { class: selFace === f.i ? 'on' : '', onclick: () => { selFace = f.i; draw3d(); drawRight(); drawCharts(); } },
        h('td', {}, h('i', { class: 'sw', style: `background:${RR.alphaColor(f.alpha[4])}` }), `${f.i} ${f.label}: ${nm(f.material)}`), h('td', {}, f.area_m2),
        ...f.alpha.map((v) => h('td', { style: `color:${RR.alphaColor(v)}` }, v.toFixed(2))), h('td', {}, f.scattering.toFixed(2))))));
    const taps = Array.isArray(g0.taps) ? g0.taps : [];
    tapsBox.replaceChildren(h('table', { class: 'rd-tbl' },
      h('tr', {}, h('th', {}, 'after direct'), h('th', {}, 'from'), h('th', {}, 'level'), h('th', {}, 'scattered'), h('th', {}, 'faces')),
      ...taps.map((tp) => h('tr', {}, h('td', {}, `${tp.delay_ms} ms`), h('td', {}, `${tp.azimuth}° / ${tp.elevation}°`), h('td', {}, `${tp.level_db} dB`), h('td', {}, `${Math.round(tp.scatter * 100)} %`), h('td', { class: 'sub' }, tp.image.join(', '))))),
      h('div', { class: 'note' }, `Source at ${src.azimuth}°, ${src.elevation}° elevation, ${src.distance} m. Image sources of the convex room with angle-dependent reflection (room_engine.ism).${g0.taps && g0.taps.error ? ` ${g0.taps.error}` : ''}`));
  }

  // ------------------------------------------------------------------ right: every value of the preset
  function syncRight() { clearTimeout(syncRight.t); syncRight.t = setTimeout(drawRight, 120); }
  function drawRight() {
    if (!P) { right.replaceChildren(); return; }
    const inScene = focusScene != null && P.scenes && P.scenes[focusScene];
    const sceneLocked = inScene && !sceneOwn.has(focusScene) && geom();
    const G = sceneLocked ? null : geom(), room = P.room || (P.room = {});
    // a space with no reflections block gets one only when something is put in it (a box, a late field)
    const refl = P.reflections || new Proxy({}, { set: (o, k, v) => { P.reflections = o; o[k] = v; return true; } });
    const ch = () => changed(), chR = () => changed(true);
    const setMat = cat.materials[(G && G.material_set) || 'room_materials'] || Object.values(cat.materials)[0];
    const matNames = Object.keys((setMat && setMat.surfaces) || {});
    const matPick = (surf, dflt) => sel(surf, () => (G.materials || {})[surf] || dflt, (v) => { (G.materials || (G.materials = {}))[surf] = v; chR(); }, matNames,
      { after: absorbSpark((setMat.surfaces || {})[(G.materials || {})[surf] || dflt]), title: `What the ${surf} is made of (absorption per octave, ${setMat.bands_hz.join(', ')} Hz)` });
    const late = refl.late;
    const phys = isPhys(G);
    const scName = inScene ? ((P.scenes[focusScene].anchor || {}).section || P.scenes[focusScene].label || `scene ${focusScene + 1}`) : '';
    const sceneCard = inScene ? card(`Scene ${focusScene + 1}: ${scName}`, sceneLocked ? [
      h('div', { class: 'note' }, `This room file holds more than one room: the base room, then one per scene. Scene ${focusScene + 1} hears the room before it with its own changes on top (${Object.keys((P.scenes[focusScene].space_overrides || {}).geometry || {}).join(', ') || 'no geometry changes yet'}). The views show that room.`),
      h('button', { class: 'primary', onclick: () => { ownScene(focusScene); changed(true); } }, `Edit scene ${focusScene + 1}'s room`),
      h('div', { class: 'note' }, 'Its shape, size, materials, physics and coupled rooms then change for this scene only; the base room stays as it is. The scene crossfades into its room over its transition at the section it is anchored to (on the binaural and ambisonic routes; the stereo bus plays the base room).'),
    ] : [
      h('div', { class: 'note' }, `Editing scene ${focusScene + 1}'s own room (space_overrides.geometry). The base room is unchanged; pick "Base room" above to edit it.`),
      h('button', { class: 'ds-x', title: 'Drop this scene\'s room changes: it hears the room before it again', onclick: () => { delete P.scenes[focusScene].space_overrides.geometry; sceneOwn.delete(focusScene); changed(true); } }, 'Reset to the room before it'),
    ], { badge: sceneLocked ? 'view' : 'editing' }) : '';
    const cards = [
      sceneCard,
      card('Identity', [
        text('Name', () => P.name, (v) => { P.name = v.trim(); cb.update(); }, { placeholder: 'lowercase_name', title: 'presets/spaces/<name>.json; the score names it as its space' }),
        text('Character', () => P.character, (v) => { P.character = v; cb.update(); clearTimeout(timer); timer = setTimeout(analyze, 400); }, { rows: 3, placeholder: 'One sentence on the place (the project gate requires it)' }),
        text('Note', () => P.note, (v) => { P.note = v; cb.update(); }, { rows: 2, placeholder: 'Why these numbers, where they come from' })]),
      ...(phys ? physRack(G, setMat) : []),
      phys ? '' : G ? card('Box', [
        num('Width', () => G.width_m, (v) => { G.width_m = v; ch(); }, { min: 1, max: 120, step: 0.1, unit: 'm', slider: true }),
        num('Depth', () => G.depth_m, (v) => { G.depth_m = v; ch(); }, { min: 1, max: 160, step: 0.1, unit: 'm', slider: true }),
        num('Height', () => G.height_m, (v) => { G.height_m = v; ch(); }, { min: 1.8, max: 60, step: 0.1, unit: 'm', slider: true }),
        Object.keys(cat.materials).length > 1 ? sel('Material set', () => G.material_set || 'room_materials', (v) => { G.material_set = v; chR(); }, Object.keys(cat.materials)) : '',
        matPick('floor', 'wood'), matPick('ceiling', 'plaster'), matPick('walls', 'plaster'),
        h('button', { class: 'primary', title: 'Same box, on the physical engine: built materials, any shape, a ray-traced decay, coupled rooms and surreal physics', onclick: () => { G.engine = 'physical'; chR(); } }, 'Move to the physical engine'),
        h('button', { class: 'ds-x', title: 'Remove the box: the room falls back to four fixed taps and a noise tail', onclick: () => { delete refl.geometry; chR(); } }, 'Remove the box')], { badge: 'geometry' })
        : sceneLocked ? '' : card('Box', [h('div', { class: 'note' }, (P.room || {}).ir ? 'This room is a measured impulse response (room.ir): its decay is the recording.' : 'This space has no geometry: its early sound is four fixed taps and its tail a noise decay from room.rt60.'),
          h('button', { onclick: () => { refl.geometry = { width_m: 10, depth_m: 12, height_m: 4, listener: { x: 5, y: 4, z: 1.2 }, materials: { floor: 'wood', ceiling: 'plaster', walls: 'plaster' }, material_set: 'room_materials', max_order: 2, max_taps: 10, min_level_db: -32, absorbers: [] }; chR(); } }, 'Give it a box')]),
      G && !phys ? card('Absorbers', [
        ...(G.absorbers || []).map((a, i) => h('div', { class: 'rd-abrow' },
          sel('', () => a.surface, (v) => { a.surface = v; chR(); }, matNames),
          num('', () => a.area_m2, (v) => { a.area_m2 = v; ch(); }, { min: 0, max: 20000, step: 1, unit: 'm²' }),
          h('button', { class: 'ds-x', title: 'Remove', onclick: () => { G.absorbers.splice(i, 1); chR(); } }, '×'))),
        h('button', { class: 'ds-x', onclick: () => { (G.absorbers || (G.absorbers = [])).push({ surface: matNames.includes('audience') ? 'audience' : matNames[0], area_m2: Math.round(G.width_m * G.depth_m * 0.5) }); chR(); } }, '+ absorber (an audience, a carpet, a stage)'),
        h('div', { class: 'note' }, 'Absorbing area that is not a wall. Without it a big plaster box rings for ten seconds; a seated audience is most of a hall\'s absorption.')]) : '',
      G && !phys ? card('Listener and source', [
        num('Listener x', () => (G.listener || {}).x ?? G.width_m / 2, (v) => { (G.listener || (G.listener = {})).x = v; ch(); }, { min: 0.1, max: G.width_m - 0.1, step: 0.1, unit: 'm' }),
        num('Listener y', () => (G.listener || {}).y ?? 0.3 * G.depth_m, (v) => { (G.listener || (G.listener = {})).y = v; ch(); }, { min: 0.1, max: G.depth_m - 0.1, step: 0.1, unit: 'm' }),
        num('Ear height', () => (G.listener || {}).z ?? 1.5, (v) => { (G.listener || (G.listener = {})).z = v; ch(); }, { min: 0.1, max: G.height_m - 0.1, step: 0.05, unit: 'm' }),
        h('div', { class: 'note' }, 'The source is only where the analysis listens from (a part keeps its own place in the score); it is not saved.'),
        num('Source azimuth', () => src.azimuth, (v) => { src.azimuth = v; ch(); }, { min: -180, max: 180, step: 1, unit: '°', slider: true }),
        num('Source elevation', () => src.elevation, (v) => { src.elevation = v; ch(); }, { min: -45, max: 80, step: 1, unit: '°' }),
        num('Source distance', () => src.distance, (v) => { src.distance = v; ch(); }, { min: 0.3, max: 80, step: 0.1, unit: 'm' })]) : '',
      card('Declared decay (the stereo bus)', [
        num('rt60', () => room.rt60, (v) => { room.rt60 = v; ch(); }, { min: 0.05, max: 30, step: 0.01, unit: 's', slider: true, title: 'room.rt60: the decay the shared return is built from' }),
        A && A.geometry && focusScene == null ? (PG() ? h('button', { class: 'ds-x', onclick: () => { room.rt60 = +A.geometry.traced_mid.toFixed(2); chR(); } }, `= traced ${A.geometry.traced_mid} s`)
          : h('button', { class: 'ds-x', onclick: () => { room.rt60 = +A.geometry.eyring_mid.toFixed(2); chR(); } }, `= Eyring ${A.geometry.eyring_mid} s`)) : '',
        num('Pre-delay', () => room.pre_delay_ms, (v) => { room.pre_delay_ms = v; ch(); }, { min: 0, max: 200, step: 1, unit: 'ms' }),
        num('HF decay', () => room.hf_decay, (v) => { room.hf_decay = v; ch(); }, { min: 0.05, max: 1.5, step: 0.01, title: 'How much faster the highs die than the lows (1 = the same)' }),
        num('Early level', () => room.early_level, (v) => { room.early_level = v; ch(); }, { min: 0, max: 1.5, step: 0.01 }),
        num('Low band of the return', () => room.reverb_low_db, (v) => { room.reverb_low_db = v; ch(); }, { min: -24, max: 6, step: 0.5, unit: 'dB', optional: true, placeholder: '0' })]),
      G ? card('Late field (the binaural tail)', late ? [
        check('enabled', () => late.enabled !== false, (v) => { late.enabled = v; ch(); }),
        num('rt60', () => late.rt60_s, (v) => { late.rt60_s = v; ch(); }, { auto: true, min: 0.05, max: 30, step: 0.01, unit: 's', autoValue: () => room.rt60 || 1 }),
        num('Pre-delay', () => late.pre_delay_ms, (v) => { late.pre_delay_ms = v; ch(); }, { auto: true, min: 0, max: 300, step: 1, unit: 'ms', autoValue: () => (A && A.geometry ? Math.round(A.geometry.mixing_ms) : 40) }),
        num('Level', () => late.level_db, (v) => { late.level_db = v; ch(); }, { auto: true, min: -60, max: 6, step: 0.5, unit: 'dB', autoValue: () => -18 }),
        num('Offset', () => late.offset_db, (v) => { late.offset_db = v; ch(); }, { min: -24, max: 24, step: 0.5, unit: 'dB', optional: true, placeholder: '0' }),
        num('HF decay', () => late.hf_decay, (v) => { late.hf_decay = v; ch(); }, { min: 0.05, max: 1.5, step: 0.01, optional: true }),
        num('Directions', () => late.count, (v) => { late.count = Math.round(v); ch(); }, { min: 2, max: 32, step: 1, optional: true }),
        num('Spread', () => late.spread_deg, (v) => { late.spread_deg = v; ch(); }, { min: 0, max: 180, step: 1, unit: '°', optional: true }),
        num('Rise', () => late.rise_s, (v) => { late.rise_s = v; ch(); }, { min: 0, max: 0.5, step: 0.005, unit: 's', optional: true }),
        check('modal resynthesis below Schroeder', () => !!late.modal, (v) => { if (v) late.modal = true; else delete late.modal; ch(); }, { title: 'The room\'s own modes instead of noise below its Schroeder frequency (opt-in)' }),
        h('button', { class: 'ds-x', onclick: () => { delete refl.late; chR(); } }, 'Remove the late field')]
        : [h('div', { class: 'note' }, 'No late field: the binaural route has early reflections only.'),
          h('button', { onclick: () => { refl.late = { enabled: true, rt60_s: 'auto', hf_decay: room.hf_decay || 0.6, level_db: 'auto', pre_delay_ms: 'auto', count: 8, spread_deg: 75, rise_s: 0.03, seed: 11, bands_hz: [125, 250, 500, 1000, 2000, 4000, 8000], offset_db: 0 }; chR(); } }, 'Add a late field (auto from the box)')], { closed: !late }) : '',
      G && !phys ? card('Early reflections (image sources)', [
        check('path physics', () => refl.path_physics !== false, (v) => { refl.path_physics = v; ch(); }),
        num('Order', () => G.max_order ?? 2, (v) => { G.max_order = Math.round(v); ch(); }, { min: 0, max: 4, step: 1, title: 'Bounces followed per image (Allen & Berkley)' }),
        num('Taps kept', () => G.max_taps ?? 8, (v) => { G.max_taps = Math.round(v); ch(); }, { min: 1, max: 40, step: 1 }),
        num('Floor', () => G.min_level_db ?? -30, (v) => { G.min_level_db = v; ch(); }, { min: -80, max: 0, step: 1, unit: 'dB', title: 'A reflection quieter than this is dropped' })], { closed: true }) : '',
      card('Distance law', [treeForm(P.distance || (P.distance = {}), { onChange: ch })], { closed: true }),
      card('Binaural', [check('bed through the head', () => !!(P.binaural || {}).bed, (v) => { (P.binaural || (P.binaural = {})).bed = v; ch(); }),
        check('spots through the head', () => !!(P.binaural || {}).spot, (v) => { (P.binaural || (P.binaural = {})).spot = v; ch(); })], { closed: true }),
      card(`Scenes (${(P.scenes || []).length})`, [h('div', { class: 'note' }, 'Dynamic rooms: one space JSON can change per section via space_overrides. Select a scene above to preview and hear its merged acoustics.'),
        ...(focusScene != null && P.scenes && P.scenes[focusScene] ? [h('div', { class: 'ds-h' }, `Scene ${focusScene + 1} (${(P.scenes[focusScene].anchor && P.scenes[focusScene].anchor.section) || 'override'})`,
          h('button', { class: 'ds-x', style: 'margin-left:8px', onclick: () => { P.scenes.splice(focusScene, 1); focusScene = null; sceneOwn.clear(); changed(true); } }, '× Remove')),
        treeForm(P.scenes[focusScene], { onChange: ch, openDepth: 2 })] : []),
        h('div', { class: 'ds-h' }, 'All scenes'), treeForm(P.scenes || (P.scenes = []), { onChange: ch, openDepth: 0 })], { closed: focusScene == null && !(P.scenes && P.scenes.length), badge: focusScene != null ? `scene ${focusScene + 1}` : '' }),
      card('Raw JSON', [rawJson()], { closed: true }),
      card('Save', [check('Use as this score\'s space', () => useInScore, (v) => { useInScore = v; }, { title: 'Write the name into the score\'s "space", so the mix and the render use this room' }),
        h('div', { class: 'note' }, `presets/spaces/${P.name || '<name>'}.json in this project. Any file it replaces is backed up to .ui_backups/.`), h('div', { class: 'row' }, h('button', { title: 'Save this room to your own library (~/.config/music-generator/presets/), read by every project. The score is not changed.', onclick: () => save(false, 'library') }, 'Save to my library'))]),
    ];
    right.replaceChildren(...cards.filter(Boolean));
  }

  // the physical engine's rack: modules from roomrack.js, every change re-analysed (the tracer is cached by geometry)
  function physRack(G, setMat) {
    const S = cat.physical;
    const g = PG();
    const legacy = (setMat && setMat.surfaces) || {};
    const on = { live: () => {}, final: () => changed(), rebuild: () => changed(true) };
    const assign = (target, spec) => {
      const mats = G.materials || (G.materials = {});
      if (target.face != null) (mats.faces || (mats.faces = {}))[target.face] = spec; else mats[target.label] = spec;
      overlay = null; changed(true);
    };
    const curOf = (t) => (t.face != null ? ((G.materials || {}).faces || {})[t.face] ?? (g && g.faces[t.face] || {}).material : (G.materials || {})[t.label]);
    const ov = overlay ? RR.module(overlay.target.face != null ? `Material for face ${overlay.target.face}` : `Material for ${overlay.target.label}`,
      overlay.mode === 'lab'
        ? RR.materialLab(cb.pid(), S, typeof curOf(overlay.target) === 'object' ? curOf(overlay.target) : null, (spec) => assign(overlay.target, spec), () => { overlay = null; drawRight(); })
        : RR.materialBrowser(S, legacy, curOf(overlay.target), (name) => assign(overlay.target, name), () => { overlay.mode = 'lab'; drawRight(); }),
      { cls: 'rr-overlay', right: h('button', { class: 'ds-x', onclick: (e) => { e.preventDefault(); overlay = null; drawRight(); } }, '×') }) : '';
    return [
      ov,
      RR.shapeModule(G, S, on),
      RR.surfaceModule(G, S, g, { selected: overlay ? (overlay.target.face ?? overlay.target.label) : selFace, browse: (t) => { overlay = { target: t, mode: 'browse' }; drawRight(); right.scrollTop = 0; }, rebuild: on.rebuild }),
      RR.absorberModule(G, S, legacy, g, on),
      RR.placeModule(G, g, src, on),
      RR.physicsModule(G, S, on),
      RR.coupledModule(G, S, g, on),
      RR.engineModule(G, S, g, engineOpt, on),
      RR.outdoorModule(cb.pid(), S, outdoorCfg, hearOutdoor),
    ];
  }
  function absorbSpark(coeffs) {
    if (!coeffs) return '';
    const c = h('canvas', { class: 'rd-spark', width: 56, height: 18, title: `absorption ${coeffs.join(', ')}` }), g = c.getContext('2d');
    coeffs.forEach((v, i) => { g.fillStyle = '#4f8cff'; g.fillRect(i * 8, 18 - v * 18, 6, v * 18); });
    return c;
  }
  function rawJson() {
    return jsonBox({ get: () => P, set: (d) => { P = d; changed(true); }, toast: cb.toast, example: () => api.design.example(cb.pid(), 'space'), kind: 'space', pid: cb.pid });
  }


  // ------------------------------------------------------------------ hear
  // the fields of the dry signal: a stem from the playhead, an engine instrument, or the first seconds of the loaded file
  function sigFields() {
    if (sig === 'stem') return { track: stemTrack, start_s: cb.now(), length_s: 6 };
    if (sig === 'instrument') { if (!instName) throw new Error('choose an instrument'); return { instrument: instName }; }
    if (sig === 'upload') {
      if (!upload) throw new Error('load an audio file first');
      const b = upload.buf, n = Math.min(b.length, Math.round(10 * b.sampleRate));     // the audition window (rooms.MAX_AUDITION_S)
      const cut = new AudioBuffer({ length: n, numberOfChannels: Math.min(2, b.numberOfChannels), sampleRate: b.sampleRate });
      for (let c = 0; c < cut.numberOfChannels; c++) cut.copyToChannel(b.getChannelData(c).subarray(0, n), c);
      const bytes = new Uint8Array(wavBytes(cut)); let bin = '';
      for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
      return { audio_b64: btoa(bin) };
    }
    return {};
  }

  // live: a microphone (or the loaded file, looped) through a ConvolverNode holding the engine's own impulse response
  // of this room (rooms.audition ir_only, unscaled); every change re-fetches the IR, so the room is heard as it is edited
  let live = null, liveFrom = 'mic', liveSeq = 0, liveTimer = 0;
  async function liveIr(ctx) {
    const wav = await api.room.audition(cb.pid(), { preset: effectivePreset(), signal: 'ir', ir_only: true });
    return ctx.decodeAudioData(wav);
  }
  async function liveOn() {
    if (!P) return;
    liveOff(); stop(); cb.stopMain();
    const my = ++liveSeq;
    try {
      const ctx = await cb.ctx();
      if (ctx.state === 'suspended') await ctx.resume();
      let src, stream = null;
      if (liveFrom === 'file') {
        if (!upload) throw new Error('load an audio file first (Hear: Your own recording)');
        src = ctx.createBufferSource(); src.buffer = upload.buf; src.loop = true;
      } else {
        if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) throw new Error('this browser gives no microphone here (it needs https or localhost)');
        stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } });
        src = ctx.createMediaStreamSource(stream);
      }
      const conv = ctx.createConvolver(); conv.normalize = false; conv.buffer = await liveIr(ctx);
      if (my !== liveSeq) { if (stream) stream.getTracks().forEach((t) => t.stop()); return; }
      const dry = ctx.createGain(), wet = ctx.createGain(); wet.gain.value = send;
      const out = ctx.monitor || ctx.destination;
      src.connect(dry).connect(out); src.connect(conv).connect(wet).connect(out);
      if (src.start) src.start();
      live = { ctx, src, stream, conv, dry, wet };
      hearInfo.textContent = `live: ${liveFrom === 'file' ? upload.name : 'microphone'} through ${focusScene != null ? `scene ${focusScene + 1}` : 'this room'}`;
      drawMid();
    } catch (e) { if (my === liveSeq) { live = null; cb.toast(`Live: ${e.message}`, true); drawMid(); } }
  }
  function liveOff() {
    ++liveSeq; clearTimeout(liveTimer);
    if (!live) return;
    const l = live; live = null;
    try { if (l.src.stop) l.src.stop(); } catch { /* */ }
    try { l.src.disconnect(); l.conv.disconnect(); l.wet.disconnect(); l.dry.disconnect(); } catch { /* */ }
    if (l.stream) l.stream.getTracks().forEach((t) => t.stop());
    hearInfo.textContent = '';
    if (P && !el.hidden) drawMid();
  }
  function liveFollow() {            // the room changed: the live convolver takes its new IR after a short pause
    if (!live) return;
    clearTimeout(liveTimer);
    liveTimer = setTimeout(async () => {
      const l = live; if (!l) return;
      try { const ir = await liveIr(l.ctx); if (live === l) l.conv.buffer = ir; } catch (e) { hearInfo.textContent = `live: ${e.message}`; }
    }, 250);
  }

  let hearSeq = 0, lastHeard = null;
  const auditionCache = new Map();
  function stop() { ++hearSeq; if (playing) { try { playing.stop(); } catch { /* */ } playing = null; } }
  async function hear(savedOne) {
    if (!P) return;
    stop(); cb.stopMain();
    const my = ++hearSeq;
    const preset = savedOne ? (saved ? JSON.parse(saved) : P) : effectivePreset();
    let fields; try { fields = sigFields(); } catch (e) { cb.toast(e.message, true); return; }
    const body = { preset, signal: sig, send, ...fields };
    const cacheKey = JSON.stringify({ ...body, audio_b64: upload && sig === 'upload' ? `${upload.name}:${upload.buf.length}` : undefined });
    hearInfo.textContent = auditionCache.has(cacheKey) ? 'playing cached…' : 'rendering…';
    try {
      const ctx = await cb.ctx();
      if (ctx.state === 'suspended') await ctx.resume();
      let buf = auditionCache.get(cacheKey);
      if (!buf) {
        const wav = await api.room.audition(cb.pid(), body);
        if (my !== hearSeq) return;
        buf = await ctx.decodeAudioData(wav);
        if (auditionCache.size >= 16) auditionCache.delete(auditionCache.keys().next().value);
        auditionCache.set(cacheKey, buf);
      }
      if (my !== hearSeq) return;
      lastHeard = buf;
      const s = ctx.createBufferSource(); s.buffer = buf; s.connect(ctx.monitor || ctx.destination); s.start(); playing = s;
      s.onended = () => { if (playing === s) playing = null; };
      hearInfo.textContent = `${savedOne ? 'the saved room' : focusScene != null ? `scene ${focusScene + 1}` : 'this room'} · ${buf.duration.toFixed(1)} s`;
    } catch (e) { if (my === hearSeq) { hearInfo.textContent = ''; cb.toast(e.message, true); } }
  }

  async function hearOutdoor(cfg) {
    stop(); cb.stopMain();
    const my = ++hearSeq;
    let fields; try { fields = sigFields(); } catch (e) { cb.toast(e.message, true); return; }
    const body = { cfg, audition: sig === 'ir' ? 'clap' : sig, ...fields };
    hearInfo.textContent = 'rendering the outdoor path…';
    try {
      const ctx = await cb.ctx();
      if (ctx.state === 'suspended') await ctx.resume();
      const buf = await ctx.decodeAudioData(await api.room.outdoorAudition(cb.pid(), body));
      if (my !== hearSeq) return;
      lastHeard = buf;
      const s2 = ctx.createBufferSource(); s2.buffer = buf; s2.connect(ctx.monitor || ctx.destination); s2.start(); playing = s2;
      s2.onended = () => { if (playing === s2) playing = null; };
      hearInfo.textContent = `outdoors, ${cfg.distance_m} m over ${cfg.ground} · ${buf.duration.toFixed(1)} s`;
    } catch (e) { if (my === hearSeq) { hearInfo.textContent = ''; cb.toast(e.message, true); } }
  }

  // ------------------------------------------------------------------ save
  async function save(overwrite, to) {
    if (!P) return false;
    const nm = await ensureName(P.name, P, 'room', cat.spaces.map((x) => x.name).filter((x) => x !== openedAs));
    if (!nm) return false;
    if (nm !== P.name) { P.name = nm; drawAll(); }
    const ownFile = !to && openedAs && openedAs === P.name && cat.spaces.some((s) => s.name === P.name && s.origin === 'project');
    try {
      const r = await api.room.save(cb.pid(), { preset: P, use: !to && useInScore, overwrite: overwrite || ownFile, to });
      saved = JSON.stringify(P); openedAs = P.name; isNew = false;
      cb.toast(`Saved ${r.written.join(', ')}${r.note ? ` — ${r.note}` : ''}${r.warnings && r.warnings.length ? ` (${r.warnings.length} warning${r.warnings.length > 1 ? 's' : ''})` : ''}`);
      cat = null; await ensure(); drawLeft(); cb.update();
      await cb.onSaved({ space: P.name, use: useInScore });
      return true;
    } catch (e) {
      if ((e.data && e.data.exists) || /exists in (this project|your library)/.test(e.message)) {
        const ok = await choose('Replace the room?', `${e.message}. Replace it? The old file is backed up to .ui_backups/.`, [{ label: 'Cancel', value: false }, { label: 'Replace', value: true, primary: true }]);
        return ok ? save(true, to) : false;
      }
      cb.toast(e.message, true); return false;
    }
  }

  window.addEventListener('resize', () => { if (!el.hidden && P) { drawPlan(); drawSection(); drawCharts(); draw3d(); } });
  return view;
}
