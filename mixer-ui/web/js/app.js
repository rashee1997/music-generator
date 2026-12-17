// app.js - state and wiring. The page holds only edits on top of the session the API sent; "Save" sends the edits
// back (the API checks them with the engine's own validators and writes the presets), "Render" asks the engine for the
// real thing. Nothing here decides a sound: it previews, measures and forwards.

import { api } from './api.js';
import { stemColor } from './colors.js';
import { AudioEngine, printedUrl } from './audio.js';
import * as rendercache from './rendercache.js';
import { createClock, pitchName } from './beats.js';
import { createMixerView, drawMeter, stepMeter } from './mixerview.js';
import { createPianoRoll } from './pianoroll.js';
import { createSpectrum } from './spectrum.js';
import { createDesigner } from './designer.js';
import { createRoomDesigner } from './roomdesigner.js';
import { createAmbienceDesigner } from './ambdesigner.js';
import { createStudio } from './studio.js';
import { createProjectView } from './projectview.js';
import { createHeadMonitor } from './headmonitor.js';
import { createPresetsView } from './presetsview.js';
import { createComposeView } from './composeview.js';
import { dawImport, openVersionManager } from './wiring/exporter.js';
import { createVocalDesigner } from './vocaldesigner.js';
import { createVocalArranger } from './vocalarranger.js';
import { createSfxDesigner } from './sfxdesigner.js';
import { installScrollHints } from './scrollhint.js';
import { createFxPanel } from './fxpanel.js';
import { detect, frames } from './mess.js';
import { propose } from './fixes.js';
import { check, defaultInstall, group, installed, isFaulty } from './layouts.js';
import { blendScene, editedKeys, editedScenes, pathOf, sceneAt } from './motion.js';
import { createStage } from './stage.js';
import { createOrbit } from './orbitview.js';
import { createStageFullscreen } from './stagefs.js';
import { h, renderMaster, renderTrack, slider } from './strip.js';
import { createTimeline } from './timeline.js';
import { createFilm } from './film.js';
import { createPictureLanes } from './picturelanes.js';
import { createSpotting } from './spotting.js';
import { createProgramStrip } from './programbus.js';
import { createMetronome } from './metronome.js';
import { createWorkspace } from './workspace.js';
import * as auto from './automation.js';
import { install as installControl } from './control.js';
import { installCommands } from './wiring/commands.js';
import { installFilmCommands } from './wiring/filmcommands.js';
import { installStudioCommands } from './wiring/studiocmds.js';
import { installActionCommands } from './wiring/actions.js';
import { installParamCommands } from './wiring/paramcmds.js';
import { createCopilot } from './copilot.js';

window.__apiBase = api.base;
import { createShell } from './shell.js';
import { createPanels } from './panels.js';
import { createBrowser } from './browser.js';
import { createInstrumentBrowser } from './instbrowser.js';
import { createRenderView } from './renderview.js';
import { createRenderDialog } from './renderdialog.js';
import { createPluginManager } from './pluginmgr.js';
import { createModView } from './modview.js';
import { createPatternView } from './patternview.js';
import { createClipEditor } from './clipview.js';
import { problems as layerProblems, split as splitClipNote } from './cliplayers.js';
import { problems as warpProblems } from './warpmarkers.js';
import { createLanesDialog } from './lanesview.js';
import { installEditingCommands } from './wiring/editcmds.js';
import { addRecording as addRecordingTo } from './recording.js';
import { exportMenu, importMidi, newFilm, newProject } from './transfer.js';
import { $, choose, fmt, modal, setBusy, short, toast } from './ui.js';
import { browseFolders } from './folderbrowser.js';
import { createHistoryMenu, createHistoryStore } from './undolist.js';
import * as modkit from './modifiers.js';
import * as routekit from './routing.js';
const ROLE_COLOR = { melody: '#ff8a5b', lead: '#ff8a5b', vocal: '#ff6fa8', counter: '#ffb36b', chord: '#7aa2ff', pad: '#8f7aff',
  arp: '#5bd1ff', ostinato: '#5bd1ff', bass: '#3ee0a1', sub: '#3ee0a1', drum: '#ffd23f', percussion: '#f5e663',
  drone: '#9aa7c7', texture: '#b49cff', fx: '#ff5ad1', environment: '#6fcf97', sfx: '#ff5ad1' };
const colorOf = (t) => (t.role === 'environment' || t.component)
  ? stemColor(t.component || t.name)                                     // ambience: generated per stem, any stem count
  : (ROLE_COLOR[t.role] || '#c8cbd2');
const EDIT_KEYS = ['gain_db', 'level_to_layers', 'send', 'widen', 'spatial', 'eq_mix', 'fx_mix', 'keys', 'trajectory', 'humanize_cfg', 'library_profile', 'input_dryness',
  'articulation_map', 'takes', 'comp_regions'];   // the last three: articulation_map.py and comping.py, written to the score

const st = {
  projects: [], pid: null, S: null, lib: null, tel: null,
  edits: {}, sceneEdits: {}, mixEdits: {}, masterChain: null, origMaster: [], selected: null, ab: false,
  F: null, M: null, R: null, past: [], future: [], pastMeta: [], futureMeta: [],
  layouts: [], c: 343, rigName: null, install: {},   // speaker tabs: the layout heard, the room as installed per layout
  fix: null, hover: null,                            // a fix being previewed; the part under the pointer
  noteEdits: {}, scoreMeta: {}, removeTracks: [],    // the score: edited notes (beats) per part, bpm/key, recorded parts taken out
  lanePreview: null,                                 // {name, arr} while a region is dragged in the timeline
};
let clock = createClock(null), editor = null, mixerView = null, spectrum = null, designer = null, fxPanel = null, studio = null;
const audio = new AudioEngine();
audio.onNotice = (m, calm) => (calm ? toast(m, false, 12000) : toast(m, true));   // calm: a fallback that still works
audio.lanesOf = (t) => lanesSec(t);                 // the score's automation, so the preview plays it
audio.routingOf = () => ({ buses: busesNow(), routing: routingNow() });   // the routing graph the preview runs
audio.clipFadeOf = (t, i) => clipFadeSec(t, i);
audio.clipLayersOf = (t, i) => clipLayersOf(t, i);
// The engine prints a part's insert effects itself (fx_engine, POST /live/print) so the preview hears the render's
// effects, not the browser's copies; localStorage ENGINE_PRINT=browser keeps the browser's offline print.
audio.enginePrint = (typeof localStorage !== 'undefined' && localStorage.getItem('ENGINE_PRINT') === 'browser') ? null : async (t, overlap = false) => {
  if (!st.pid || !t.stem) throw new Error('no stem to print');
  if (audio.sfzLocal.has(t.name)) throw new Error('the page renders this SFZ part itself');
  const chain = audio._chainOf(t), sent = JSON.stringify(chain);
  const r = await api.livePrint(st.pid, t.name, chain);
  const next = Object.assign({}, r.state, { _chain: sent });
  // the new print is fetched and decoded before it replaces what plays (audio.reloadStems): no gap, no sketch. The
  // part's print record changes in the same step, so until then everything still reads the print that is playing.
  const adopt = () => audio.reloadStems([t.name], null, {
    rebuild: true, src: (x) => printedUrl({ fx_print: next }) || x.stem.url, onSwap: () => { t.fx_print = next; } });
  // The server prints one part at a time. A caller that queues prints (the first load) does not wait for the page to
  // fetch and decode this one before asking for the next, so the server is never idle behind the page's own work.
  if (!overlap) { await adopt(); return next; }
  adopt().catch((e) => {
    audio._notice(`${t.name}: its print could not be loaded (${(e && e.message) || e}); the part plays unprinted`);
    t.fx_print = Object.assign({}, t.fx_print, { off: true });
    audio.reloadStems([t.name], null, { rebuild: true }).catch(() => {});
  });
  return next;
};
audio.componentsMixUrl = api.componentsMixUrl;
// a part the page rendered itself (an SFZ part) has no stem on the server: its audio goes up and the engine prints the
// effects (fx_engine: every effect the render runs), unless ENGINE_PRINT=browser
audio.pagePrintUrl = (typeof localStorage !== 'undefined' && localStorage.getItem('ENGINE_PRINT') === 'browser') ? null : api.livePrintPageUrl;
audio.sfzSourceOf = () => (st.pid ? { pid: st.pid, preview: api.sfzPreviewUrl(st.pid), sample: api.sfzSampleUrl(st.pid),   // ?sfz=browser
  score: (st.S && st.S.score_file) || null } : null);
audio.editNotesOf = (name) => {      // an SFZ part's edited notes as the save sends them (the server applies them to the score's notes)
  const arr = st.noteEdits[name];
  return arr ? arr.map((n) => [+n.t.toFixed(4), +n.d.toFixed(4), n.p, n.v, n.idx ?? null, null, n.art || null, n.kw || null]) : null;
};
// stems the engine plays alone are released from memory (audio.js); these stay decoded: the selected part (editor, fx
// panel) and every follower's source
audio.pinned = () => {
  const keep = new Set();
  if (st.selected) keep.add(st.selected);
  for (const t of (st.S && st.S.tracks) || []) for (const m of modsOf(t.name)) if (m.type === 'follower') keep.add(m.source || t.name);
  return keep;
};
audio.onHydrate = (name) => {                       // a released stem is decoded again: what waited for its samples redraws
  lanesMemo.clear(); envMemo.clear();
  if (st.selected === name) { if (editor) editor.draw(); if (fxPanel && !$('dock-fx').hidden) fxPanel.select(name); }
  refreshMotion(true);
};
window.__mixer = { audio, st };          // for the browser console and the page tests
let stage = null, stagefs = null, timeline = null, orbit = null, orbitSync = () => {};
let compEdits = {};                         // an environment part's layers, tried: {track: {layer: {gain_db?, mute?}}} until saved to the preset
let film = null, lanes = null, spotting = null, program = null;               // the Film workspace: the picture viewer and the Picture tab's lanes

// ------------------------------------------------------------------------------------------------ values
function original(t) {
  const stel = st.tel && st.tel.stems && st.tel.stems[t.name];
  return { gain_db: t.gain_db ?? 0, send: t.send ?? 0, widen: t.widen ?? 0, spatial: t.spatial || {}, eq_mix: t.eq_mix || [],
    fx_mix: t.fx_mix || [], keys: {}, pan: t.pan, library_profile: t.library_profile_override || 'auto',
    input_dryness: t.input_dryness ?? 0, stage_gain_db: stel ? stel.stage_gain_db : 0,
    articulation_map: t.articulation_map ?? null, takes: t.takes ?? null, comp_regions: t.comp_regions ?? null };
}
function valuesOf(t) {
  const o = original(t);
  return st.ab ? o : Object.assign(o, st.edits[t.name] || {});
}
const changed = () => Object.keys(st.edits).length + Object.keys(st.sceneEdits).length + Object.keys(st.mixEdits).length + (st.masterChain ? 1 : 0)
  + Object.keys(st.noteEdits).length + Object.keys(st.scoreMeta).length + st.removeTracks.length;

// ------------------------------------------------------------------------------------------------ the notes
// A part's notes as the page edits them: [{t, d (beats), p, v (0..127), idx (in the score; null = new), off (a clip's
// offset in its file, s), art, kw}]. An edited part plays as the note sketch (its stem still holds the old notes) until a render.
const origNotes = (t) => t.notes.map((n) => ({ t: n[5], d: n[6], p: n[2], v: n[3], art: n[4] || null, idx: n[7], off: n[8] || 0, kw: n[9] || null }));
const sameNotes = (a, b) => a.length === b.length && a.every((n, i) => n.t === b[i].t && n.d === b[i].d && n.p === b[i].p && n.v === b[i].v && (n.art || null) === (b[i].art || null) && JSON.stringify(n.kw || null) === JSON.stringify(b[i].kw || null) && n.idx === b[i].idx && (n.off || 0) === (b[i].off || 0));
function notesBeats(t) { return (!st.ab && st.noteEdits[t.name]) || origNotes(t); }
const isEdited = (t) => !st.ab && !!st.noteEdits[t.name];
// the same notes, cached per source list, for views that draw every frame (the editor's ghost notes)
const notesMemo = new WeakMap();
function notesBeatsCached(t) {
  const src = (!st.ab && st.noteEdits[t.name]) || t.notes;
  let v = notesMemo.get(src);
  if (!v) { v = src === t.notes ? origNotes(t) : src; notesMemo.set(src, v); }
  return v;
}
function toSec(arr) { return arr.map((n) => { const s0 = clock.sec(n.t); return [s0, clock.sec(n.t + n.d) - s0, n.p, n.v, n.off || 0]; }); }
function notesSec(t) {
  if (st.lanePreview && st.lanePreview.name === t.name) return toSec(st.lanePreview.arr);
  return st.ab || !st.noteEdits[t.name] ? t.notes.map((n) => [n[0], n[1], n[2], n[3], n[8] || 0]) : toSec(st.noteEdits[t.name]);
}
function pushOverrides() {
  const notes = new Map(), clips = new Map();
  if (st.S && !st.ab) {
    for (const t of st.S.tracks) {
      const e = st.noteEdits[t.name];
      if (!e) continue;
      const sec = toSec(e);
      if (t.audio) clips.set(t.name, sec.map(([s0, d, , v, off]) => [s0, d, off, v / 127]));
      else notes.set(t.name, sec.map(([s0, d, p, v]) => [s0, d, p, v]).sort((a, b) => a[0] - b[0]));
    }
  }
  audio.setOverrides(notes, clips);
}
function setNotes(t, arr, label) {
  remember(label ? `${t.name}: ${label}` : `${t.name}: notes`); commit();
  putNotes(t, arr, label);
}
// the notes of a part replaced, inside an undo step the caller opened
function putNotes(t, arr, label) {
  if (sameNotes(arr, origNotes(t))) delete st.noteEdits[t.name]; else st.noteEdits[t.name] = arr.map((n) => Object.assign({}, n));
  st.lanePreview = null;
  pushOverrides(); updateBar(); timeline.refreshRows();
  if (editor && editor.track() && editor.track().name === t.name) editor.setNotesQuiet(notesBeats(t));
  $('dockhint').textContent = label ? `${t.name}: ${label}${t.audio ? '' : ' · heard as a sketch until Render'}` : '';
}
// a region moved, copied or trimmed in the timeline: ds seconds applied to each selected note through the tempo map
function laneTransform(t, idx, kind, ds, copy) {
  const arr = notesBeats(t).map((n) => Object.assign({}, n)), out = copy ? arr.slice() : arr, sel = new Set();
  for (const i of idx) {
    const n = copy ? Object.assign({}, arr[i], { idx: null }) : arr[i], s0 = clock.sec(arr[i].t), s1 = clock.sec(arr[i].t + arr[i].d);
    if (kind === 'move') { const a = Math.max(0, s0 + ds); n.t = clock.beat(a); n.d = clock.beat(a + (s1 - s0)) - n.t; }
    else if (kind === 'end') { const len = t.audio && audio.buffers.get(t.name) ? audio.buffers.get(t.name).duration - (n.off || 0) : 1e9; n.d = Math.max(0.05, clock.beat(Math.min(s0 + len, Math.max(s0 + 0.03, s1 + ds))) - n.t); }
    else if (kind === 'start') { const a = Math.min(s1 - 0.03, Math.max(s0 - (n.off || 0), s0 + ds)); n.off = Math.max(0, (n.off || 0) + (a - s0)); n.t = clock.beat(Math.max(0, a)); n.d = clock.beat(s1) - n.t; }
    if (copy) { out.push(n); sel.add(out.length - 1); } else sel.add(i);
  }
  return { arr: out, sel };
}

// ------------------------------------------------------------------------------------------------ what moves
// A moving part's path (motion.js: the engine's sampled path, or a PCHIP through the edited keys) and the rooms over
// time. Both exist only on the ambisonic bus; on any other route every part stays at its place and one room plays.
const hoa = () => !!(st.S && st.S.space && st.S.space.route && st.S.space.route.hoa);
const pathCache = new Map();
function pathOfTrack(t) {
  if (!t.motion || !hoa()) return null;
  const keys = valuesOf(t).keys || {}, k = JSON.stringify(keys);
  const c = pathCache.get(t.name);
  if (c && c.k === k && c.S === st.S) return c.fn;
  const fn = pathOf(t.motion, keys, (st.S.mix || {}).immersive);
  pathCache.set(t.name, { k, S: st.S, fn });
  return fn;
}
function scenesNow() { return editedScenes((st.S && st.S.space && st.S.space.scenes) || [], st.ab ? {} : st.sceneEdits); }
// What the screen shows follows what is HEARD: while playing, the song position at the moment the speakers play
// (the render position less the output latency), read once per animation frame so every view agrees.
let heardAt = -1, heardPos = 0;
function viewPos() {
  if (!audio.playing) return audio.position();
  const now = performance.now();
  if (now !== heardAt) { heardAt = now; heardPos = audio.heardPosition(now); }
  return heardPos;
}
function placeNow(t) {
  const p = pathOfTrack(t);
  return p ? p(viewPos()) : (valuesOf(t).spatial || {});
}
// The levels the stage draws, delayed to what is heard: analysers and the engine's meters read the audio as it is
// rendered, a device buffer before the listener hears it. Each frame stores the levels with the render position and
// the stage reads the newest entry at or before the heard position.
const levelHist = [];
function recordLevels() {
  const p = audio.position();
  // another project, or a seek back: the stored levels belong to other audio
  if (levelHist.S !== st.S || (levelHist.length && levelHist[levelHist.length - 1].p > p + 0.05)) { levelHist.length = 0; levelHist.S = st.S; }
  const lv = new Map(), spk = new Map();
  for (const t of st.S.tracks) lv.set(t.name, audio.levelDb(t.name));
  if (st.rigName && rigLayout()) for (const s of rigLayout().speakers) spk.set(s.name, audio.speakerDb(s.name));
  levelHist.push({ p, lv, spk });
  while (levelHist.length > 300) levelHist.shift();     // ~5 s at 60 fps: longer than any output delay
}
function heardEntry() {
  const p = viewPos();
  for (let i = levelHist.length - 1; i >= 0; i--) if (levelHist[i].p <= p + 1e-4) return levelHist[i];
  return null;                                          // nothing heard yet from what was stored: show silence
}
function heardSpeaker(name) { const e = heardEntry(); return e ? e.spk.get(name) ?? audio.speakerDb(name) : -100; }
function heardLevel(name) { const e = heardEntry(); return e ? e.lv.get(name) ?? -100 : -100; }
let lastRoom = '', lastPathKey = '';
function refreshMotion(force) {
  if (!st.S || !stage) return;
  // the room drawn is the room heard: the scenes blended with the weights the convolvers crossfade with, every frame
  const sc = scenesNow(), pos = viewPos(), roomKey = `${pos}|${force ? Math.random() : ''}`;
  if (roomKey !== lastRoom) { stage.setRoom(hoa() && sc.length && sc[0].geometry ? blendScene(sc, pos) : null); lastRoom = roomKey; }
  const key = JSON.stringify([st.selected, st.ab, Object.fromEntries(st.S.tracks.filter((t) => t.motion).map((t) => [t.name, valuesOf(t).keys]))]);
  if (force || key !== lastPathKey) {
    lastPathKey = key;
    stage.setPaths(st.S.tracks.filter((t) => pathOfTrack(t)).map((t) => {
      const fn = pathOfTrack(t), pts = [];
      for (let x = 0; x <= st.S.duration_s; x += 0.25) { const p = fn(x); pts.push([p.azimuth, p.elevation, p.distance]); }
      return { name: t.name, color: colorOf(t), points: pts, keys: editedKeys(t.motion, valuesOf(t).keys), selected: t.name === st.selected };
    }));
  }
  stage.update(placeNow);
}
function refresh() { pathCache.clear(); refreshMotion(true); scheduleMess(); renderPanel(); updateBar(); timeline && timeline.draw(); }

// the words a part's edit shows in the undo history
const EDIT_WORDS = { gain_db: 'level', pan: 'pan', send: 'room send', widen: 'width', spatial: 'position', mute: 'mute', solo: 'solo',
  fx_mix: 'effects', instrument: 'instrument', motion: 'movement', eq: 'EQ', comp: 'compressor' };
function snapshot() { return JSON.stringify({ e: st.edits, m: st.masterChain, s: st.sceneEdits, x: st.mixEdits, i: st.install, n: st.noteEdits, q: st.scoreMeta, r: st.removeTracks }); }
function remember(label) {
  leaveB(); st.past.push(snapshot()); st.pastMeta.push({ label: label || 'Edit', at: Date.now() });
  if (st.past.length > 200) { st.past.shift(); st.pastMeta.shift(); }
  st.future = []; st.futureMeta = []; endFix();
}
function clearHistory() { st.past = []; st.future = []; st.pastMeta = []; st.futureMeta = []; }
// B plays the saved mix: an edit made while hearing B would change A unheard, so the first edit goes back to A
function leaveB() {
  if (!st.ab) return;
  st.ab = false; pathCache.clear(); audio.rebuildAll(); refreshMotion(true); scheduleMess(); updateBar();
  toast('Back on your changes (A): edits are made to A, not to the saved mix');
}
function restore(s) {
  const x = JSON.parse(s); st.edits = x.e; st.masterChain = x.m; st.sceneEdits = x.s || {}; st.mixEdits = x.x || {}; st.install = x.i || {};
  st.noteEdits = x.n || {}; st.scoreMeta = x.q || {}; st.removeTracks = x.r || []; pushOverrides(); renderTransport();
  if (editor && editor.track()) editor.setNotesQuiet(notesBeats(editor.track()));
  audio.masterChain = st.masterChain || st.origMaster; audio.rigSpec = rigSpec(); audio.rebuildAll(); drawSpeakers(); refresh(); updateBar();
  paintMods(); paintPatterns(); if ('chords' in st.scoreMeta || keyInfo) refreshKey();
  mixerView && !$('dock-mixer').hidden && mixerView.build();
}
function undo(quiet) {
  if (!st.past.length) return; endFix();
  const m = st.pastMeta.pop() || { label: 'Edit' };
  st.future.push(snapshot()); st.futureMeta.push(m); restore(st.past.pop());
  if (!quiet) toast(`Undone: ${m.label}`);
}
function redo(quiet) {
  if (!st.future.length) return; endFix();
  const m = st.futureMeta.pop() || { label: 'Edit' };
  st.past.push(snapshot()); st.pastMeta.push(m); restore(st.future.pop());
  if (!quiet) toast(`Redone: ${m.label}`);
}
// n steps back (negative) or forward (positive) through the history, as one move
function jumpHistory(n) {
  const k = Math.trunc(n) || 0;
  for (let i = 0; i < -k && st.past.length; i++) undo(true);
  for (let i = 0; i < k && st.future.length; i++) redo(true);
  return { can_undo: st.past.length, can_redo: st.future.length };
}
// the history as the History menu, the commands and the saved file see it
function historySteps() {
  return { past: st.pastMeta.map((m) => Object.assign({}, m)), future: st.futureMeta.map((m) => Object.assign({}, m)) };
}
// what is written to <project>/.ui_history/undo.json: the unsaved edits and every step, against the version they were made on
function historyBody() {
  if (!st.pid || !st.S) return null;
  return { pid: st.pid, data: { base: String(st.S.version ?? ''), score: st.S.score_file || null, current: snapshot(),
    past: st.past, future: st.future, past_meta: st.pastMeta, future_meta: st.futureMeta, dirty: !!changed() } };
}
const histStore = createHistoryStore({ api, body: historyBody });
// drop every step and keep the edits as they stand: written at once, so the kept file follows
async function forgetHistory() {
  const n = st.past.length + st.future.length;
  clearHistory(); updateBar(); await histStore.flush();
  return { forgot: n, can_undo: 0, can_redo: 0 };
}
// the project just opened: put back the edits and steps kept for it, when they were made on this version of its files
async function bringBackHistory(pid, seq) {
  const H = await histStore.load(pid);
  if (seq !== openSeq || st.pid !== pid) return;
  if (!H || !H.found) { histStore.known(pid, null); histStore.resume(); return; }
  const same = String(H.base || '') === String(st.S.version ?? '') && (H.score || null) === (st.S.score_file || null);
  const past = Array.isArray(H.past) ? H.past : [], future = Array.isArray(H.future) ? H.future : [];
  if (!same) {
    // made on other files (a save elsewhere, the engine): they would land on the wrong notes. The next write removes them
    histStore.known(pid, null); histStore.resume(); histStore.schedule();
    if (past.length || future.length) toast('The undo history kept for this project was made on an older version of its files, so it was not put back');
    return;
  }
  try {
    st.past = past.slice(); st.future = future.slice();
    st.pastMeta = (H.past_meta || []).slice(-past.length); st.futureMeta = (H.future_meta || []).slice(-future.length);
    while (st.pastMeta.length < past.length) st.pastMeta.unshift({ label: 'Edit', at: null });
    while (st.futureMeta.length < future.length) st.futureMeta.unshift({ label: 'Edit', at: null });
    if (H.current) restore(H.current);
    const n = changed();
    if (n || past.length || future.length) toast(`Put back ${n ? `${n} unsaved change${n > 1 ? 's' : ''} and ` : ''}${past.length} undo step${past.length === 1 ? '' : 's'} from your last visit`);
  } catch (e) {
    console.warn('undo history', e); clearHistory();
  }
  const b = historyBody(); histStore.known(pid, b && b.data); histStore.resume(); updateBar();
}

// ------------------------------------------------------------------------------------------------ automation
// The score's lanes (S.automation, in beats) with the page's edits over them (st.scoreMeta.automation: {track: {param:
// lane | null}}). Edits are score edits: they go through undo and Save like a tempo change, and play at once.
function lanesBeats(name) {
  const base = (st.S && st.S.automation && st.S.automation[name]) || {};
  const ed = (!st.ab && st.scoreMeta.automation && st.scoreMeta.automation[name]) || {};
  const out = Object.assign({}, base);
  for (const [k, v] of Object.entries(ed)) { if (v === null) delete out[k]; else out[k] = v; }
  return out;
}
function lanesSec(t) {
  const out = {};
  for (const [k, v] of Object.entries(lanesBeats(t.name))) if (v && v.length) out[k] = auto.toSec(v, clock);
  return withModifiers(t, out);
}

// ------------------------------------------------------------------------------------------------ modifiers and macros
// The score's modifiers ({track: [modifier]}) and macros ([{name, value, targets}]) with the page's edits over them
// (st.scoreMeta.modifiers: {track: list | null}; st.scoreMeta.macros: the whole list). The preview plays them folded
// into the lanes (modifiers.js), the render the same way (scripts/modifiers.py).
function modsOf(name) {
  const ed = !st.ab && st.scoreMeta.modifiers;
  if (ed && name in ed) return ed[name] || [];
  return ((st.S && st.S.modifiers) || {})[name] || [];
}
function macrosNow() { return 'macros' in st.scoreMeta && !st.ab ? (st.scoreMeta.macros || []) : ((st.S && st.S.macros) || []); }
const lanesMemo = new Map(), envMemo = new Map();
function followerEnv(m, owner) {
  const src = m.source || owner, buf = audio.stemData(src);       // a follower's source is pinned, so this is the decoded stem
  if (!buf) return null;
  const key = `${src}|${m.attack_ms}|${m.release_ms}|${m.gain_db}`;
  const hit = envMemo.get(key);
  if (hit && hit.buf === buf) return hit.fn;
  const fn = modkit.followerEnvelope(buf, m.attack_ms, m.release_ms, m.gain_db);
  envMemo.set(key, { buf, fn });
  return fn;
}
function withModifiers(t, lanes) {
  const mods = modsOf(t.name), macros = macrosNow(), fold = routekit.foldDb(busesNow(), routingNow(), t.name, audio.graphOwns(t.name));
  if (!mods.length && !fold && !macros.some((mc) => (mc.targets || []).some((x) => x.track === t.name))) return lanes;
  const statics = { pan: valuesOf(t).pan || 0 };
  const srcs = mods.filter((m) => m.type === 'follower').map((m) => { const b = audio.buffers.get(m.source || t.name); return b ? b.length : 0; });
  const key = JSON.stringify([lanes, mods, macros, fold, statics, srcs, st.S.duration_s, clock.sec(64), mods.some((m) => m.sync === 'note' || m.type === 'tracker') ? notesBeats(t).length : 0]);
  const hit = lanesMemo.get(t.name);
  if (hit && hit.key === key) return hit.out;
  const nb = notesBeats(t);
  const out = modkit.effectiveLanes({ name: t.name, lanes, mods, macros, statics, duration: (st.S.duration_s || 0) + 2, beatOf: (s) => clock.beat(s),
    notes: nb.map((n) => [n.t, n.p, Math.min(1, (+n.v || 0) / 127)]), env: (m) => followerEnv(m, t.name), offsets: fold ? { gain_db: fold } : null });
  lanesMemo.set(t.name, { key, out });
  return out;
}
function savedMods(name) { return ((st.S && st.S.modifiers) || {})[name] || []; }
// a part's whole list of modifiers, as one undo step
function setMods(name, list, label) {
  const t = st.S && st.S.tracks.find((x) => x.name === name);
  if (!t) throw new Error(`no part "${name}"`);
  leaveB(); remember(`${name}: ${label || 'modifiers'}`);
  const meta = Object.assign({}, st.scoreMeta.modifiers || {});
  const next = (list || []).map((m) => JSON.parse(JSON.stringify(m)));
  if (sameJSON(next, savedMods(name))) delete meta[name]; else meta[name] = next.length ? next : null;
  if (Object.keys(meta).length) st.scoreMeta.modifiers = meta; else delete st.scoreMeta.modifiers;
  audio.automationChanged(t); updateBar(); timeline && timeline.draw(); paintMods();
  return modsOf(name);
}
function setMacros(list, label) {
  leaveB(); remember(label || 'Macros');
  const next = (list || []).map((m) => JSON.parse(JSON.stringify(m)));
  if (sameJSON(next, (st.S && st.S.macros) || [])) delete st.scoreMeta.macros; else st.scoreMeta.macros = next;
  for (const t of st.S.tracks) audio.automationChanged(t);
  updateBar(); paintMods();
  return macrosNow();
}
// ------------------------------------------------------------------------------------------------ buses and routing
// The score's buses ([{name, kind, ...}]) and routing ({part: {out, vca, sends, duck}}) with the page's edits over them
// (st.scoreMeta.buses: the whole list; st.scoreMeta.routing: {part: route | null}). The preview folds each part's VCA
// and group levels into its lanes (routing.js); the render runs the whole plan (scripts/render_plan.py).
function busesNow() { return 'buses' in st.scoreMeta && !st.ab ? (st.scoreMeta.buses || []) : ((st.S && st.S.buses) || []); }
function routingNow() {
  const base = Object.assign({}, (st.S && st.S.routing) || {}), ed = (!st.ab && st.scoreMeta.routing) || {};
  for (const [k, v] of Object.entries(ed)) { if (v === null) delete base[k]; else base[k] = v; }
  return base;
}
// buses and the whole routing as one undo step; throws with what is wrong, so a bad plan never reaches the preview
function setRouting(next, label) {
  const names = (st.S && st.S.tracks.map((t) => t.name)) || [];
  const buses = (next.buses || []).map((b) => routekit.cleanBus(b)), routing = {};
  for (const [p, r] of Object.entries(next.routing || {})) if (r && Object.keys(r).length) routing[p] = JSON.parse(JSON.stringify(r));
  const bad = routekit.problems(buses, routing, names, (st.S && st.S.max_buses) || 128);
  const before = new Set(busesNow().map((b) => JSON.stringify(b.fx || [])));   // a chain already there (a rename too) is not checked again
  for (const b of buses) {                     // a changed bus chain must be one the render can run (render_plan, fx_engine)
    if (!b.fx || before.has(JSON.stringify(b.fx))) continue;
    if (b.kind === 'vca') { bad.push(`${b.name}: a VCA carries no sound, so it takes no effects`); continue; }
    for (const step of b.fx) bad.push(...routekit.fxStepProblems(step, st.lib).map((p) => `${b.name}: ${p}`));
  }
  if (bad.length) throw new Error(bad.join('; '));
  leaveB(); remember(label || 'Routing');
  if (sameJSON(buses, (st.S && st.S.buses) || [])) delete st.scoreMeta.buses; else st.scoreMeta.buses = buses;
  const saved = (st.S && st.S.routing) || {}, meta = {};
  for (const p of new Set([...Object.keys(saved), ...Object.keys(routing)])) {
    if (!sameJSON(routing[p] || null, saved[p] || null)) meta[p] = routing[p] || null;
  }
  if (Object.keys(meta).length) st.scoreMeta.routing = meta; else delete st.scoreMeta.routing;
  for (const t of st.S.tracks) audio.automationChanged(t);
  updateBar(); timeline && (timeline.refreshRows(), timeline.draw()); mixerView && !$('dock-mixer').hidden && mixerView.build();
  return { buses: busesNow(), routing: routingNow() };
}
function paintMods() { if (modView && !$('dock-mods').hidden) modView.show(); }

// ------------------------------------------------------------------------------------------------ patterns and chords
// The chord lane (score `chords`: [{t beat, chord}]) and the pattern clips (score `patterns`: {part: [pattern]}) with
// the page's edits over them (st.scoreMeta.chords / .patterns: the whole lane, the whole block). A pattern's notes are
// ordinary note edits of its part, marked kw.pattern; the server makes them (scripts/patterns.py) and keeps hand edits.
function chordsNow() { return 'chords' in st.scoreMeta && !st.ab ? (st.scoreMeta.chords || []) : ((st.S && st.S.chords) || []); }
function patternsNow() { return 'patterns' in st.scoreMeta && !st.ab ? (st.scoreMeta.patterns || {}) : ((st.S && st.S.patterns) || {}); }
function patternsOf(name) { return patternsNow()[name] || []; }
function barBeats() { const ts = (st.S && st.S.ts) || [4, 4]; return Array.isArray(ts) && ts[1] ? ts[0] * 4 / ts[1] : 4; }
let keyInfo = null, keyAsk = 0;
// the lane read in the key (each chord's notes, whether it stays in the key) and the key's own chords, from the server
async function refreshKey() {
  if (!st.S) return null;
  const k = keyNow(), n = ++keyAsk;
  try {
    const r = await api.compose.chords(st.pid, { score: st.S.score_file, key: k.key, mode: k.mode, chords: chordsNow() });
    if (n !== keyAsk) return keyInfo;
    keyInfo = r;
  } catch { if (n === keyAsk) keyInfo = null; }
  timeline && timeline.draw(); editor && editor.draw(); paintPatterns();
  return keyInfo;
}
// the chord lane for drawing: [{t (beat), t_s, end (beat), chord, pcs, in_key}]
function chordSpans() {
  const res = new Map(((keyInfo && keyInfo.resolved) || []).map((r) => [`${r.t}|${r.chord}`, r]));
  const list = chordsNow().slice().sort((a, b) => a.t - b.t), endBeat = clock ? clock.beat((st.S && st.S.duration_s) || 0) : 0;
  return list.map((c, i) => {
    const r = res.get(`${+c.t}|${c.chord}`) || {};
    const end = i + 1 < list.length ? +list[i + 1].t : Math.max(+c.t + barBeats(), endBeat);
    return { t: +c.t, t_s: clock.sec(+c.t), end, end_s: clock.sec(end), chord: c.chord, pcs: r.pcs || null, in_key: r.in_key !== false && !r.error };
  });
}
function checkChords(list) {
  if (!Array.isArray(list)) throw new Error('chords: a list of {t, chord}');
  return list.map((c) => {
    const t = +(c && c.t), chord = String((c && c.chord) || '').trim();
    if (!(t >= 0)) throw new Error('a chord starts on a beat of 0 or more');
    if (!chord) throw new Error('a chord needs a symbol (a roman numeral or a name)');
    return { t: +t.toFixed(4), chord };
  }).sort((a, b) => a.t - b.t);
}
function setChords(list, label) {
  const next = checkChords(list);
  leaveB(); remember(`Chords: ${label || 'lane'}`);
  if (sameJSON(next, (st.S && st.S.chords) || [])) delete st.scoreMeta.chords; else st.scoreMeta.chords = next;
  updateBar(); timeline && timeline.draw(); paintPatterns(); refreshKey();
  return chordsNow();
}
const patternIdOf = (n) => (n.kw && n.kw.pattern) || null;
function patternNotes(name, id) { const t = st.S && st.S.tracks.find((x) => x.name === name); return t ? notesBeats(t).filter((n) => patternIdOf(n) === id) : []; }
// one undo step: the part's notes of pattern `id` replaced by `notes`, and the pattern itself (null: removed)
function applyPattern(name, id, notes, pattern, label) {
  const t = st.S && st.S.tracks.find((x) => x.name === name);
  if (!t) throw new Error(`no part "${name}"`);
  if (t.audio) throw new Error(`${name} is a recorded part: patterns write notes, so they go on a part that plays notes`);
  leaveB(); remember(`${name}: ${label || 'pattern'}`); commit();
  const keep = notesBeats(t).filter((n) => patternIdOf(n) !== id);
  const made = (notes || []).map((n) => ({ t: +n.t, d: +n.d, p: n.p | 0, v: n.v | 0, art: null, idx: null, off: 0, kw: Object.assign({}, n.kw || {}, { pattern: id }) }));
  putNotes(t, keep.concat(made).sort((a, b) => a.t - b.t || a.p - b.p), label);
  const block = JSON.parse(JSON.stringify(patternsNow())), list = (block[name] || []).filter((p) => p.id !== id);
  const at = (patternsOf(name).findIndex((p) => p.id === id));
  if (pattern) list.splice(at < 0 ? list.length : at, 0, pattern);
  if (list.length) block[name] = list; else delete block[name];
  if (sameJSON(block, (st.S && st.S.patterns) || {})) delete st.scoreMeta.patterns; else st.scoreMeta.patterns = block;
  updateBar(); timeline && timeline.draw(); paintPatterns();
  return patternsOf(name);
}
// make (or make again) one pattern of a part on the server, then apply it as one undo step
async function makePattern(name, pattern, label) {
  if (!st.S) throw new Error('no project open');
  const t = st.S.tracks.find((x) => x.name === name);
  if (!t) throw new Error(`no part "${name}"`);
  if (t.audio) throw new Error(`${name} is a recorded part: patterns write notes, so they go on a part that plays notes`);
  const p = JSON.parse(JSON.stringify(pattern || {}));
  const fresh = !!p._fresh; delete p._fresh;
  if (!p.id) throw new Error('a pattern needs an id');
  const list = patternsOf(name), old = list.find((x) => x.id === p.id) || null;
  const k = keyNow();
  const r = await api.compose.pattern(st.pid, { score: st.S.score_file, key: k.key, mode: k.mode, ts: st.S.ts, chords: chordsNow(),
    pattern: p, old: fresh ? null : old, current: fresh || !old ? [] : patternNotes(name, p.id) });
  return applyPattern(name, p.id, r.notes, r.pattern, label || `${p.id} ${old ? 'changed' : 'added'}`);
}
function removePattern(name, id) {
  if (!patternsOf(name).some((p) => p.id === id)) throw new Error(`${name} has no pattern "${id}"`);
  return applyPattern(name, id, [], null, `${id} removed`);
}
async function guessChords() {
  const k = keyNow();
  const r = await api.compose.chords(st.pid, { score: st.S.score_file, key: k.key, mode: k.mode, chords: chordsNow(), guess: true });
  return r.guess || [];
}
function paintPatterns() { if (patternView && !$('dock-pattern').hidden) patternView.show(); }
let autoMemo = false;
function setLane(tname, param, ptsSec, preview) {
  if (!autoMemo) { leaveB(); remember(`${tname}: ${param} automation`); autoMemo = true; }
  const meta = Object.assign({}, st.scoreMeta.automation || {});
  const lane = ptsSec && ptsSec.length ? auto.toBeats(ptsSec, clock) : null;
  const base = ((st.S.automation || {})[tname] || {})[param];
  const tk = Object.assign({}, meta[tname] || {});
  if (JSON.stringify(lane) === JSON.stringify(base ? base.map((p) => [p[0], p[1], p[2] || 'linear']) : null)) delete tk[param]; else tk[param] = lane;
  if (Object.keys(tk).length) meta[tname] = tk; else delete meta[tname];
  if (Object.keys(meta).length) st.scoreMeta.automation = meta; else delete st.scoreMeta.automation;
  if (!preview) {
    autoMemo = false;
    const t = st.S.tracks.find((x) => x.name === tname);
    if (t) audio.automationChanged(t);
    updateBar();
  }
}
// the page's older automation.json: lanes the score does not have yet, offered as unsaved edits so one Save keeps them
function adoptLegacyLanes(S) {
  const old = S.automation_legacy || {};
  if (!Object.keys(old).length) return;
  const meta = Object.assign({}, st.scoreMeta.automation || {});
  for (const [t, lanes] of Object.entries(old)) meta[t] = Object.assign({}, lanes, meta[t] || {});
  st.scoreMeta.automation = meta;
  toast('Automation drawn on an earlier page is loaded. Save to keep it in the score, where the render plays it');
}
// ------------------------------------------------------------------------------------------------ markers and loop
// The score's own markers ({beat, name}) and loop region ({a, b}, beats), with the page's edit over them
// (st.scoreMeta.markers: the whole list; st.scoreMeta.loop: {a, b} | null). Saved in the score like a tempo change.
const sameJSON = (a, b) => JSON.stringify(a) === JSON.stringify(b);
function markersBeats() { return 'markers' in st.scoreMeta && !st.ab ? st.scoreMeta.markers : ((st.S && st.S.score_markers) || []); }
function markersSec() { return markersBeats().map((m) => ({ t: clock.sec(m.beat), name: m.name })); }
function setMarkers(listSec) {
  remember('Markers');
  const list = listSec.map((m) => ({ beat: +clock.beat(Math.max(0, m.t)).toFixed(4), name: m.name })).sort((a, b) => a.beat - b.beat);
  if (sameJSON(list, (st.S && st.S.score_markers) || [])) delete st.scoreMeta.markers; else st.scoreMeta.markers = list;
  updateBar(); timeline.draw();
}
function loopBeats() { return 'loop' in st.scoreMeta && !st.ab ? st.scoreMeta.loop : ((st.S && st.S.loop) || null); }
function loopSec() { const l = loopBeats(); return l ? { a: clock.sec(l.a), b: clock.sec(l.b) } : null; }
function setLoopEdit(lSec) {
  const l = lSec && lSec.b > lSec.a ? { a: +clock.beat(lSec.a).toFixed(4), b: +clock.beat(lSec.b).toFixed(4) } : null;
  if (sameJSON(l, loopBeats())) return;
  remember('Loop');
  if (sameJSON(l, (st.S && st.S.loop) || null)) delete st.scoreMeta.loop; else st.scoreMeta.loop = l;
  updateBar();
}
// a whole section deleted, copied or moved in every part (scripts/score_ops.py). It rewrites the score, so it goes on
// its own: the page's other edits are saved or undone first, and the save shows the new form before it writes.
async function sectionMenu(name) {
  const secs = (st.S && st.S.section_bars) || [];
  const s = secs.find((x) => x.name === name);
  if (!s) return toast(`"${name}" is not placed by bars in the score's plan, so it cannot be moved here`, true);
  if (changed()) return toast('Save or undo your other edits first: moving a section rewrites the whole score', true);
  const r = await choose(`Section "${name}", bars ${s.start_bar}–${s.end_bar}`,
    'Every part moves together: notes, automation, hits, markers, tempo and meter. The score is backed up before it is written, and the parts are rendered again.',
    [{ label: 'Cancel', value: null }, { label: 'Copy after it', value: 'copy' }, { label: 'Copy to the end', value: 'copy_end' },
      { label: 'Move…', value: 'move' }, { label: 'Delete', value: 'delete', danger: true }]);
  if (!r) return;
  let op = { op: r === 'copy_end' ? 'copy' : r, section: name };
  if (r === 'copy_end') op.before = 'end';
  if (r === 'move') {
    const others = secs.filter((x) => x.name !== name);
    const to = await choose(`Move "${name}" to`, 'It lands right before the section you pick.',
      [{ label: 'Cancel', value: null }, ...others.map((x) => ({ label: `before ${x.name}`, value: x.name })), { label: 'the end', value: 'end' }]);
    if (!to) return;
    op.before = to;
  }
  st.scoreMeta.section_op = op;
  try { await save(); } finally { delete st.scoreMeta.section_op; updateBar(); }
}
// a recorded clip's fades live on its note (kw.fade_in / kw.fade_out in beats, kw.fade_shape)
let fadeDrag = null;                          // {name, idx, patch} while a fade handle is dragged
function clipFadeSec(t, idx) {
  const n = notesBeats(t)[idx];
  if (!n) return {};
  const kw = Object.assign({}, n.kw || {}, fadeDrag && fadeDrag.name === t.name && fadeDrag.idx === idx ? fadeDrag.patch : {});
  const s0 = clock.sec(n.t), s1 = clock.sec(n.t + n.d);
  return { fade_in_s: kw.fade_in ? clock.sec(n.t + kw.fade_in) - s0 : 0, fade_out_s: kw.fade_out ? s1 - clock.sec(n.t + n.d - kw.fade_out) : 0,
    shape: kw.fade_shape || 'linear' };
}
function setClipFade(tname, idx, patchSec, preview) {
  const t = st.S.tracks.find((x) => x.name === tname);
  if (!t) return;
  const arr = notesBeats(t).map((n) => Object.assign({}, n)), n = arr[idx];
  if (!n) return;
  const patch = Object.assign({}, fadeDrag && fadeDrag.idx === idx && fadeDrag.name === tname ? fadeDrag.patch : {});
  if ('fade_in_s' in patchSec) patch.fade_in = patchSec.fade_in_s > 0 ? +(clock.beat(clock.sec(n.t) + patchSec.fade_in_s) - n.t).toFixed(4) : null;
  if ('fade_out_s' in patchSec) patch.fade_out = patchSec.fade_out_s > 0 ? +(n.t + n.d - clock.beat(clock.sec(n.t + n.d) - patchSec.fade_out_s)).toFixed(4) : null;
  if ('shape' in patchSec) patch.fade_shape = patchSec.shape;
  if (preview) { fadeDrag = { name: tname, idx, patch }; return; }
  fadeDrag = null;
  const kw = Object.assign({}, n.kw || {}, patch);
  for (const k of Object.keys(kw)) if (kw[k] === null || kw[k] === 0) delete kw[k];
  if (!kw.fade_in && !kw.fade_out) delete kw.fade_shape;
  n.kw = Object.keys(kw).length ? kw : null;
  setNotes(t, arr, 'clip fade');
}

// a recorded clip's layers live on its note (kw.layers, scripts/clip_layers.py): an ordered list the render applies
function clipLayersOf(t, idx) { const n = notesBeats(t)[idx]; return (n && n.kw && n.kw.layers) || null; }
function setClipLayers(tname, idx, layers, label) {
  const t = st.S && st.S.tracks.find((x) => x.name === tname);
  if (!t || !t.audio) throw new Error(`${tname} is not a recorded part`);
  const arr = notesBeats(t).map((n) => Object.assign({}, n)), n = arr[idx];
  if (!n) throw new Error(`${tname} has no clip ${idx + 1}`);
  const bad = layerProblems(layers);
  if (bad.length) throw new Error(bad.join('; '));
  const kw = Object.assign({}, n.kw || {});
  if (layers && layers.length) kw.layers = JSON.parse(JSON.stringify(layers)); else delete kw.layers;
  n.kw = Object.keys(kw).length ? kw : null;
  setNotes(t, arr, label ? `clip ${label}` : 'clip layers');
  return clipLayersOf(t, idx) || [];
}
// a recorded clip's warp markers (scripts/warp.py): {markers: [[file_s, beat]], source_bpm}, or null to take them off
function setClipWarp(tname, idx, w, label) {
  const t = st.S && st.S.tracks.find((x) => x.name === tname);
  if (!t || !t.audio) throw new Error(`${tname} is not a recorded part`);
  const arr = notesBeats(t).map((n) => Object.assign({}, n)), n = arr[idx];
  if (!n) throw new Error(`${tname} has no clip ${idx + 1}`);
  const bad = warpProblems(w, n.d);
  if (bad.length) throw new Error(bad.join('; '));
  if (w && ((n.kw && n.kw.layers) || []).some((x) => x.type === 'varispeed')) throw new Error('a clip has warp or a varispeed layer, not both');
  const kw = Object.assign({}, n.kw || {});
  if (w) kw.warp = JSON.parse(JSON.stringify(w)); else delete kw.warp;
  n.kw = Object.keys(kw).length ? kw : null;
  setNotes(t, arr, label ? `clip ${label}` : 'clip warp');
  return (n.kw && n.kw.warp) || null;
}
// one recorded clip cut in two at a beat inside it, its sound left where it was (cliplayers.split)
function splitClip(tname, idx, atBeat) {
  const t = st.S && st.S.tracks.find((x) => x.name === tname);
  if (!t || !t.audio) throw new Error(`${tname} is not a recorded part`);
  const arr = notesBeats(t).map((n) => Object.assign({}, n)), n = arr[idx];
  if (!n) throw new Error(`${tname} has no clip ${idx + 1}`);
  const two = splitClipNote(n, atBeat, (b) => clock.sec(b));
  if (!two) return null;
  arr.splice(idx, 1, ...two);
  setNotes(t, arr, 'split clip');
  return two;
}
// frozen parts: {part: {file, start_s}} (scripts/freeze.py). Freezing copies the part's stem on the server; the entry
// is an ordinary score edit, so undo and unfreeze work like any other
function frozenNow() { return 'frozen' in st.scoreMeta && !st.ab ? (st.scoreMeta.frozen || {}) : ((st.S && st.S.frozen) || {}); }
function isFrozen(name) { return !!frozenNow()[name]; }
function setFrozen(next, label) {
  leaveB(); remember(label);
  if (sameJSON(next, (st.S && st.S.frozen) || {})) delete st.scoreMeta.frozen; else st.scoreMeta.frozen = next;
  updateBar(); timeline && timeline.refreshRows(); mixerView && mixerView.build();
  return frozenNow();
}
async function freezePart(name) {
  const t = st.S && st.S.tracks.find((x) => x.name === name);
  if (!t) throw new Error(`no part "${name}"`);
  if (t.audio) throw new Error(`${name} is a recorded part: it already plays its file`);
  const res = await api.compose.freeze(st.pid, { track: name });
  setFrozen(Object.assign({}, frozenNow(), { [name]: { file: res.file, start_s: res.start_s } }), `${name}: freeze`);
  toast(`${name} is frozen: renders play its kept stem until you unfreeze it. Save to keep it.`);
  return frozenNow()[name];
}
function unfreezePart(name) {
  if (!isFrozen(name)) return null;
  const next = Object.assign({}, frozenNow()); delete next[name];
  setFrozen(next, `${name}: unfreeze`);
  return name;
}
// a part's rendered stem added as a recorded part through the upload path (uploads.py); the original is muted here
async function bouncePart(name, opts = {}) {
  const t = st.S && st.S.tracks.find((x) => x.name === name);
  if (!t) throw new Error(`no part "${name}"`);
  if (!t.stem || !t.stem.url) throw new Error(`${name} has no rendered stem yet: render it first`);
  let base = `${name}_bounce`.toLowerCase().replace(/[^a-z0-9_]+/g, '_').slice(0, 40), nm = opts.name || base, i = 2;
  if (!opts.name) while (st.S.tracks.some((x) => x.name === nm)) nm = `${base.slice(0, 36)}_${i++}`;
  setBusy(`Bouncing ${name}…`);
  try {
    const blob = await (await fetch(api.url(t.stem.url))).blob();
    const q = new URLSearchParams({ name: nm, role: t.role || 'melody', start: String(+clock.beat(t.stem.start_s || 0).toFixed(4)),
      source: opts.source || `bounced from the part ${name} of this project`, licence: opts.licence || 'as the project\'s own parts',
      filename: `${nm}.wav`, score: st.S.score_file || '' });
    const res = await fetch(api.url(`/api/project/${st.pid}/upload?${q}`), { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: blob });
    const data = await res.json();
    if (!res.ok || data.ok === false) throw new Error(data.error || (data.problems || []).join('; ') || res.statusText);
    await openProjectQuiet(data.track);
    const orig = st.S.tracks.find((x) => x.name === name);
    if (orig && !orig._mute && opts.mute !== false) toggleMute(orig);
    toast(`Bounced ${name} to ${data.track}. ${name} is muted here; mute it in the render too, or a render plays both.`);
    return { track: data.track, seconds: data.seconds };
  } finally { setBusy(null); }
}

let pendingMemo = false;
function setEdit(t, patch) {               // the edit itself, with no sound and no history
  const cur = Object.assign({}, st.edits[t.name] || {}, patch);
  const o = original(t);
  for (const k of Object.keys(cur)) if (JSON.stringify(cur[k]) === JSON.stringify(o[k])) delete cur[k];
  if (Object.keys(cur).length) st.edits[t.name] = cur; else delete st.edits[t.name];
}
function edit(t, patch, opts = {}) {
  const par = compParent(t);
  if (par && 'gain_db' in patch) { compSet(par, par.components.find((c) => c.stem === t.component).part, { gain_db: patch.gain_db }); compApply(par); return; }
  leaveB();
  if (!pendingMemo) { remember(`${t.name}: ${Object.keys(patch).map((k) => EDIT_WORDS[k] || k.replace(/_/g, ' ')).join(', ')}`); pendingMemo = true; }
  setEdit(t, patch);
  if (opts.move) audio.movePart(t); else if (opts.rebuild) audio.buildTrack(t); else audio.setLevel(t);
  if ('keys' in patch) { refreshMotion(); timeline && timeline.draw(); }
  stage && stage.update(placeNow);
  if (!opts.light) scheduleMess();
  updateBar();
  if (opts.rerender) renderPanel();
}
function commit() { pendingMemo = false; }

// one key of a moving part (keys: {<index>: {azimuth, elevation, distance}} over the preset's keyframes)
function editKey(t, index, patch, opts = {}) {
  const cur = Object.assign({}, valuesOf(t).keys || {});
  cur[index] = Object.assign({}, cur[index] || {}, patch);
  edit(t, { keys: cur }, Object.assign({ rebuild: true }, opts));
}

// one room of the space (scene index, or "base" for the room before the first scene)
let roomTimer = null;
function editScene(key, patch) {
  leaveB();
  if (!pendingMemo) { remember('Room'); pendingMemo = true; }
  const orig = ((st.S.space || {}).scenes || []).find((x) => (x.index == null ? 'base' : x.index) === key) || {};
  const was = { transition_s: orig.fade_s, level_db: orig.level_db, hf_decay: orig.hf_decay,
    width_m: (orig.geometry || {}).width_m, depth_m: (orig.geometry || {}).depth_m, height_m: (orig.geometry || {}).height_m };
  const cur = Object.assign({}, st.sceneEdits[key] || {}, patch);
  for (const k of Object.keys(cur)) if (cur[k] === was[k]) delete cur[k];
  if (Object.keys(cur).length) st.sceneEdits[key] = cur; else delete st.sceneEdits[key];
  clearTimeout(roomTimer); roomTimer = setTimeout(() => audio.rebuildAll(), 300);    // new rooms: new impulse responses
  refreshMotion(true); timeline.draw(); scheduleMess(); updateBar();
}

// ------------------------------------------------------------------------------------------------ speaker layouts
// A tab per loudspeaker layout preset (references/data/presets/layouts + the project's own). On a tab the preview
// plays the mix the way spatial_engine/render.LayoutBus would feed those speakers (rig.js), in a room as installed
// (each speaker's own distance, delay, level, polarity; the seat), and layouts.check() lists what goes wrong there.
// The room is not part of the mix: it is never saved, only heard and checked.
const rigLayout = () => (st.rigName ? st.layouts.find((l) => l.name === st.rigName) || null : null);
function rigInstall(L) { if (!st.install[L.name]) st.install[L.name] = defaultInstall(L); return st.install[L.name]; }
function rigSpec() { const L = rigLayout(); return L ? { L, I: rigInstall(L), c: st.c } : null; }
function drawSpeakers() {
  if (!stage) return;
  const L = rigLayout();
  if (!L) return stage.setSpeakers([], null);
  const I = rigInstall(L), inst = installed(L, I, st.c);
  stage.setSpeakers(L.speakers.map((s) => ({ name: s.name, pos: inst[s.name].pos, group: group(L, s), lfe: s.lfe,
    mute: I.speakers[s.name].mute, invert: I.speakers[s.name].invert, r: I.radius })), I.listener);
}
function selectRig(name) {
  st.rigName = name || null;
  localStorage.setItem('mixer.rig', st.rigName || '');
  // sound first: the graph switches now, the speaker drawing and the mess check follow once it plays
  audio.setRig(rigSpec()); drawSpeakers(); renderPanel();
  setTimeout(computeMess, 30);
  const L = rigLayout();
  $('stagekind').textContent = `${stage.kind === '3d' ? '3D' : 'top view'}${L ? ` · on ${L.label} (${L.name})` : ''}`;
}
function renderTabs() {
  const box = $('rigtabs'), n = st.R ? st.R.issues.length : 0;
  box.replaceChildren(h('button', { class: st.rigName ? '' : 'on', title: 'The mix itself, on the route chosen in the bar (speakers or headphones)', onclick: () => selectRig(null) }, 'Mix'),
    ...st.layouts.filter((L) => !L.decode_only || L.speakers.length).map((L) => h('button', {
      class: L.name === st.rigName ? 'on' : '', title: `${L.name}${L.character ? `\n${L.character}` : ''}${L.target ? `\nLFE roles from ${L.target}` : ''}${L.problems.length ? `\n⚠ ${L.problems.join('; ')}` : ''}`,
      onclick: () => selectRig(L.name) }, L.label,
    st.install[L.name] && isFaulty(st.install[L.name]) ? h('span', { class: 'fault', title: 'This room has faults set' }, '⚠') : '',
    L.name === st.rigName && n ? h('span', { class: 'n' }, n) : '')));
}
let rigTimer = null;
function editInstall(fn, opts = {}) {
  if (!pendingMemo) { remember('Speaker setup'); pendingMemo = true; }
  fn(rigInstall(rigLayout()));
  drawSpeakers();
  clearTimeout(rigTimer);
  rigTimer = setTimeout(() => { audio.setRig(rigSpec()); computeMess(); }, 150);
  if (opts.rerender) renderPanel();
}
function rigSection() {
  const L = rigLayout(), I = rigInstall(L);
  const mon = h('select', { onchange: (e) => editInstall((x) => { x.monitor = e.target.value; }) },
    h('option', { value: 'room' }, 'In the room (every speaker, from the seat)'),
    h('option', { value: 'fold' }, 'Stereo fold-down (the layout\'s downmix)'),
    h('option', { value: 'mono' }, 'Mono (a phone, one speaker)'),
    ...L.speakers.map((s) => h('option', { value: `solo:${s.name}` }, `Only ${s.name}`)));
  mon.value = I.monitor || 'room';
  const num = (v, min, max, step, set) => h('input', { type: 'number', value: v, min, max, step, onchange: (e) => editInstall((x) => set(x, +e.target.value), { rerender: true }) });
  const rows = L.speakers.map((s) => {
    const d = I.speakers[s.name];
    return h('div', { class: 'spk', title: `${s.name}: ${s.azimuth}° / ${s.elevation}°${s.lfe ? ' (LFE)' : ''}` }, h('b', {}, s.name),
      num(d.dAz, -60, 60, 1, (x, v) => { x.speakers[s.name].dAz = v; }),
      num(d.dEl, -30, 30, 1, (x, v) => { x.speakers[s.name].dEl = v; }),
      num(d.dDist, -2, 3, 0.1, (x, v) => { x.speakers[s.name].dDist = v; }),
      num(d.trim_db, -24, 6, 0.5, (x, v) => { x.speakers[s.name].trim_db = v; }),
      h('button', { class: d.mute ? 'on' : '', title: 'Dead speaker', onclick: () => { editInstall((x) => { x.speakers[s.name].mute = !d.mute; }, { rerender: true }); commit(); } }, '✕'),
      h('button', { class: d.invert ? 'on' : '', title: 'Wired in reverse (+ to −)', onclick: () => { editInstall((x) => { x.speakers[s.name].invert = !d.invert; }, { rerender: true }); commit(); } }, '±'));
  });
  return h('details', { open: true }, h('summary', {}, `Speaker setup: ${L.label} (${L.name})`),
    h('div', { class: 'note' }, L.character || '', L.target ? h('div', {}, `LFE: ${(L.lfe.roles || []).join(', ') || 'none'} below ${L.lfe.lowpass_hz} Hz at ${L.lfe.send_db} dB (${L.target})`) : h('div', {}, 'No output preset gives this layout LFE roles: nothing feeds the LFE.')),
    h('label', { class: 'ctl' }, h('span', { class: 'lbl' }, 'Listen'), mon),
    slider('Radius', I.radius, 1, 8, 0.1, 'm', (v) => editInstall((x) => { x.radius = v; }), commit, 'distance of every speaker from the centre as installed'),
    slider('Seat ←→', I.listener.x, -2, 2, 0.05, 'm', (v) => editInstall((x) => { x.listener.x = v; }), commit, 'the listener off the sweet spot: right is +'),
    slider('Seat front', I.listener.y, -2, 2, 0.05, 'm', (v) => editInstall((x) => { x.listener.y = v; }), commit, 'forward is +'),
    slider('Seat up', I.listener.z, -1, 1, 0.05, 'm', (v) => editInstall((x) => { x.listener.z = v; }), commit, 'ear height above the speaker plane'),
    h('div', { class: 'spk head' }, h('span', {}, ''), h('span', {}, 'turned °'), h('span', {}, 'tilted °'), h('span', {}, 'nearer/farther m'), h('span', {}, 'trim dB'), h('span', {}, 'dead'), h('span', {}, 'rev')),
    ...rows,
    h('div', { class: 'row' }, h('button', { onclick: () => { editInstall((x) => { Object.assign(x, defaultInstall(L), { monitor: x.monitor }); }, { rerender: true }); commit(); } }, 'Reset the room'),
      h('span', { class: 'note' }, 'A fault here is the room, not the mix: it is heard and checked, never saved.')));
}

// ------------------------------------------------------------------------------------------------ mess
let messTimer = null;
function scheduleMess() { clearTimeout(messTimer); messTimer = setTimeout(computeMess, 200); }
function computeMess() {
  if (!st.S) return;
  const sc = scenesNow();
  const opts = { pathOf: hoa() ? pathOfTrack : null, rtAt: hoa() && sc.length > 1 ? (x) => sc[sceneAt(sc, x)].rt60 || 0 : null };
  st.F = frames(st.S, st.tel, valuesOf, audio.ctx, opts);
  st.M = detect(st.S, st.F, (t) => valuesOf(t), opts);
  const L = rigLayout();
  st.R = L ? check(st.S, st.F, valuesOf, L, rigInstall(L), { c: st.c }) : null;
  timeline.setData(st.S, st.F, st.M, valuesOf, colorOf);
  stage.setCrowd(st.M.issues.filter((i) => i.kind === 'crowd').map((i) => i.stems));
  renderIssues();
}

const KIND_WORD = { clash: 'Fighting', crowd: 'Crowded', bleed: 'Echo bleed', clutter: 'Too busy', rig: 'Speakers' };
function allIssues() { return [...(st.M ? st.M.issues : []), ...(st.R ? st.R.issues : [])]; }
function renderIssues() {
  const box = $('issues'), M = st.M;
  if (!M) return;
  const all = allIssues(), counts = { clash: 0, crowd: 0, bleed: 0, clutter: 0, rig: 0 };
  all.forEach((i) => counts[i.kind]++);
  for (const k of Object.keys(counts)) {
    const el = document.querySelector(`.light[data-k="${k}"]`);
    el.querySelector('b').textContent = counts[k];
    el.classList.toggle('lit', counts[k] > 0);
  }
  document.querySelector('.light[data-k="rig"]').hidden = !st.R;
  if (!st.R && box.dataset.filter === 'rig') box.dataset.filter = '';
  renderTabs();
  const filter = box.dataset.filter || '', focus = focusSet();
  const list = all.filter((i) => (!filter || i.kind === filter) && (!focus || i.stems.some((n) => focus.has(n))));
  const fixCtx = { S: st.S, F: st.F, valuesOf, pathOf: pathOfTrack, placeAt: (t, x) => { const p = pathOfTrack(t); return p ? p(x) : (valuesOf(t).spatial || {}); },
    rig: rigLayout() ? { L: rigLayout(), I: rigInstall(rigLayout()) } : null };
  $('issue-list').replaceChildren(
    M.estimated ? h('div', { class: 'note warn' }, 'Estimated from the notes (no stems yet). Render once and compute telemetry for measured lights.') : h('div', { class: 'note' }, 'Measured from the rendered stems (telemetry) + your mix diagnostics thresholds.'),
    list.length ? '' : h('div', { class: 'note' }, focus ? `No problem involves ${[...focus].join(', ')}${filter ? ' of this kind' : ''}.` : filter ? 'Nothing of this kind.' : 'No mess found with the current settings.'),
    ...list.slice(0, 120).map((i) => {
      const fx = st.ab ? null : propose(i, fixCtx);
      return h('div', { class: `issue k-${i.kind}`, onclick: () => goIssue(i) },
        i.kind === 'rig' ? h('div', { class: 'sub' }, `${rigLayout().label} · ${i.sub}`) : '',
        h('div', {}, i.text), h('div', { class: 'fix' }, i.fix),
        fx ? h('div', { class: 'fixrow' },
          h('span', { class: 'what', title: fx.why }, `Fix: ${fx.label}${fx.previewOnly ? ' (preview only)' : ''}`),
          h('button', { title: 'Apply it and play from just before the problem, with a Before / After switch', onclick: (e) => { e.stopPropagation(); applyFix(fx, i, false); } }, 'Preview fix'),
          h('button', { title: 'Apply it now (undo with Ctrl+Z)', onclick: (e) => { e.stopPropagation(); applyFix(fx, i, true); } }, 'Auto-fix')) : '');
    }));
}

// ------------------------------------------------------------------------------------------------ one-click fixes
// A fix is applied as one undoable step. Previewed, the bar above the list switches between the state before it and
// after it (the same restore() the undo uses), from just before the problem, until Keep or Revert.
function applyFix(fx, issue, keep) {
  endFix();
  const before = snapshot();
  remember(`Fix: ${(issue && (issue.title || issue.kind)) || 'problem'}`);
  for (const p of fx.patches) { const t = st.S.tracks.find((x) => x.name === p.name); if (t) setEdit(t, p.patch); }
  for (const k of fx.keys) {
    const t = st.S.tracks.find((x) => x.name === k.name);
    if (!t) continue;
    const cur = Object.assign({}, valuesOf(t).keys || {}); cur[k.index] = Object.assign({}, cur[k.index] || {}, k.patch);
    setEdit(t, { keys: cur });
  }
  if (fx.install && rigLayout()) fx.install(rigInstall(rigLayout()));
  const after = snapshot();
  restore(after);
  const at = Math.max(0, (issue.t0 || 0) - 1);
  if (!keep) {
    st.fix = { fx, before, after, hearing: 'after', at };
    audio.seek(at); timeline.setTime(at);
    if (!audio.playing) togglePlay();
  } else toast(`Fixed: ${fx.label}`);
  renderFixBar();
}
function hearFix(which) {
  const f = st.fix;
  if (!f || f.hearing === which) return;
  f.hearing = which; restore(which === 'after' ? f.after : f.before); st.fix = f; renderFixBar();
}
function endFix() { if (st.fix) { st.fix = null; renderFixBar(); } }
function keepFix() { const f = st.fix; if (!f) return; if (f.hearing === 'before') restore(f.after); st.fix = null; renderFixBar(); toast(`Kept: ${f.fx.label}`); }
function revertFix() { const f = st.fix; if (!f) return; st.fix = null; restore(f.before); st.past.pop(); updateBar(); renderFixBar(); toast('Reverted'); }
function renderFixBar() {
  const bar = $('fixbar'), f = st.fix;
  bar.hidden = !f;
  if (!f) return bar.replaceChildren();
  // the buttons first, so they stay in view however little room the panel has
  bar.replaceChildren(
    h('div', { class: 'row' },
      h('span', { class: 'ab' },
        h('button', { class: f.hearing === 'before' ? 'on' : '', title: 'Hear it as it was (key [)', onclick: () => hearFix('before') }, 'Before'),
        h('button', { class: f.hearing === 'after' ? 'on' : '', title: 'Hear it fixed (key ])', onclick: () => hearFix('after') }, 'After')),
      h('button', { title: 'Play again from just before the problem', onclick: () => { audio.seek(f.at); timeline.setTime(f.at); if (!audio.playing) togglePlay(); } }, '⟲ Replay'),
      h('span', { class: 'grow' }),
      h('button', { class: 'primary', onclick: keepFix }, 'Keep'),
      h('button', { onclick: revertFix }, 'Revert')),
    h('div', {}, h('b', {}, 'Previewing: '), f.fx.label), h('div', { class: 'sub', title: f.fx.why }, f.fx.why),
    f.fx.previewOnly ? h('div', { class: 'warn' }, f.fx.previewOnly) : '');
}

// ------------------------------------------------------------------------------------------------ isolation
// The part under the pointer in the timeline, or else the soloed parts: the stage dims the rest and the issue list
// shows only the problems they are in.
function focusSet() {
  if (!st.S) return null;
  if (st.hover) return new Set([st.hover]);
  const solo = st.S.tracks.filter((t) => t._solo).map((t) => t.name);
  return solo.length ? new Set(solo) : null;
}
let focusKey = null, issuesTimer = 0;
function updateFocus(hover) {
  const f = focusSet(), chip = $('isofocus'), key = f ? [...f].join('\u0001') : '';
  if (hover && key === focusKey) return;          // the pointer moved inside the same part: nothing to redraw
  focusKey = key;
  stage && stage.setFocus(f);
  chip.hidden = !f;
  if (f) {
    const solo = !st.hover;
    chip.replaceChildren(h('span', {}, `${solo ? 'Soloed' : 'Showing'}: problems with ${[...f].join(', ')}`),
      solo ? h('button', { title: 'Clear the solos', onclick: () => { st.S.tracks.forEach((t) => { t._solo = false; }); audio.refreshMutes(); timeline.refreshRows(); renderPanel(); updateFocus(); } }, '×') : '');
  }
  if (st.M) {
    if (hover) { clearTimeout(issuesTimer); issuesTimer = setTimeout(renderIssues, 120); }   // a pointer sweeping across lanes rebuilds the list once, not per lane
    else renderIssues();
  }
}

function goIssue(i) {
  const t = st.S.tracks.find((x) => x.name === i.stems[0]);
  if (t) select(t);
  if (i.kind !== 'crowd' || i.moving) { timeline.focus(i.t0, i.t1); audio.seek(i.t0); timeline.setTime(i.t0); }
}

// ------------------------------------------------------------------------------------------------ panel
// A lane of one layer of an environment part (the session has one per stems/components file, with no stem of its own)
// is the layer's control in the parent's mix: mute, solo and level go to the layers section (compApply), not the engine.
function compParent(t) {
  if (!t || !t.component || !st.S) return null;
  return st.S.tracks.find((p) => p !== t && p.stem && !p.audio && (p.components || []).length > 1 && p.components.some((c) => c.stem === t.component)) || null;
}
function compApply(parent) {
  const e = compEdits[parent.name] || {};
  for (const k of Object.keys(e)) if (!e[k].mute && !e[k].gain_db) delete e[k];
  const solo = parent.components.filter((c) => { const l = st.S.tracks.find((x) => x.component === c.stem); return l && l._solo; }).map((c) => c.part);
  parent.compEdits = e; audio.setComponentMix(parent, e, solo); timeline && timeline.draw();
}
function compSet(parent, part, patch) { const e = compEdits[parent.name] || (compEdits[parent.name] = {}); e[part] = Object.assign({}, e[part], patch); }
function toggleMute(t) {
  const par = compParent(t);
  if (par) { const part = par.components.find((c) => c.stem === t.component).part; t._mute = !t._mute; compSet(par, part, { mute: t._mute }); compApply(par); renderPanel(); timeline.refreshRows(); return; }
  t._mute = !t._mute; audio.refreshMutes(); scheduleMess(); renderPanel(); timeline.refreshRows();
}
function openEditor(t, at) { select(t); showDock('editor'); if (editor) { editor.setTrack(t, notesBeats(t), { at: at != null ? clock.beat(at) : null }); editor.focus(); } }
function openSpatialQuickEdit(t, at) {
  if (!t) return;
  select(t);
  const v = valuesOf(t), sp = Object.assign({ azimuth: 0, elevation: 0, distance: 1.5 }, v.spatial || {});
  const sliderRow = (label, min, max, step, val, unit, onVal) => {
    const num = h('span', { class: 'mono' }, `${val}${unit}`);
    const inp = h('input', { type: 'range', min, max, step, value: val, oninput: () => {
      const x = parseFloat(inp.value);
      num.textContent = `${x}${unit}`;
      onVal(x);
    } });
    return h('div', { class: 'ds-row', style: 'display:grid;grid-template-columns:110px 1fr 64px;gap:8px;align-items:center;margin:6px 0;' },
      h('span', { class: 'lbl' }, label), inp, num);
  };
  const applySp = (patch) => {
    Object.assign(sp, patch);
    edit(t, { spatial: Object.assign({}, sp) });
    audio.holdMotion(audio.position());
    stage.setData(st.S.tracks, placeNow, colorOf, st.S.space);
    timeline.refreshRows();
  };
  const body = h('div', { style: 'min-width:340px;' },
    h('div', { class: 'note' }, `${t.instrument} · ${t.role || 'track'}`),
    sliderRow('Azimuth', -180, 180, 1, Math.round(sp.azimuth ?? 0), '°', (x) => applySp({ azimuth: x })),
    sliderRow('Elevation', -90, 90, 1, Math.round(sp.elevation ?? 0), '°', (x) => applySp({ elevation: x })),
    sliderRow('Distance', 0.5, 30, 0.25, +(sp.distance ?? 1.5).toFixed(2), ' m', (x) => applySp({ distance: x })),
    sliderRow('Gain', -36, 12, 0.5, +(v.gain_db ?? 0).toFixed(1), ' dB', (x) => { edit(t, { gain_db: x }); audio.setLevel(t); }),
    sliderRow('Room Send', 0, 1.5, 0.02, +(v.send ?? 0).toFixed(2), '', (x) => { edit(t, { send: x }); audio.setLevel(t); }),
    sliderRow('Width', 0, 2, 0.05, +(v.widen ?? 0).toFixed(2), '', (x) => { edit(t, { widen: x }); }),
    h('div', { class: 'ds-row', style: 'margin-top:10px;display:flex;gap:8px;' },
      h('button', { onclick: () => toggleMute(t) }, t._mute ? 'Unmute' : 'Mute'),
      h('button', { onclick: () => toggleSolo(t) }, t._solo ? 'Unsolo' : 'Solo'),
      /^env:/.test(t.instrument || '') && studio ? h('button', { onclick: () => { const m = $('modal'); if (m) m.hidden = true; studio.open('ambience', { from: t.instrument.slice(4) }); } }, 'Ambience Designer')
      : /^sfx:/.test(t.instrument || '') && studio ? h('button', { onclick: () => { const m = $('modal'); if (m) m.hidden = true; studio.open('sfx', { from: t.instrument.slice(4) }); } }, 'SFX Designer')
      : h('button', { onclick: () => { const m = $('modal'); if (m) m.hidden = true; openEditor(t, at); } }, 'Notes Editor')
    ),
    t.audio ? '' : h('div', { class: 'ds-row', style: 'margin-top:8px;display:flex;gap:8px;flex-wrap:wrap;' },
      isFrozen(t.name)
        ? h('button', { title: 'Render this part again from its notes', onclick: () => { unfreezePart(t.name); $('modal').close(); } }, 'Unfreeze')
        : h('button', { disabled: !t.stem, title: t.stem ? 'Keep the rendered stem: renders skip this part until it is unfrozen' : 'Render once before freezing',
          onclick: async () => { $('modal').close(); try { await freezePart(t.name); } catch (e) { toast(e.message, true); } } }, 'Freeze'),
      h('button', { disabled: !t.stem, title: t.stem ? 'Add the rendered stem as a recorded part' : 'Render once before bouncing',
        onclick: async () => { $('modal').close(); try { await bouncePart(t.name); } catch (e) { toast(e.message, true); } } }, 'Bounce to audio'))
  );
  modal(`Spatial & Mix — ${t.name}`, body, 'Done');
}
function toggleSolo(t) {
  const par = compParent(t);
  if (par) { t._solo = !t._solo; compApply(par); renderPanel(); timeline.refreshRows(); return; }
  t._solo = !t._solo; audio.refreshMutes(); renderPanel(); timeline.refreshRows(); updateFocus();
}
function select(t) {
  st.selected = t ? t.name : null;
  if (t) audio.hydrate(t.name).catch(() => {});          // the editor and the fx panel read this part's samples
  audio.scheduleRelease(8000);                           // and the part that was selected before lets go of its samples
  const sn = $('stripname'); if (sn) sn.textContent = t ? `· ${t.name}` : '· Master';
  stage.setSelected(st.selected); orbitSync(); refreshMotion(); timeline.setSelected(st.selected);
  if (stagefs) stagefs.sync();
  if (t && editor) { editor.setTrack(t, notesBeats(t)); $('edname').textContent = `· ${t.name}${t.audio ? ' (clips)' : ''}`; }
  if (mixerView && !$('dock-mixer').hidden) mixerView.build();
  if (fxPanel && t && !$('dock-fx').hidden) fxPanel.select(t.name);
  paintMods();
  renderPanel();
}
function renderPanel() {
  const el = $('stripbody');
  const t = st.S && st.S.tracks.find((x) => x.name === st.selected);
  if (!st.S) return;
  if (!t) {
    const sc = scenesNow();
    renderMaster(el, { session: st.S, library: st.lib, masterChain: st.masterChain || st.origMaster, volume: audio.volume,
      mixEdits: st.mixEdits,
      onMixSetting: (grp, key, val) => {
        remember(`Mix: ${key.replace(/_/g, ' ')}`);
        st.mixEdits[grp] = Object.assign({}, st.mixEdits[grp] || {}, { [key]: val });
        commit(); updateBar();
      },
      scenes: sc, current: sc.length > 1 ? sceneAt(sc, audio.position()) : 0, onScene: editScene, onCommit: commit,
      onGo: (x) => { audio.seek(x); timeline.setTime(x); renderPanel(); },
      onVolume: (v) => audio.setVolume(v),
      matchLoudness: audio.matchLoudness !== false, onMatchLoudness: (on) => audio.setMatchLoudness(on),
      onStagePreview: async () => {
        try {
          const ab = await api.room.stagePreview(st.pid, {
            start_s: audio.position(),
            stereo_stage: st.mixEdits.stereo_stage || undefined,
            score: st.S.score_file,
          });
          const ctx = audio.ensure();
          if (ctx.state === 'suspended') await ctx.resume();
          const buf = await ctx.decodeAudioData(ab.slice(0));
          stopStagePreview(); if (audio.playing) { audio.pause(); $('play').textContent = '▶'; }
          const src = ctx.createBufferSource();
          src.buffer = buf;
          src.connect(ctx.monitor || ctx.destination);
          src.onended = () => { if (stagePreview === src) stagePreview = null; };
          src.start(); stagePreview = src;
          toast('Playing 4 s spaudiopy StereoStageBus preview (Space or Esc stops it)');
        } catch (e) { toast(e.message, true); }
      },
      onMasterChain: (c) => { remember('Master effects'); st.masterChain = c; audio.setMasterChain(c); updateBar(); },
      onDawExport: () => dawExport(),
      onDawImport: () => dawImport(st.pid, st.S && st.S.version, () => openProjectQuiet(false)),
      onVersions: () => openVersionManager(st.pid) });
    if (rigLayout()) el.prepend(rigSection());
    return;
  }
  renderTrack(el, {
    track: t, values: valuesOf(t), session: st.S, library: st.lib, ctx: audio.ctx, color: colorOf(t), now: () => audio.position(),
    issues: (st.M ? st.M.issues : []).filter((i) => i.stems.includes(t.name)),
    onIssue: goIssue,
    onChange: (patch, o = {}) => edit(t, patch, o), onCommit: commit,
    onMute: () => toggleMute(t),
    onSolo: () => toggleSolo(t),
    onPreviewBypass: () => audio.buildTrack(t),
    onKey: (i, patch) => editKey(t, i, patch),
    onGo: (x) => { audio.seek(x); timeline.setTime(x); refreshMotion(); renderPanel(); },
    onPrint: (tr, act) => printChain(tr, act),
  });
  const tools = h('details', { open: true }, h('summary', {}, t.audio ? 'Recorded file' : 'Notes'),
    t.audio ? h('div', { class: 'note' }, h('div', {}, `${t.audio.file}${t.audio.exists ? '' : ' (missing)'}`), h('div', {}, `source: ${t.audio.source || '?'} · licence: ${t.audio.licence || '?'}`),
      'Its effects, EQ, level and place are saved like any part\'s (mix preset and presets/instruments).') : h('div', { class: 'note' }, `${notesBeats(t).length} notes${isEdited(t) ? ' · edited: heard as a sketch until Render' : ''}`),
    h('div', { class: 'row' }, h('button', { onclick: () => openEditor(t) }, t.audio ? 'Edit clips' : 'Edit notes'),
      isEdited(t) ? h('button', { title: 'Back to the score\'s notes', onclick: () => setNotes(t, origNotes(t), 'notes reset') }, 'Reset notes') : '',
      t.audio ? h('button', { class: st.removeTracks.includes(t.name) ? 'on' : '', title: 'Take this recorded part out of the score on Save (its file and preset stay)',
        onclick: () => { remember(`${t.name}: remove`); commit(); st.removeTracks = st.removeTracks.includes(t.name) ? st.removeTracks.filter((x) => x !== t.name) : [...st.removeTracks, t.name]; updateBar(); renderPanel(); } },
      st.removeTracks.includes(t.name) ? 'Will be removed on Save (undo)' : 'Remove from the score') : ''));
  el.insertBefore(tools, el.children[1] || null);
  if (t.components && t.components.length > 1 && !t.audio) el.insertBefore(layersSection(t), el.children[2] || null);
}

// An environment part's layers (stems/components): level and mute each one and hear it about a second later (the server
// sums the component files with these edits, audio.setComponentMix); Save writes them into the project's environment preset.
function layersSection(t) {
  const apply = () => compApply(t);
  const rows = t.components.map((cm) => {
    const cur = () => (compEdits[t.name] || {})[cm.part] || {};
    const mute = h('button', { class: cur().mute ? 'on' : '', title: 'Take this layer out of the mix', onclick: () => { const m = !cur().mute; compSet(t, cm.part, { mute: m }); const ln = st.S.tracks.find((x) => x.component === cm.stem); if (ln) ln._mute = m; mute.classList.toggle('on', m); apply(); timeline.refreshRows(); } }, 'M');
    return h('div', { class: 'row', style: 'align-items:center;gap:6px;' }, mute,
      slider(cm.part, cur().gain_db || 0, -24, 12, 0.5, ' dB', (x) => compSet(t, cm.part, { gain_db: x }), apply, `${cm.kind || 'layer'}${cm.spatial && cm.spatial.azimuth != null ? ` · ${Math.round(cm.spatial.azimuth)}°` : ''}`));
  });
  const save = h('button', { title: 'Write the levels into the project\'s environment preset (a muted layer is taken out of it; the old preset is backed up)', onclick: () => saveLayers(t) }, 'Save to preset');
  const reset = h('button', { onclick: () => { compEdits[t.name] = {}; for (const c of t.components) { const ln = st.S.tracks.find((x) => x.component === c.stem); if (ln) { ln._mute = false; ln._solo = false; } } apply(); renderPanel(); timeline.refreshRows(); } }, 'Reset');
  return h('details', { open: true }, h('summary', {}, `Layers (${t.components.length})`),
    h('div', { class: 'note' }, 'Level or mute a layer: heard in about a second. Render makes it final.'), ...rows, h('div', { class: 'row' }, save, reset));
}

async function saveLayers(t) {
  const e = compEdits[t.name] || {}, env = (t.instrument || '').replace(/^env:/, '');
  try {
    setBusy(true);
    const r = await api.ambience.start(st.pid, { from: env });
    const p = r.preset;
    if (!Array.isArray(p.layers)) throw new Error('only an ambience made of layers can take these levels (a biome or scene preset: use the Ambience Designer)');
    const shipped = /^a copy of /.test(r.note || '');
    p.layers = p.layers.filter((l) => !(e[l.name] && e[l.name].mute)).map((l) => (e[l.name] && e[l.name].gain_db ? Object.assign({}, l, { gain_db: +((l.gain_db ?? -18) + e[l.name].gain_db).toFixed(2) }) : l));
    const body = { preset: p, overwrite: true };
    if (shipped) { p.name = `${env}_${st.pid}`.slice(0, 40).replace(/[^a-z0-9_]/gi, '_').toLowerCase(); body.assign = t.name; }
    const res = await api.ambience.save(st.pid, body);
    if (!res.ok) throw new Error((res.problems || []).join('; ') || 'not saved');
    toast(`Layers saved to ${res.written[0]}${shipped ? ' (a copy of the shipped preset)' : ''}: Render to bake them in`);
  } catch (err) { toast(err.message || String(err), true); } finally { setBusy(false); }
}

// Print a part's chain for the preview (POST /live/print): the engine plays what the page cannot, once, into a file.
async function printChain(t, act) {
  const v = valuesOf(t);
  const chain = [...(t.fx_preset || []), ...(t.fx_shared || []).flatMap((s) => s.chain), ...(v.fx_mix || [])];
  try {
    if (act === 'toggle') t.fx_print.off = !t.fx_print.off;
    else {
      setBusy(true);
      const r = act === 'clear' ? await api.liveClear(st.pid, t.name) : await api.livePrint(st.pid, t.name, chain);
      t.fx_print = r.state;
      if (act === 'print') toast(`${t.name}: printed ${r.effects} effect(s) in ${r.seconds} s`);
    }
    await audio.reloadStems([t.name], null, { rebuild: true });
  } catch (e) { toast(`${t.name}: ${e.message || e}`, true); } finally { setBusy(false); renderPanel(); }
}

// ------------------------------------------------------------------------------------------------ projects
async function loadProjects(selectId) {
  st.projects = await api.projects();
  const sel = $('project');
  const groups = { opened: 'Opened', recent: 'Recent', scan: 'Found in project folders' };
  const opt = (p) => h('option', { value: p.id, title: p.path }, p.film
    ? `${p.film.cue}${p.title && p.title !== p.name ? ` · ${p.title}` : ''}${p.film.has_video ? '' : ' · no picture yet'}`
    : `${p.title}${p.title !== p.name ? ` (${p.name})` : ''}${p.has_stems ? '' : ' · notes only'}${p.in_skill ? '' : ' · external'}`);
  // a film's cues sit together under the film's name, whichever list found it
  const films = new Map();
  for (const p of st.projects) if (p.film && !films.has(p.film.path)) films.set(p.film.path, { title: p.film.title, cues: [] });
  for (const p of st.projects) if (p.film) films.get(p.film.path).cues.push(p);
  // older folders (scores, no manifest) and broken manifests are listed apart: choosing one asks before anything opens
  const shut = st.projects.filter((p) => !p.openable);
  const optShut = (p) => h('option', { value: p.id, title: [p.path, ...(p.problems || [])].join('\n') },
    `${p.title}${p.title !== p.name ? ` (${p.name})` : ''} · ${p.status === 'not_adopted' ? 'old, adopt to open' : 'broken manifest'}`);
  sel.replaceChildren(h('option', { value: '' }, st.projects.length ? 'Choose a project…' : 'No projects found: open a folder'),
    ...[...films.values()].map((f) => h('optgroup', { label: `Film: ${f.title}` }, ...f.cues.filter((p) => p.openable).map(opt))),
    ...Object.entries(groups).map(([k, label]) => {
      const ps = st.projects.filter((p) => p.source === k && !p.film && p.openable);
      return ps.length ? h('optgroup', { label }, ...ps.map(opt)) : null;
    }),
    shut.filter((p) => p.status === 'not_adopted').length ? h('optgroup', { label: 'Older projects (adopt to open)' }, ...shut.filter((p) => p.status === 'not_adopted').map(optShut)) : null,
    shut.filter((p) => p.status !== 'not_adopted').length ? h('optgroup', { label: 'Broken manifests' }, ...shut.filter((p) => p.status !== 'not_adopted').map(optShut)) : null);
  if (selectId) sel.value = selectId;
  requestAnimationFrame(fitBar);
}

let openSeq = 0;
// Open a folder from the page (the box, the folder browser, an older entry in the list). An older project is never
// opened silently: the server answers "Old project, adopt it?" and the person decides. A broken manifest is shown
// with its errors. Returns the id that opened, or null.
async function openFolder(path) {
  let r = await api.open(path);
  if (r.kind === 'old') {
    const f = r.folder || {};
    const yes = await choose(r.question || 'Old project, adopt it?', h('div', {},
      h('p', {}, `"${f.title || f.name || path}" has scores but no project manifest (project.mgproj.json), so this DAW does not treat it as a project yet.`),
      h('p', {}, 'Adopting writes the manifest: a new id, the title and kind, and the tags from its metadata.json (that file is folded in and removed; a copy stays in .mgproj_backups/). Nothing else in the folder changes.'),
      h('p', { class: 'sub' }, 'The output licence is left unchosen: the plan step asks you before the next render.'),
      h('p', { class: 'sub' }, f.path || path)),
    [{ label: 'Not now', value: null }, { label: 'Adopt it', value: 'yes', primary: true }]);
    if (yes !== 'yes') return null;
    r = await api.adopt(path);
    toast(`Adopted ${(r.adopted || []).length || 1} project(s)`);
  }
  if (r.kind === 'broken') {
    await choose('This project\'s manifest is broken', h('div', {},
      h('p', {}, 'project.mgproj.json does not match its schema, so the project does not open. Fix these, then open it again:'),
      h('ul', { class: 'pv-checks' }, ...(r.problems || []).map((t) => h('li', { class: 'bad' }, t))),
      h('p', { class: 'sub' }, `python scripts/project_manifest.py check "${(r.folder || {}).path || path}"`)), [{ label: 'Close', value: null }]);
    return null;
  }
  const id = r.kind === 'root' ? (r.projects.find((p) => p.openable) || {}).id : r.project.id;
  toast(r.kind === 'project' ? `Opened ${r.project.title}` : r.kind === 'film' ? `Opened the film ${r.film.title || ''}: ${r.projects.length} cue(s)`
    : `Added ${r.projects.length} project(s) from that folder`);
  await loadProjects(id);
  if (r.kind !== 'root' && id) openProject(id);
  return id || null;
}

async function openProject(pid, score) {
  if (!pid) return;
  const entry = (st.projects || []).find((p) => p.id === pid);
  if (entry && !entry.openable) {                    // older or broken: ask, never open silently
    $('project').value = st.pid || '';
    try { await openFolder(entry.path); } catch (err) { toast(err.message, true); }
    return;
  }
  const back = () => { $('project').value = st.pid; if (st.S) $('score').value = st.S.score_file; };
  if (changed() && !confirm('Leave this project? Unsaved changes are dropped.')) { back(); return; }
  if (studio && pid !== st.pid && !(await studio.beforeProject())) { back(); return; }
  const seq = ++openSeq;
  const prevPid = st.pid;
  audio.stop();
  setBusy('Loading project…');
  histStore.pause(60000);
  try {
    const [S, lib, lays] = await Promise.all([api.session(pid, score), st.lib ? st.lib : api.fxLibrary(), api.layouts(pid).catch(() => null)]);
    if (seq !== openSeq) return;
    st.layouts = lays ? lays.layouts : []; st.c = lays ? lays.c : 343; st.install = {}; st.fix = null; renderFixBar();
    const wantRig = localStorage.getItem('mixer.rig') || null;
    st.rigName = st.layouts.some((l) => l.name === wantRig) ? wantRig : null; audio.rigSpec = rigSpec();
    compEdits = {};
    rendercache.sweepOnce(pid);            // the render cache keeps this project's entries and drops every other project's
    st.pid = pid; st.S = S; st.lib = lib; st.edits = {}; st.sceneEdits = {}; st.mixEdits = {}; pathCache.clear(); clearHistory(); st.selected = null; st.ab = false;
    st.noteEdits = {}; st.scoreMeta = {}; st.removeTracks = []; st.lanePreview = null; clock = createClock(S); adoptLegacyLanes(S);
    keyInfo = null; keyAsk++; if ((S.chords || []).length) refreshKey();
    st.origMaster = S.mix.master_fx || []; st.masterChain = null; audio.masterChain = st.origMaster;
    st.tel = null;
    localStorage.setItem('mixer.pid', pid);
    history.replaceState(null, '', `?${new URLSearchParams(Object.assign(Object.fromEntries(new URLSearchParams(location.search)), { project: pid }))}`);
    if (editor) { editor.setTrack(null, []); $('edname').textContent = ''; }
    if (studio && pid !== prevPid) studio.reset();
    if (fxPanel) fxPanel.reset();
    await audio.load(S, lib, valuesOf);
    if (seq !== openSeq) return;
    // the page is usable now: the parts, the timeline and the stage draw at once, and the stems stream in behind them
    // (play waits for them by itself, audio.play)
    setBusy(null);
    streamStems(seq);
    if (S.telemetry_available) api.telemetry(pid).then((tel) => { if (seq === openSeq) { st.tel = tel; $('telemetry').hidden = true; computeMess(); } }).catch(() => {});
    pushOverrides();
    stage.setData(S.tracks, placeNow, colorOf, S.space); orbitSync();
    drawSpeakers(); stage.setFocus(null); st.hover = null;
    refreshMotion(true);
    timeline.fit();
    if (film && pid !== prevPid) film.load(pid);   // the picture: its own fetch, the mix does not wait for it
    if (spotting && pid !== prevPid) spotting.load((st.projects.find((p) => p.id === pid) || {}).film ? pid : null);   // only a film's cue has a cue sheet (the server answers 400 for any other)
    refreshBrowser();
    computeMess(); select(null); updateBar();
    $('stagekind').textContent = `${stage.kind === '3d' ? '3D' : 'top view'}${rigLayout() ? ` · on ${rigLayout().label} (${rigLayout().name})` : ''}`;
    const sc = $('score'), list = S.scores || [];
    sc.replaceChildren(...list.map((x) => h('option', { value: x.file, title: `${x.tracks} parts · ${x.notes} notes` }, `${x.file}${x.title ? ` — ${x.title}` : ''}`)));
    sc.value = S.score_file || ''; sc.hidden = list.length < 1;      // show the score being mixed even when it is the only one
    $('title').textContent = S.title || S.name;
    $('meta').textContent = [S.key && `${S.key} ${S.mode || ''}`, S.bpm && `${S.bpm} bpm`, S.duration_s && fmt(S.duration_s),
      `${S.tracks.length} parts`, S.path].filter(Boolean).join(' · ');
    const w = S.warnings || [];
    $('warn').textContent = w.length ? `⚠ ${w.length}` : ''; $('warn').title = w.join('\n');
    const hasStems = S.tracks.some((t) => t.stem);
    $('telemetry').hidden = !hasStems || !!st.tel;
    renderTransport(); mixerView && mixerView.build();
    if (!audio.loading) showMode();
    requestAnimationFrame(fitBar);
    await bringBackHistory(pid, seq);
  } catch (e) { toast(e.message, true); console.error(e); histStore.resume(); }
  if (seq === openSeq) setBusy(null);
}

function showMode() {
  $('mode').textContent = audio.mode === 'stems' ? 'Stems' : 'Sketch (notes)';
  $('mode').title = audio.mode === 'stems' ? 'Playing the rendered stems through the preview chain' : 'No stems yet: a simple sketch of each part from its notes. Render to hear the real instruments.';
  $('mode').classList.remove('loading'); $('mode').style.removeProperty('--p');
}
// the stems of the project just opened, in the background: the bar's mode pill fills as they land, the timeline redraws
// each part as its audio arrives, and a newer project stops the drawing (audio.js drops the superseded buffers)
let stemDraw = 0;
async function streamStems(seq) {
  const pill = $('mode');
  const progress = (i, n) => {
    if (seq !== openSeq) return;
    pill.classList.add('loading'); pill.textContent = `Loading audio ${i}/${n}`; pill.style.setProperty('--p', `${Math.round((i / Math.max(1, n)) * 100)}%`);
    pill.title = 'The page works while the stems load; Play starts when they are in';
    const now = performance.now();
    if (now - stemDraw > 150) { stemDraw = now; timeline && timeline.draw(); }
  };
  try { await audio.loadAll(progress); } catch (e) { console.warn('stems', e); }
  if (seq !== openSeq) return;
  showMode(); timeline && timeline.draw(); mixerView && !$('dock-mixer').hidden && mixerView.build();
}

// ------------------------------------------------------------------------------------------------ save / render
function payload(dry) {
  const clean = (c) => (c || []).filter((x) => !x._bypass).map((x) => { const y = Object.assign({}, x); delete y._bypass; return y; });
  const tracks = {};
  for (const [name, e] of Object.entries(st.edits)) {
    tracks[name] = {};
    for (const k of EDIT_KEYS) if (k in e) tracks[name][k] = k === 'fx_mix' ? clean(e[k]) : k === 'eq_mix' ? clean(e[k]) : e[k];
  }
  const p = { dry_run: dry, tracks, score: st.S.score_file, base_version: st.S.version };
  if (Object.keys(st.sceneEdits).length) p.scenes = st.sceneEdits;
  if (Object.keys(st.mixEdits).length) p.mix_settings = st.mixEdits;
  if (st.masterChain) p.master_fx = clean(st.masterChain);
  const notes = {};
  for (const [name, arr] of Object.entries(st.noteEdits)) {
    const t = st.S.tracks.find((x) => x.name === name);
    notes[name] = arr.map((n) => [+n.t.toFixed(4), +n.d.toFixed(4), n.p, n.v, n.idx ?? null, t && t.audio ? +(n.off || 0).toFixed(4) : null, n.art || null, n.kw || null]);
  }
  if (Object.keys(notes).length) p.notes = notes;
  if (Object.keys(st.scoreMeta).length) p.score_meta = st.scoreMeta;
  if (st.removeTracks.length) p.remove_tracks = st.removeTracks;
  return p;
}

// the edit state a save sent, per map: after it lands, only the entries still equal to what was sent are cleared, so an
// edit made while the save was on its way stays (and stays unsaved)
function sentState() { return JSON.parse(JSON.stringify({ edits: st.edits, sceneEdits: st.sceneEdits, mixEdits: st.mixEdits, noteEdits: st.noteEdits, scoreMeta: st.scoreMeta, masterChain: st.masterChain, removeTracks: st.removeTracks })); }
function clearSent(sent) {
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  for (const k of ['edits', 'sceneEdits', 'mixEdits', 'noteEdits', 'scoreMeta']) {
    for (const key of Object.keys(st[k])) if (key in sent[k] && same(st[k][key], sent[k][key])) delete st[k][key];
  }
  if (same(st.masterChain, sent.masterChain)) st.masterChain = null;
  st.removeTracks = st.removeTracks.filter((n) => !sent.removeTracks.includes(n));
}
// a score-level edit (notes, humanize, library profile, dryness) changes what the engine renders for that part
const SCORE_KEYS = ['humanize_cfg', 'library_profile', 'input_dryness', 'articulation_map', 'takes', 'comp_regions'];

let saving = false;
async function save(force = false) {
  if (!changed()) return toast('Nothing to save');
  if (saving) return toast('A save is already on its way');
  saving = true;
  try {
    // the plan the user confirms and the save that writes are the same payload, captured once: an edit made while the
    // plan is shown is not written (it stays unsaved, and is kept by clearSent)
    const sent = sentState();
    const writePayload = Object.assign(payload(false), force ? { force: true } : {});
    let plan;
    try { plan = await api.save(st.pid, Object.assign({}, writePayload, { dry_run: true })); } catch (e) {
      if (e.data && e.data.conflict) return conflict(e.data);
      throw e;
    }
    const ok = plan.ok && plan.changes.length;
    const warn = plan.warnings || [];
    // a refusal with a one-click way out: the fix changes the page's edits, the dialog closes and the save runs again
    let refix = null;
    const fixFor = (p) => {
      const m = /^(.+?): a hybrid preset holds placement, never a level/.exec(p), ed = m && st.edits[m[1]];
      if (!ed) return '';
      const tr = st.S.tracks.find((x) => x.name === m[1]), dv = +((+ed.gain_db || 0) - (+(tr && tr.gain_db) || 0)).toFixed(1);
      const go = (f) => { refix = () => { f(); if (!Object.keys(ed).length) delete st.edits[m[1]]; }; $('modal').querySelector('.row.end button').click(); };
      return h('div', { class: 'fixrow' }, h('span', { class: 'what' }, 'This instrument is a blend of layers, so it has no volume of its own. Fix:'),
        'gain_db' in ed && dv ? h('button', { title: 'Every layer moves by the same amount, so the blend sounds the same, only louder or softer',
          onclick: () => go(() => { ed.level_to_layers = dv; }) }, `Turn every layer ${dv > 0 ? 'up' : 'down'} by ${Math.abs(dv)} dB`) : '',
        h('button', { title: 'Keep your other changes and drop the volume, room send and width change on this part',
          onclick: () => go(() => { for (const k of ['gain_db', 'send', 'widen', 'level_to_layers']) delete ed[k]; }) }, 'Save without the level change'));
    };
    const body = h('div', {},
      plan.problems.length ? h('div', { class: 'note warn issue' }, h('b', {}, 'The engine refuses these:'), h('ul', {}, ...plan.problems.map((p) => h('li', {}, p, fixFor(p))))) : '',
      warn.length ? h('div', { class: 'note warn' }, h('b', {}, 'Check before writing:'), h('ul', {}, ...warn.map((p) => h('li', {}, p)))) : '',
      plan.changes.length ? h('table', { class: 'changes' }, h('tr', {}, h('th', {}, 'File'), h('th', {}, 'Setting'), h('th', {}, 'Was'), h('th', {}, 'Becomes')),
        ...plan.changes.map((c) => h('tr', {}, h('td', {}, c.file), h('td', {}, c.key), h('td', {}, short(c.old)), h('td', {}, short(c.new))))) : h('div', { class: 'note' }, 'No file would change.'),
      h('div', { class: 'note' }, 'Every file is backed up to .ui_backups/ in the project before it is written.'));
    const yes = await modal('Save to the project presets', body, ok ? 'Write files' : null);
    if (!yes && refix) { refix(); updateBar(); saving = false; return save(force); }
    if (!yes) return;
    const editedTracks = Array.from(new Set([
      ...Object.keys(sent.noteEdits || {}),
      ...Object.keys(sent.edits || {}).filter((k) => sent.edits[k] && SCORE_KEYS.some((x) => x in sent.edits[k])),
    ]));
    let res;
    try { res = await api.save(st.pid, writePayload); } catch (e) {
      if (e.data && e.data.conflict) return conflict(e.data);
      if (e.data && e.data.problems) return toast(e.data.problems.join('; '), true);
      throw e;
    }
    toast(`Saved ${res.written.length} file(s)`);
    const keep = st.selected;
    clearSent(sent);
    await openProjectQuiet(keep);
    // the steps were made on the files before this save: undoing one now would write the old notes back over the new
    // ones. A save starts a new history (the file goes when nothing is left to keep)
    clearHistory(); updateBar();
    if (res.written.some((f) => f.startsWith('scores/'))) {
      // tempo, meter or key: every part moves. Automation, modifiers and routing change no stem: the mix plays them
      const tempoOrKey = Object.keys(sent.scoreMeta || {}).filter((k) => !['automation', 'modifiers', 'macros', 'buses', 'routing', 'chords', 'patterns', 'frozen'].includes(k)).length;
      if (tempoOrKey || editedTracks.length) await refreshStems(tempoOrKey ? [] : editedTracks);
    }
  } catch (e) { toast(e.message, true); } finally { saving = false; }
}

// the files changed on disk since this page loaded them: reload (drops the page's edits) or write over them
async function conflict(d) {
  const r = await choose('The project changed on disk', h('div', {},
    h('p', {}, (d.problems || []).join(' ')),
    h('p', {}, 'Reload shows what is on disk now and drops your unsaved changes. Save anyway writes your changes over it; a note edit may then land on a note that moved.')),
  [{ label: 'Cancel', value: null }, { label: 'Reload', value: 'reload' }, { label: 'Save anyway', value: 'force', danger: true }]);
  if (r === 'reload') {
    st.edits = {}; st.sceneEdits = {}; st.mixEdits = {}; st.masterChain = null; st.noteEdits = {}; st.scoreMeta = {}; st.removeTracks = []; clearHistory();
    await openProjectQuiet(st.selected);
  } else if (r === 'force') { saving = false; await save(true); }
}

// re-render the stems a save changed, then hear them. The render can take longer than anyone waits at a busy overlay:
// after a minute the overlay goes and the job is followed in the background until it ends, whatever it takes.
async function refreshStems(tracks) {
  if (!st.pid || !st.S) return;
  const pid = st.pid;
  let job, busy = true;
  const label = tracks && tracks.length ? `Refreshing stems (${tracks.join(', ')})…` : 'Refreshing stems…';
  try {
    setBusy(label);
    job = await api.render(pid, { draft: true, score: st.S.score_file, stems_only: true, tracks: tracks && tracks.length ? tracks : undefined });
    const t0 = Date.now(), DEADLINE = 2 * 3600e3;  // a stem render that runs past two hours is reported, not followed forever
    for (let wait = 500; ; wait = Math.min(5000, wait * 1.25)) {
      await new Promise((r) => setTimeout(r, wait));
      if (busy && Date.now() - t0 > 60000) { busy = false; setBusy(null); toast('Still rendering the stems: they refresh by themselves when the render ends'); }
      if (Date.now() - t0 > DEADLINE) { toast('The stem render has run for two hours: stems not refreshed. Check the render log, or render again', true); break; }
      let j;
      try { j = await api.job(job.id); } catch { continue; }   // a hiccup of the API: keep following until the deadline
      if (j.state === 'running') continue;
      if (st.pid !== pid) break;                    // another project is open now: nothing of this one to reload
      if (j.state === 'done') {
        const targetTracks = tracks && tracks.length ? tracks : (st.S.tracks || []).filter((t) => t.stem).map((t) => t.name);
        await audio.reloadStems(targetTracks);
        toast('Stems refreshed');
      } else {
        toast('Stem refresh failed: see the render log', true);
      }
      break;
    }
  } catch (e) { toast('Stem refresh failed: ' + e.message, true); }
  if (busy) setBusy(null);
}

// one layer of a hybrid (or one voice of a modelled instrument), edited where the timeline groups it under its part:
// level, mute, transpose, pan and its key / velocity / expression zones, saved in the preset (presetlib.save checks it)
async function editZone(t, i) {
  const kind = t.preset && t.preset.kind, name = String(t.preset && t.preset.path || '').split(/[\\/]/).pop().replace(/\.json$/, '');
  if (!name || !['hybrids', 'instruments'].includes(kind)) { toast('This part has no preset file to edit', true); return; }
  let r;
  try { r = await api.presets.open(st.pid, kind, name); } catch (e) { toast(e.message, true); return; }
  const P = r.preset, hyb = kind === 'hybrids', list = hyb ? P.layers : P.voices, z = list && list[i];
  if (!z) { toast('That layer is no longer in the preset', true); return; }
  const K = hyb ? { keys: 'pitch_range', vels: 'vel_range', exprs: 'expr_range' } : { keys: 'keys', vels: 'vels', exprs: 'exprs' };
  const num = (v, lo, hi, step = 1) => h('input', { type: 'number', value: v ?? '', min: lo, max: hi, step, style: 'width:64px' });
  const pair = (k) => { const v = z[K[k]] || [0, 127]; return [num(v[0], 0, 127), num(v[1], 0, 127)]; };
  const f = { gain: num(z.gain_db ?? 0, -40, 12, 0.5), pan: num(z.pan ?? 0, -1, 1, 0.05), tr: num(z.transpose ?? 0, -36, 36),
    mute: h('input', { type: 'checkbox', checked: !!z.mute }), keys: pair('keys'), vels: pair('vels'), exprs: pair('exprs') };
  const row = (label, ...els) => h('div', { class: 'row' }, h('span', { style: 'width:110px' }, label), ...els);
  const body = h('div', {},
    h('p', { class: 'note' }, `${t.name} plays ${kind === 'hybrids' ? 'hybrid' : 'instrument'} ${name}. These change ${hyb ? 'this layer' : 'this voice'} in the preset; a render plays them.`),
    row('Level (dB)', f.gain), row('Pan', f.pan), hyb ? row('Transpose', f.tr) : '', hyb ? row('Muted', f.mute) : '',
    row('Keys', ...f.keys), row('Velocity', ...f.vels), row('Expression', ...f.exprs),
    studio ? h('p', {}, h('button', { title: 'Every option of this preset (envelopes, filter, modulation, effects, model physics), opened at this ' + (hyb ? 'layer' : 'voice'),
      onclick: () => { const m = $('modal'); if (m) m.hidden = true; studio.open('instrument', { from: name, keep: true, goto: `${hyb ? 'layer' : 'voice'}${i}` }); } }, 'Every option: open in the designer')) : '');
  if (!(await modal(`${hyb ? 'Layer' : 'Voice'}: ${z.name || i + 1}`, body, 'Save'))) return;
  const setNum = (k, el, dflt) => { const v = parseFloat(el.value); if (!Number.isFinite(v) || v === dflt) delete z[k]; else z[k] = v; };
  setNum('gain_db', f.gain, 0); setNum('pan', f.pan, 0);
  if (hyb) { setNum('transpose', f.tr, 0); if (f.mute.checked) z.mute = true; else delete z.mute; }
  for (const k of ['keys', 'vels', 'exprs']) {
    const a = Math.round(+f[k][0].value), b = Math.round(+f[k][1].value);
    if (!Number.isFinite(a) || !Number.isFinite(b) || (a <= 0 && b >= 127)) delete z[K[k]]; else z[K[k]] = [Math.max(0, Math.min(a, b)), Math.min(127, Math.max(a, b))];
  }
  const save = (extra) => api.presets.save(st.pid, { kind, name, preset: P, from: name, ...extra });
  try {
    let res = await save({});
    if (!res.ok && res.exists) {
      if (!(await modal('Save this preset in the project?', h('p', {}, res.problems.join(' ')), 'Save it'))) return;
      res = await save({ overwrite: true });
    }
    if (!res.ok) { toast(res.problems.join(' · '), true); return; }
    toast(`Saved ${res.file}: render to hear the change`);
    await openProjectQuiet(t.name);
  } catch (e) { toast(e.message, true); }
}
async function openProjectQuiet(keep) {
  const pos = audio.position();
  const S = await api.session(st.pid, st.S && st.S.score_file);
  // a master chain edited while a save was on its way is still unsaved: keep hearing it
  st.S = S; pathCache.clear(); st.origMaster = S.mix.master_fx || []; audio.masterChain = st.masterChain || st.origMaster; clock = createClock(S);
  for (const n of Object.keys(st.noteEdits)) if (!S.tracks.some((t) => t.name === n)) delete st.noteEdits[n];
  if (S.telemetry_available) { try { st.tel = await api.telemetry(st.pid); } catch { /* */ } }
  const bufs = audio.buffers;
  await audio.load(S, st.lib, valuesOf);
  audio.buffers = bufs; audio.pos0 = pos; audio.syncWasmStems();
  if (audio.mode === 'stems' && !bufs.size) await audio.loadStems();
  await audio.loadAudioClips(); pushOverrides(); renderTransport(); mixerView && mixerView.build();
  stage.setData(S.tracks, placeNow, colorOf, S.space); orbitSync();
  drawSpeakers();
  refreshMotion(true);
  computeMess(); select(S.tracks.find((t) => t.name === keep) || null); updateBar();
  refreshBrowser();
}
// the Browser's list is read again after the project changes (a render writes stems, a place adds a recorded part)
function refreshBrowser() {
  if (!browser) return;
  browser.forget();
  if (view.dock && view.tab === 'browser') browser.load(); else browser.paint();
  if (renderView && view.dock && view.tab === 'render') renderView.show();
  if (instBrowser) { instBrowser.forget(); if (view.dock && view.tab === 'instruments') instBrowser.load(); else instBrowser.paint(); }
}

// A part played by another instrument: the score is written by the server (backed up), so unsaved edits are saved first
// and the project is read again. `sfz` is the {library, instrument} block of a library instrument, or null.
// A voice preset on a recorded part (voicepanel.py): the part becomes a voice part with that repair, tone and loudness.
async function applyVoice(t, name) {
  if (!st.pid) return null;
  t = t || (st.S && st.selected && st.S.tracks.find((x) => x.name === st.selected));
  if (!t) { toast('Select a recorded voice part first, or drag the preset onto it', true); return null; }
  if (changed()) { await save(); if (changed()) { toast('Save or undo the open edits first, then try again', true); return null; } }
  try {
    await api.voice.apply(st.pid, { track: t.name, preset: name, score: st.S && st.S.score_file });
    toast(`${t.name} now uses the ${name.replace(/_/g, ' ')} voice preset; render to hear it`);
    await openProjectQuiet(t.name);
    return true;
  } catch (e) { toast(e.message, true); return null; }
}

// Move a recording to another lane (voice, music, sfx, ambience); the choice is saved on the part as the person's.
async function moveLane(t, lane) {
  if (!st.pid || !t) return null;
  if (changed()) { await save(); if (changed()) { toast('Save or undo the open edits first, then try again', true); return null; } }
  try {
    const r = await api.voice.lane(st.pid, { track: t.name, lane, score: st.S && st.S.score_file });
    toast(r.note || `${t.name} moved to the ${lane} lane`);
    await openProjectQuiet(t.name);
    return r;
  } catch (e) { toast(e.message, true); return null; }
}

async function assignInstrument(t, value, sfz) {
  if (!st.pid || !t) return null;
  if (t.audio) { toast(`${t.name} plays a recording; it has no instrument to change`, true); return null; }
  if (changed()) { await save(); if (changed()) { toast('Save or undo the open edits first, then try again', true); return null; } }
  try {
    const r = await api.assignInstrument(st.pid, { track: t.name, instrument: value, score: st.S && st.S.score_file, ...(sfz ? { sfz } : {}) });
    toast(`${t.name} now plays ${value}`);
    await openProjectQuiet(t.name);
    return r;
  } catch (e) { toast(e.message, true); return null; }
}

async function render() {
  if (st.renderJob && st.renderJob.state === 'running') { renderDlg.open({ owner: `job:${st.renderJob.id}` }); return; }   // it is running: show it
  const draft = h('input', { type: 'checkbox', checked: true });
  const go = await modal('Render with the engine', h('div', {},
    h('div', { class: 'note' }, 'Runs scripts/pipeline.py on this project\'s score: stems, mix, master and the quality gate. Saved presets are used — save first if you want your changes in it.'),
    h('label', {}, draft, ' Draft (faster: skips tier-2 rows and does not publish to out/)')), 'Start render');
  if (!go) return;
  if (changed()) toast('Unsaved changes are not in this render', true);
  try {
    const job = await api.render(st.pid, { draft: draft.checked, score: st.S.score_file });
    const pid = st.pid, score = st.S.score_file;
    st.renderJob = { id: job.id, state: 'running' };
    const owner = `job:${job.id}`;
    renderDlg.open({ owner, title: 'Render', sub: `${st.S.title || st.S.name || pid}${draft.checked ? ' · draft' : ''}`, started: job.started });
    const poll = setInterval(async () => {
      let j;
      try { j = await api.job(job.id); } catch { return; }
      if (st.renderJob && st.renderJob.id === job.id) st.renderJob.state = j.state;
      if (j.state === 'running') { renderDlg.update(j, owner); return; }
      clearInterval(poll);
      await renderDlg.finish(j, owner);
      toast(j.state === 'done' ? 'Render finished: reloading stems' : 'Render failed: the render window has the gate and the log', j.state !== 'done');
      if (j.state === 'done' && st.pid === pid) await openProject(pid, score);
    }, 1500);
  } catch (e) { toast(e.message, true); }
}

async function telemetry() {
  setBusy('Measuring stems…');
  try { await api.computeTelemetry(st.pid); st.tel = await api.telemetry(st.pid); $('telemetry').hidden = true; audio.rebuildAll(); computeMess(); toast('Stem measurements ready'); }
  catch (e) { toast(e.message, true); }
  setBusy(null);
}

// ------------------------------------------------------------------------------------------------ transport
// BAR · TIME · BPM · METER · KEY. The tempo and the key are the score's: a change is written on Save and heard in the
// real instruments after a render (the preview's stems were rendered at the old ones).
function tempoAt(x) { const ts = (st.S && st.S.grid && st.S.grid.tempos) || []; let b = st.S ? st.S.bpm : 120; for (const p of ts) if (p.t <= x + 1e-6) b = p.bpm; return b; }
function keyNow() { return { key: st.scoreMeta.key ?? (st.S && st.S.key), mode: st.scoreMeta.mode ?? (st.S && st.S.mode) }; }
function scalePcs() {
  const th = st.S && st.S.theory, k = keyNow();
  if (!th || !k.key || !th.modes[k.mode]) return null;
  const root = th.pcs[k.key];
  return new Set(th.modes[k.mode].map((x) => (root + Math.round(x)) % 12));
}
function renderTransport() {
  if (!st.S) return;
  const k = keyNow();
  $('tkey').textContent = k.key ? `${k.key} ${(k.mode || '').replace(/_/g, ' ')}` : '—';
  $('tkeycell').classList.toggle('pending', 'key' in st.scoreMeta || 'mode' in st.scoreMeta);
  $('tbpmcell').classList.toggle('pending', 'bpm' in st.scoreMeta);
  $('tmetercell').classList.toggle('pending', 'meter_plan' in st.scoreMeta);
  tickTransport(true);
}
let lastBar = '';
const metro = createMetronome(audio);
let countInBars = 0; // count-in bars before playback (module: metronome.js)
function tickTransport(force) {
  if (!st.S) return;
  const x = viewPos(), b = clock.beat(x), lab = clock.label(b);
  if (lab !== lastBar || force) {
    lastBar = lab; $('tbar').textContent = lab;
    const bar = clock.barAt(b); $('tmeter').textContent = `${bar.num}/${bar.den}`;
    $('tbpm').textContent = 'bpm' in st.scoreMeta ? `${st.scoreMeta.bpm}` : `${Math.round(tempoAt(x) * 10) / 10}`;
  }
}
function editBpm() {
  if (!st.S) return;
  const cell = $('tbpmcell'), was = st.scoreMeta.bpm ?? st.S.bpm;
  const inp = h('input', { type: 'number', value: was, min: 20, max: 400, step: 1, style: 'width:64px' });
  const done = (ok) => {
    if (ok && +inp.value !== +was) {
      remember('Tempo'); commit();
      if (+inp.value === +st.S.bpm) delete st.scoreMeta.bpm; else st.scoreMeta.bpm = Math.max(20, Math.min(400, +inp.value));
      toast('Tempo is written to the score on Save; the stems keep the old tempo until a render');
    }
    cell.replaceChildren(h('b', { id: 'tbpm', class: 'mono' }, ''), h('i', {}, 'BPM')); updateBar(); renderTransport();
  };
  inp.addEventListener('keydown', (e) => { e.stopPropagation(); if (e.key === 'Enter') done(true); if (e.key === 'Escape') done(false); });
  inp.addEventListener('blur', () => done(true));
  cell.replaceChildren(inp, h('i', {}, 'BPM')); inp.focus(); inp.select();
}
async function editScoreKey() {
  if (!st.S || !st.S.theory) return;
  const th = st.S.theory, k = keyNow();
  const ks = h('select', {}, ...th.names.map((n) => h('option', { value: n }, n)));
  const ms = h('select', {}, ...Object.keys(th.modes).map((m) => h('option', { value: m }, m.replace(/_/g, ' '))));
  ks.value = th.names.includes(k.key) ? k.key : th.names.find((n) => th.pcs[n] === th.pcs[k.key]) || 'C'; ms.value = k.mode || 'major';
  const tr = h('input', { type: 'checkbox' });
  const body = h('div', {},
    h('div', { class: 'note' }, 'The key and scale the score declares (theory.MODES). The piano roll shades the notes of the scale.'),
    h('label', { class: 'ctl' }, h('span', { class: 'lbl' }, 'Key'), ks), h('label', { class: 'ctl' }, h('span', { class: 'lbl' }, 'Scale'), ms),
    h('label', {}, tr, ' Move the pitched notes to the new key (nearest way; drums, recordings and effects stay)'),
    h('div', { class: 'note warn' }, 'A key change is a composition change: it is written to the score on Save and heard after a render.'));
  if (!await modal('Key and scale', body, 'Set')) return;
  remember('Key and scale'); commit();
  const was = { key: st.S.key, mode: st.S.mode };
  const meta = Object.assign({}, st.scoreMeta);
  if (ks.value !== was.key) meta.key = ks.value; else delete meta.key;
  if (ms.value !== was.mode) meta.mode = ms.value; else delete meta.mode;
  const d = ((th.pcs[ks.value] - th.pcs[was.key || 'C']) % 12 + 12) % 12, semis = d > 6 ? d - 12 : d;
  if (tr.checked && semis) meta.transpose = semis; else delete meta.transpose;
  if (meta.transpose) { meta.key = ks.value; meta.mode = ms.value; }
  st.scoreMeta = meta; updateBar(); renderTransport(); editor && editor.draw(); refreshKey();
}

// ------------------------------------------------------------------------------------------------ panels
// The Layout menu (workspace.js) says which panels show and their sizes; shell.js builds the grid, fits the bar and
// owns the splitters and the bar's menus.
let panels = null, browser = null, instBrowser = null, renderView = null, renderDlg = null, pluginMgr = null, modView = null, patternView = null, clipEditor = null, lanesDialog = null;
const ws = createWorkspace($('layoutmenu'), (v, fresh) => {
  layout(); if (fresh && v.dock) showDock(v.tab || 'editor');
  if (panels) panels.sync();
  $('filmbtn').classList.toggle('on', !!v.film);
});
const view = ws.view;
$('filmbtn').classList.toggle('on', !!view.film);
const shell = createShell(ws, () => { timeline && timeline.draw(); editor && editor.draw(); });
const layout = () => shell.layout(), fitBar = () => shell.fitBar();

function showDock(tab) {
  if (tab === 'design') tab = 'editor';                 // the Instrument designer is a full-screen view now (studio.js)
  if (!view.dock) ws.change({ dock: 1 });
  ws.setTab(tab);
  document.querySelectorAll('.dock-tabs button[data-tab]').forEach((b) => b.classList.toggle('on', b.dataset.tab === tab));
  document.querySelectorAll('.dock-body').forEach((d) => { d.hidden = d.dataset.tab !== tab; });
  if (tab === 'mixer' && mixerView) mixerView.build();
  if (tab === 'editor' && editor) requestAnimationFrame(() => editor.draw());
  if (fxPanel) { if (tab === 'fx' && st.S) fxPanel.show(); else fxPanel.hide(); }
  if (tab === 'picture' && lanes) requestAnimationFrame(() => lanes.draw());
  if (tab === 'spotting' && spotting) requestAnimationFrame(() => spotting.draw());
  if (tab === 'browser' && browser) browser.load();
  if (tab === 'instruments' && instBrowser) instBrowser.load();
  if (tab === 'render' && renderView) renderView.show();
  if (tab === 'plugins' && pluginMgr) pluginMgr.show();
  if (tab === 'mods' && modView) modView.show();
  if (tab === 'pattern' && patternView) { patternView.show(); refreshKey(); }
  if (panels) panels.sync();
}

// ------------------------------------------------------------------------------------------------ a recorded part
async function dawExport() {
  setBusy('Exporting DAWproject…');
  try { const r = await api.dawExport(st.pid, { score: st.S.score_file }); toast(`DAWproject written: ${r.file}. Download it from Export, drop into OpenDAW, run opendaw_add_room_reverb.ts on the Room bus.`); } catch (e) { toast(e.message, true); }
  setBusy(null);
}
function exportEdits() {
  const blob = new Blob([JSON.stringify(payload(true), null, 2)], { type: 'application/json' });
  h('a', { href: URL.createObjectURL(blob), download: `${(st.S || {}).name || 'mix'}_edits.json` }).click();
}
// in and out of the project (transfer.js): what it needs from the page
const txCb = {
  pid: () => st.pid, dirty: () => changed(), beat: () => clock.beat(audio.position()),
  reload: (keep) => openProjectQuiet(keep),
  opened: async (id) => { await loadProjects(id); if (id) await openProject(id); },
  exportEdits: () => exportEdits(), dawExport: () => dawExport(),
};
const isMidi = (f) => /\.midi?$/i.test(f.name || '') || f.type === 'audio/midi';
// ------------------------------------------------------------------------------------------------ sound effects
// A hit placed on the SFX lane: into a part that already plays that effect (a note edit, like any other), or as a new
// effects part written into the score by the server (sfxdesign.place) and loaded at once.
async function placeSfx(sfx, sec, lenS, into) {
  const b = clock.beat(Math.max(0, sec)), d = Math.max(0.05, clock.beat(sec + (lenS || 1)) - b);
  const t = into && st.S.tracks.find((x) => x.name === into);
  if (t) { setNotes(t, [...notesBeats(t), { t: b, d, p: 60, v: 100, idx: null }], `a ${sfx} hit at ${clock.label(b)}`); select(t); return; }
  try {
    const r = await api.sfx.place(st.pid, { sfx, at_beats: +b.toFixed(4), d_beats: +d.toFixed(4), score: st.S.score_file });
    await openProjectQuiet(r.part);
    toast(`${r.part}: a new effects part with one ${sfx} hit. ${r.note}`);
  } catch (e) { toast(e.message, true); }
}
// A take heard in a designer, kept as a WAV at sounds/generated/ and put on the timeline at the playhead as audio.
async function placeTake(blob, filename) {
  if (!st.pid) return null;
  try {
    const k = await api.sounds.keep(st.pid, blob, { filename });
    if (studio && studio.close) studio.close();
    return await browser.place({ file: k.file, sec: audio.position() });
  } catch (e) { toast(e.message, true); return null; }
}
async function sfxAddDialog(sec) {
  if (!st.S) return;
  let cat;
  try { cat = await api.sfx.catalog(st.pid); } catch (e) { toast(e.message, true); return; }
  const parts = st.S.tracks.filter((t) => /^sfx:/.test(t.instrument || ''));
  const sel = h('select', {}, ...cat.items.map((it) => h('option', { value: it.name }, `${it.name} · ${it.way || ''}${it.origin === 'project' ? ' ●' : ''}`)));
  const cur = parts.find((t) => t.name === st.selected); if (cur) sel.value = cur.instrument.slice(4);
  const len = h('input', { type: 'number', min: 0.05, max: 20, step: 0.05, value: 1 });
  const into = h('select', {});
  const fill = () => {
    const same = parts.filter((t) => t.instrument === `sfx:${sel.value}`);
    into.replaceChildren(h('option', { value: '' }, 'a new effects part'), ...same.map((t) => h('option', { value: t.name }, `the part ${t.name}`)));
    if (same.some((t) => t.name === st.selected)) into.value = st.selected;
    const it = cat.items.find((x) => x.name === sel.value); if (it && it.seconds) len.value = it.seconds;
  };
  sel.addEventListener('change', fill); fill();
  const body = h('div', { class: 'col' },
    h('p', {}, `At ${clock.label(clock.beat(sec))} (${sec.toFixed(2)} s). Each hit renders as its own component stem.`),
    h('label', {}, 'Effect ', sel), h('label', {}, 'Length s ', len), h('label', {}, 'Into ', into));
  const r = await choose('Place a sound effect', body, [{ label: 'Cancel', value: null }, { label: 'Design a new one…', value: 'design' }, { label: 'Place', value: 'place', primary: true }]);
  if (r === 'design') { studio.open('sfx', { way: 'scene' }); return; }
  if (r === 'place') await placeSfx(sel.value, sec, Number(len.value) || 1, into.value || null);
}
async function openCurvesModal() {
  if (!st.S) return;
  const tp = (st.scoreMeta.tempo_points || st.S.tempo_points || []).map((p) => p.slice());
  const dyn = (st.scoreMeta.dynamics || st.S.dynamics_beats || []).map((p) => p.slice());
  // the bar plan in beats (at_beat, num, den): the piece's `meter_plan`, or its one `ts` when it never changes
  const mp = (st.scoreMeta.meter_plan || st.S.meter_plan || []).map((r) => [Number(r.at_beat) || 0, Number(r.num) || 4, Number(r.den) || 4]);
  if (!mp.length) mp.push([0, (st.S.ts && st.S.ts[0]) || 4, (st.S.ts && st.S.ts[1]) || 4]);
  const box = h('div', { class: 'tx-form' });
  const renderRows = () => {
    const mkTable = (title, pts, unit, minV, maxV, stepV, defV) => {
      const rows = pts.map((pt, i) => h('tr', {},
        h('td', {}, h('input', { type: 'number', class: 'num', min: 0, step: 0.5, value: pt[0], onchange: (e) => { pt[0] = Math.max(0, +e.target.value || 0); } })),
        h('td', {}, h('input', { type: 'number', class: 'num', min: minV, max: maxV, step: stepV, value: pt[1], onchange: (e) => { pt[1] = Math.max(minV, Math.min(maxV, +e.target.value || defV)); } })),
        h('td', {}, h('button', { onclick: () => { pts.splice(i, 1); renderRows(); } }, '✕')),
      ));
      return h('div', { class: 'sx-box' },
        h('div', { class: 'sx-row' }, h('b', {}, title), h('span', { class: 'grow' }),
          h('button', { onclick: () => { pts.push([pts.length ? pts[pts.length - 1][0] + 4 : 0, defV]); renderRows(); } }, '+ Point')),
        pts.length
          ? h('table', { class: 'tx-table' }, h('tr', {}, h('th', {}, 'Beat'), h('th', {}, unit), h('th', {})), ...rows)
          : h('div', { class: 'sub' }, 'No points (uses constant score value).'));
    };
    const denOf = (r, i) => {
      const sel = h('select', {}, ...[2, 4, 8, 16].map((d) => h('option', { value: d }, `/${d}`)));
      sel.value = String(r[2]); sel.addEventListener('change', () => { r[2] = +sel.value; });
      return sel;
    };
    const meterTable = h('div', { class: 'sx-box' },
      h('div', { class: 'sx-row' }, h('b', {}, 'Meter plan (bar changes)'), h('span', { class: 'grow' }),
        h('button', { onclick: () => { const z = mp[mp.length - 1]; mp.push([z ? z[0] + 4 : 0, z ? z[1] : 4, z ? z[2] : 4]); renderRows(); } }, '+ Change')),
      h('table', { class: 'tx-table' },
        h('tr', {}, h('th', {}, 'Beat'), h('th', {}, 'Num'), h('th', {}, 'Den'), h('th', {})),
        ...mp.map((r, i) => h('tr', {},
          h('td', {}, h('input', { type: 'number', class: 'num', min: 0, step: 0.5, value: r[0], onchange: (e) => { r[0] = Math.max(0, +e.target.value || 0); } })),
          h('td', {}, h('input', { type: 'number', class: 'num', min: 1, max: 32, step: 1, value: r[1], onchange: (e) => { r[1] = Math.max(1, Math.min(32, Math.round(+e.target.value) || 4)); } })),
          h('td', {}, denOf(r, i)),
          h('td', {}, h('button', { onclick: () => { mp.splice(i, 1); renderRows(); } }, '✕')),
        ))),
      h('div', { class: 'note' }, 'The bar each change starts on (beats, the same clock as tempo points). A plan starts at beat 0 and every change is later than the last; denominators 2, 4, 8, 16. The grouping (9/8 as 3+3+3 or aksak 2+2+2+3, 4/4 as 3+3+2) is a direction-sheet decision and the renderer accents a compound numerator 3+3+3 by default.'),
    );
    box.replaceChildren(
      h('p', { class: 'sub' }, 'Written to the score on Save; heard after Render.'),
      meterTable,
      mkTable('Tempo points (rubato / accelerando)', tp, 'BPM', 20, 400, 1, st.S.bpm || 110),
      mkTable('Dynamics curve (0..1)', dyn, 'Level', 0, 1, 0.05, 0.7),
    );
  };
  renderRows();
  const ok = await modal('Tempo, Meter & Dynamics Curves', box, 'Apply');
  if (!ok) return;
  const plan = mp.map((r) => [Number(r[0]) || 0, Math.max(1, Math.round(Number(r[1]) || 4)), Number(r[2]) || 4]).sort((a, b) => a[0] - b[0]);
  let bad = null;
  if (!plan.length) bad = 'the meter plan needs the opening bar';
  else if (plan[0][0] !== 0) bad = 'the meter plan must start at beat 0';
  else for (let i = 1; i < plan.length && !bad; i++) if (!(plan[i][0] > plan[i - 1][0])) bad = 'every meter change must be later than the one before';
  for (const r of plan) if (!bad && ![2, 4, 8, 16].includes(r[2])) bad = 'a meter denominator must be 2, 4, 8 or 16';
  if (bad) { toast(bad, true); return; }
  remember('Meter'); commit();
  st.scoreMeta.meter_plan = plan.map(([at_beat, num, den]) => ({ at_beat, num, den }));
  st.scoreMeta.tempo_points = tp.sort((a, b) => a[0] - b[0]);
  st.scoreMeta.dynamics = dyn.sort((a, b) => a[0] - b[0]);
  updateBar(); renderTransport(); if (timeline) timeline.draw();
  toast('Tempo, meter plan & dynamics staged (click Save to write to score)');
}
// Fit a bar line to a picture hit (mixer-ui/api/barfit.py): the server answers the tempo points that put a bar's
// downbeat on timeline second t (the bar before the previous hit, or bar 1, stays put); they are staged as the
// curves modal stages its points, and the picture's own sounds (role sfx: the hit stingers) are staged at the beats
// that keep them on their frames. Save writes both; the bars move on the timeline then, and Render plays it.
const pictureLocked = (t) => t.role === 'sfx' || /^hit_\d+$/.test(t.name);
async function fitBarAt(t, opt = {}) {
  if (!st.S || !st.pid) throw new Error('open a cue first');
  const locked = st.S.tracks.filter(pictureLocked);
  const keep = {};
  for (const tr of locked) keep[tr.name] = notesBeats(tr).flatMap((n) => [n.t, n.t + n.d]);
  const body = { t, keep, score: st.S.score_file || undefined };
  if (st.scoreMeta.tempo_points) body.tempo_points = st.scoreMeta.tempo_points;
  for (const k of ['bar', 'anchor_bar', 'after_t']) if (opt[k] != null) body[k] = opt[k];
  const r = await api.fitBar(st.pid, body);
  remember(`Fit bar ${r.bar} to the picture`); commit();
  st.scoreMeta.tempo_points = r.tempo_points;
  for (const tr of locked) {
    const b = r.keep[tr.name];
    if (!b) continue;
    putNotes(tr, notesBeats(tr).map((n, i) => Object.assign({}, n, { t: b[2 * i], d: Math.max(1e-3, +(b[2 * i + 1] - b[2 * i]).toFixed(4)) })), 'kept on the picture');
  }
  updateBar(); renderTransport(); if (timeline) timeline.draw();
  const moved = `${r.moved_s >= 0 ? '+' : ''}${(r.moved_s * 1000).toFixed(0)} ms`;
  toast(`Bar ${r.bar} fitted to ${r.t.toFixed(3)} s (${moved}): ${r.bpm} bpm from bar ${r.anchor_bar}. Save to move the bars, Render to hear it`);
  for (const n of r.notes || []) toast(n);
  return r;
}
const addRecording = (file, atSec) => (isMidi(file) ? importMidi(file, { ...txCb, beat: () => clock.beat(atSec ?? audio.position()) }) : addRecordingTo(file, atSec, {
  session: () => st.S, pid: () => st.pid, clock: () => clock, openProjectQuiet,
  openEditor: (name) => openEditor(st.S.tracks.find((t) => t.name === name)),
}));

// ------------------------------------------------------------------------------------------------ chrome
function updateBar() {
  const n = changed();
  $('save').textContent = n ? `Save (${n})` : 'Save';
  $('save').disabled = !n;
  $('undo').disabled = !st.past.length; $('redo').disabled = !st.future.length;
  $('undo').title = st.past.length ? `Undo ${st.pastMeta[st.pastMeta.length - 1].label} (Ctrl+Z)` : 'Undo (Ctrl+Z)';
  $('redo').title = st.future.length ? `Redo ${st.futureMeta[st.futureMeta.length - 1].label} (Ctrl+Shift+Z)` : 'Redo (Ctrl+Shift+Z)';
  $('ab').classList.toggle('on', st.ab);
  histStore.schedule();
}

function tick() {
  const t = viewPos(), nowMs = performance.now();
  // one persistent text node, written only when the text changes: replacing the element's children every frame made the
  // scroll-hint observer (and a style recalculation) run once a frame
  const timeEl = $('time');
  if (!tick.tn || tick.tn.parentNode !== timeEl) { timeEl.textContent = ''; tick.tn = timeEl.appendChild(document.createTextNode('')); }
  const ts = fmt(t);
  if (tick.tn.nodeValue !== ts) tick.tn.nodeValue = ts;
  if (st.S && (audio.playing || t !== tick.last)) {
    tick.last = t;
    // the stage moves every frame while playing (positions are read at the heard time, so motion is smooth and
    // locked to the sound); paused, a scrub is followed at most every 32 ms
    if (audio.playing || nowMs - (tick.motionAt || 0) > 32) { tick.motionAt = nowMs; refreshMotion(); }
    tickTransport(); if (editor && view.dock && view.tab === 'editor') editor.draw();
  }
  if (film && view.film) film.sync(t, audio.playing);
  if (lanes && view.dock && view.tab === 'picture') lanes.setTime(t);
  if (spotting && view.dock && view.tab === 'spotting' && audio.playing) spotting.draw();
  if (audio.playing) tick.activeUntil = nowMs + 1200;
  if (st.S && (audio.playing || nowMs < (tick.activeUntil || 0)) && nowMs - (tick.meterAt || 0) > 32) {
    tick.meterAt = nowMs;
    timeline.meters((n) => audio.meter(n), stepMeter, drawMeter);
    if (view.dock && view.tab === 'mixer') mixerView.update();
    if (view.dock && view.tab === 'spectrum') spectrum.update();
  } else if (st.S && !audio.playing && view.dock && view.tab === 'spectrum' && !tick.specPaused) {
    tick.specPaused = true; spectrum.update();
  }
  if (audio.playing) {
    tick.specPaused = false;
    // the click is made now and then delayed by the output like the music, so it is triggered on the render clock
    if (st.S && (metro.on || countInBars > 0)) metro.tick(clock.beat(audio.position()));
    timeline.setTime(t);
    if (st.S) recordLevels();
    stage.meters(heardLevel);
    if (stage.tick) stage.tick(t, nowMs);
    if (nowMs - (tick.stageAt || 0) > 32) {
      tick.stageAt = nowMs;
      if (st.rigName) stage.speakerMeters(heardSpeaker);
      const m = audio.masterDb();
      $('meter').style.width = `${Math.max(0, Math.min(100, (m.rms + 50) * 2))}%`;
      $('meter').classList.toggle('hot', m.peak > -1);
      const ld = audio.loudness, le = $('lufs');
      if (le && ld) {
        const f = (v) => (v > -70 ? v.toFixed(1) : '—');
        le.textContent = `S ${f(ld.s)} · I ${f(ld.i)} / ${ld.target} LUFS${ld.limit_db > 0.5 ? ` · limit −${ld.limit_db.toFixed(1)}` : ''}`;
        le.classList.toggle('off', ld.i > -70 && Math.abs(ld.i - ld.target) > 1.5);
      }
      if (stagefs) stagefs.sync();
    }
  }
  requestAnimationFrame(tick);
}

// The ruler scrubs: paused, every move places the parts, morphs the stage room and glides the room crossfade (the
// convolver weights) to that moment; playing, the audio restarts there at most every SCRUB_MS so it stays a scrub.
const SCRUB_MS = 120;
let scrubAt = 0;
function scrubTo(t, o) {
  timeline.setTime(t);
  const now = performance.now();
  if (!o || !o.scrub || !audio.playing || now - scrubAt > SCRUB_MS) { audio.seek(t); scrubAt = now; }
  refreshMotion();
  if (o && o.scrub === false && !st.selected) renderPanel();
}

let stagePreview = null;                   // the master panel's 4 s stage preview, while it sounds
function stopStagePreview() { if (stagePreview) { const s = stagePreview; stagePreview = null; try { s.stop(); } catch { /* ended */ } return true; } return false; }
async function togglePlay() {
  if (!st.S) return;
  if (stopStagePreview()) return;           // Space first stops the preview it is hearing
  audio.ensure(); audio.unlock();
  if (audio.loading) {
    toast('Preparing stems — playback will start automatically when ready');
    audio.ready.then(() => { if (!audio.playing && st.S) togglePlay(); });
    return;
  }
  if (audio.playing) audio.pause();
  else {
    if (fxPanel) fxPanel.hide();
    try { await audio.play(audio.position()); }
    catch (e) { audio.playing = false; audio.stopSources(); toast(`Playback error: ${e.message}`, true); console.error(e); }
  }
  $('play').textContent = audio.playing ? '❚❚' : '▶';
  if (stagefs) stagefs.sync();
}

async function main() {
  audio.avOffsetMs = Number(localStorage.getItem('stage.avOffsetMs')) || 0;
  stage = await createStage($('stage'), {
    onSelect: (t) => select(t),
    avOffset: () => audio.avOffsetMs,
    setAvOffset: (ms) => { audio.avOffsetMs = ms; localStorage.setItem('stage.avOffsetMs', String(ms)); },
    latencyMs: () => audio.latencyMs(),
    onMove: (t, sp) => {
      const keys = pathOfTrack(t) ? editedKeys(t.motion, valuesOf(t).keys) : [];
      if (keys.length) {                    // a moving part: the drag moves the key nearest the playhead, heard at that key
        const now = audio.position(), k = keys.reduce((a, b) => (Math.abs(b.t - now) < Math.abs(a.t - now) ? b : a));
        if (Math.abs(k.t - now) > 0.05) {
          audio.seek(k.t); timeline.setTime(k.t);
          toast(`Moving key ${k.index + 1} (${k.anchor.section || `${k.t} s`}) of ${t.name}: the playhead jumped to it`);
        }
        editKey(t, k.index, sp, { move: true });
      } else edit(t, { spatial: Object.assign({}, valuesOf(t).spatial, sp) }, { move: true });   // no rebuild while dragging
      if (st.selected === t.name) renderPanel();
    },
    onCommit: commit,
  });
  $('stagekind').textContent = stage.kind === '3d' ? '3D' : 'top view (3D library not loaded)';
  // the Orbit tab: the same card, a 2D view of every part's notes round the listener (orbitview.js)
  orbit = createOrbit($('orbit'), { onSelect: (t) => select(t) });
  const orbitData = () => orbit.setData(st.S ? st.S.tracks : [], { notesOf: (t) => audio.notesOf(t), colorOf, distOf: (t) => (valuesOf(t).spatial || {}).distance ?? 1.5,
    timeOf: () => viewPos(), durOf: () => (st.S && st.S.duration_s) || 60 });
  const showStageTab = (orb) => {
    $('stage').hidden = orb; $('orbit').hidden = !orb; $('tab3d').classList.toggle('on', !orb); $('tabOrbit').classList.toggle('on', orb);
    if (orb) { orbitData(); orbit.setSelected(st.selected); orbit.resize(); } else if (stage.resize) stage.resize();
    localStorage.setItem('stage.tab', orb ? 'orbit' : '3d');
  };
  $('tab3d').addEventListener('click', () => showStageTab(false)); $('tabOrbit').addEventListener('click', () => showStageTab(true));
  orbitSync = () => { if (!$('orbit').hidden) { orbitData(); orbit.setSelected(st.selected); } };
  if (localStorage.getItem('stage.tab') === 'orbit') showStageTab(true);
  stagefs = createStageFullscreen({
    wrap: $('stagewrap'), stageEl: $('stage'), cardsEl: $('stagecards'),
    backBtn: $('stageback'), fsBtn: $('stagefs'),
    getState: () => {
      const tr = st.S && st.selected && (st.S.tracks || []).find((x) => x.name === st.selected);
      const v = tr ? valuesOf(tr) : null;
      const sp = tr ? placeNow(tr) : null;
      return {
        S: st.S, selected: st.selected, mess: st.M, playing: audio.playing, time: viewPos(),
        rigLabel: rigLayout() ? rigLayout().label : '',
        trackInfo: tr ? {
          name: tr.name,
          badge: tr.library_profile === 'recorded_wet' ? ' [wet]' : (tr.library_profile ? ' [dry]' : ''),
          gain_db: v.gain_db ?? 0, distance: sp.distance ?? 2,
        } : null,
      };
    },
    onPlay: togglePlay,
    onStop: () => $('stop').click(),
    onSeek: (t) => scrubTo(t, { scrub: true }),
    onTrackEdit: (patch) => {
      const tr = st.S && st.selected && (st.S.tracks || []).find((x) => x.name === st.selected);
      if (!tr) return;
      if (patch.gain_db !== undefined) edit(tr, { gain_db: patch.gain_db });
      if (patch.distance !== undefined) edit(tr, { spatial: Object.assign({}, valuesOf(tr).spatial, { distance: patch.distance }) }, { move: true });
    },
  });
  // the Film workspace (film.js, picturelanes.js): the picture is slaved to the heard time; the lanes share the
  // timeline's axis (onView) and seek through it
  const filmCb = { time: () => viewPos(), seek: (t) => scrubTo(t), toast, offset: () => (film ? film.offset : 0) };
  lanes = createPictureLanes($('dock-picture'), api, Object.assign({}, filmCb, {
    fitBar: (t, afterT) => fitBarAt(t, { after_t: afterT }),
  }));
  film = createFilm($('filmwrap'), api, Object.assign({}, filmCb, {
    cuts: () => lanes.cuts(),
    onPicture: (p) => { lanes.setPicture(p, st.pid); program.load(p && p.source ? st.pid : null); },
    onPictureChanged: (id) => loadProjects(id),
    onOffset: () => lanes.draw(),
  }));
  // Part B: the program bus under the picture (programbus.js) and the film's cue sheet (spotting.js)
  program = createProgramStrip(audio, api, { toast });
  $('filmwrap').append(program.el);
  spotting = createSpotting($('dock-spotting'), api, {
    time: () => viewPos() - (film ? film.offset : 0), toast,
    openCue: async (id) => { await openProject(id); await loadProjects(st.pid); },
    onCuesChanged: () => loadProjects(st.pid),
    onSaved: () => film && film.load(st.pid),
  });
  browser = createBrowser($('dock-browser'), {
    pid: () => st.pid, session: () => st.S, clock: () => clock, position: () => audio.position(),
    placeSfx: (n, sec, len) => placeSfx(n, sec, len),
    importFile: () => $('audiofile').click(),
    openDesigner: (kind, name) => studio && studio.open(kind, name ? { from: name } : {}),
    reload: (keep) => openProjectQuiet(keep),
    stopMain: () => { if (audio.playing) togglePlay(); },
    applyVoice: (t, name) => applyVoice(t, name),
  });
  instBrowser = createInstrumentBrowser($('dock-instruments'), {
    pid: () => st.pid,
    selected: () => (st.S && st.S.tracks.find((t) => t.name === st.selected)) || null,
    assign: (t, value, sfz) => assignInstrument(t, value, sfz),
  });
  pluginMgr = createPluginManager($('dock-plugins'), { pid: () => st.pid });
  renderDlg = createRenderDialog({
    tracks: () => (st.S ? st.S.tracks.map((t) => t.name) : []),
    select: (name) => { const t = st.S && st.S.tracks.find((x) => x.name === name); if (t) select(t); },
    gate: () => api.gate(st.pid),
  });
  renderView = createRenderView($('dock-render'), {
    pid: () => st.pid, score: () => st.S && st.S.score_file, title: () => (st.S && (st.S.title || st.S.name)) || '',
    parts: () => (st.S ? st.S.tracks.map((t) => ({ name: t.name, role: t.role, mute: !!t._mute })) : []),
    loop: () => loopSec(), markers: () => markersSec(), duration: () => (st.S && st.S.duration_s) || 0,
    unsaved: () => !!changed(), stopMain: () => { if (audio.playing) togglePlay(); },
    onRendered: () => toast('A render finished: its files are in the Render tab'), dialog: () => renderDlg,
  });
  modView = createModView($('dock-mods'), {
    parts: () => (st.S ? st.S.tracks.map((t) => ({ name: t.name, role: t.role })) : []),
    selected: () => st.selected,
    select: (name) => { const t = st.S && st.S.tracks.find((x) => x.name === name); if (t) select(t); },
    modsOf, setMods, macros: macrosNow, setMacros, toast,
    hasAudio: (name) => audio.buffers.has(name),
    spb: () => Math.max(1e-3, clock.sec(1) - clock.sec(0)),
    notes: (name) => { const t = st.S && st.S.tracks.find((x) => x.name === name); return t ? notesBeats(t).map((n) => [n.t, n.p, Math.min(1, (+n.v || 0) / 127)]) : []; },
  });
  patternView = createPatternView($('dock-pattern'), {
    parts: () => (st.S ? st.S.tracks.filter((t) => !t.audio).map((t) => ({ name: t.name, role: t.role })) : []),
    selected: () => st.selected,
    select: (name) => { const t = st.S && st.S.tracks.find((x) => x.name === name); if (t) select(t); },
    patternsOf, chords: chordsNow, setChords, keyInfo: () => keyInfo, refreshKey,
    meta: () => (st.S && st.S.pattern_meta) || {},
    make: makePattern, remove: removePattern, guess: guessChords, barBeats,
    playheadBeat: () => (clock ? clock.beat(audio.position()) : 0),
    noteCount: (name, id) => patternNotes(name, id).length, toast,
  });
  clipEditor = createClipEditor({
    clip: (t, idx) => notesBeats(t)[idx] || null,
    setLayers: (name, idx, layers, label) => { try { setClipLayers(name, idx, layers, label); } catch (e) { toast(e.message, true); } },
    fadeOf: (t, idx) => clipFadeSec(t, idx),
    setFade: (name, idx, patch) => setClipFade(name, idx, patch, false),
    split: (name, idx, at) => { try { return !!splitClip(name, idx, at); } catch (e) { toast(e.message, true); return false; } },
    playheadBeat: () => (clock ? clock.beat(audio.position()) : 0),
    clock: () => clock, frozen: (name) => isFrozen(name),
    moveLane: (t, lane) => moveLane(t, lane),
    setWarp: (name, idx, w, label) => { try { setClipWarp(name, idx, w, label); return true; } catch (e) { toast(e.message, true); return false; } },
  });
  lanesDialog = createLanesDialog({
    valuesOf, notesBeats, clock: () => clock, playheadBeat: () => (clock ? clock.beat(audio.position()) : 0),
    edit: (t, patch, label) => { edit(t, patch, { rerender: false }); commit(); },
  });
  timeline = createTimeline($('timeline'), {
    // groups (submix buses) as headers that fold over their parts; the fold is a view setting kept per project
    buses: busesNow, routing: routingNow, projectKey: () => st.pid || '',
    onGroupMute: (name) => { const b = busesNow().find((x) => x.name === name); if (b) setRouting({ buses: busesNow().map((x) => (x.name === name ? Object.assign({}, x, { mute: !x.mute }) : x)), routing: routingNow() }, `${name}: ${b.mute ? 'unmuted' : 'muted'}`); },
    onGroupOpen: (name) => { showDock('mixer'); mixerView && mixerView.openFx(name); },
    onZoneEdit: (t, i) => editZone(t, i),
    chordsOf: () => chordSpans(),
    clipLayersOf: (t, idx) => clipLayersOf(t, idx),
    frozenOf: (name) => isFrozen(name),
    onClipMenu: (t, idx) => clipEditor.open(t, idx),
    onSeek: (t, o) => scrubTo(t, o),
    onView: (v, gut) => lanes && lanes.onView(v, gut),
    clock: () => clock,
    notesOf: (t) => notesSec(t),
    isEdited: (t) => isEdited(t),
    bufferOf: (t) => audio.buffers.get(t.name),
    onOpenEditor: (t, at) => openEditor(t, at),
    onQuickSpatial: (t, at) => openSpatialQuickEdit(t, at),
    onLanePreview: (t, idx, kind, ds, copy) => { st.lanePreview = t ? { name: t.name, arr: laneTransform(t, idx, kind, ds, copy).arr } : null; timeline.draw(); },
    onLaneEdit: (t, idx, kind, ds, copy) => { const r = laneTransform(t, idx, kind, ds, copy); setNotes(t, r.arr, copy ? 'copied' : kind === 'move' ? 'moved' : 'trimmed'); return { name: t.name, idx: r.sel }; },
    onLaneDelete: (t, idx) => setNotes(t, notesBeats(t).filter((_, i) => !idx.has(i)), `deleted ${idx.size}`),
    onDropFile: (f, at) => addRecording(f, at),
    onDropSound: (snd, at) => browser && browser.drop(snd, at),
    onDropInstrument: (t, inst) => assignInstrument(t, inst.value, inst.sfz),
    onDropVoice: (t, name) => applyVoice(t, name),
    onHover: (t) => { st.hover = t ? t.name : null; updateFocus(true); },
    onSelect: (t) => t && select(t),
    onMute: toggleMute,
    onSolo: toggleSolo,
    scenes: scenesNow,
    onRoomEdit: (sc) => studio && st.S.space && st.S.space.name && studio.open('room', { from: st.S.space.name, scene: sc.index, label: sc.label }),
    // the SFX lane: a hit opens its effect in the SFX designer; a double-click on empty lane places one
    onSfxOpen: (t) => studio && studio.open('sfx', { from: t.instrument.slice(4) }),
    onSfxAdd: (sec) => sfxAddDialog(sec),
    automationOf: (t, param) => lanesSec(t)[param] || [],
    rangeOf: (t, param) => auto.rangeOf(param, valuesOf(t).fx_mix, st.lib),
    onAutomationChange: (tname, param, pts, preview) => setLane(tname, param, pts, preview),
    clipFadeOf: (t, clipIdx) => clipFadeSec(t, clipIdx),
    onClipFadeChange: (tname, clipIdx, patch, preview) => setClipFade(tname, clipIdx, patch, preview),
    onOpenCurves: () => openCurvesModal(),
    markersOf: () => markersSec(),
    onMarkersChange: (list) => setMarkers(list),
    loopOf: () => loopSec(),
    onLoopChange: (l) => setLoopEdit(l),
    onSectionMenu: (name) => sectionMenu(name),
    // the FX lane: a span opens the part's fx; dragging the project's own span retimes it
    onOpenFx: (t) => { select(t); showDock('fx'); },
    onFxRetime: (t, j, a, b) => {
      const chain = JSON.parse(JSON.stringify(valuesOf(t).fx_mix || []));
      if (!chain[j]) return;
      chain[j].start_s = a; chain[j].end_s = b;
      edit(t, { fx_mix: chain }, { rebuild: true }); commit(); timeline.draw();
      $('dockhint').textContent = `${t.name}: ${chain[j].type || chain[j].name || 'fx'} now ${a}–${b} s`;
    },
  });
  audio.pathOf = pathOfTrack; audio.scenesOf = scenesNow;
  const selT = () => st.S && st.S.tracks.find((x) => x.name === st.selected);
  editor = createPianoRoll($('dock-editor'), {
    clock: () => clock, now: () => audio.position(),
    setNotes: (arr, label) => { const t = editor.track(); if (t) setNotes(t, arr, label); },
    onAudition: (p, v) => { const t = editor.track(); if (t && !audio.playing) audio.audition(t, p, v); $('dockhint').textContent = `${pitchName(p)} · ${p}`; },
    onSeek: (x) => scrubTo(x, { scrub: true }),
    scale: scalePcs, chords: () => (st.S ? chordSpans() : []), color: () => { const t = editor.track(); return t ? colorOf(t) : '#7aa2ff'; },
    buffer: () => { const t = editor.track(); return t && audio.stemData(t.name); },
    clipLength: () => { const t = editor.track(), b = t && audio.buffers.get(t.name); return b ? b.duration : 1e9; },
    playing: () => !!audio.playing, loopOf: () => loopSec(),
    setLoop: (a, b) => timeline && timeline.setLoop({ a, b }),
    // the other parts' notes, for the editor's ghost view (recorded parts and the one being edited left out)
    ghosts: () => { const t = editor.track(); return st.S ? st.S.tracks.filter((p) => p !== t && !p.audio && !p.component).map((p) => ({ name: p.name, color: colorOf(p), notes: notesBeatsCached(p) })) : []; },
    openLanes: () => { const t = editor.track(); if (t) lanesDialog.open(t); },
  });
  mixerView = createMixerView($('dock-mixer'), {
    session: () => st.S, valuesOf, colorOf, selected: () => st.selected, select: (t) => select(t),
    edit: (t, patch, o) => edit(t, patch, o || {}), commit, mute: toggleMute, solo: toggleSolo,
    meter: (n) => audio.meter(n), masterMeter: () => { const m = audio.playing ? audio.masterDb() : null; return m && m.rms != null ? m : { rms: -100, peak: -100 }; },
    volume: () => audio.volume, setVolume: (v) => audio.setVolume(v),
    openFx: (t) => { select(t); showDock('fx'); },
    buses: busesNow, routing: routingNow, setRouting, rooms: () => (st.S && st.S.aux_rooms) || [], maxBuses: () => (st.S && st.S.max_buses) || 128,
    library: () => st.lib,
    toast,
  });
  spectrum = createSpectrum($('dock-spectrum'), {
    selected: () => st.selected, playing: () => audio.playing, spectrum: (n) => audio.spectrum(n),
    colorOf: (n) => { const t = st.S && st.S.tracks.find((x) => x.name === n); return t ? colorOf(t) : '#fff'; },
  });
  // the designers: full-screen views over the mixer (studio.js), each with Back, Save and an unsaved-changes guard
  const stCb = {
    pid: () => st.pid, toast, ctx: () => audio.ensure(), now: () => audio.position(),
    update: () => studio && studio.update(), guard: (why) => (studio ? studio.guard(why) : true),
    confirm: async (title, text) => !!(await choose(title, text, [{ label: 'Cancel', value: false }, { label: 'Replace', value: true, primary: true }])),
    stopMain: () => { if (audio.playing) { audio.pause(); $('play').textContent = '▶'; } },
    tracks: () => (st.S ? st.S.tracks.map((t) => ({ name: t.name, role: t.role })) : []),
    partNotes: () => {
      const t = st.S && st.S.tracks.find((x) => x.name === st.selected);
      if (!t || t.audio) return null;
      const b0 = clock.beat(audio.position()), bpm = tempoAt(audio.position());
      const ns = notesBeats(t).filter((n) => n.t + n.d > b0 + 1e-6).sort((x, y) => x.t - y.t);
      if (!ns.length) return null;
      const start = Math.max(b0, ns[0].t);
      const out = ns.filter((n) => (n.t - start + Math.min(n.d, 8)) * 60 / bpm <= 15).slice(0, 96)
        .map((n) => [+Math.max(0, n.t - start).toFixed(4), +Math.min(n.d, 8).toFixed(4), n.p, Math.max(0.01, Math.min(1, n.v / 127))]);
      return out.length ? { notes: out, bpm } : null;
    },
  };
  designer = createDesigner(h('div'), Object.assign({}, stCb, {
    selected: () => st.selected,
    // the selected part's notes from the playhead, at most 15 s / 96 notes, as an audition phrase (beats from 0, vel 0..1)
    onSaved: async (r, body) => {
      if (!body.assign && !body.add_track) return;
      await openProjectQuiet(body.assign || body.add_track.name);
    },
  }));
  const roomDesigner = createRoomDesigner(Object.assign({}, stCb, {
    // the mix hears the saved room at once when the score uses it
    onSaved: async (r) => { if (r.use || (st.S && st.S.space && st.S.space.name === r.space)) { await openProjectQuiet(st.selected); audio.rebuildAll(); } },
  }));
  const ambDesigner = createAmbienceDesigner(Object.assign({}, stCb, {
    onSaved: async (r) => { if (r.score || (st.S && st.S.tracks.some((t) => t.instrument === `env:${r.environment}`))) await openProjectQuiet(st.selected); },
  }));
  const vocalDesigner = createVocalDesigner(Object.assign({}, stCb, {
    onSaved: async (r, body) => { if (body.assign || body.add_track) await openProjectQuiet(body.assign || body.add_track.name); },
  }));
  const vocalArranger = createVocalArranger(Object.assign({}, stCb, {
    onSaved: async (r) => { await openProjectQuiet((r.written || [])[0] || st.selected); },
  }));
  const sfxDesigner = createSfxDesigner(Object.assign({}, stCb, {
    onSaved: async (n) => { if (st.S && st.S.tracks.some((t) => t.instrument === `sfx:${n}`)) await openProjectQuiet(st.selected); },
    placeAt: (n, len) => { studio.close && studio.close(); placeSfx(n, audio.position(), len); },
    placeTake: (blob, filename) => placeTake(blob, filename),
  }));
  const projectView = createProjectView(Object.assign({}, stCb, {
    // each placed part's direction, for the sound-field map's placed-versus-heard check
    placements: () => (st.S ? st.S.tracks.map((t) => [t, valuesOf(t).spatial || {}]).filter(([, sp]) => sp.azimuth != null)
      .map(([t, sp]) => [+sp.azimuth, +(sp.elevation || 0), t.name]) : []),
    onSaved: async (kind) => { if (kind === '__spatial__' || kind === 'performance') await openProjectQuiet(st.selected); },
  }));
  const presetsView = createPresetsView(Object.assign({}, stCb, {
    openDesigner: (id, name) => studio.open(id, { from: name }),
    onSaved: async () => { await openProjectQuiet(st.selected); },
  }));
  const composeView = createComposeView(Object.assign({}, stCb, {
    session: () => st.S,
    onSaved: async () => { await openProjectQuiet(st.selected); },
  }));
  // the FX designer: the mixer's FX tab as a full-screen view among the designers (a chain per part, its own name)
  const fxEl = h('div', { class: 'fxv' });
  const fxStudio = createFxPanel(fxEl, {
    pid: () => st.pid, session: () => st.S, library: () => st.lib, selected: () => st.selected, colorOf, toast,
    select: (t) => select(t), ctx: () => audio.ensure(), stemBuffer: (n) => audio.stemData(n),
    now: () => audio.position(), loop: () => timeline.getLoop(),
    stopMain: () => { if (audio.playing) { audio.pause(); $('play').textContent = '▶'; } },
    applyToPart: (t, chain) => { edit(t, { fx_mix: chain }, { rebuild: true }); commit(); renderPanel(); toast(`${t.name}: the rack is on the part in the mix (Save writes it)`); },
    onSaved: (name) => openProjectQuiet(name),
  });
  const fxView = {
    el: fxEl, label: 'FX', noun: 'Chain', hint: 'Effect chains: any effect of the engine\'s library on any part, heard through the engine, saved as presets/fx/<name>.json',
    title: () => fxStudio.title(), dirty: () => fxStudio.dirty(), isNew: () => false,
    status: () => ({ problems: (fxStudio.problems() || []).length }),
    design: { get: () => fxStudio.chain(), set: (d) => fxStudio.setChain(d), problems: () => fxStudio.problems() },
    async show(arg) { if (arg && arg.from) fxStudio.select(arg.from); await fxStudio.show(); },
    hide() { fxStudio.hide(); }, revert() { fxStudio.revert(); }, reset() { fxStudio.reset(); },
    save: () => fxStudio.save(),
  };
  studio = createStudio({ presets: presetsView, compose: composeView, room: roomDesigner, ambience: ambDesigner, instrument: designer, vocal: vocalDesigner, singers: vocalArranger, sfx: sfxDesigner, fx: fxView, project: projectView }, {
    onOpen: () => { stCb.stopMain(); if (fxPanel) fxPanel.hide(); shell.closeMenus(); },
    onClose: () => { layout(); },
    // a design saved here changed files the mix's own save checks: take the new disk version, so the next mixer save
    // is not refused as a conflict with the user's own design
    onSaved: async () => { if (!st.pid) return; try { const v = await api.version(st.pid); if (st.S) { st.S.version = v.version; histStore.schedule(); } } catch { /* the next save asks */ } },
  });
  window.__mixer.studio = studio;          // the page tests open a full-screen view by name
  installScrollHints();
  const selVocal = () => { const t = st.S && st.S.tracks.find((x) => x.name === st.selected); return t && t.preset && t.preset.kind === 'vocals' ? t.instrument : null; };
  const selPreset = () => {                 // the selected part's own preset, when it has one
    const t = st.S && st.S.tracks.find((x) => x.name === st.selected), k = t && t.preset && t.preset.kind, p = k && t.preset.path;
    return p ? { kind: k, name: p.split('/').pop().replace(/\.json$/, '') } : null;
  };
  const selSfx = () => { const t = st.S && st.S.tracks.find((x) => x.name === st.selected); return t && /^sfx:/.test(t.instrument || '') ? t.instrument.slice(4) : null; };
  const selEnv = () => { const t = st.S && st.S.tracks.find((x) => x.name === st.selected); return t && /^env:/.test(t.instrument || '') ? t.instrument.slice(4) : null; };
  const dm = $('designmenu'), dmb = dm.querySelector('.menubody');
  dm.addEventListener('toggle', () => {
    if (!dm.open) return;
    const sp = st.S && st.S.space && st.S.space.name, env = selEnv();
    const item = (label, sub, fn) => h('button', { class: 'lm-item', onclick: () => { dm.open = false; if (st.S) fn(); else toast('Open a project first', true); } }, h('span', {}, h('b', {}, label), h('span', { class: 'lm-key' }, sub)));
    dmb.replaceChildren(
      h('div', { class: 'lm-head' }, 'Full-screen designers'),
      item('All presets', 'every kind: edit and hear it change', () => studio.open('presets', selPreset())),
      item('Room', sp ? `this score's space: ${sp}` : 'a space and its physics', () => studio.open('room', sp ? { from: sp } : null)),
      item('Ambience', env ? `the selected part: ${env}` : 'an environment or a biome', () => studio.open('ambience', env ? { from: env } : null)),
      item('Instrument', 'a hybrid or a physical model', () => studio.open('instrument')),
      item('Vocal', selVocal() ? `the selected part: ${selVocal()}` : 'a voice or a choir', () => studio.open('vocal', selVocal() ? { from: selVocal() } : null)),
      item('Singers', 'several voices on one timeline, with words and harmonies', () => studio.open('singers')),
      item('SFX', selSfx() ? `the selected part: ${selSfx()}` : 'a one-hit effect: a scene, a model, a recipe', () => studio.open('sfx', selSfx() ? { from: selSfx() } : null)),
      h('div', { class: 'lm-head' }, 'The project'),
      item('Compose & arrange', 'palette & meter, motif/idiom generator, notes plan', () => studio.open('compose')),
      item('Delivery & space', 'deliverables, binaural / ambisonic / speakers', () => studio.open('project', { kind: '__spatial__' })),
      item('Direction & performance', 'sheet, brief, notes plan, emotion arc, performance', () => studio.open('project', { kind: 'direction_sheet', file: 'direction/direction_sheet.json', label: 'Direction sheet' })));
  });
  fxPanel = createFxPanel($('dock-fx'), {
    pid: () => st.pid, session: () => st.S, library: () => st.lib, selected: () => st.selected, colorOf, toast,
    select: (t) => select(t), ctx: () => audio.ensure(), stemBuffer: (n) => audio.stemData(n),
    now: () => audio.position(), loop: () => timeline.getLoop(),
    stopMain: () => { if (audio.playing) { audio.pause(); $('play').textContent = '▶'; } },
    applyToPart: (t, chain) => { edit(t, { fx_mix: chain }, { rebuild: true }); commit(); renderPanel(); toast(`${t.name}: the rack is on the part in the mix (Save writes it)`); },
    onSaved: (name) => openProjectQuiet(name),
  });
  document.querySelectorAll('.dock-tabs button[data-tab]').forEach((b) => b.addEventListener('click', () => showDock(b.dataset.tab)));
  layout(); if (view.dock) showDock(view.tab || 'editor'); else ws.setTab(view.tab || 'editor');
  panels = createPanels({ ws, showDock }); panels.sync(); fitBar();
  $('tbpmcell').addEventListener('click', (e) => { if (e.target.tagName !== 'INPUT') editBpm(); });
  $('tmetercell').addEventListener('click', () => openCurvesModal());
  $('tkeycell').addEventListener('click', editScoreKey);
  $('addaudio').addEventListener('click', () => $('audiofile').click());
  $('audiofile').addEventListener('change', (e) => { const f = e.target.files[0]; e.target.value = ''; $('filemenu').open = false; if (f) addRecording(f, audio.position()); });
  void selT;
  // metronome toggle (header, injected once)
  if (!$('metro')) {
    const b = h('button', { id: 'metro', title: 'Metronome click (module: metronome.js) — Shift+click cycles count-in 0/1/2 bars', onclick: (e) => { if (e.shiftKey) { countInBars = (countInBars + 1) % 3; metro.setCountIn(countInBars); e.currentTarget.classList.toggle('on', countInBars > 0 || metro.on); e.currentTarget.title = `Count-in ${countInBars} bars`; } else e.currentTarget.classList.toggle('on', metro.toggle()); } }, '⏱');
    $('master').after(b);
  }
  // audible click driver (called from tick)
  // First-gesture audio unlock (Chrome autoplay policy): resume the context so play + fx LFOs start cleanly.
  const unlockAudio = () => { audio.unlock(); window.removeEventListener('pointerdown', unlockAudio); window.removeEventListener('keydown', unlockAudio); };
  window.addEventListener('pointerdown', unlockAudio);
  window.addEventListener('keydown', unlockAudio);
  $('score').addEventListener('change', (e) => openProject(st.pid, e.target.value));
  audio.onEnded = () => { $('play').textContent = '▶'; };
  $('project').addEventListener('change', (e) => openProject(e.target.value));
  $('openform').addEventListener('submit', async (e) => {
    e.preventDefault();
    const path = $('openpath').value.trim();
    if (!path) return;
    try { await openFolder(path); } catch (err) { toast(err.message, true); }
  });
  $('browsefolders').addEventListener('click', async () => {
    $('filemenu').open = false;
    const path = await browseFolders();
    if (path) { try { await openFolder(path); } catch (err) { toast(err.message, true); } }
  });
  $('forget').addEventListener('click', async () => {
    if (!st.pid) return;
    await api.forget(st.pid); toast('Removed from the recent list (nothing deleted)'); await loadProjects(st.pid);
  });
  $('play').addEventListener('click', togglePlay);
  $('stop').addEventListener('click', () => { audio.stop(); $('play').textContent = '▶'; timeline.setTime(0); });
  $('route').addEventListener('change', (e) => audio.setRoute(e.target.value));
  createHeadMonitor($('headmenu'), audio, { route: (r) => { $('route').value = r; audio.setRoute(r); } });
  $('ab').addEventListener('click', () => { st.ab = !st.ab; pathCache.clear(); audio.rebuildAll(); refreshMotion(true); scheduleMess(); renderPanel(); updateBar(); toast(st.ab ? 'Hearing the saved mix (B)' : 'Hearing your changes (A)'); });
  $('undo').addEventListener('click', undo); $('redo').addEventListener('click', redo);
  $('save').addEventListener('click', save); $('render').addEventListener('click', render);
  $('telemetry').addEventListener('click', telemetry);
  $('master').addEventListener('click', () => select(null));
  $('gatebtn').addEventListener('click', () => {
    if (!st.pid) return toast('Open a project first', true);
    renderDlg.showReport({ title: 'Quality gate', sub: 'The last render\'s report (reports/ci_report.json)' });
  });
  $('hollywoodseat').addEventListener('click', async () => {
    if (!st.pid || !st.S) return toast('Open a project first', true);
    try {
      const r = await api.hollywoodSeating(st.pid);
      if (!r.count) return toast('No orchestral instrument names matched hollywood_seating.seats', true);
      remember('Orchestral seating');
      for (const [tname, seat] of Object.entries(r.seats)) {
        const t = st.S.tracks.find((x) => x.name === tname);
        if (t) edit(t, { spatial: Object.assign({}, valuesOf(t).spatial || {}, seat) }, { rebuild: true });
      }
      commit();
      toast(`Seated ${r.count} track(s) on Hollywood Decca-tree template (click Save to persist)`);
    } catch (e) { toast(e.message, true); }
  });
  $('banksbtn').addEventListener('click', async () => {
    if (!st.pid || !st.S) return toast('Open a project first', true);
    try {
      const data = await api.soundbanks(st.pid);
      const tracks = data.tracks || [];
      const trSel = h('select', {}, ...tracks.map((t) => h('option', { value: t.name, selected: t.name === st.selected }, `${t.name} (${t.instrument})`)));
      const assign = async (inst, sfzBlk) => {
        const tn = trSel.value;
        if (!tn) return;
        await api.assignInstrument(st.pid, { track: tn, instrument: inst, ...(sfzBlk ? { sfz: sfzBlk } : {}) });
        toast(`Assigned ${inst} to ${tn}`);
        await openProjectQuiet(tn);
      };
      const body = h('div', { class: 'tx-form' },
        h('div', { class: 'sx-row' }, h('b', {}, 'Target track'), trSel, h('span', { class: 'sub' }, 'Writes to score (backed up)')),
        h('div', { class: 'tx-h' }, `Hybrids (${(data.hybrids || []).length})`),
        h('table', { class: 'tx-table' },
          h('tr', {}, ...['Preset', 'Layers', 'Character', ''].map((x) => h('th', {}, x))),
          ...(data.hybrids || []).map((hb) => h('tr', {},
            h('td', { class: 'mono' }, `hybrid:${hb.name}`),
            h('td', { class: 'sub' }, hb.layers.join(' + ')),
            h('td', { class: 'sub' }, hb.character),
            h('td', {}, h('button', { class: 'primary', onclick: () => assign(`hybrid:${hb.name}`) }, 'Assign')),
          ))),
        h('div', { class: 'tx-h' }, `SFZ Libraries (${(data.sfzlibs || []).length})`),
        h('table', { class: 'tx-table' },
          h('tr', {}, ...['Library', 'Status', 'Licence', 'Instruments', ''].map((x) => h('th', {}, x))),
          ...(data.sfzlibs || []).map((lb) => {
            const instSel = lb.instruments.length
              ? h('select', {}, ...lb.instruments.map((i) => h('option', { value: i }, i)))
              : h('span', { class: 'sub' }, 'patch-level');
            return h('tr', {},
              h('td', { class: 'mono' }, lb.name),
              h('td', { style: `color:${lb.installed ? '#3ee0a1' : 'var(--sub)'}` }, lb.installed ? 'installed' : 'not installed'),
              h('td', { class: 'sub' }, lb.licence || '—'),
              h('td', {}, instSel),
              h('td', {}, lb.instruments.length
                ? h('button', { onclick: () => assign(instSel.value, { library: lb.name, instrument: instSel.value }) }, 'Assign')
                : ''),
            );
          })),
      );
      await choose('Soundbanks, SFZ Libraries & Hybrids', body, [{ label: 'Close', value: null }]);
    } catch (e) { toast(e.message, true); }
  });
  $('export').addEventListener('click', () => { $('filemenu').open = false; if (st.pid) exportMenu(txCb); });
  $('newproject').addEventListener('click', () => { $('filemenu').open = false; newProject(txCb); });
  $('newfilm').addEventListener('click', () => { $('filemenu').open = false; newFilm(txCb, () => ws.apply('film', false)); });
  $('filmbtn').addEventListener('click', () => ws.apply(view.film && view.name === 'film' ? 'mix' : 'film', false));
  $('importmidi').addEventListener('click', () => $('midifile').click());
  $('midifile').addEventListener('change', (e) => { const f = e.target.files[0]; e.target.value = ''; $('filemenu').open = false; if (f && st.pid) importMidi(f, txCb); });
  document.querySelectorAll('.light').forEach((el) => el.addEventListener('click', () => {
    const box = $('issues'); box.dataset.filter = box.dataset.filter === el.dataset.k ? '' : el.dataset.k;
    document.querySelectorAll('.light').forEach((x) => x.classList.toggle('sel', x.dataset.k === box.dataset.filter));
    if (st.M) renderIssues();
  }));
  window.addEventListener('keydown', (e) => {
    if (studio && studio.isOpen()) return;                   // the studio has its own keys (studio.js)
    if (['INPUT', 'SELECT', 'TEXTAREA'].includes(e.target.tagName)) return;
    if (ws.key(e)) return;
    if (panels && panels.key(e)) return;
    if (e.key === 'Escape' && shell.closeMenus()) return;
    if (e.key === 'Escape' && stagefs && stagefs.isOpen()) { stagefs.toggle(false); return; }
    const t = st.S && st.S.tracks.find((x) => x.name === st.selected);
    if (e.code === 'Space') { e.preventDefault(); togglePlay(); }
    else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') { e.preventDefault(); e.shiftKey ? redo() : undo(); }
    else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'y') { e.preventDefault(); redo(); }
    else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') { e.preventDefault(); save(); }
    else if (e.key === 'Home') { audio.seek(0); timeline.setTime(0); }
    else if (e.key === 'Escape') { if (!stopStagePreview()) select(null); }
    else if (e.key === 'm' && t) toggleMute(t);
    else if (e.key === 's' && t) toggleSolo(t);
    else if (e.key === 'b') $('ab').click();
    else if (e.key === 'f' && stagefs) stagefs.toggle();
    else if ((e.key === ',' || e.key === '.') && film && view.film) film.step(e.key === ',' ? -1 : 1);
    else if (e.key === '[' && st.fix) hearFix('before');
    else if (e.key === ']' && st.fix) hearFix('after');
  });
  // a file this page wrote outside the mixer's own Save (a designer, the fx or mic panel, a preset): take the new disk
  // version, so the next mixer save is not refused as a conflict with the user's own work
  let verTimer = null;
  window.addEventListener('mixer:project-written', (e) => {
    if (!st.pid || e.detail.pid !== st.pid) return;
    clearTimeout(verTimer);
    verTimer = setTimeout(async () => { try { const v = await api.version(st.pid); if (st.S) { st.S.version = v.version; histStore.schedule(); } } catch { /* the next save asks */ } }, 150);
  });
  window.addEventListener('beforeunload', (e) => { histStore.flush(); if (changed() || (studio && studio.dirty())) { e.preventDefault(); e.returnValue = ''; } });
  createHistoryMenu($('histmenu'), { steps: historySteps, jump: (n) => jumpHistory(n), clear: forgetHistory });
  // every action above as a named command (control.js), for the page tests, the console and AI panels
  installCommands({
    st, audio, metro, ws, get view() { return view; }, clock: () => clock, timeline: () => timeline, studio: () => studio, browser: () => browser, instruments: () => instBrowser, assignInstrument: (t, v, sfz) => assignInstrument(t, v, sfz), editor: () => editor, console: () => mixerView, renderView: () => renderView,
    click: (id) => $(id).click(), changed, valuesOf, edit, commit, select, toggleMute, toggleSolo, openEditor, showDock,
    togglePlay, scrubTo, save, render, undo, redo, jumpHistory, historySteps, forgetHistory, modsOf, setMods, macrosNow, setMacros, freshMod: modkit.fresh, lanesSec, busesNow, routingNow, setRouting, chordsNow, setChords, patternsNow, patternsOf, makePattern, removePattern, guessChords, refreshKey, keyInfo: () => keyInfo, barBeats,
    clipLayersOf, setClipLayers, setClipWarp, splitClip, frozenNow, isFrozen, freezePart, unfreezePart, bouncePart, openClip: (t, idx) => clipEditor.open(t, idx),
    savePlan: () => api.save(st.pid, payload(true)), openProject, placeSfx, notesBeats, setNotes, lanesBeats,
    setLane, markersSec, setMarkers, loopSec,
  });
  installEditingCommands({ st, valuesOf, edit, commit, notesBeats, setNotes, setClipWarp, clock: () => clock, openLanes: (t) => lanesDialog.open(t) });
  installFilmCommands({ st, film: () => film, lanes: () => lanes, spotting: () => spotting, fitBarAt, changed });
  // param.*, automation.*, fx.*: every setting by one path (wiring/command-schema.json)
  installParamCommands({ st, valuesOf, edit, commit, setLane, lanesBeats, busesNow, clock: () => clock, timeline: () => timeline,
    setMasterChain: (c, label) => { leaveB(); remember(label || 'Master effects'); st.masterChain = c; audio.setMasterChain(c); updateBar(); renderPanel(); },
  }).catch((e) => console.warn('param commands', e));
  installControl({ base: api.base || '' });
  installStudioCommands(() => studio);   // the designers' designs as JSON, for the co-pilot and the control API
  // action lists: record what you do and play it back; fx.print prints a part's chain for the preview
  installActionCommands({ menu: $('actionsmenu'), printChain, tracks: () => (st.S ? st.S.tracks : []), toast });
  createCopilot({ studio: () => studio });   // the AI co-pilot panel (Alt+I): drives the page through the commands above
  requestAnimationFrame(tick);
  try {
    const startup = await api.startup().catch(() => ({}));
    // an engine build older than its source still works, slower: say so once, with the command that fixes it
    for (const m of ((startup.engine || {}).messages || [])) toast(`Engine build: ${m}`, true);
    const want = new URLSearchParams(location.search).get('project') || startup.opened_id || localStorage.getItem('mixer.pid');
    await loadProjects(want);
    if (want && st.projects.some((p) => p.id === want)) openProject(want);
  } catch (e) { toast(`API not reachable at ${api.base || location.origin}: ${e.message}`, true); }
}

main();
