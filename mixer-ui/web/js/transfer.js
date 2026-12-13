// transfer.js - what goes in and out of a project from the page: a new project, a MIDI file in, MIDI / stems / mixes out
// (mixer-ui/api/transfer.py). An imported track becomes a part of the score with its notes in beats, so the score's
// tempo plays it; its sound stays a preset choice (General MIDI until you give it one). Each imported track shows
// GigaMIDI's detectors (expressive.js) so a played take and a quantised one are told apart before they are brought in.
import { api } from './api.js';
import { h } from './strip.js';
import { choose, modal, setBusy, toast } from './ui.js';

const star = (v, th) => (v != null && th != null && v >= th ? '★' : '');

export async function newProject(cb) {
  const name = h('input', { placeholder: 'my_cue', spellcheck: 'false' }), title = h('input', { placeholder: 'My Cue' });
  const ok = await modal('New project', h('div', { class: 'tx-form' },
    h('label', {}, h('span', {}, 'Folder name'), name), h('label', {}, h('span', {}, 'Title'), title),
    h('p', { class: 'sub' }, 'Scaffolds direction/, presets/, scores/, stems/ and STATUS.md (setup_project.py) next to your other projects, then opens it.')), 'Create');
  if (!ok) return;
  setBusy('Creating the project…');
  try {
    const r = await api.newProject({ name: name.value, title: title.value });
    toast(`Created ${r.title} (${r.path})`);
    await cb.opened(r.opened && r.opened.project ? r.opened.project.id : null);
  } catch (e) { toast(e.message, true); }
  setBusy(null);
}

export async function newFilm(cb, showFilm) {
  const name = h('input', { placeholder: 'my_film', spellcheck: 'false' }), title = h('input', { placeholder: 'My Film' });
  const fps = h('select', {}, ...['23.976', '24', '25', '29.97', '30', '48', '50', '59.94', '60'].map((f) => h('option', { value: f }, f)));
  fps.value = '25';
  const cues = h('input', { placeholder: '1m1, 1m2, 2m1', spellcheck: 'false', value: '1m1' });
  const ok = await modal('New film', h('div', { class: 'tx-form' },
    h('label', {}, h('span', {}, 'Folder name'), name), h('label', {}, h('span', {}, 'Title'), title),
    h('label', {}, h('span', {}, 'Picture rate (fps)'), fps), h('label', {}, h('span', {}, 'Cues'), cues),
    h('p', { class: 'sub' }, 'Makes film.json, spotting/ (cut list, cue sheet, notes) and one music project per cue (setup_project.py --new-film), then opens the first cue in the Film workspace, where you add the video. The rate is replaced by the video\'s own once it is added.')), 'Create');
  if (!ok) return;
  setBusy('Creating the film…');
  try {
    const r = await api.newFilm({ name: name.value, title: title.value, fps: Number(fps.value), cues: cues.value });
    toast(`Created ${r.title} (${r.path})`);
    await cb.opened(r.opened && r.opened.project ? r.opened.project.id : null);
    showFilm && showFilm();
  } catch (e) { toast(e.message, true); }
  setBusy(null);
}

export async function importMidi(file, cb) {
  if (cb.dirty() && !(await choose('Unsaved edits', 'Importing writes the score on disk. Your unsaved edits on this page stay, but save them first if they matter.', [
    { label: 'Cancel', value: false }, { label: 'Import anyway', value: true, primary: true }]))) return;
  setBusy('Reading the MIDI file…');
  let r;
  try { r = await api.midiInspect(cb.pid(), file); } catch (e) { setBusy(null); toast(e.message, true); return; }
  setBusy(null);
  const th = r.thresholds || {};
  const gm = h('datalist', { id: 'tx-gm' }, ...r.gm.map((g) => h('option', { value: g })));
  const rows = r.tracks.map((t) => {
    const use = h('input', { type: 'checkbox', checked: true });
    const name = h('input', { value: t.name.toLowerCase().replace(/[^a-z0-9_]+/g, '_').replace(/^_+|_+$/g, '') || 'part', class: 'tx-name' });
    const inst = h('input', { value: t.instrument, list: 'tx-gm', class: 'tx-inst', title: 'A General MIDI name, or any instrument preset of the project (synth:…, hybrid:…)' });
    const role = h('select', {}, ...r.roles.map((x) => h('option', { value: x }, x))); role.value = t.role || (t.drum ? 'drum' : 'melody');
    const into = h('select', { title: 'Add as a new part, or replace the notes of a part the score has' },
      h('option', { value: '' }, 'new part'), ...r.parts.map((p) => h('option', { value: p }, `replace ${p}`)));
    const e = t.expressive || {};
    const tr = h('tr', {}, h('td', {}, use), h('td', {}, name), h('td', {}, inst), h('td', {}, role), h('td', {}, into),
      h('td', { class: 'sub' }, `${t.notes} · ${t.beats} beats`),
      h('td', { class: 'tx-x', title: 'GigaMIDI detectors (Lee et al. 2025): NOMML 12 = timing off every grid, DNVR = velocity variety, DNODR = timing variety. ★ = played by the paper\'s threshold' },
        `${e.nomml}${star(e.nomml, th.nomml)} · ${(e.dnvr ?? 0).toFixed(0)}%${star(e.dnvr, th.dnvr)} · ${(e.dnodr ?? 0).toFixed(1)}%${star(e.dnodr, th.dnodr)} ${e.played && e.played.nomml ? 'played' : 'quantised'}`));
    return { t, use, name, inst, role, into, tr };
  });
  const setTempo = h('input', { type: 'checkbox', checked: false });
  const atHead = h('input', { type: 'checkbox', checked: false });
  const body = h('div', { class: 'tx-form' }, gm,
    h('p', { class: 'sub' }, `${file.name}: ${r.tracks.length} track(s), ${r.tpq} ticks per beat${r.bpm ? `, ${r.bpm} bpm` : ''}${r.ts ? `, ${r.ts.join('/')}` : ''}.`),
    h('table', { class: 'tx-table' }, h('tr', {}, ...['', 'part', 'instrument', 'role', 'into', 'notes', 'NOMML · DNVR · DNODR'].map((x) => h('th', {}, x))), ...rows.map((x) => x.tr)),
    h('label', { class: 'tx-chk' }, setTempo, r.bpm ? ` Use the file's tempo and bar (${r.bpm} bpm${r.ts ? `, ${r.ts.join('/')}` : ''}) for the score` : ' (the file states no tempo)'),
    h('label', { class: 'tx-chk' }, atHead, ` Start at beat ${cb.beat().toFixed(2)} (the playhead, or where the file was dropped) instead of beat 0`));
  if (!r.bpm) setTempo.disabled = true;
  if (!(await modal('Import MIDI', body, 'Import'))) return;
  const tracks = rows.filter((x) => x.use.checked).map((x) => ({ index: x.t.index, name: x.name.value, instrument: x.inst.value, role: x.role.value, ...(x.into.value ? { replace: x.into.value } : {}) }));
  if (!tracks.length) return;
  setBusy('Importing…');
  try {
    const res = await api.midiApply(cb.pid(), { file: r.file, tracks, set_tempo: setTempo.checked, offset_beats: atHead.checked ? cb.beat() : 0 });
    toast(`Imported ${res.parts.map((p) => `${p.part} (${p.notes} notes${p.replaced ? ', replaced' : ''})`).join(', ')}. ${res.note || ''}`);
    await cb.reload(res.parts[0] && res.parts[0].part);
  } catch (e) { toast(e.message, true); }
  setBusy(null);
}

async function grab(url) {
  try {
    const res = await fetch(url);
    if (!res.ok) {
      const j = await res.json().catch(() => ({}));
      throw new Error(j.error || `${res.status} ${res.statusText}`);
    }
    const blob = await res.blob();
    const cd = res.headers.get('Content-Disposition') || '';
    const m = cd.match(/filename="([^"]+)"/);
    const a = h('a', { href: URL.createObjectURL(blob), download: m ? m[1] : 'export' });
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  } catch (e) { toast(e.message, true); }
}

export async function exportMenu(cb) {
  let f;
  try { f = await api.exportFiles(cb.pid()); } catch (e) { toast(e.message, true); return; }
  const pid = cb.pid(), u = (p) => api.url(`/api/project/${pid}/export/${p}`);
  const kb = (n) => (n > 2 ** 20 ? `${(n / 2 ** 20).toFixed(1)} MB` : `${Math.ceil(n / 1024)} kB`);
  const btn = (label, title, fn) => h('button', { class: 'tx-dl', title, onclick: fn }, label);
  const body = h('div', { class: 'tx-form' },
    h('div', { class: 'tx-h' }, 'Notes'),
    btn('⇩ MIDI as written', 'Every part\'s notes as the score writes them, with its tempo, bar and General MIDI programs', () => grab(u('midi?kind=written'))),
    btn('⇩ MIDI as performed', 'The same parts as the humanize engine plays them: timing and velocity of the performance, at the score\'s tempo', () => grab(u('midi?kind=performed'))),
    h('div', { class: 'tx-h' }, 'Audio'),
    f.stems ? btn(`⇩ All stems (${f.stems}, zip)`, 'stems/*.wav and the ambience parts, as the last render wrote them (before the mix bus)', () => grab(u('stems.zip')))
      : h('p', { class: 'sub' }, 'No stems yet: render the project first.'),
    ...f.files.map((x) => btn(`⇩ ${x.path}`, `${kb(x.size)} · ${new Date(x.mtime * 1000).toLocaleString()}`, () => grab(u(`file?path=${encodeURIComponent(x.path)}`)))),
    h('div', { class: 'tx-h' }, 'Session'),
    btn('⇩ Edits (JSON)', 'The page\'s unsaved edits, as JSON', () => cb.exportEdits()),
    btn('DAWproject…', 'Write out/<project>.dawproject (stems + notes) for Bitwig, Studio One, OpenDAW', () => cb.dawExport()));
  await choose('Export', body, [{ label: 'Close', value: null }]);
}
