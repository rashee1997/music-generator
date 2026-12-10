// app.js - state and wiring. The page holds only edits on top of the session the API sent; "Save" sends the edits
// back (the API checks them with the engine's own validators and writes the presets), "Render" asks the engine for the
// real thing. Nothing here decides a sound: it previews, measures and forwards.

import { api } from './api.js';
import { AudioEngine } from './audio.js';
import { detect, frames } from './mess.js';
import { propose } from './fixes.js';
import { check, defaultInstall, group, installed, isFaulty } from './layouts.js';
import { blendScene, editedKeys, editedScenes, pathOf, sceneAt } from './motion.js';
import { createStage } from './stage.js';
import { h, renderMaster, renderTrack, slider } from './strip.js';
import { createTimeline } from './timeline.js';

window.__apiBase = api.base;
const $ = (id) => document.getElementById(id);
const ROLE_COLOR = { melody: '#ff8a5b', lead: '#ff8a5b', vocal: '#ff6fa8', counter: '#ffb36b', chord: '#7aa2ff', pad: '#8f7aff',
  arp: '#5bd1ff', ostinato: '#5bd1ff', bass: '#3ee0a1', sub: '#3ee0a1', drum: '#ffd23f', percussion: '#f5e663',
  drone: '#9aa7c7', texture: '#b49cff', fx: '#ff5ad1', environment: '#6fcf97', sfx: '#ff5ad1' };
const colorOf = (t) => ROLE_COLOR[t.role] || '#c9d1e6';
const EDIT_KEYS = ['gain_db', 'send', 'widen', 'spatial', 'eq_mix', 'fx_mix', 'keys'];

const st = {
  projects: [], pid: null, S: null, lib: null, tel: null,
  edits: {}, sceneEdits: {}, masterChain: null, origMaster: [], selected: null, ab: false,
  F: null, M: null, R: null, past: [], future: [],
  layouts: [], c: 343, rigName: null, install: {},   // speaker tabs: the layout heard, the room as installed per layout
  fix: null, hover: null,                            // a fix being previewed; the part under the pointer
};
const audio = new AudioEngine();
window.__mixer = { audio, st };          // for the browser console and the page tests
let stage = null, timeline = null;

// ------------------------------------------------------------------------------------------------ values
function original(t) {
  const stel = st.tel && st.tel.stems && st.tel.stems[t.name];
  return { gain_db: t.gain_db ?? 0, send: t.send ?? 0, widen: t.widen ?? 0, spatial: t.spatial || {}, eq_mix: t.eq_mix || [],
    fx_mix: t.fx_mix || [], keys: {}, pan: t.pan, library_profile: t.library_profile, stage_gain_db: stel ? stel.stage_gain_db : 0 };
}
function valuesOf(t) {
  const o = original(t);
  return st.ab ? o : Object.assign(o, st.edits[t.name] || {});
}
const changed = () => Object.keys(st.edits).length + Object.keys(st.sceneEdits).length + (st.masterChain ? 1 : 0);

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
function placeNow(t) {
  const p = pathOfTrack(t);
  return p ? p(audio.position()) : (valuesOf(t).spatial || {});
}
let lastRoom = '', lastPathKey = '';
function refreshMotion(force) {
  if (!st.S || !stage) return;
  // the room drawn is the room heard: the scenes blended with the weights the convolvers crossfade with, every frame
  const sc = scenesNow(), pos = audio.position(), roomKey = `${pos}|${force ? Math.random() : ''}`;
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

function snapshot() { return JSON.stringify({ e: st.edits, m: st.masterChain, s: st.sceneEdits, i: st.install }); }
function remember() { st.past.push(snapshot()); if (st.past.length > 200) st.past.shift(); st.future = []; endFix(); }
function restore(s) {
  const x = JSON.parse(s); st.edits = x.e; st.masterChain = x.m; st.sceneEdits = x.s || {}; st.install = x.i || {};
  audio.masterChain = st.masterChain || st.origMaster; audio.rigSpec = rigSpec(); audio.rebuildAll(); drawSpeakers(); refresh();
}
function undo() { if (!st.past.length) return; endFix(); st.future.push(snapshot()); restore(st.past.pop()); toast('Undone'); }
function redo() { if (!st.future.length) return; endFix(); st.past.push(snapshot()); restore(st.future.pop()); toast('Redone'); }

let pendingMemo = false;
function setEdit(t, patch) {               // the edit itself, with no sound and no history
  const cur = Object.assign({}, st.edits[t.name] || {}, patch);
  const o = original(t);
  for (const k of Object.keys(cur)) if (JSON.stringify(cur[k]) === JSON.stringify(o[k])) delete cur[k];
  if (Object.keys(cur).length) st.edits[t.name] = cur; else delete st.edits[t.name];
}
function edit(t, patch, opts = {}) {
  if (!pendingMemo) { remember(); pendingMemo = true; }
  setEdit(t, patch);
  if (opts.rebuild) audio.buildTrack(t); else audio.setLevel(t);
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
  if (!pendingMemo) { remember(); pendingMemo = true; }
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
  audio.setRig(rigSpec()); drawSpeakers(); computeMess(); renderPanel();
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
  if (!pendingMemo) { remember(); pendingMemo = true; }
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
    M.estimated ? h('div', { class: 'note warn' }, 'Estimated from the notes (no stems yet). Render once and compute telemetry for measured lights.') : '',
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
  remember();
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
  bar.replaceChildren(h('div', {}, h('b', {}, 'Previewing: '), f.fx.label), h('div', { class: 'sub' }, f.fx.why),
    f.fx.previewOnly ? h('div', { class: 'warn' }, f.fx.previewOnly) : '',
    h('div', { class: 'row' },
      h('span', { class: 'ab' },
        h('button', { class: f.hearing === 'before' ? 'on' : '', title: 'Hear it as it was (key [)', onclick: () => hearFix('before') }, 'Before'),
        h('button', { class: f.hearing === 'after' ? 'on' : '', title: 'Hear it fixed (key ])', onclick: () => hearFix('after') }, 'After')),
      h('button', { title: 'Play again from just before the problem', onclick: () => { audio.seek(f.at); timeline.setTime(f.at); if (!audio.playing) togglePlay(); } }, '⟲ Replay'),
      h('span', { class: 'grow' }),
      h('button', { class: 'primary', onclick: keepFix }, 'Keep'),
      h('button', { onclick: revertFix }, 'Revert')));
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
function updateFocus() {
  const f = focusSet(), chip = $('isofocus');
  stage && stage.setFocus(f);
  chip.hidden = !f;
  if (f) {
    const solo = !st.hover;
    chip.replaceChildren(h('span', {}, `${solo ? 'Soloed' : 'Showing'}: problems with ${[...f].join(', ')}`),
      solo ? h('button', { title: 'Clear the solos', onclick: () => { st.S.tracks.forEach((t) => { t._solo = false; }); audio.refreshMutes(); timeline.refreshRows(); renderPanel(); updateFocus(); } }, '×') : '');
  }
  if (st.M) renderIssues();
}

function goIssue(i) {
  const t = st.S.tracks.find((x) => x.name === i.stems[0]);
  if (t) select(t);
  if (i.kind !== 'crowd' || i.moving) { timeline.focus(i.t0, i.t1); audio.seek(i.t0); timeline.setTime(i.t0); }
}

// ------------------------------------------------------------------------------------------------ panel
function toggleMute(t) { t._mute = !t._mute; audio.refreshMutes(); scheduleMess(); renderPanel(); timeline.refreshRows(); }
function toggleSolo(t) { t._solo = !t._solo; audio.refreshMutes(); renderPanel(); timeline.refreshRows(); updateFocus(); }
function select(t) {
  st.selected = t ? t.name : null;
  stage.setSelected(st.selected); refreshMotion(); timeline.setSelected(st.selected);
  renderPanel();
}
function renderPanel() {
  const el = $('strip');
  const t = st.S && st.S.tracks.find((x) => x.name === st.selected);
  if (!st.S) return;
  if (!t) {
    const sc = scenesNow();
    renderMaster(el, { session: st.S, library: st.lib, masterChain: st.masterChain || st.origMaster, volume: audio.volume,
      scenes: sc, current: sc.length > 1 ? sceneAt(sc, audio.position()) : 0, onScene: editScene, onCommit: commit,
      onGo: (x) => { audio.seek(x); timeline.setTime(x); renderPanel(); },
      onVolume: (v) => audio.setVolume(v),
      onMasterChain: (c) => { remember(); st.masterChain = c; audio.setMasterChain(c); updateBar(); } });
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
  });
}

// ------------------------------------------------------------------------------------------------ projects
async function loadProjects(selectId) {
  st.projects = await api.projects();
  const sel = $('project');
  const groups = { opened: 'Opened', recent: 'Recent', scan: 'Found in project folders' };
  sel.replaceChildren(h('option', { value: '' }, st.projects.length ? 'Choose a project…' : 'No projects found: open a folder'),
    ...Object.entries(groups).map(([k, label]) => {
      const ps = st.projects.filter((p) => p.source === k);
      return ps.length ? h('optgroup', { label }, ...ps.map((p) => h('option', { value: p.id, title: p.path },
        `${p.title}${p.title !== p.name ? ` (${p.name})` : ''}${p.has_stems ? '' : ' · notes only'}${p.in_skill ? '' : ' · external'}`))) : null;
    }));
  if (selectId) sel.value = selectId;
}

async function openProject(pid, score) {
  if (!pid) return;
  if (changed() && !confirm('Leave this project? Unsaved changes are dropped.')) { $('project').value = st.pid; if (st.S) $('score').value = st.S.score_file; return; }
  audio.stop();
  setBusy('Loading project…');
  try {
    const [S, lib, lays] = await Promise.all([api.session(pid, score), st.lib ? st.lib : api.fxLibrary(), api.layouts(pid).catch(() => null)]);
    st.layouts = lays ? lays.layouts : []; st.c = lays ? lays.c : 343; st.install = {}; st.fix = null; renderFixBar();
    const wantRig = localStorage.getItem('mixer.rig') || null;
    st.rigName = st.layouts.some((l) => l.name === wantRig) ? wantRig : null; audio.rigSpec = rigSpec();
    st.pid = pid; st.S = S; st.lib = lib; st.edits = {}; st.sceneEdits = {}; pathCache.clear(); st.past = []; st.future = []; st.selected = null; st.ab = false;
    st.origMaster = S.mix.master_fx || []; st.masterChain = null; audio.masterChain = st.origMaster;
    st.tel = null;
    if (S.telemetry_available) { try { st.tel = await api.telemetry(pid); } catch { /* computed later */ } }
    localStorage.setItem('mixer.pid', pid);
    history.replaceState(null, '', `?${new URLSearchParams(Object.assign(Object.fromEntries(new URLSearchParams(location.search)), { project: pid }))}`);
    await audio.load(S, lib, valuesOf);
    if (audio.mode === 'stems') { await audio.loadStems((i, n) => setBusy(`Loading stems ${i}/${n}…`)); }
    stage.setData(S.tracks, placeNow, colorOf, S.space);
    drawSpeakers(); stage.setFocus(null); st.hover = null;
    refreshMotion(true);
    timeline.fit();
    computeMess(); select(null); updateBar();
    $('stagekind').textContent = `${stage.kind === '3d' ? '3D' : 'top view'}${rigLayout() ? ` · on ${rigLayout().label} (${rigLayout().name})` : ''}`;
    const sc = $('score'), list = S.scores || [];
    sc.replaceChildren(...list.map((x) => h('option', { value: x.file, title: `${x.tracks} parts · ${x.notes} notes` }, `${x.file}${x.title ? ` — ${x.title}` : ''}`)));
    sc.value = S.score_file || ''; sc.hidden = list.length < 2;
    $('title').textContent = S.title || S.name;
    $('meta').textContent = [S.key && `${S.key} ${S.mode || ''}`, S.bpm && `${S.bpm} bpm`, S.duration_s && fmt(S.duration_s),
      `${S.tracks.length} parts`, S.path].filter(Boolean).join(' · ');
    const w = S.warnings || [];
    $('warn').textContent = w.length ? `⚠ ${w.length}` : ''; $('warn').title = w.join('\n');
    const hasStems = S.tracks.some((t) => t.stem);
    $('telemetry').hidden = !hasStems || !!st.tel;
    $('mode').textContent = audio.mode === 'stems' ? 'Stems' : 'Sketch (notes)';
    $('mode').title = audio.mode === 'stems' ? 'Playing the rendered stems through the preview chain' : 'No stems yet: a simple sketch of each part from its notes. Render to hear the real instruments.';
  } catch (e) { toast(e.message, true); console.error(e); }
  setBusy(null);
}

// ------------------------------------------------------------------------------------------------ save / render
function payload(dry) {
  const clean = (c) => (c || []).filter((x) => !x._bypass).map((x) => { const y = Object.assign({}, x); delete y._bypass; return y; });
  const tracks = {};
  for (const [name, e] of Object.entries(st.edits)) {
    tracks[name] = {};
    for (const k of EDIT_KEYS) if (k in e) tracks[name][k] = k === 'fx_mix' ? clean(e[k]) : k === 'eq_mix' ? clean(e[k]) : e[k];
  }
  const p = { dry_run: dry, tracks, score: st.S.score_file };
  if (Object.keys(st.sceneEdits).length) p.scenes = st.sceneEdits;
  if (st.masterChain) p.master_fx = clean(st.masterChain);
  return p;
}

async function save() {
  if (!changed()) return toast('Nothing to save');
  try {
    const plan = await api.save(st.pid, payload(true));
    const ok = plan.ok && plan.changes.length;
    const body = h('div', {},
      plan.problems.length ? h('div', { class: 'note warn' }, h('b', {}, 'The engine refuses these:'), h('ul', {}, ...plan.problems.map((p) => h('li', {}, p)))) : '',
      plan.changes.length ? h('table', { class: 'changes' }, h('tr', {}, h('th', {}, 'File'), h('th', {}, 'Setting'), h('th', {}, 'Was'), h('th', {}, 'Becomes')),
        ...plan.changes.map((c) => h('tr', {}, h('td', {}, c.file), h('td', {}, c.key), h('td', {}, short(c.old)), h('td', {}, short(c.new))))) : h('div', { class: 'note' }, 'No file would change.'),
      h('div', { class: 'note' }, 'Every file is backed up to .ui_backups/ in the project before it is written.'));
    const yes = await modal('Save to the project presets', body, ok ? 'Write files' : null);
    if (!yes) return;
    const res = await api.save(st.pid, payload(false));
    if (!res.ok) return toast(res.problems.join('; '), true);
    toast(`Saved ${res.written.length} file(s)`);
    const keep = st.selected;
    st.edits = {}; st.sceneEdits = {}; st.masterChain = null;
    await openProjectQuiet(keep);
  } catch (e) { toast(e.message, true); }
}

async function openProjectQuiet(keep) {
  const pos = audio.position();
  const S = await api.session(st.pid, st.S && st.S.score_file);
  st.S = S; pathCache.clear(); st.origMaster = S.mix.master_fx || []; audio.masterChain = st.origMaster;
  if (S.telemetry_available) { try { st.tel = await api.telemetry(st.pid); } catch { /* */ } }
  const bufs = audio.buffers;
  await audio.load(S, st.lib, valuesOf);
  audio.buffers = bufs; audio.pos0 = pos;
  if (audio.mode === 'stems' && !bufs.size) await audio.loadStems();
  stage.setData(S.tracks, placeNow, colorOf, S.space);
  drawSpeakers();
  refreshMotion(true);
  computeMess(); select(S.tracks.find((t) => t.name === keep) || null); updateBar();
}

async function render() {
  const draft = h('input', { type: 'checkbox', checked: true });
  const go = await modal('Render with the engine', h('div', {},
    h('div', { class: 'note' }, 'Runs scripts/pipeline.py on this project\'s score: stems, mix, master and the quality gate. Saved presets are used — save first if you want your changes in it.'),
    h('label', {}, draft, ' Draft (faster: skips tier-2 rows and does not publish to out/)')), 'Start render');
  if (!go) return;
  if (changed()) toast('Unsaved changes are not in this render', true);
  try {
    const job = await api.render(st.pid, { draft: draft.checked, score: st.S.score_file });
    const log = $('log'); $('logbox').hidden = false; log.textContent = '';
    const poll = setInterval(async () => {
      const j = await api.job(job.id);
      log.textContent = j.log.join('\n'); log.scrollTop = log.scrollHeight;
      $('jobstate').textContent = j.state;
      if (j.state !== 'running') {
        clearInterval(poll);
        toast(j.state === 'done' ? 'Render finished: reloading stems' : 'Render failed: see the log', j.state !== 'done');
        if (j.state === 'done') await openProject(st.pid, st.S.score_file);
      }
    }, 1500);
  } catch (e) { toast(e.message, true); }
}

async function telemetry() {
  setBusy('Measuring stems…');
  try { await api.computeTelemetry(st.pid); st.tel = await api.telemetry(st.pid); $('telemetry').hidden = true; audio.rebuildAll(); computeMess(); toast('Stem measurements ready'); }
  catch (e) { toast(e.message, true); }
  setBusy(null);
}

// ------------------------------------------------------------------------------------------------ chrome
const fmt = (s) => `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, '0')}`;
const short = (v) => { const s = v == null ? '—' : JSON.stringify(v); return s.length > 80 ? s.slice(0, 77) + '…' : s; };

function updateBar() {
  const n = changed();
  $('save').textContent = n ? `Save (${n})` : 'Save';
  $('save').disabled = !n;
  $('undo').disabled = !st.past.length; $('redo').disabled = !st.future.length;
  $('ab').classList.toggle('on', st.ab);
}

function toast(msg, bad) {
  const t = h('div', { class: `toast ${bad ? 'bad' : ''}` }, msg);
  $('toasts').append(t); setTimeout(() => t.remove(), bad ? 7000 : 3000);
}
function setBusy(msg) { $('busy').hidden = !msg; $('busy').textContent = msg || ''; }

function modal(title, body, okText) {
  return new Promise((res) => {
    const d = $('modal');
    d.replaceChildren(h('h3', {}, title), body, h('div', { class: 'row end' },
      h('button', { onclick: () => { d.close(); res(false); } }, 'Cancel'),
      okText ? h('button', { class: 'primary', onclick: () => { d.close(); res(true); } }, okText) : ''));
    d.showModal();
  });
}

function tick() {
  const t = audio.position();
  $('time').textContent = fmt(t);
  if (st.S && (audio.playing || t !== tick.last)) { tick.last = t; refreshMotion(); }
  if (audio.playing) {
    timeline.setTime(t);
    stage.meters((n) => audio.levelDb(n));
    if (st.rigName) stage.speakerMeters((n) => audio.speakerDb(n));
    const m = audio.masterDb();
    $('meter').style.width = `${Math.max(0, Math.min(100, (m.rms + 50) * 2))}%`;
    $('meter').classList.toggle('hot', m.peak > -1);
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

function togglePlay() {
  if (!st.S) return;
  if (audio.playing) audio.pause(); else audio.play(audio.position());
  $('play').textContent = audio.playing ? '❚❚' : '▶';
}

async function main() {
  stage = await createStage($('stage'), {
    onSelect: (t) => select(t),
    onMove: (t, sp) => {
      const keys = pathOfTrack(t) ? editedKeys(t.motion, valuesOf(t).keys) : [];
      if (keys.length) {                    // a moving part: the drag moves the key nearest the playhead, heard at that key
        const now = audio.position(), k = keys.reduce((a, b) => (Math.abs(b.t - now) < Math.abs(a.t - now) ? b : a));
        if (Math.abs(k.t - now) > 0.05) {
          audio.seek(k.t); timeline.setTime(k.t);
          toast(`Moving key ${k.index + 1} (${k.anchor.section || `${k.t} s`}) of ${t.name}: the playhead jumped to it`);
        }
        editKey(t, k.index, sp);
      } else edit(t, { spatial: Object.assign({}, valuesOf(t).spatial, sp) }, { rebuild: true });
      if (st.selected === t.name) renderPanel();
    },
    onCommit: commit,
  });
  $('stagekind').textContent = stage.kind === '3d' ? '3D' : 'top view (3D library not loaded)';
  timeline = createTimeline($('timeline'), {
    onSeek: (t, o) => scrubTo(t, o),
    onHover: (t) => { st.hover = t ? t.name : null; updateFocus(); },
    onSelect: (t) => t && select(t),
    onMute: toggleMute,
    onSolo: toggleSolo,
    scenes: scenesNow,
  });
  audio.pathOf = pathOfTrack; audio.scenesOf = scenesNow;
  $('score').addEventListener('change', (e) => openProject(st.pid, e.target.value));
  audio.onEnded = () => { $('play').textContent = '▶'; };
  $('project').addEventListener('change', (e) => openProject(e.target.value));
  $('openform').addEventListener('submit', async (e) => {
    e.preventDefault();
    const path = $('openpath').value.trim();
    if (!path) return;
    try {
      const r = await api.open(path);
      const id = r.kind === 'project' ? r.project.id : (r.projects[0] || {}).id;
      toast(r.kind === 'project' ? `Opened ${r.project.title}` : `Added ${r.projects.length} project(s) from that folder`);
      await loadProjects(id);
      if (r.kind === 'project') openProject(id);
    } catch (err) { toast(err.message, true); }
  });
  $('forget').addEventListener('click', async () => {
    if (!st.pid) return;
    await api.forget(st.pid); toast('Removed from the recent list (nothing deleted)'); await loadProjects(st.pid);
  });
  $('play').addEventListener('click', togglePlay);
  $('stop').addEventListener('click', () => { audio.stop(); $('play').textContent = '▶'; timeline.setTime(0); });
  $('route').addEventListener('change', (e) => audio.setRoute(e.target.value));
  $('ab').addEventListener('click', () => { st.ab = !st.ab; pathCache.clear(); audio.rebuildAll(); refreshMotion(true); scheduleMess(); renderPanel(); updateBar(); toast(st.ab ? 'Hearing the saved mix (B)' : 'Hearing your changes (A)'); });
  $('undo').addEventListener('click', undo); $('redo').addEventListener('click', redo);
  $('save').addEventListener('click', save); $('render').addEventListener('click', render);
  $('telemetry').addEventListener('click', telemetry);
  $('master').addEventListener('click', () => select(null));
  $('logclose').addEventListener('click', () => { $('logbox').hidden = true; });
  $('export').addEventListener('click', () => {
    const blob = new Blob([JSON.stringify(payload(true), null, 2)], { type: 'application/json' });
    h('a', { href: URL.createObjectURL(blob), download: `${(st.S || {}).name || 'mix'}_edits.json` }).click();
  });
  document.querySelectorAll('.light').forEach((el) => el.addEventListener('click', () => {
    const box = $('issues'); box.dataset.filter = box.dataset.filter === el.dataset.k ? '' : el.dataset.k;
    document.querySelectorAll('.light').forEach((x) => x.classList.toggle('sel', x.dataset.k === box.dataset.filter));
    if (st.M) renderIssues();
  }));
  window.addEventListener('keydown', (e) => {
    if (['INPUT', 'SELECT', 'TEXTAREA'].includes(e.target.tagName)) return;
    const t = st.S && st.S.tracks.find((x) => x.name === st.selected);
    if (e.code === 'Space') { e.preventDefault(); togglePlay(); }
    else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'z') { e.preventDefault(); e.shiftKey ? redo() : undo(); }
    else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'y') { e.preventDefault(); redo(); }
    else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') { e.preventDefault(); save(); }
    else if (e.key === 'Home') { audio.seek(0); timeline.setTime(0); }
    else if (e.key === 'Escape') select(null);
    else if (e.key === 'm' && t) toggleMute(t);
    else if (e.key === 's' && t) toggleSolo(t);
    else if (e.key === 'b') $('ab').click();
    else if (e.key === '[' && st.fix) hearFix('before');
    else if (e.key === ']' && st.fix) hearFix('after');
  });
  window.addEventListener('beforeunload', (e) => { if (changed()) { e.preventDefault(); e.returnValue = ''; } });
  requestAnimationFrame(tick);
  try {
    const want = new URLSearchParams(location.search).get('project') || localStorage.getItem('mixer.pid');
    await loadProjects(want);
    if (want && st.projects.some((p) => p.id === want)) openProject(want);
  } catch (e) { toast(`API not reachable at ${api.base || location.origin}: ${e.message}`, true); }
}

main();
