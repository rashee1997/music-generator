// app.js - state and wiring. The page holds only edits on top of the session the API sent; "Save" sends the edits
// back (the API checks them with the engine's own validators and writes the presets), "Render" asks the engine for the
// real thing. Nothing here decides a sound: it previews, measures and forwards.

import { api } from './api.js';
import { AudioEngine } from './audio.js';
import { detect, frames } from './mess.js';
import { editedKeys, editedScenes, pathOf, sceneAt } from './motion.js';
import { createStage } from './stage.js';
import { h, renderMaster, renderTrack } from './strip.js';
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
  F: null, M: null, past: [], future: [],
};
const audio = new AudioEngine();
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
let lastRoom = -1, lastPathKey = '';
function refreshMotion(force) {
  if (!st.S || !stage) return;
  const sc = scenesNow(), i = sc.length > 1 && hoa() ? sceneAt(sc, audio.position()) : -1;
  if (force || i !== lastRoom) { stage.setRoom(i >= 0 ? sc[i] : (sc[0] && sc[0].geometry && hoa() ? sc[0] : null)); lastRoom = i; }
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

function snapshot() { return JSON.stringify({ e: st.edits, m: st.masterChain, s: st.sceneEdits }); }
function remember() { st.past.push(snapshot()); if (st.past.length > 200) st.past.shift(); st.future = []; }
function restore(s) { const x = JSON.parse(s); st.edits = x.e; st.masterChain = x.m; st.sceneEdits = x.s || {}; audio.masterChain = st.masterChain || st.origMaster; audio.rebuildAll(); refresh(); }
function undo() { if (!st.past.length) return; st.future.push(snapshot()); restore(st.past.pop()); toast('Undone'); }
function redo() { if (!st.future.length) return; st.past.push(snapshot()); restore(st.future.pop()); toast('Redone'); }

let pendingMemo = false;
function edit(t, patch, opts = {}) {
  if (!pendingMemo) { remember(); pendingMemo = true; }
  const cur = Object.assign({}, st.edits[t.name] || {}, patch);
  const o = original(t);
  for (const k of Object.keys(cur)) if (JSON.stringify(cur[k]) === JSON.stringify(o[k])) delete cur[k];
  if (Object.keys(cur).length) st.edits[t.name] = cur; else delete st.edits[t.name];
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

// ------------------------------------------------------------------------------------------------ mess
let messTimer = null;
function scheduleMess() { clearTimeout(messTimer); messTimer = setTimeout(computeMess, 200); }
function computeMess() {
  if (!st.S) return;
  const sc = scenesNow();
  const opts = { pathOf: hoa() ? pathOfTrack : null, rtAt: hoa() && sc.length > 1 ? (x) => sc[sceneAt(sc, x)].rt60 || 0 : null };
  st.F = frames(st.S, st.tel, valuesOf, audio.ctx, opts);
  st.M = detect(st.S, st.F, (t) => valuesOf(t), opts);
  timeline.setData(st.S, st.F, st.M, valuesOf, colorOf);
  stage.setCrowd(st.M.issues.filter((i) => i.kind === 'crowd').map((i) => i.stems));
  renderIssues();
}

function renderIssues() {
  const box = $('issues'), M = st.M;
  const counts = { clash: 0, crowd: 0, bleed: 0, clutter: 0 };
  M.issues.forEach((i) => counts[i.kind]++);
  for (const k of Object.keys(counts)) {
    const el = document.querySelector(`.light[data-k="${k}"]`);
    el.querySelector('b').textContent = counts[k];
    el.classList.toggle('lit', counts[k] > 0);
  }
  const filter = box.dataset.filter || '';
  const list = M.issues.filter((i) => !filter || i.kind === filter);
  $('issue-list').replaceChildren(
    M.estimated ? h('div', { class: 'note warn' }, 'Estimated from the notes (no stems yet). Render once and compute telemetry for measured lights.') : '',
    list.length ? '' : h('div', { class: 'note' }, filter ? 'Nothing of this kind.' : 'No mess found with the current settings.'),
    ...list.slice(0, 120).map((i) => h('div', { class: `issue k-${i.kind}`, onclick: () => goIssue(i) },
      h('div', {}, i.text), h('div', { class: 'fix' }, i.fix))));
}
function goIssue(i) {
  const t = st.S.tracks.find((x) => x.name === i.stems[0]);
  if (t) select(t);
  if (i.kind !== 'crowd' || i.moving) { timeline.focus(i.t0, i.t1); audio.seek(i.t0); timeline.setTime(i.t0); }
}

// ------------------------------------------------------------------------------------------------ panel
function toggleMute(t) { t._mute = !t._mute; audio.refreshMutes(); scheduleMess(); renderPanel(); timeline.refreshRows(); }
function toggleSolo(t) { t._solo = !t._solo; audio.refreshMutes(); renderPanel(); timeline.refreshRows(); }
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
    const [S, lib] = await Promise.all([api.session(pid, score), st.lib ? st.lib : api.fxLibrary()]);
    st.pid = pid; st.S = S; st.lib = lib; st.edits = {}; st.sceneEdits = {}; pathCache.clear(); st.past = []; st.future = []; st.selected = null; st.ab = false;
    st.origMaster = S.mix.master_fx || []; st.masterChain = null; audio.masterChain = st.origMaster;
    st.tel = null;
    if (S.telemetry_available) { try { st.tel = await api.telemetry(pid); } catch { /* computed later */ } }
    localStorage.setItem('mixer.pid', pid);
    history.replaceState(null, '', `?${new URLSearchParams(Object.assign(Object.fromEntries(new URLSearchParams(location.search)), { project: pid }))}`);
    await audio.load(S, lib, valuesOf);
    if (audio.mode === 'stems') { await audio.loadStems((i, n) => setBusy(`Loading stems ${i}/${n}…`)); }
    stage.setData(S.tracks, placeNow, colorOf, S.space);
    refreshMotion(true);
    timeline.fit();
    computeMess(); select(null); updateBar();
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
    const m = audio.masterDb();
    $('meter').style.width = `${Math.max(0, Math.min(100, (m.rms + 50) * 2))}%`;
    $('meter').classList.toggle('hot', m.peak > -1);
  }
  requestAnimationFrame(tick);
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
    onSeek: (t) => { audio.seek(t); timeline.setTime(t); },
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
