// wiring/commands.js - the mixer page's named commands (control.js), each calling the function its own button,
// key or drag calls. app.js hands over its state and functions in `x`; nothing here keeps state of its own.
//
// Times: a command takes a position as seconds (time_s), beats (beat) or a bar number (bar), and answers in all
// three. Levels are dB, pan is -1..1, sends are 0..2 as in the inspector. A command that writes files (save, render,
// placing a new effects part, moving a section) is marked danger, so a panel that drives the page can ask its user
// first; the page itself runs it like the button.

import { TRANSFORMS, transform as noteTransform } from '../notetools.js';
import { command, provideState } from '../control.js';
import { api } from '../api.js';
import { PANELS, PRESETS } from '../workspace.js';
import { RANGES, SHAPES, valueAt } from '../automation.js';
import * as routekit from '../routing.js';
import { freshPattern, nextPatternId } from '../patternview.js';
import { registerPluginCommands } from '../plugins.js';

const AT = { time_s: { type: 'number', desc: 'seconds from the start' }, beat: { type: 'number', desc: 'quarter-note beats from the start' },
  bar: { type: 'number', desc: 'bar number (1 = the first bar)' } };
const TRACK = { track: { type: 'string', desc: 'part name; the selected part when left out' } };
const DOCK_TABS = ['browser', 'instruments', 'editor', 'mixer', 'fx', 'pattern', 'mods', 'render', 'spectrum', 'picture', 'spotting', 'plugins'];
const STUDIO = ['presets', 'compose', 'room', 'ambience', 'instrument', 'vocal', 'sfx', 'project'];

export function installCommands(x) {
  const { st, audio } = x;
  const need = () => { if (!st.S) throw new Error('no project is open (project.open opens one)'); return st.S; };
  const track = (name) => {
    const S = need(), n = name || st.selected;
    if (!n) throw new Error('name a part (track) or select one first');
    const t = S.tracks.find((p) => p.name === n) || S.tracks.find((p) => p.name.toLowerCase() === String(n).toLowerCase());
    if (!t) throw new Error(`no part "${n}" (track.list shows them)`);
    return t;
  };
  const clock = () => x.clock();
  registerPluginCommands(() => st.pid, () => x.showDock('plugins'));
  const barBeat = (n) => {
    const bars = clock().bars;
    const hit = bars.find((b) => b.n === n);
    if (hit) return hit.b;
    if (!bars.length) return (n - 1) * 4;
    const last = bars[bars.length - 1]; return last.b + (n - last.n) * last.len;
  };
  const secOf = (a, fallback) => {
    if (a.time_s != null) return Math.max(0, a.time_s);
    if (a.beat != null) return Math.max(0, clock().sec(a.beat));
    if (a.bar != null) return Math.max(0, clock().sec(barBeat(a.bar)));
    if (fallback !== undefined) return fallback;
    throw new Error('give time_s, beat or bar');
  };
  const where = (s) => { const b = clock().beat(s); return { time_s: +s.toFixed(3), beat: +b.toFixed(3), bar: clock().barAt(b).n, label: clock().label(b) }; };
  const partRow = (t) => {
    const v = x.valuesOf(t);
    return { name: t.name, role: t.role || null, instrument: t.instrument || null, audio: !!t.audio, mute: !!t._mute, solo: !!t._solo,
      selected: st.selected === t.name, gain_db: v.gain_db, pan: v.pan ?? null, send: v.send, widen: v.widen,
      distance: (v.spatial || {}).distance ?? null, azimuth: (v.spatial || {}).azimuth ?? null, edited: !!st.edits[t.name] || !!st.noteEdits[t.name],
      frozen: x.isFrozen ? x.isFrozen(t.name) : false };
  };

  // ---------------------------------------------------------------------------------------------- state
  provideState('project', () => st.S ? { id: st.pid, name: st.S.name, score: st.S.score_file, bpm: st.S.bpm, key: st.S.key, mode: st.S.mode,
    duration_s: st.S.duration, parts: st.S.tracks.length, unsaved: x.changed(), can_undo: st.past.length, can_redo: st.future.length, hearing: st.ab ? 'B (saved)' : 'A (your changes)' } : null);
  provideState('transport', () => Object.assign({ playing: !!audio.playing, loop: x.loopSec() }, st.S ? where(audio.position()) : {}));
  provideState('selection', () => st.selected);
  provideState('layout', () => { const v = x.view; return { name: v.name, custom: !!v.custom, changed: !!v.dirty, panels: Object.fromEntries(PANELS.map(([k]) => [k, !!v[k]])), dock_tab: v.tab, studio: x.studio() && x.studio().isOpen() }; });

  // ---------------------------------------------------------------------------------------------- transport
  command('transport.play', { title: 'Play from the playhead', args: AT, keys: 'Space', run: async (a) => {
    need(); if (Object.keys(a).some((k) => a[k] != null)) x.scrubTo(secOf(a));
    if (!audio.playing) await x.togglePlay(); return where(audio.position());
  } });
  command('transport.pause', { title: 'Pause', run: async () => { if (audio.playing) await x.togglePlay(); return st.S ? where(audio.position()) : null; } });
  command('transport.toggle', { title: 'Play or pause', keys: 'Space', run: async () => { need(); await x.togglePlay(); return { playing: !!audio.playing }; } });
  command('transport.stop', { title: 'Stop and go back to the start', run: () => { x.click('stop'); return { playing: false }; } });
  command('transport.seek', { title: 'Move the playhead', args: AT, run: (a) => { need(); const s = secOf(a); x.scrubTo(s); return where(s); } });
  command('transport.where', { title: 'Where the playhead is', run: () => { need(); return where(audio.position()); } });
  command('transport.metronome', { title: 'Metronome click on or off', args: { on: { type: 'boolean', desc: 'leave out to toggle' } }, run: ({ on }) => {
    const b = document.getElementById('metro'); if (!b) throw new Error('no metronome on this page');
    if (on == null || on !== x.metro.on) b.click();
    return { on: !!x.metro.on };
  } });
  command('loop.set', { title: 'Set the loop region', args: { from_s: { type: 'number' }, to_s: { type: 'number' }, from_bar: { type: 'number' }, to_bar: { type: 'number', desc: 'the loop ends where this bar starts' } }, run: (a) => {
    need();
    const A = a.from_s ?? (a.from_bar != null ? clock().sec(barBeat(a.from_bar)) : null), B = a.to_s ?? (a.to_bar != null ? clock().sec(barBeat(a.to_bar)) : null);
    if (A == null || B == null || !(B > A)) throw new Error('give a start before an end, in seconds (from_s, to_s) or bars (from_bar, to_bar)');
    x.timeline().setLoop({ a: A, b: B }); return x.loopSec();
  } });
  command('loop.clear', { title: 'Clear the loop region', run: () => { need(); x.timeline().setLoop(null); return null; } });

  // ---------------------------------------------------------------------------------------------- project
  command('project.list', { title: 'The projects the mixer knows', run: () => st.projects.map((p) => ({ id: p.id, title: p.title || p.name || p.id, open: p.id === st.pid })) });
  command('project.open', { title: 'Open a project (and a score in it)', args: { id: { type: 'string', required: true }, score: { type: 'string' } }, run: async ({ id, score }) => {
    if (!st.projects.some((p) => p.id === id)) throw new Error(`no project "${id}" (project.list shows them)`);
    await x.openProject(id, score); return { id: st.pid, name: st.S && st.S.name };
  } });
  command('project.plan', { title: 'What a save would write, without writing: each file and setting that would change, and what the engine would refuse', run: async () => {
    need(); if (!x.changed()) return { ok: true, changes: [], problems: [], warnings: [] };
    const r = await x.savePlan(); return { ok: r.ok, changes: r.changes, problems: r.problems, warnings: r.warnings || [] }; } });
  command('project.save', { title: 'Save the edits into the project', danger: true, keys: 'Ctrl+S', run: async () => { need(); await x.save(); return { unsaved: x.changed() }; } });
  command('project.render', { title: 'Render the project with the engine', danger: true, run: async () => { need(); await x.render(); return { started: true }; } });
  command('spatial.map', { title: 'Where a rendered AmbiX file puts its sound, per band, and each placed part against the nearest heard peak (the newest ambisonic file in out/ by default)',
    args: { file: { type: 'string', desc: 'an ambisonic WAV in out/' } }, run: async (a) => {
      const S = need();
      const expect = S.tracks.map((t) => [t, x.valuesOf(t).spatial || {}]).filter(([, sp]) => sp.azimuth != null).map(([t, sp]) => [+sp.azimuth, +(sp.elevation || 0), t.name]);
      const doc = await api.spatialMap(st.pid, { file: a.file, expect });
      return { file: doc.file, files: doc.files.map((f) => f.file), order: doc.order, bands: doc.bands, placed_vs_heard: doc.placed_vs_heard };
    } });
  command('edit.undo', { title: 'Undo', keys: 'Ctrl+Z', run: () => { x.undo(); return { can_undo: st.past.length, can_redo: st.future.length }; } });
  command('edit.redo', { title: 'Redo', keys: 'Ctrl+Shift+Z', run: () => { x.redo(); return { can_undo: st.past.length, can_redo: st.future.length }; } });
  command('edit.history', { title: 'The undo history: every step with its label and time (undo: newest first; redo: next first). Kept with the project until a save', run: () => {
    const { past, future } = x.historySteps();
    return { undo: past.reverse().map((m, i) => ({ steps: i + 1, label: m.label, at: m.at })), redo: future.reverse().map((m, i) => ({ steps: i + 1, label: m.label, at: m.at })), unsaved: x.changed() };
  } });
  command('edit.jump', { title: 'Move through the undo history in one go: steps < 0 undoes that many, steps > 0 redoes', args: { steps: { type: 'number', required: true } },
    run: (a) => x.jumpHistory(a.steps) });
  command('edit.clear_history', { title: 'Forget every undo and redo step; the unsaved edits stay as they are', run: () => x.forgetHistory() });
  command('mix.ab', { title: 'Hear the saved mix (B) or your changes (A)', args: { hear: { type: 'string', enum: ['A', 'B'], desc: 'leave out to toggle' } }, run: ({ hear }) => {
    need(); if (!hear || (hear === 'B') !== st.ab) x.click('ab'); return { hearing: st.ab ? 'B' : 'A' };
  } });

  // ---------------------------------------------------------------------------------------------- panels and layout
  command('panel.list', { title: 'The panels and which are open', run: () => {
    const v = x.view;
    return { panels: PANELS.map(([id, label]) => ({ id, label, open: !!v[id] })), dock_tabs: DOCK_TABS.map((id) => ({ id, open: !!v.dock && v.tab === id })),
      layouts: PRESETS.map((p) => ({ id: p.id, label: p.label, hint: p.hint, current: !v.custom && v.name === p.id })), studio_views: STUDIO };
  } });
  const panelArg = { panel: { type: 'string', required: true, enum: [...PANELS.map((p) => p[0]), ...DOCK_TABS], desc: 'a panel, or a bottom-panel tab' } };
  const setPanel = (panel, on) => {
    if (DOCK_TABS.includes(panel)) { if (on) x.showDock(panel); else if (x.view.tab === panel) x.ws.change({ dock: 0 }); }
    else x.ws.change({ [panel]: on ? 1 : 0 });
    return { panel, open: DOCK_TABS.includes(panel) ? !!x.view.dock && x.view.tab === panel : !!x.view[panel] };
  };
  command('panel.open', { title: 'Open a panel', args: panelArg, run: ({ panel }) => setPanel(panel, true) });
  command('panel.close', { title: 'Close a panel', args: panelArg, run: ({ panel }) => setPanel(panel, false) });
  command('panel.toggle', { title: 'Open or close a panel', args: panelArg, run: ({ panel }) => setPanel(panel, DOCK_TABS.includes(panel) ? !(x.view.dock && x.view.tab === panel) : !x.view[panel]) });
  command('layout.apply', { title: 'Switch to a built-in layout', args: { name: { type: 'string', required: true, enum: PRESETS.map((p) => p.id) } }, keys: 'Alt+1..5', run: ({ name }) => { x.ws.apply(name, false); return { layout: name }; } });
  command('layout.size', { title: 'Resize the panels (fractions of the window, widths in px)', args: { top: { type: 'number', desc: 'top row share 0.15..0.85' }, dock: { type: 'number', desc: 'bottom panel share 0.15..0.85' }, inspector_px: { type: 'number' }, problems_px: { type: 'number' } }, run: (a) => {
    const clip = (v, lo, hi) => Math.max(lo, Math.min(hi, v)), p = {};
    if (a.top != null) p.topF = clip(a.top, 0.15, 0.85);
    if (a.dock != null) p.dockF = clip(a.dock, 0.15, 0.85);
    if (a.inspector_px != null) p.stripW = clip(a.inspector_px, 220, 720);
    if (a.problems_px != null) p.issuesW = clip(a.problems_px, 180, 560);
    if (!Object.keys(p).length) throw new Error('give top, dock, inspector_px or problems_px');
    x.ws.change(p); return p;
  } });
  command('studio.open', { title: 'Open a full-screen designer', args: { view: { type: 'string', required: true, enum: STUDIO }, from: { type: 'string', desc: 'the preset or design to start from' },
    with: { type: 'object', desc: 'what else the designer opens on: presets {kind, name}, compose {tool: suggest|generate|notesplan}, project {kind, file}, sfx {way}' } }, run: async ({ view, from, with: more }) => {
    need(); const arg = Object.assign({}, more || {}, from ? { from } : {}); await x.studio().open(view, Object.keys(arg).length ? arg : null); return { open: view };
  } });
  command('studio.close', { title: 'Close the full-screen designer', run: () => { const s = x.studio(); if (s && s.isOpen()) s.close(); return { open: false }; } });

  // ---------------------------------------------------------------------------------------------- parts
  command('track.list', { title: 'The parts with their levels and state', run: () => need().tracks.map(partRow) });
  command('track.get', { title: 'One part in full', args: TRACK, run: ({ track: n }) => partRow(track(n)) });
  command('track.select', { title: 'Select a part (or the master with none)', args: { track: { type: 'string' } }, run: ({ track: n }) => { need(); x.select(n ? track(n) : null); return { selected: st.selected }; } });
  command('track.mute', { title: 'Mute or unmute a part', args: Object.assign({ on: { type: 'boolean', desc: 'leave out to toggle' } }, TRACK), run: ({ track: n, on }) => {
    const t = track(n); if (on == null || !!t._mute !== on) x.toggleMute(t); return { track: t.name, mute: !!t._mute };
  } });
  command('track.solo', { title: 'Solo a part', args: Object.assign({ on: { type: 'boolean', desc: 'leave out to toggle' } }, TRACK), run: ({ track: n, on }) => {
    const t = track(n); if (on == null || !!t._solo !== on) x.toggleSolo(t); return { track: t.name, solo: !!t._solo };
  } });
  command('track.set', { title: 'Set a part\'s level, pan, room send, width or distance', args: Object.assign({
    gain_db: { type: 'number', desc: '-60..+12 dB' }, pan: { type: 'number', desc: '-1 (left)..1 (right)' }, send: { type: 'number', desc: 'room send 0..2' },
    widen: { type: 'number', desc: '0..1' }, distance: { type: 'number', desc: 'metres from the listener' }, azimuth: { type: 'number', desc: 'degrees, 0 = front' } }, TRACK), run: (a) => {
    const t = track(a.track), v = x.valuesOf(t), patch = {}; let rebuild = false;
    const clip = (k, lo, hi) => { if (a[k] != null) patch[k] = Math.max(lo, Math.min(hi, a[k])); };
    clip('gain_db', -60, 12); clip('pan', -1, 1); clip('send', 0, 2); clip('widen', 0, 1);
    if (a.distance != null || a.azimuth != null) {
      const sp = Object.assign({}, v.spatial || {});
      if (a.distance != null) sp.distance = Math.max(0.3, Math.min(200, a.distance));
      if (a.azimuth != null) sp.azimuth = ((a.azimuth + 180) % 360 + 360) % 360 - 180;
      patch.spatial = sp; rebuild = true;
    }
    if (!Object.keys(patch).length) throw new Error('give gain_db, pan, send, widen, distance or azimuth');
    x.edit(t, patch, { rebuild, rerender: true }); x.commit(); x.timeline().draw();
    return partRow(t);
  } });
  command('track.edit_notes', { title: 'Open a part in the note editor', args: Object.assign({}, TRACK, AT), run: (a) => {
    const t = track(a.track); x.openEditor(t, a.time_s != null || a.beat != null || a.bar != null ? secOf(a) : null); return { editing: t.name };
  } });

  // ---------------------------------------------------------------------------------------------- notes
  command('notes.get', { title: 'A part\'s notes in beats ({t, d, p, v})', args: Object.assign({ from_beat: { type: 'number' }, to_beat: { type: 'number' } }, TRACK), run: (a) => {
    const t = track(a.track); if (t.audio) throw new Error(`${t.name} is recorded audio, it has clips and no notes`);
    return x.notesBeats(t).filter((n) => (a.from_beat == null || n.t + n.d > a.from_beat) && (a.to_beat == null || n.t < a.to_beat))
      .map((n) => Object.assign({ t: n.t, d: n.d, p: n.p, v: n.v, art: n.art || null }, n.kw && n.kw.pattern ? { pattern: n.kw.pattern } : {}));
  } });
  command('notes.set', { title: 'Replace a part\'s notes (one undo step); notes in beats {t, d, p (MIDI), v (1..127)}', args: Object.assign({ notes: { type: 'array', required: true }, why: { type: 'string', desc: 'shown in the editor\'s note line' } }, TRACK), run: (a) => {
    const t = track(a.track); if (t.audio) throw new Error(`${t.name} is recorded audio, it has clips and no notes`);
    const old = x.notesBeats(t);
    const arr = a.notes.map((n, i) => {
      const t0 = Number(n.t), d = Number(n.d), p = Math.round(Number(n.p)), v = Math.round(Number(n.v ?? 90));
      if (![t0, d, p, v].every(Number.isFinite) || t0 < 0 || d <= 0 || p < 0 || p > 127 || v < 1 || v > 127) throw new Error(`note ${i + 1}: t >= 0, d > 0, p 0..127, v 1..127`);
      const same = old.find((o) => Math.abs(o.t - t0) < 1e-6 && o.p === p);           // a note kept in place keeps its link to the score
      return { t: t0, d, p, v, art: n.art || (same && same.art) || null, idx: same ? same.idx : null, off: same ? same.off || 0 : 0, kw: same ? same.kw || null : null };
    }).sort((p, q) => p.t - q.t || p.p - q.p);
    x.setNotes(t, arr, a.why || `${arr.length} notes set from a panel`);
    return { track: t.name, notes: arr.length };
  } });

  const tnames = Object.keys(TRANSFORMS);
  command('notes.transform', { title: `Change a part's notes in one undo step: ${tnames.join(', ')}`, args: Object.assign({
    op: { type: 'string', required: true, enum: tnames }, params: { type: 'object', desc: 'the op\'s settings, e.g. {"step": 0.25} for chop; editor.transforms lists them' },
    selected: { type: 'boolean', desc: 'act on the notes selected in the note editor (that part must be open there)' },
    from_beat: { type: 'number' }, to_beat: { type: 'number' }, pitch_lo: { type: 'number' }, pitch_hi: { type: 'number' },
  }, TRACK), run: (a) => {
    const t = track(a.track); if (t.audio) throw new Error(`${t.name} is recorded audio, it has clips and no notes`);
    const ed = x.editor && x.editor();
    if (a.selected) {
      if (!ed || !ed.track() || ed.track().name !== t.name) throw new Error(`open ${t.name} in the note editor first (track.edit_notes)`);
      const r = ed.transform(a.op, a.params || {}); if (!r) throw new Error('nothing to change');
      return Object.assign({ track: t.name, op: a.op }, r);
    }
    const list = x.notesBeats(t);
    const ks = new Set(list.map((n, i) => (((a.from_beat == null || n.t + n.d > a.from_beat) && (a.to_beat == null || n.t < a.to_beat)
      && (a.pitch_lo == null || n.p >= a.pitch_lo) && (a.pitch_hi == null || n.p <= a.pitch_hi)) ? i : -1)).filter((i) => i >= 0));
    if (!ks.size) throw new Error('no notes in that range');
    const r = noteTransform(a.op, list, ks, a.params || {});
    const out = r.notes.slice().sort((p, q) => p.t - q.t || p.p - q.p);
    x.setNotes(t, out, `${TRANSFORMS[a.op].label.toLowerCase()} (${ks.size} notes)`);
    return { track: t.name, op: a.op, changed: ks.size, notes: out.length };
  } });

  // ---------------------------------------------------------------------------------------------- the note editor's view
  const ed = () => { const e = x.editor && x.editor(); if (!e) throw new Error('the note editor is not ready'); return e; };
  const edOpen = () => { const e = ed(); if (!e.track()) throw new Error('no part is open in the note editor (track.edit_notes opens one)'); return e; };
  command('editor.state', { title: 'What the note editor shows: part, tool, snap, selection, view', run: () => ed().state() });
  command('editor.transforms', { title: 'The note transforms and their settings', run: () => Object.fromEntries(Object.entries(TRANSFORMS).map(([k, o]) => [k, {
    label: o.label, params: o.params.map(([n, l, lo, hi, , d]) => (Array.isArray(lo) ? { name: n, label: l, choices: lo, default: d } : { name: n, label: l, min: lo, max: hi, default: d })) }])) });
  command('editor.tool', { title: 'Pick the note editor\'s tool', args: { tool: { type: 'string', required: true, enum: ['select', 'draw', 'slice', 'erase'] } }, run: ({ tool }) => { ed().setTool(tool); return ed().state(); } });
  command('editor.snap', { title: 'Set the note editor\'s snap in beats (bar, 1, 0.5, 0.25, 0.125, or 0 for off)', args: { snap: { required: true } }, run: ({ snap }) => { ed().setSnap(snap); return ed().state(); } });
  command('editor.lane', { title: 'What the editor\'s bottom lane shows', args: { lane: { type: 'string', required: true, enum: ['vel', 'cc11', 'bend'] } }, run: ({ lane }) => { ed().setLane(lane); return ed().state(); } });
  command('editor.view', { title: 'Fold to used pitches, show other parts as ghosts, follow the playhead', args: { fold: { type: 'boolean' }, ghosts: { type: 'boolean' }, follow: { type: 'boolean' } }, run: (a) => {
    const e = ed(); for (const k of ['fold', 'ghosts', 'follow']) if (a[k] != null) e.setPref(k, a[k]); return e.state();
  } });
  command('editor.select', { title: 'Select notes in the editor: all, none, or by beats and pitch', args: { all: { type: 'boolean' }, none: { type: 'boolean' }, from_beat: { type: 'number' }, to_beat: { type: 'number' }, pitch_lo: { type: 'number' }, pitch_hi: { type: 'number' } }, run: (a) => {
    const e = edOpen(); return { selected: e.select(a), notes: e.selection() };
  } });
  command('editor.show', { title: 'Show a stretch of beats in the editor (leave both out to fit every note)', args: { from_beat: { type: 'number' }, to_beat: { type: 'number' } }, run: (a) => {
    const e = edOpen(); if (a.from_beat == null && a.to_beat == null) e.fit(); else e.show(a.from_beat ?? 0, a.to_beat); return e.state();
  } });
  command('editor.loop_selection', { title: 'Loop playback over the notes selected in the editor', run: () => {
    const r = edOpen().loopSelection(); if (!r) throw new Error('select some notes first (editor.select)'); return r;
  } });

  // ---------------------------------------------------------------------------------------------- the console (Mixer tab)
  const con = () => { const c = x.console && x.console(); if (!c) throw new Error('the mixer console is not ready'); return c; };
  command('console.state', { title: 'The mixer console: strip width, filter, hidden strips, held peaks', run: () => { need(); return con().state(); } });
  command('console.layout', { title: 'Narrow or wide strips, and which kind of part to show (all, or a role)', args: { wide: { type: 'boolean' }, filter: { type: 'string' } }, run: (a) => {
    need(); const c = con(); if (a.wide != null) c.setWide(a.wide); if (a.filter != null) c.setFilter(a.filter); return c.state();
  } });
  command('console.hide', { title: 'Hide or show a part\'s strip on the console (a view setting, not saved in the project)', args: Object.assign({ hidden: { type: 'boolean', required: true } }, TRACK), run: (a) => {
    const t = track(a.track); con().hide(t.name, a.hidden); return con().state();
  } });
  command('console.show_all', { title: 'Show every strip again', run: () => { need(); con().showAll(); return con().state(); } });
  command('console.reset_peaks', { title: 'Reset every held peak on the console', run: () => { need(); con().resetPeaks(); return con().state(); } });

  // ---------------------------------------------------------------------------------------------- render window
  const rv = () => { const r = x.renderView(); if (!r) throw new Error('the render window is not ready'); return r; };
  const RENDER_SET = {
    range: { type: 'string', enum: ['whole', 'loop', 'markers', 'custom'], desc: 'whole piece, the loop, between markers, or the times a and b' },
    from: { type: 'number', desc: 'markers: index of the first marker (0 = the first)' }, to: { type: 'number', desc: 'markers: index of the end marker; the number of markers = the end' },
    a: { type: 'number', desc: 'custom: start in seconds' }, b: { type: 'number', desc: 'custom: end in seconds' },
    mix: { type: 'boolean', desc: 'write the mix' }, tracks: { type: 'any', desc: '"all", "none" or a list of part names' },
    roles: { type: 'any', desc: '"all" or a list of roles, each summed into one file' },
    pattern: { type: 'string', desc: 'file name pattern of {project} {title} {stem} {kind} {version} {date} {range}' },
    bits: { type: 'number', enum: [16, 24, 32], desc: '16 (dithered), 24 or 32-bit float' },
    loudness: { type: 'boolean', desc: 'match the loudness target' }, target_lufs: { type: 'number', desc: 'loudness target (turns matching on)' },
    ceiling_dbtp: { type: 'number', desc: 'true-peak ceiling' }, stems_follow: { type: 'boolean', desc: 'stems get the mix\'s gain' },
    render: { type: 'boolean', desc: 'run the engine before packaging' }, draft: { type: 'boolean', desc: 'a draft engine render' },
  };
  command('render.state', { title: 'The render window\'s settings and the file names they give', run: () => { need(); return rv().state(); } });
  command('render.set', { title: 'Change the render window\'s settings (range, what to write, names, format, loudness, engine)', args: RENDER_SET, run: (a) => { need(); return rv().set(a); } });
  command('render.names', { title: 'The file names a render with these settings would write', args: RENDER_SET, run: async (a) => { need(); const r = await rv().previewNames(Object.keys(a).length ? a : null); return { files: r.files, version: r.version }; } });
  command('render.add', { title: 'Queue a render with the window\'s settings (and any given here); it runs in the background', danger: true, args: RENDER_SET,
    run: async (a) => { need(); const i = await rv().add(Object.keys(a).length ? a : null); return { id: i.id, version: i.version, files: i.planned.map((f) => f.name), state: i.state }; } });
  command('render.queue', { title: 'The render queue and the finished renders with their files, loudness and true peak', run: async () => { need(); const d = await rv().refresh();
    return { queue: d.queue.map((i) => ({ id: i.id, version: i.version, state: i.state, progress: i.progress, files: i.planned.map((f) => f.name), error: i.error })),
      renders: d.renders.map((r) => ({ folder: r.folder, version: r.version, range: r.range, files: r.files })) }; } });
  command('render.cancel', { title: 'Drop a waiting render or stop a running one', args: { id: { type: 'string', required: true } }, run: async ({ id }) => { need(); await rv().cancel(id); return { cancelled: id }; } });

  // ---------------------------------------------------------------------------------------------- modifiers and macros
  // A modifier moves a part's level, pan or room send by itself (modifiers.js has the fields of each type); a macro is one
  // 0..1 knob that moves several settings on several parts. Each change is one undo step, saved with the score.
  const MOD_TYPES = ['lfo', 'step', 'random', 'breakpoint', 'follower', 'tracker'];
  const modIndex = (list, a) => {
    if (a.id != null) { const i = list.findIndex((m) => m.id === a.id); if (i < 0) throw new Error(`no modifier "${a.id}" (mod.list shows them)`); return i; }
    if (a.index != null) { const i = Math.trunc(a.index); if (!list[i]) throw new Error(`no modifier at index ${i}`); return i; }
    throw new Error('name the modifier by id or index');
  };
  const MOD_REF = Object.assign({ id: { type: 'string', desc: 'the modifier\'s id' }, index: { type: 'number', desc: 'its place in the part\'s list, from 0' } }, TRACK);
  command('mod.values', { title: 'A part\'s level, pan or send as it plays, with its lanes, modifiers and macros together: [[time_s, value]] over a range',
    args: Object.assign({ param: { type: 'string', required: true, enum: ['gain_db', 'pan', 'send'] }, from_s: { type: 'number', default: 0 }, to_s: { type: 'number' }, points: { type: 'number', default: 33 } }, TRACK),
    run: (a) => {
      const t = track(a.track), L = x.lanesSec(t)[a.param], from = Math.max(0, a.from_s || 0), to = a.to_s != null ? a.to_s : from + 8, n = Math.max(2, Math.min(2000, Math.trunc(a.points || 33)));
      const vals = [];
      for (let i = 0; i < n; i++) { const s = from + (to - from) * i / (n - 1); vals.push([+s.toFixed(4), L && L.length ? +valueAt(L, s).toFixed(4) : null]); }
      return { track: t.name, param: a.param, moving: !!(L && L.length), values: vals };
    } });
  command('mod.list', { title: 'A part\'s modifiers (what moves its level, pan or send by itself)', args: TRACK, run: ({ track: n }) => { const t = track(n); return { track: t.name, modifiers: x.modsOf(t.name) }; } });
  command('mod.add', { title: 'Add a modifier to a part (one undo step). type: lfo, step, random, breakpoint, follower or tracker; fields fills or overrides its settings, e.g. {"rate": "1/8", "targets": [{"param": "gain_db", "amount": -6}]}',
    args: Object.assign({ type: { type: 'string', required: true, enum: MOD_TYPES }, fields: { type: 'object', desc: 'settings over the type\'s defaults' } }, TRACK),
    run: (a) => {
      const t = track(a.track), list = JSON.parse(JSON.stringify(x.modsOf(t.name)));
      if (list.length >= 8) throw new Error('a part takes 8 modifiers at most');
      let k = 1; while (list.some((m) => m.id === `${a.type}${k}`)) k++;
      const m = Object.assign(x.freshMod(a.type, `${a.type}${k}`), a.fields || {}, { type: a.type });
      if (list.some((o) => o.id === m.id)) throw new Error(`a modifier "${m.id}" is already on ${t.name}`);
      list.push(m);
      return { track: t.name, id: m.id, modifiers: x.setMods(t.name, list, `add ${a.type}`) };
    } });
  command('mod.set', { title: 'Change a modifier\'s settings (one undo step); patch is merged over it, a null field drops it', args: Object.assign({ patch: { type: 'object', required: true } }, MOD_REF),
    run: (a) => {
      const t = track(a.track), list = JSON.parse(JSON.stringify(x.modsOf(t.name))), i = modIndex(list, a);
      for (const [k, v] of Object.entries(a.patch)) { if (k === 'type') throw new Error('the type of a modifier cannot change: remove it and add another'); if (v === null) delete list[i][k]; else list[i][k] = v; }
      return { track: t.name, modifiers: x.setMods(t.name, list, `${list[i].id || 'modifier'} changed`) };
    } });
  command('mod.remove', { title: 'Remove a modifier from a part (one undo step)', args: MOD_REF, run: (a) => {
    const t = track(a.track), list = JSON.parse(JSON.stringify(x.modsOf(t.name))), i = modIndex(list, a), gone = list.splice(i, 1)[0];
    return { track: t.name, removed: gone.id || gone.type, modifiers: x.setMods(t.name, list, `${gone.id || gone.type} removed`) };
  } });
  const macroAt = (list, name) => { const i = list.findIndex((m) => m.name === name); if (i < 0) throw new Error(`no macro "${name}" (macro.list shows them)`); return i; };
  const MACRO_TARGETS = { type: 'array', desc: '[{track, param: gain_db|pan|send, amount}]: how far each setting moves with the macro at 1' };
  const cleanTargets = (ts) => (ts || []).map((tg) => { const t = track(tg.track); if (!['gain_db', 'pan', 'send'].includes(tg.param)) throw new Error(`a macro moves gain_db, pan or send, not "${tg.param}"`); return { track: t.name, param: tg.param, amount: Number(tg.amount) || 0 }; });
  command('macro.list', { title: 'The mix macros: each knob\'s value and what it moves', run: () => { need(); return { macros: x.macrosNow() }; } });
  command('macro.add', { title: 'Add a mix macro (one undo step)', args: { name: { type: 'string', required: true }, value: { type: 'number', desc: '0..1, default 0' }, targets: MACRO_TARGETS },
    run: (a) => { need(); const list = JSON.parse(JSON.stringify(x.macrosNow()));
      if (list.some((m) => m.name === a.name)) throw new Error(`a macro "${a.name}" already exists`);
      list.push({ name: a.name, value: Math.max(0, Math.min(1, Number(a.value) || 0)), targets: cleanTargets(a.targets) });
      return { macros: x.setMacros(list, `Macro ${a.name} added`) }; } });
  command('macro.set', { title: 'Turn a macro or change it (one undo step): value 0..1, a new name or its targets', args: { name: { type: 'string', required: true }, value: { type: 'number' }, rename: { type: 'string' }, targets: MACRO_TARGETS },
    run: (a) => { need(); const list = JSON.parse(JSON.stringify(x.macrosNow())), i = macroAt(list, a.name);
      if (a.value != null) list[i].value = Math.max(0, Math.min(1, Number(a.value) || 0));
      if (a.targets) list[i].targets = cleanTargets(a.targets);
      if (a.rename) { if (list.some((m, k) => k !== i && m.name === a.rename)) throw new Error(`a macro "${a.rename}" already exists`); list[i].name = a.rename; }
      return { macros: x.setMacros(list, `Macro ${list[i].name}`) }; } });
  command('macro.remove', { title: 'Delete a macro (one undo step)', args: { name: { type: 'string', required: true } },
    run: ({ name }) => { need(); const list = JSON.parse(JSON.stringify(x.macrosNow())), i = macroAt(list, name); list.splice(i, 1); return { macros: x.setMacros(list, `Macro ${name} removed`) }; } });

  // ---------------------------------------------------------------------------------------------- buses and routing
  // buses (aux returns, groups, VCAs), each part's group, VCA, sends and sidechain: one plan the render follows
  // (scripts/render_plan.py); the preview plays the groups' and VCAs' levels. Every change is one undo step.
  const rnow = () => ({ buses: JSON.parse(JSON.stringify(x.busesNow())), routing: JSON.parse(JSON.stringify(x.routingNow())) });
  const busAt = (all, name) => { const b = all.find((v) => v.name === name); if (!b) throw new Error(`no bus "${name}" (bus.list shows them)`); return b; };
  const BUS_ARGS = { gain_db: { type: 'number', desc: '-60..12' }, mute: { type: 'boolean' }, out: { type: 'string', desc: 'master or a group (aux, group)' },
    room: { type: 'string', desc: 'a room for an aux (bus.list gives the names)' }, vca: { type: 'string', desc: 'a parent VCA (vca)' }, fx: { type: 'array', desc: 'effects, as a part\'s fx chain (aux, group; heard in a render)' } };
  command('bus.list', { title: 'The buses, every part\'s routing, the rooms an aux can run and how many buses fit', run: () => {
    const S = need(), r = rnow();
    return Object.assign(r, { rooms: S.aux_rooms || [], max_buses: S.max_buses || 8,
      fold_db: Object.fromEntries(S.tracks.map((t) => [t.name, +routekit.foldDb(r.buses, r.routing, t.name).toFixed(2)]).filter((e) => e[1])) });
  } });
  command('bus.add', { title: 'Add a bus (one undo step): kind aux, submix (a group) or vca', args: Object.assign({ kind: { type: 'string', required: true, enum: routekit.KINDS },
    name: { type: 'string', desc: 'default: Aux 1, Group 1, VCA 1...' } }, BUS_ARGS), run: (a) => {
    const S = need(), r = rnow();
    const b = Object.assign({ name: a.name || routekit.freshName(a.kind, r.buses, S.tracks.map((t) => t.name)), kind: a.kind },
      Object.fromEntries(Object.keys(BUS_ARGS).filter((k) => a[k] !== undefined).map((k) => [k, a[k]])));
    return Object.assign({ added: b.name }, x.setRouting({ buses: [...r.buses, b], routing: r.routing }, `${b.name} added`));
  } });
  command('bus.set', { title: 'Change a bus or rename it (one undo step; every route follows a rename); null clears a field', args: Object.assign({ name: { type: 'string', required: true },
    rename: { type: 'string' } }, BUS_ARGS), run: (a) => {
    need(); let r = rnow(); const b = busAt(r.buses, a.name);
    for (const k of Object.keys(BUS_ARGS)) if (k in a) { if (a[k] === null) delete b[k]; else b[k] = a[k]; }
    if (a.rename && a.rename !== a.name) r = routekit.renameBus(r.buses, r.routing, a.name, a.rename);
    return x.setRouting(r, `${a.rename || a.name} changed`);
  } });
  command('bus.remove', { title: 'Remove a bus (one undo step): its parts go back to the master, its sends go', args: { name: { type: 'string', required: true } }, danger: true, run: ({ name }) => {
    need(); const r = rnow(); busAt(r.buses, name); return x.setRouting(routekit.removeBus(r.buses, r.routing, name), `${name} removed`);
  } });
  command('route.set', { title: 'Where a part goes (one undo step): its group (out), its VCA and its sidechain; null clears one', args: Object.assign({
    out: { type: 'string', desc: 'master or a group' }, vca: { type: 'string' },
    duck: { type: 'any', desc: '{by: part, db: -40..0} to be ducked by that part, false for never, null for automatic' } }, TRACK), run: (a) => {
    need(); const t = track(a.track), r = rnow(), patch = {};
    for (const k of ['out', 'vca', 'duck']) if (k in a) patch[k] = a[k];
    if (patch.duck && typeof patch.duck === 'object') patch.duck = { by: track(patch.duck.by).name, db: Number(patch.duck.db ?? -6) };
    r.routing[t.name] = routekit.withRoute(r.routing[t.name], patch);
    return Object.assign({ track: t.name, route: r.routing[t.name] }, x.setRouting(r, `${t.name}: routing`));
  } });
  command('send.set', { title: 'Send a part to an aux bus (one undo step); level_db null removes the send', args: Object.assign({
    bus: { type: 'string', required: true }, level_db: { type: 'number', desc: '-60..12; null removes' }, pre: { type: 'boolean', desc: 'before the part\'s fader' } }, TRACK), run: (a) => {
    need(); const t = track(a.track), r = rnow(); busAt(r.buses, a.bus);
    r.routing[t.name] = routekit.withSend(r.routing[t.name], a.bus, a.level_db === undefined ? 0 : a.level_db, a.pre);
    return Object.assign({ track: t.name, route: r.routing[t.name] || {} }, x.setRouting(r, `${t.name}: send to ${a.bus}`));
  } });

  // the effect chain of an aux or a group (heard in a render): the same form as a part's chain, from the fx library.
  // `index` counts from 1. Each change is one undo step; a step the render could not run is refused and changes nothing.
  const fxBus = (all, name) => {
    const b = busAt(all, name);
    if (!routekit.FX_KINDS.includes(b.kind)) throw new Error(`${name} is a VCA: it carries no sound, so it takes no effects`);
    return b;
  };
  const fxAt = (b, n) => {
    const i = Math.round(Number(n)) - 1, chain = b.fx || [];
    if (!(i >= 0 && i < chain.length)) throw new Error(`${b.name} has no effect ${n} (it has ${chain.length}; bus.fx.list shows them)`);
    return i;
  };
  const fxRow = (step, i) => ({ index: i + 1, type: step.type, params: routekit.fxParams(step), mix: step.mix ?? null,
    start_s: step.start_s ?? null, end_s: step.end_s ?? null, automate: step.automate || null,
    character: ((st.lib && st.lib.effects && st.lib.effects[step.type]) || {}).character || null });
  const setFx = (r, b, chain, label) => {
    x.setRouting({ buses: routekit.withBusFx(r.buses, b.name, chain), routing: r.routing }, `${b.name}: ${label}`);
    return { bus: b.name, fx: chain.map(fxRow) };
  };
  const FX_VALUES = { params: { type: 'object', desc: 'the effect\'s own values by name (bus.fx.types gives them); null removes one' },
    mix: { type: 'number', desc: 'dry/wet 0..1; null: the default' }, start_s: { type: 'number', desc: 'where it starts, seconds; null: the start' },
    end_s: { type: 'number', desc: 'where it ends, seconds; null: the end' }, automate: { type: 'object', desc: '{param: {from, to, curve}}; null removes' } };
  const fxValues = (a) => {
    const patch = Object.assign({}, a.params || {});
    for (const k of ['mix', 'start_s', 'end_s', 'automate']) if (k in a) patch[k] = a[k];
    if ('type' in patch) throw new Error('the type of an effect does not change: remove it and add another');
    return patch;
  };
  command('bus.fx.types', { title: 'The effects a bus can run (the fx library), with their values and ranges; give type for one', args: { type: { type: 'string' } }, run: ({ type }) => {
    const lib = st.lib; if (!lib) throw new Error('the fx library has not loaded yet');
    const one = (n) => ({ type: n, character: lib.effects[n].character || '', params: lib.effects[n].params || {} });
    if (type) { if (!lib.effects[type]) throw new Error(`"${type}" is not an effect of the library`); return one(type); }
    return Object.keys(lib.effects).filter((n) => n !== 'external' && n !== 'custom').sort().map((n) => ({ type: n, character: lib.effects[n].character || '' }));
  } });
  command('bus.fx.list', { title: 'The effects on an aux or group bus, in order (all such buses when name is left out)', args: { name: { type: 'string' } }, run: ({ name }) => {
    need(); const r = rnow();
    if (name) { const b = fxBus(r.buses, name); return { bus: b.name, kind: b.kind, fx: (b.fx || []).map(fxRow) }; }
    return r.buses.filter((b) => routekit.FX_KINDS.includes(b.kind)).map((b) => ({ bus: b.name, kind: b.kind, fx: (b.fx || []).map(fxRow) }));
  } });
  command('bus.fx.add', { title: 'Add an effect to an aux or group bus (one undo step); at the end unless index says where', args: Object.assign({
    name: { type: 'string', required: true, desc: 'the bus' }, type: { type: 'string', required: true, desc: 'an effect of the library (bus.fx.types)' },
    index: { type: 'number', desc: 'its place, 1 = first; default: last' } }, FX_VALUES), run: (a) => {
    need(); const r = rnow(), b = fxBus(r.buses, a.name), chain = (b.fx || []).slice();
    const step = routekit.fxPatch({ type: a.type }, fxValues(a));
    const at = a.index == null ? chain.length : Math.max(0, Math.min(chain.length, Math.round(a.index) - 1));
    chain.splice(at, 0, step);
    return Object.assign({ added: at + 1 }, setFx(r, b, chain, `${a.type.replace(/_/g, ' ')} added`));
  } });
  command('bus.fx.set', { title: 'Change an effect on a bus (one undo step): its values, mix, time range or automation; null goes back to the default', args: Object.assign({
    name: { type: 'string', required: true }, index: { type: 'number', required: true, desc: '1 = the first effect' } }, FX_VALUES), run: (a) => {
    need(); const r = rnow(), b = fxBus(r.buses, a.name), i = fxAt(b, a.index), chain = b.fx.slice();
    chain[i] = routekit.fxPatch(chain[i], fxValues(a));
    return setFx(r, b, chain, `${chain[i].type.replace(/_/g, ' ')} changed`);
  } });
  command('bus.fx.remove', { title: 'Remove an effect from a bus (one undo step)', args: { name: { type: 'string', required: true }, index: { type: 'number', required: true } }, run: (a) => {
    need(); const r = rnow(), b = fxBus(r.buses, a.name), i = fxAt(b, a.index), chain = b.fx.slice(), [gone] = chain.splice(i, 1);
    return Object.assign({ removed: gone.type }, setFx(r, b, chain, `${gone.type.replace(/_/g, ' ')} removed`));
  } });
  command('bus.fx.move', { title: 'Move an effect to another place in its bus\'s chain (one undo step)', args: {
    name: { type: 'string', required: true }, index: { type: 'number', required: true }, to: { type: 'number', required: true, desc: 'its new place, 1 = first' } }, run: (a) => {
    need(); const r = rnow(), b = fxBus(r.buses, a.name), i = fxAt(b, a.index), chain = routekit.fxMove(b.fx, i, Math.round(a.to) - 1);
    return setFx(r, b, chain, `${b.fx[i].type.replace(/_/g, ' ')} moved`);
  } });
  command('bus.fx.open', { title: 'Open the effect rack of an aux or group bus under the mixer console (leave name out to close it)', args: { name: { type: 'string' } }, run: ({ name }) => {
    need(); if (name) { fxBus(rnow().buses, name); x.showDock('mixer'); }
    const c = x.console && x.console(); if (!c) throw new Error('the mixer console is not ready');
    return { fx_panel: c.openFx(name || null) };
  } });

  // ---------------------------------------------------------------------------------------------- automation
  command('automation.get', { title: 'A part\'s automation lanes in beats ([[beat, value, shape]])', args: TRACK, run: ({ track: n }) => x.lanesBeats(track(n).name) });
  command('automation.set', { title: 'Draw an automation lane (one undo step); points [[beat, value, shape?]], an empty list removes the lane', args: Object.assign({
    param: { type: 'string', required: true, enum: Object.keys(RANGES) }, points: { type: 'array', required: true } }, TRACK), run: (a) => {
    const t = track(a.track), [lo, hi] = RANGES[a.param];
    const pts = a.points.map((p, i) => {
      const b = Number(p[0]), v = Number(p[1]), sh = p[2] || 'linear';
      if (!Number.isFinite(b) || b < 0 || !Number.isFinite(v)) throw new Error(`point ${i + 1}: [beat >= 0, value]`);
      if (!SHAPES.includes(sh)) throw new Error(`point ${i + 1}: shape must be one of ${SHAPES.join(', ')}`);
      return [clock().sec(b), Math.max(lo, Math.min(hi, v)), sh];
    }).sort((p, q) => p[0] - q[0]);
    x.setLane(t.name, a.param, pts, false); x.timeline().draw();
    return { track: t.name, param: a.param, points: pts.length };
  } });

  // ---------------------------------------------------------------------------------------------- markers
  command('marker.list', { title: 'The score\'s markers', run: () => { need(); return x.markersSec().map((m) => Object.assign({ name: m.name }, where(m.t))); } });
  command('marker.add', { title: 'Add a marker', args: Object.assign({ name: { type: 'string', required: true } }, AT), run: (a) => {
    need(); const s = secOf(a, audio.position());
    x.setMarkers([...x.markersSec(), { t: s, name: a.name }]); return Object.assign({ name: a.name }, where(s));
  } });
  command('marker.remove', { title: 'Remove a marker by name', args: { name: { type: 'string', required: true } }, run: ({ name }) => {
    need(); const cur = x.markersSec(), keep = cur.filter((m) => m.name !== name);
    if (keep.length === cur.length) throw new Error(`no marker "${name}"`);
    x.setMarkers(keep); return { removed: name };
  } });
  command('marker.go', { title: 'Move the playhead to a marker', args: { name: { type: 'string', required: true } }, run: ({ name }) => {
    need(); const m = x.markersSec().find((k) => k.name === name); if (!m) throw new Error(`no marker "${name}"`);
    x.scrubTo(m.t); return where(m.t);
  } });

  // ---------------------------------------------------------------------------------------------- timeline view
  command('timeline.zoom', { title: 'Zoom the timeline (above 1 zooms in)', args: { factor: { type: 'number', required: true } }, run: ({ factor }) => {
    need(); if (!(factor > 0)) throw new Error('factor must be above 0'); x.timeline().zoom(1 / factor); return x.timeline().range();
  } });
  command('timeline.fit', { title: 'Show the whole piece', run: () => { need(); x.timeline().fit(); return x.timeline().range(); } });
  command('timeline.show', { title: 'Show a stretch of time', args: { from_s: { type: 'number', required: true }, to_s: { type: 'number', required: true } }, run: ({ from_s, to_s }) => {
    need(); if (!(to_s > from_s)) throw new Error('to_s must be after from_s'); x.timeline().focus(from_s, to_s); return x.timeline().range();
  } });
  command('timeline.lanes', { title: 'The timeline rows: each part, its height and its open automation lane', run: () => { need(); return x.timeline().lanes(); } });
  command('timeline.view', { title: 'What clips show: auto, wave or notes', args: { view: { type: 'string', enum: ['auto', 'wave', 'notes'] } }, run: ({ view }) => {
    need(); if (view) x.timeline().setView(view); return { view: x.timeline().view() };
  } });
  command('timeline.groups', { title: 'The groups on the timeline: each group bus with parts in it, the parts inside and whether it is folded', run: () => { need(); return x.timeline().groups(); } });
  command('timeline.fold', { title: 'Fold or open a group on the timeline (a view setting kept for this project, not an edit); leave folded out to toggle; group "all" for every group',
    args: { group: { type: 'string', required: true }, folded: { type: 'boolean' } }, run: ({ group, folded }) => {
      need(); const tl = x.timeline(), gs = tl.groups();
      if (group === 'all') { for (const g of gs) tl.setFold(g.group, folded ?? !gs.every((k) => k.folded)); return tl.groups(); }
      if (!gs.some((g) => g.group === group)) throw new Error(`no group "${group}" with parts on the timeline (timeline.groups shows them)`);
      tl.setFold(group, folded); return tl.groups().find((g) => g.group === group);
    } });
  command('lane.height', { title: 'Set a part\'s row height in pixels (leave px out to reset)', args: { track: { type: 'string' }, px: { type: 'number' } }, run: ({ track: n, px }) => {
    const t = track(n); x.timeline().setLaneHeight(t.name, px == null ? null : px);
    return x.timeline().lanes().find((r) => r.track === t.name);
  } });
  command('lane.automation', { title: 'Open or close a part\'s own automation lane', args: { track: { type: 'string' }, param: { type: 'string', enum: ['gain_db', 'pan', 'send', 'off'] } }, run: ({ track: n, param }) => {
    const t = track(n); x.timeline().toggleAutoLane(t.name, param || 'gain_db');
    return x.timeline().lanes().find((r) => r.track === t.name);
  } });

  // ---------------------------------------------------------------------------------------------- sound effects
  // ---------------------------------------------------------------- the Instruments tab: what a part plays, free libraries
  const ib = () => { const b = x.instruments && x.instruments(); if (!b) throw new Error('the Instruments tab is not ready'); return b; };
  command('instruments.list', { title: 'Instruments a part can play (presets, or patches of libraries in the project), or the free library catalog', group: 'instruments',
    args: { view: { type: 'string', desc: 'presets, installed or libraries' }, search: { type: 'string', desc: 'words to filter by' },
      safe: { type: 'boolean', desc: 'libraries only: keep only licences that allow selling the music (default true)' } },
    run: async (a) => {
      need(); const b = ib(); await b.load();
      if (a.view !== undefined) b.tab(a.view); if (a.safe !== undefined) b.safe(a.safe); if (a.search !== undefined) b.search(a.search);
      return { view: b.tab(), items: b.list() };
    } });
  command('instruments.refresh', { title: 'Read the instruments and libraries again', group: 'instruments', run: async () => { need(); const b = ib(); b.forget(); await b.load(true); return { items: b.list().length }; } });
  command('instruments.assign', { title: 'Play a part with an instrument (saves open edits first; the score is backed up)', group: 'instruments', danger: true,
    args: { track: { type: 'string', required: true, desc: 'the part' }, instrument: { type: 'string', required: true, desc: 'a value from instruments.list' },
      sfz: { type: 'object', desc: 'the {library, instrument} block a library row carries' } },
    run: async (a) => {
      need(); const t = st.S.tracks.find((y) => y.name === a.track); if (!t) throw new Error(`no part named ${a.track}`);
      const r = await x.assignInstrument(t, a.instrument, a.sfz || null);
      if (!r) throw new Error(`${a.track} was not changed`);
      return { track: a.track, instrument: a.instrument };
    } });
  command('library.get', { title: 'Download a free sample library (or some of its parts) into the project, in the background', group: 'instruments', danger: true,
    args: { id: { type: 'string', required: true, desc: 'a library id from instruments.list view=libraries' }, parts: { type: 'array', desc: 'part ids; all when left out' },
      licence_read: { type: 'boolean', required: true, desc: 'true only when the person opened the licence and read it' } },
    run: async (a) => { need(); const b = ib(); await b.load(); const j = await b.fetch(a.id, a.parts || [], a.licence_read); if (!j) throw new Error(`${a.id} did not start`); return { job: j.id, library: a.id }; } });
  command('library.jobs', { title: 'Library downloads started from this page and where each stands', group: 'instruments', run: () => ({ jobs: ib().jobs() }) });

  // ---------------------------------------------------------------- the Browser: sounds to put on the timeline
  const br = () => { const b = x.browser && x.browser(); if (!b) throw new Error('the Browser is not ready'); return b; };
  command('browser.list', { title: 'The sounds and effects the Browser offers (after any search and group)', group: 'browser',
    args: { search: { type: 'string', desc: 'words to filter by (name, folder, kind)' }, group: { type: 'string', desc: 'all, generated, sfx, ambience, sounds, custom, rendered or presets' } },
    run: async (a) => { need(); const b = br(); await b.load(); if (a.group !== undefined) b.group(a.group); if (a.search !== undefined) b.search(a.search); return { groups: b.groups(), items: b.list() }; } });
  command('browser.refresh', { title: 'Read the project\'s sounds again', group: 'browser', run: async () => { need(); const b = br(); b.forget(); await b.load(true); return { items: b.list().length }; } });
  command('browser.audition', { title: 'Hear a sound from the Browser (again to stop)', group: 'browser',
    args: { file: { type: 'string', required: true, desc: 'its project path, as browser.list gives it' } },
    run: async (a) => { need(); const b = br(); await b.load(); return { playing: b.audition(a.file) ? a.file : null }; } });
  command('browser.stop', { title: 'Stop hearing a sound from the Browser', group: 'browser', run: () => { br().stop(); return { playing: null }; } });
  command('browser.place', { title: 'Put a sound from the Browser on the timeline (a file as a recorded part, an SFX preset as one hit)', group: 'browser', danger: true,
    args: Object.assign({ file: { type: 'string', desc: 'a file from browser.list' }, sfx: { type: 'string', desc: 'an SFX preset name' },
      source: { type: 'string', desc: 'where the file comes from, when it does not say' }, licence: { type: 'string', desc: 'its licence, when it does not say' },
      name: { type: 'string', desc: 'the new part\'s name' }, role: { type: 'string', desc: 'the new part\'s role (default fx)' } }, AT),
    run: async (a) => {
      need(); if (!a.file === !a.sfx) throw new Error('give a file or an sfx preset, one of the two');
      const s = secOf(a, audio.position());
      const r = await br().place({ file: a.file, sfx: a.sfx, sec: s, source: a.source, licence: a.licence, name: a.name, role: a.role });
      return Object.assign({ placed: a.file || a.sfx, track: r && r.track }, where(s));
    } });
  command('sfx.place', { title: 'Place a sound effect on the timeline (into a part that plays it, or a new effects part)', danger: true,
    args: Object.assign({ name: { type: 'string', required: true, desc: 'the effect\'s name in the SFX catalogue' }, length_s: { type: 'number' }, into: { type: 'string', desc: 'an effects part to add the hit to' } }, AT), run: async (a) => {
      need(); const s = secOf(a, audio.position());
      await x.placeSfx(a.name, s, a.length_s || 1, a.into || null); return Object.assign({ placed: a.name }, where(s));
    } });

  // ---------------------------------------------------------------------------------------------- chords and patterns
  // The chord lane is beats from the score's start; `bar` (1-based) is accepted wherever `t` is.
  const bbOf = () => x.barBeats();
  const beatArg = (a, fallback) => (a.bar != null ? (Math.round(a.bar) - 1) * bbOf() : a.t != null ? Number(a.t) : fallback);
  const patArgs = {
    style: { type: 'string', desc: 'per mode: arp up|down|updown|random|outside, chords block|stab|offbeat, bass root|root5|octave|walk, melody steps|leaps|sparse' },
    rate: { type: 'number', desc: 'beats per step: 0.25 = 1/16, 0.5 = 1/8, 1 = 1/4' }, octave: { type: 'number' }, span: { type: 'number', desc: 'octaves an arpeggio climbs (1-4)' },
    gate: { type: 'number', desc: 'note length as a share of a step (0.05-4)' }, velocity: { type: 'number', desc: '0..1' }, seed: { type: 'number' },
    density: { type: 'number', desc: 'melody: share of steps with a note (0..1)' },
    rows: { type: 'array', desc: 'steps: [{p: 0..127, cells: [0..1, ...]}]' },
    from_bar: { type: 'number', desc: 'where it starts (1-based bar)' }, bars: { type: 'number', desc: 'how many bars it plays' },
  };
  const patSet = (p, a) => {
    for (const k of ['style', 'rate', 'octave', 'span', 'gate', 'velocity', 'seed', 'density', 'rows']) if (a[k] !== undefined) { if (a[k] === null) delete p[k]; else p[k] = a[k]; }
    const pl = (p.place && p.place[0]) || { at: 0, length: 4 * bbOf() };
    if (a.from_bar != null || a.bars != null) p.place = [{ at: a.from_bar != null ? Math.max(0, (Math.round(a.from_bar) - 1) * bbOf()) : pl.at, length: a.bars != null ? Math.max(1, Math.round(a.bars)) * bbOf() : pl.length }];
    return p;
  };
  const patOf = (name, id) => { const p = x.patternsOf(name).find((q) => q.id === id); if (!p) throw new Error(`${name} has no pattern "${id}" (pattern.list shows them)`); return JSON.parse(JSON.stringify(p)); };
  provideState('patterns', () => (st.S ? { chords: x.chordsNow(), patterns: x.patternsNow() } : null));
  command('chord.list', { title: 'The chord lane (beats and bars), each chord\'s notes, and the key\'s own chords', run: async () => {
    need(); const info = await x.refreshKey(), bb = bbOf();
    return { bar_beats: bb, chords: x.chordsNow().map((c) => Object.assign({ bar: +(c.t / bb + 1).toFixed(3) }, c)),
      resolved: (info && info.resolved) || [], key: info && info.key, mode: info && info.mode, triads: (info && info.triads) || [], sevenths: (info && info.sevenths) || [] };
  } });
  command('chord.set', { title: 'Put a chord on the lane at a beat or bar (one undo step); one already there is replaced',
    args: { chord: { type: 'string', required: true, desc: 'a roman numeral in the key (i, VI, V7/V) or a name (Bbmaj7)' }, t: { type: 'number' }, bar: { type: 'number' } }, run: (a) => {
      need(); const t = beatArg(a, null);
      if (t == null || !(t >= 0)) throw new Error('give t (beat) or bar');
      const list = x.chordsNow().filter((c) => Math.abs(c.t - t) > 1e-6).concat([{ t, chord: a.chord }]);
      return { chords: x.setChords(list, `${a.chord} at bar ${+(t / bbOf() + 1).toFixed(2)}`) };
    } });
  command('chord.remove', { title: 'Take the chord at a beat or bar off the lane (one undo step)', args: { t: { type: 'number' }, bar: { type: 'number' } }, run: (a) => {
    need(); const t = beatArg(a, null), list = x.chordsNow();
    if (!list.some((c) => Math.abs(c.t - t) < 1e-6)) throw new Error(`no chord at beat ${t}`);
    return { chords: x.setChords(list.filter((c) => Math.abs(c.t - t) > 1e-6), 'remove chord') };
  } });
  command('chord.replace', { title: 'Replace the whole chord lane (one undo step); [] clears it', args: { chords: { type: 'array', required: true, desc: '[{t or bar, chord}]' } }, run: (a) => {
    need(); return { chords: x.setChords(a.chords.map((c) => ({ t: beatArg(c, 0), chord: c.chord })), 'chord lane replaced') };
  } });
  command('chord.guess', { title: 'Propose a chord lane read from the parts that already play harmony (changes nothing; chord.replace applies it)', run: async () => {
    need(); return { chords: await x.guessChords() };
  } });
  command('pattern.list', { title: 'Pattern clips of a part (or every part), with how many notes each holds now', args: { track: { type: 'string' } }, run: (a) => {
    need(); const block = a.track ? { [track(a.track).name]: x.patternsOf(track(a.track).name) } : x.patternsNow();
    return Object.fromEntries(Object.entries(block).map(([n, list]) => [n, list.map((p) => Object.assign({}, p))]));
  } });
  command('pattern.add', { title: 'Add a pattern clip to a part and make its notes (one undo step)',
    args: Object.assign({ mode: { type: 'string', required: true, enum: ['arp', 'chords', 'bass', 'melody', 'steps'] }, id: { type: 'string' } }, patArgs, TRACK), run: async (a) => {
      need(); const t = track(a.track), list = x.patternsOf(t.name);
      if (a.id && list.some((p) => p.id === a.id)) throw new Error(`${t.name} already has a pattern "${a.id}"`);
      const p = patSet(freshPattern(a.mode, a.id || nextPatternId(list, a.mode), 0, 4, bbOf()), a);
      await x.makePattern(t.name, p, `${p.id} added`);
      return { track: t.name, pattern: patOf(t.name, p.id) };
    } });
  command('pattern.set', { title: 'Change a pattern clip and make it again (one undo step); note edits made to it are kept; null clears a field',
    args: Object.assign({ id: { type: 'string', required: true }, fresh: { type: 'boolean', desc: 'drop the hand edits' } }, patArgs, TRACK), run: async (a) => {
      need(); const t = track(a.track), p = patSet(patOf(t.name, a.id), a);
      if (a.fresh) { p.overrides = []; p._fresh = 1; }
      await x.makePattern(t.name, p, `${a.id} changed`);
      return { track: t.name, pattern: patOf(t.name, a.id) };
    } });
  command('pattern.remove', { title: 'Remove a pattern clip and its notes (one undo step)', args: Object.assign({ id: { type: 'string', required: true } }, TRACK), danger: true, run: (a) => {
    need(); const t = track(a.track); patOf(t.name, a.id); x.removePattern(t.name, a.id); return { track: t.name, removed: a.id };
  } });

  // ---------------------------------------------------------------------------------------------- clips, freeze, bounce
  // a recorded part's clips by number (1 = the first in the score's order); layers as clip_layers.py reads them
  const CLIP = Object.assign({ clip: { type: 'number', required: true, desc: 'clip number, 1 = the first (clip.list)' } }, TRACK);
  const recorded = (name) => { const t = track(name); if (!t.audio) throw new Error(`${t.name} is not a recorded part (its clips are notes)`); return t; };
  const clipAt = (t, n) => { const i = Math.round(Number(n)) - 1, c = x.notesBeats(t)[i]; if (!c) throw new Error(`${t.name} has no clip ${n} (clip.list shows them)`); return [i, c]; };
  const clipRow = (t, c, i) => Object.assign({ clip: i + 1, ...where(clock().sec(c.t)), length_beats: c.d, offset_s: c.off || 0 },
    { fade_in: (c.kw && c.kw.fade_in) || 0, fade_out: (c.kw && c.kw.fade_out) || 0, fade_shape: (c.kw && c.kw.fade_shape) || null, layers: (c.kw && c.kw.layers) || [] });
  provideState('frozen', () => (st.S ? x.frozenNow() : null));
  command('clip.list', { title: 'A recorded part\'s clips: where each starts, its offset in the file, fades and layers', args: TRACK, run: (a) => {
    const t = recorded(a.track); return x.notesBeats(t).map((c, i) => clipRow(t, c, i));
  } });
  command('clip.layers.set', { title: 'Replace a clip\'s layers, in order (one undo step): [{type: gain, points: [[u 0..1, dB]]} | {type: reverse} | {type: normalise, peak_db} | {type: varispeed, semitones} | {type: invert}]',
    args: Object.assign({ layers: { type: 'array', required: true } }, CLIP), run: (a) => {
      const t = recorded(a.track), [i] = clipAt(t, a.clip);
      x.setClipLayers(t.name, i, a.layers, 'layers'); return clipRow(t, x.notesBeats(t)[i], i);
    } });
  command('clip.layers.add', { title: 'Add one layer at the end of a clip\'s list (one undo step)', args: Object.assign({ layer: { type: 'object', required: true } }, CLIP), run: (a) => {
    const t = recorded(a.track), [i, c] = clipAt(t, a.clip);
    x.setClipLayers(t.name, i, [...((c.kw && c.kw.layers) || []), a.layer], `add ${a.layer && a.layer.type}`); return clipRow(t, x.notesBeats(t)[i], i);
  } });
  command('clip.split', { title: 'Cut a clip in two at a position inside it; the sound stays where it was (one undo step)', args: Object.assign({}, CLIP, AT), run: (a) => {
    const t = recorded(a.track), [i] = clipAt(t, a.clip), at = clock().beat(secOf(a));
    const two = x.splitClip(t.name, i, at);
    if (!two) throw new Error(`clip ${a.clip} does not cover ${clock().label(at)}`);
    return [clipRow(t, x.notesBeats(t)[i], i), clipRow(t, x.notesBeats(t)[i + 1], i + 1)];
  } });
  command('clip.open', { title: 'Open a clip\'s editor (fades, layers, split)', args: CLIP, run: (a) => {
    const t = recorded(a.track), [i] = clipAt(t, a.clip); x.openClip(t, i); return { track: t.name, clip: i + 1 };
  } });
  command('track.freeze', { title: 'Keep a part\'s rendered stem: renders play it instead of the part until it is unfrozen (copies the stem; save keeps it)', args: TRACK, danger: true, run: async (a) => {
    const t = track(a.track); const e = await x.freezePart(t.name); return { track: t.name, frozen: e };
  } });
  command('track.unfreeze', { title: 'Render a frozen part from its notes again (one undo step)', args: TRACK, run: (a) => {
    const t = track(a.track); if (!x.isFrozen(t.name)) throw new Error(`${t.name} is not frozen`); x.unfreezePart(t.name); return { track: t.name, frozen: false };
  } });
  command('track.bounce', { title: 'Add a part\'s rendered stem as a new recorded part (writes a file, a preset and a score part); the original is muted on the page',
    args: Object.assign({ name: { type: 'string', desc: 'the new part\'s name' } }, TRACK), danger: true, run: async (a) => {
      const t = track(a.track); return x.bouncePart(t.name, { name: a.name });
    } });
}
