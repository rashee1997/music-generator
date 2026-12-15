// exporter.js - DAWproject + Render Version Manager modal (engine: daw_export, version_manager).
import { api } from '../api.js';
import { h } from '../strip.js';
import { choose, toast } from '../ui.js';

export function exportSection(o) {
  return h('div', { class: 'row' },
    h('button', { title: 'Export .dawproject (dry stems + room IR; run the OpenDAW Convolver script for reverb)', onclick: o.onDawExport || (() => {}) }, '⇩ DAWproject'),
    o.onDawImport ? h('button', { title: 'Bring a .dawproject back from Cubase, Studio One, Bitwig…: levels, sends, notes, markers and automation, shown before anything is saved', onclick: o.onDawImport }, '⇧ Import DAWproject…') : '',
    h('button', { title: 'Inspect, audition, tag, and roll back certified render versions', onclick: o.onVersions || (() => {}) }, 'Versions…'));
}

// Import a .dawproject (scripts/daw_import.py): pick the file, see what comes over and what does not, then apply it
// through Save's own checks. `reload` reopens the project after it is written.
export async function dawImport(pid, version, reload) {
  const file = await new Promise((res) => {
    const inp = h('input', { type: 'file', accept: '.dawproject,application/zip' });
    inp.addEventListener('change', () => res(inp.files[0] || null));
    inp.click();
  });
  if (!file) return;
  let r;
  try { r = await api.dawImport(pid, file); } catch (e) { toast(e.message, true); return; }
  const rep = r.report || {};
  const sec = (title, rows) => rows && rows.length ? [h('b', {}, title), h('ul', {}, ...rows.map((x) => h('li', {}, x)))] : [];
  const problems = (r.plan && r.plan.problems) || [];
  const lanes = h('input', { type: 'checkbox' });
  const body = h('div', {},
    ...sec('Comes over', rep.exact), ...sec('Comes over approximately', rep.approximate), ...sec('Not imported', rep.dropped),
    ...sec('Save would refuse', problems),
    (rep.exact || []).length + (rep.approximate || []).length ? '' : h('div', { class: 'note' }, 'Nothing changed in the DAW that the project can take.'),
    h('label', {}, lanes, ' Replace lanes the score already has with the DAW\'s'));
  const go = await choose(`Import ${r.file}`, body, [{ value: 'cancel', label: 'Cancel' }, { value: 'apply', label: 'Apply to the project', primary: true }]);
  if (go !== 'apply') return;
  try {
    const res = await api.dawApply(pid, { file: r.file, replace_lanes: lanes.checked, base_version: version });
    toast(`Imported ${r.file}: ${(res.changes || []).length} change(s) saved`);
    if (reload) await reload();
  } catch (e) { toast(e.message, true); }
}

export async function openVersionManager(pid) {
  let data;
  try {
    data = await api.versions(pid);
  } catch (e) {
    toast(e.message, true);
    return;
  }
  const versions = data.versions || [];
  if (!versions.length) {
    toast(data.output || 'No certified render versions yet (run a non-draft render first).', false);
    return;
  }
  const player = h('audio', { controls: true, style: 'width:100%;margin-top:6px;', hidden: true });
  const rows = versions.slice().reverse().map((v) => {
    const tagInp = h('input', { value: v.tag || '', placeholder: 'tag…', style: 'width:90px;' });
    const noteInp = h('input', { value: v.note || '', placeholder: 'note…', style: 'width:130px;' });
    const isLatest = v.version === data.latest;
    return h('tr', {},
      h('td', { class: 'mono' }, `v${String(v.version).padStart(2, '0')}${isLatest ? ' ★' : ''}`),
      h('td', { class: 'sub' }, (v.timestamp || '').replace('T', ' ').slice(0, 16)),
      h('td', {}, v.change || '—'),
      h('td', { class: 'mono sub' }, `${v.integrated_lufs != null ? v.integrated_lufs.toFixed(1) : '?'} LUFS · ${v.true_peak_dbtp != null ? v.true_peak_dbtp.toFixed(1) : '?'} dBTP`),
      h('td', {}, tagInp),
      h('td', {}, noteInp),
      h('td', { class: 'row' },
        h('button', {
          title: 'Audition this version',
          onclick: () => { player.hidden = false; player.src = api.versionAudioUrl(pid, v.file); player.play().catch(() => {}); },
        }, '▶'),
        h('button', {
          title: 'Save tag & note',
          onclick: async () => {
            try { await api.tagVersion(pid, { version: v.version, tag: tagInp.value, note: noteInp.value }); toast(`Tagged v${v.version}`); }
            catch (e) { toast(e.message, true); }
          },
        }, 'Save'),
        h('button', {
          title: 'Restore this version as active out/<project>.wav',
          onclick: async () => {
            try {
              const r = await api.rollbackVersion(pid, { version: v.version });
              toast(`Rolled back master to v${v.version} (${r.master})`);
            } catch (e) { toast(e.message, true); }
          },
        }, 'Rollback'),
      ),
    );
  });

  const body = h('div', { class: 'tx-form' },
    h('p', { class: 'sub' }, `${data.project}: ${versions.length} certified version(s). Latest: v${String(data.latest || 0).padStart(2, '0')}.`),
    h('table', { class: 'tx-table' },
      h('tr', {}, ...['Ver', 'Time', 'Change', 'Loudness', 'Tag', 'Note', 'Actions'].map((x) => h('th', {}, x))),
      ...rows,
    ),
    player,
  );
  await choose('Render Versions', body, [{ label: 'Close', value: null }]);
  player.pause();
}
