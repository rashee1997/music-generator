// browser.js - the Browser tab: every sound the project can put on the timeline, in one list.
//
//   Sounds       the WAVs the project holds (sounds.py): takes kept from the designers, SFX and ambience recordings,
//                recorded parts and the last render of each part. ▶ hears one, Add puts it at the playhead as a
//                recorded part, and a row can be dragged onto the timeline to land where it is dropped.
//   SFX presets  the effects the SFX designer made: Add places one hit at the playhead (a new effects part).
//   Import       a WAV, FLAC, AIFF or OGG from disk, the same as dropping it on the timeline.
//
// Search filters both lists by name, folder and kind; ↑ ↓ move through the rows, Enter adds, Space hears.
import { api } from './api.js';
import { h } from './strip.js';
import { modal, toast } from './ui.js';

export const DRAG_TYPE = 'application/x-mixer-sound';
export const VOICE_DRAG = 'application/x-mixer-voice';       // a voice preset: dropped on a recorded part (voicepanel.py)
const fmtS = (s) => (s == null ? '' : s < 60 ? `${(+s).toFixed(s < 10 ? 2 : 1)} s` : `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`);

export function createBrowser(root, c) {
  let sounds = null, cat = null, voices = null, err = '', q = '', group = 'all', cursor = -1, loading = null, loadedFor = null;
  const player = typeof Audio === 'function' ? new Audio() : null;
  let playingFile = null;
  if (player) player.addEventListener('ended', () => { playingFile = null; paintPlaying(); });

  const search = h('input', { type: 'search', class: 'br-search', placeholder: 'Search sounds and effects', 'aria-label': 'Search sounds and effects' });
  const groups = h('div', { class: 'seg br-groups', role: 'group', 'aria-label': 'Which sounds' });
  const list = h('div', { class: 'br-list', role: 'listbox', tabindex: '0', 'aria-label': 'Sounds' });
  const count = h('span', { class: 'sub br-count' });
  root.replaceChildren(
    h('div', { class: 'br-bar' }, search, groups, h('span', { class: 'grow' }), count,
      h('button', { title: 'Read the project\'s sounds again', onclick: () => load(true) }, 'Refresh'),
      h('button', { title: 'Bring in an audio file from disk as a recorded part at the playhead', onclick: () => c.importFile() }, 'Import file…'),
      h('button', { title: 'Design a new sound effect', onclick: () => c.openDesigner('sfx') }, 'New effect…')),
    list);
  search.addEventListener('input', () => { q = search.value.trim().toLowerCase(); cursor = -1; paint(); });
  search.addEventListener('keydown', (e) => { if (e.key === 'ArrowDown') { e.preventDefault(); list.focus(); move(1); } });
  list.addEventListener('keydown', onKey);

  async function load(force) {
    const pid = c.pid();
    if (!pid) { sounds = null; cat = null; paint(); return null; }
    if (!force && loadedFor === pid && sounds) return { sounds, cat };
    if (loading && !force) return loading;
    loading = (async () => {
      err = '';
      const [s, k, v] = await Promise.allSettled([api.sounds.list(pid), api.sfx.catalog(pid), api.voice.presets(pid)]);
      if (c.pid() !== pid) return null;
      voices = v.status === 'fulfilled' ? v.value : { items: [] };
      sounds = s.status === 'fulfilled' ? s.value : { items: [], groups: [] };
      cat = k.status === 'fulfilled' ? k.value : { items: [] };
      if (s.status === 'rejected') err = `Sounds could not be read: ${s.reason.message}`;
      loadedFor = pid;
      paint();
      return { sounds, cat };
    })();
    try { return await loading; } finally { loading = null; }
  }

  // ------------------------------------------------------------------------------------------- what the list shows
  function rows() {
    const out = [];
    const match = (...xs) => !q || xs.join(' ').toLowerCase().includes(q);
    if (sounds && group !== 'presets' && group !== 'voices') {
      for (const it of sounds.items) {
        if (group !== 'all' && it.group !== group) continue;
        if (match(it.name, it.owner, it.file, it.group)) out.push({ kind: 'file', it });
      }
    }
    if (cat && (group === 'all' || group === 'presets')) {
      for (const it of cat.items || []) if (match(it.name, it.way, it.summary || '', 'sfx preset effect')) out.push({ kind: 'sfx', it });
    }
    if (voices && (group === 'all' || group === 'voices')) {
      for (const it of voices.items || []) if (match(it.name, it.character || '', it.use, 'voice preset vocal')) out.push({ kind: 'voice', it });
    }
    return out;
  }
  function paintGroups() {
    const gs = [['all', 'All'], ...((sounds && sounds.groups) || []).filter((g) => g.count).map((g) => [g.id, g.label, g.hint, g.count])];
    if (cat && (cat.items || []).length) gs.push(['presets', 'SFX presets', 'The effects the SFX designer made', cat.items.length]);
    if (voices && (voices.items || []).length) gs.push(['voices', 'Voice presets', 'Drag one onto a recorded voice: its repair, tone and loudness', voices.items.length]);
    if (!gs.some(([id]) => id === group)) group = 'all';
    groups.replaceChildren(...gs.map(([id, label, hint, n]) => h('button', {
      class: id === group ? 'on' : '', 'aria-pressed': String(id === group), title: hint || 'Every sound',
      onclick: () => { group = id; cursor = -1; paint(); },
    }, n ? `${label} ${n}` : label)));
  }
  function paint() {
    paintGroups();
    if (!c.pid()) { list.replaceChildren(h('div', { class: 'br-empty' }, 'Open a project to see its sounds.')); count.textContent = ''; return; }
    if (!sounds) { list.replaceChildren(h('div', { class: 'br-empty' }, 'Reading the project\'s sounds…')); return; }
    const rs = rows();
    count.textContent = `${rs.length} shown`;
    const kids = [];
    if (err) kids.push(h('div', { class: 'note bad' }, err));
    if (!rs.length) {
      kids.push(h('div', { class: 'br-empty' }, q ? `Nothing matches "${q}".`
        : 'No sounds yet. Render the project, keep a take from the SFX or Ambience designer, or import a file.'));
    }
    let last = null;
    rs.forEach((r, i) => {
      const head = r.kind === 'sfx' ? 'SFX presets' : r.kind === 'voice' ? 'Voice presets' : (((sounds.groups || []).find((g) => g.id === r.it.group) || {}).label || r.it.group);
      if (group === 'all' && head !== last) { kids.push(h('div', { class: 'br-head' }, head)); last = head; }
      kids.push(row(r, i));
    });
    list.replaceChildren(...kids);
    paintPlaying();
  }
  function voiceRow(r, i) {
    const it = r.it, t = it.target || {};
    const sub = [it.use === 'sung' ? 'singing' : 'speech', t.lufs != null ? `${t.lufs} LUFS` : '', it.duck && it.duck.enabled ? 'ducks the music' : '',
      it.origin === 'project' ? 'this project' : ''].filter(Boolean).join(' · ');
    const el = h('div', { class: `br-row${i === cursor ? ' cur' : ''}`, role: 'option', draggable: 'true', 'aria-selected': String(i === cursor), 'data-i': i,
      title: `${it.character || it.name}: drag onto a recorded voice part, or select the part and press Use` },
    h('span', { class: 'br-play', 'aria-hidden': 'true' }, '🎙'),
    h('div', { class: 'br-name' }, h('span', {}, it.name.replace(/_/g, ' ')), h('span', { class: 'sub' }, sub)),
    h('span', { class: 'br-len' }),
    h('button', { class: 'br-add', title: 'Use it on the selected recorded part', onclick: (e) => { e.stopPropagation(); c.applyVoice && c.applyVoice(null, it.name); } }, 'Use'));
    el.addEventListener('dragstart', (e) => {
      e.dataTransfer.setData(VOICE_DRAG, JSON.stringify({ kind: 'voice', name: it.name }));
      e.dataTransfer.setData('text/plain', `voice preset ${it.name}`);
      e.dataTransfer.effectAllowed = 'copy';
    });
    return el;
  }
  function row(r, i) {
    if (r.kind === 'voice') return voiceRow(r, i);
    const it = r.it, file = r.kind === 'file';
    const sub = file ? [it.owner || it.file.split('/').slice(0, -1).join('/'), it.channels === 1 ? 'mono' : it.channels === 2 ? 'stereo' : `${it.channels} ch`, `${Math.round(it.rate / 100) / 10} kHz`].filter(Boolean).join(' · ')
      : [it.way, it.origin === 'project' ? 'this project' : 'library'].filter(Boolean).join(' · ');
    const el = h('div', {
      class: `br-row${i === cursor ? ' cur' : ''}`, role: 'option', draggable: 'true', 'aria-selected': String(i === cursor),
      'data-i': i, 'data-file': file ? it.file : '', title: file ? `${it.file}: drag onto the timeline, or Add at the playhead` : `${it.summary || it.name}: drag onto the timeline, or Add at the playhead`,
    },
    h('button', { class: 'br-play', 'aria-label': `Hear ${it.name}`, title: file ? 'Hear it' : 'Open it in the SFX designer to hear it', onclick: (e) => { e.stopPropagation(); if (file) audition(it.file); else c.openDesigner('sfx', it.name); } }, file ? '▶' : '✎'),
    h('div', { class: 'br-name' }, h('span', {}, it.name), h('span', { class: 'sub' }, sub)),
    h('span', { class: 'br-len mono' }, fmtS(it.seconds)),
    h('button', { class: 'br-add', title: 'Put it on the timeline at the playhead', onclick: (e) => { e.stopPropagation(); add(r, c.position()); } }, 'Add'));
    el.addEventListener('click', () => { cursor = i; list.querySelectorAll('.br-row').forEach((x) => { const on = +x.dataset.i === i; x.classList.toggle('cur', on); x.setAttribute('aria-selected', String(on)); }); });
    el.addEventListener('dblclick', () => add(r, c.position()));
    el.addEventListener('dragstart', (e) => {
      const data = file ? { kind: 'file', file: it.file, name: it.name, seconds: it.seconds } : { kind: 'sfx', name: it.name, seconds: it.seconds || 1 };
      e.dataTransfer.setData(DRAG_TYPE, JSON.stringify(data));
      e.dataTransfer.setData('text/plain', file ? it.file : `sfx:${it.name}`);
      e.dataTransfer.effectAllowed = 'copy';
    });
    return el;
  }
  function paintPlaying() {
    list.querySelectorAll('.br-row').forEach((x) => {
      const on = !!playingFile && x.dataset.file === playingFile;
      x.classList.toggle('playing', on);
      const b = x.querySelector('.br-play'); if (b && x.dataset.file) b.textContent = on ? '■' : '▶';
    });
  }

  // ------------------------------------------------------------------------------------------- hearing and placing
  function audition(file) {
    if (!player) return false;
    if (playingFile === file) { stop(); return false; }
    if (c.stopMain) c.stopMain();
    player.src = api.sounds.url(c.pid(), file);
    playingFile = file;
    const p = player.play(); if (p && p.catch) p.catch(() => { playingFile = null; paintPlaying(); });
    paintPlaying();
    return true;
  }
  function stop() { if (player) { player.pause(); } playingFile = null; paintPlaying(); }

  // A sound from the list put on the timeline at `sec`: a file becomes a recorded part (sounds.place), a preset one hit
  // of a new effects part (the same as the SFX lane). A file that states no source and licence asks for them first.
  async function add(r, sec, extra = {}) {
    const pid = c.pid(), S = c.session();
    if (!pid || !S) { toast('Open a project first', true); return null; }
    if (r.kind === 'sfx') { await c.placeSfx(r.it.name, sec, r.it.seconds || 1); return { sfx: r.it.name }; }
    const at = +c.clock().beat(Math.max(0, sec)).toFixed(4);
    const { ask, ...more } = extra;
    const body = { file: r.it.file, at_beats: at, score: S.score_file || '', ...more };
    try {
      const res = await api.sounds.place(pid, body);
      toast(`Added ${res.track} at ${c.clock().label(at)}: ${res.seconds} s`);
      await c.reload(res.track);
      return res;
    } catch (e) {
      if (e.data && (e.data.needs || []).includes('licence') && !extra.licence && ask !== false) {
        const got = await askLicence(r.it);
        if (got) return add(r, sec, { ...extra, ...got });
        return null;
      }
      toast(e.message, true);
      if (ask === false) throw e;
      return null;
    }
  }
  async function askLicence(it) {
    const src = h('input', { placeholder: 'e.g. my own recording, 2026 · freesound.org/s/12345' });
    const lic = h('input', { placeholder: 'e.g. mine, all rights reserved · CC0 · CC-BY 4.0' });
    const body = h('div', {},
      h('div', { class: 'note' }, `${it.file} does not say where it comes from. The engine plays a recorded file only with its source and licence stated.`),
      h('label', { class: 'ctl' }, h('span', { class: 'lbl' }, 'Source'), src), h('label', { class: 'ctl' }, h('span', { class: 'lbl' }, 'Licence'), lic));
    if (!await modal(`Place ${it.name}`, body, 'Place')) return null;
    if (!src.value.trim() || !lic.value.trim()) { toast('Both the source and the licence are needed', true); return null; }
    return { source: src.value.trim(), licence: lic.value.trim() };
  }

  // A drop from the list onto the timeline (timeline.js reads DRAG_TYPE and calls this with the dropped time).
  function drop(data, sec) {
    if (!data) return null;
    if (data.kind === 'sfx') return c.placeSfx(data.name, sec, data.seconds || 1);
    const it = (sounds && sounds.items.find((x) => x.file === data.file)) || { file: data.file, name: data.name || data.file };
    return add({ kind: 'file', it }, sec);
  }

  function onKey(e) {
    const rs = rows();
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); move(e.key === 'ArrowDown' ? 1 : -1); return; }
    if (cursor < 0 || cursor >= rs.length) return;
    if (e.key === 'Enter') { e.preventDefault(); add(rs[cursor], c.position()); }
    else if (e.key === ' ') { e.preventDefault(); if (rs[cursor].kind === 'file') audition(rs[cursor].it.file); }
  }
  function move(d) {
    const n = rows().length; if (!n) return;
    cursor = Math.max(0, Math.min(n - 1, cursor + d));
    paint();
    const el = list.querySelector(`.br-row[data-i="${cursor}"]`); if (el && el.scrollIntoView) el.scrollIntoView({ block: 'nearest' });
  }

  return {
    load, paint, stop, audition, drop,
    focus: () => search.focus(),
    search: (text) => { search.value = text || ''; q = search.value.trim().toLowerCase(); cursor = -1; paint(); return rows().length; },
    group: (g) => { group = g || 'all'; cursor = -1; paint(); return group; },
    list: () => rows().map((r) => (r.kind === 'file'
      ? { kind: 'file', file: r.it.file, name: r.it.name, group: r.it.group, seconds: r.it.seconds, channels: r.it.channels, states_licence: r.it.states_licence }
      : { kind: 'sfx', name: r.it.name, way: r.it.way, seconds: r.it.seconds, origin: r.it.origin })),
    groups: () => [['all', 'All'], ...(((sounds && sounds.groups) || []).map((g) => [g.id, g.label, g.count])), ['presets', 'SFX presets', (cat && cat.items || []).length]],
    // put one sound on the timeline from outside the list (the control API): {file | sfx} at `sec`
    place: async ({ file, sfx, sec, source, licence, name, role }) => {
      await load();
      if (sfx) { await c.placeSfx(sfx, sec, ((cat && cat.items.find((x) => x.name === sfx)) || {}).seconds || 1); return { sfx }; }
      const it = (sounds && sounds.items.find((x) => x.file === file)) || { file, name: file };
      return add({ kind: 'file', it }, sec, { ask: false, ...(source ? { source } : {}), ...(licence ? { licence } : {}), ...(name ? { name } : {}), ...(role ? { role } : {}) });
    },
    playing: () => playingFile,
    forget: () => { sounds = null; cat = null; loadedFor = null; },
  };
}
