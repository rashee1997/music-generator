// renderview.js - the Render tab: what to write, over which stretch, under which names, and the queue of renders.
//
//   Range     the whole piece, the loop, between two markers, or two times typed in.
//   Write     the mix, each part (all or chosen ones) and each role summed (drums, bass, ...).
//   Names     a pattern of {project} {title} {stem} {kind} {version} {date} {range}, with the names it gives shown live.
//   Format    WAV 16-bit (dithered), 24-bit or 32-bit float, at the stems' own rate.
//   Loudness  a target in LUFS and a true-peak ceiling; the mix gets one plain gain (it stops at the ceiling and says
//             how far short it is), and the stems can follow the same gain so they still add up to the mix.
//   Engine    run the engine first (the same render as the Render button), or package what is already on disk.
//
// Requests wait in one queue on the server (mixer-ui/api/renderq.py) and run one at a time while you keep working.
// Finished renders are listed under the queue with their files, loudness and true peak; ▶ hears a file. Details on a
// queue item opens the render window (renderdialog.js): its stages, the quality gate when the engine ran, the log.
import { api } from './api.js';
import { h } from './strip.js';
import { toast } from './ui.js';

const TOKENS = ['project', 'title', 'stem', 'kind', 'version', 'date', 'range'];
const RANGES = [['whole', 'Whole'], ['loop', 'Loop'], ['markers', 'Markers'], ['custom', 'Times']];
const fmtT = (s) => (s == null || !isFinite(s) ? '—' : `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, '0')}`);
const PREFS = 'mixer.render';

function loadPrefs() {
  try { return JSON.parse(localStorage.getItem(PREFS) || '{}') || {}; } catch { return {}; }
}

export function createRenderView(root, c) {
  const saved = loadPrefs();
  const s = {
    range: 'whole', from: 0, to: 1, a: 0, b: 0,
    mix: true, tracks: 'none', picked: new Set(), roles: new Set(),
    pattern: saved.pattern || '{project}_{stem}_{version}', bits: saved.bits || 24,
    loud: saved.loud ?? false, target: saved.target ?? -14, ceiling: saved.ceiling ?? -1, follow: saved.follow ?? true,
    render: false, draft: true,
  };
  let data = { queue: [], renders: [] }, names = [], namesErr = '', poll = null, namesTimer = null, err = '';
  const player = typeof Audio === 'function' ? new Audio() : null;
  let playing = null;
  if (player) player.addEventListener('ended', () => { playing = null; paintList(); });

  const keep = () => { try { localStorage.setItem(PREFS, JSON.stringify({ pattern: s.pattern, bits: s.bits, loud: s.loud, target: s.target, ceiling: s.ceiling, follow: s.follow })); } catch { /* private mode */ } };

  // ------------------------------------------------------------------------------------------------------ the form
  const seg = (items, cur, set, label) => h('div', { class: 'seg', role: 'group', 'aria-label': label },
    ...items.map(([v, txt]) => h('button', { class: cur() === v ? 'on' : '', 'aria-pressed': String(cur() === v), onclick: () => { set(v); paintForm(); refreshNames(); } }, txt)));
  const field = (label, ...kids) => h('div', { class: 'rv-field' }, h('div', { class: 'rv-label' }, label), h('div', { class: 'rv-ctl' }, ...kids));
  const num = (val, set, attrs) => h('input', Object.assign({ type: 'number', class: 'rv-num', value: String(val), onchange: (e) => { const v = Number(e.target.value); if (isFinite(v)) { set(v); keep(); refreshNames(); paintForm(); } } }, attrs || {}));

  const form = h('div', { class: 'rv-form' });
  const side = h('div', { class: 'rv-side' });
  const addBtn = h('button', { class: 'primary', onclick: () => add() }, 'Add to queue');
  const status = h('span', { class: 'sub rv-status' });
  root.replaceChildren(
    h('div', { class: 'rv-bar' }, h('strong', {}, 'Render'), status, h('span', { class: 'grow' }),
      h('button', { title: 'Read the queue and the finished renders again', onclick: () => refresh() }, 'Refresh'), addBtn),
    h('div', { class: 'rv-body' }, form, side));

  function parts() { return c.parts(); }
  function rolesAll() { return [...new Set(parts().map((p) => p.role || 'other'))].sort(); }

  function rangeSec() {
    if (s.range === 'loop') { const l = c.loop(); return l ? { a: l.a, b: l.b, label: 'loop' } : null; }
    if (s.range === 'markers') {
      const ms = c.markers(), dur = c.duration();
      const a = ms[s.from] ? ms[s.from].t : 0;
      const b = s.to >= ms.length ? dur : ms[s.to] ? ms[s.to].t : dur;
      return { a, b, label: 'markers' };
    }
    if (s.range === 'custom') return { a: s.a, b: s.b, label: 'times' };
    return { a: null, b: null, label: 'whole' };
  }

  function request() {
    const r = rangeSec();
    return {
      range: r || { a: null, b: null, label: 'whole' },
      outputs: { mix: s.mix, tracks: s.tracks === 'all' ? 'all' : s.tracks === 'some' ? [...s.picked] : [], roles: [...s.roles] },
      parts: parts().map((p) => ({ name: p.name, role: p.role || 'other', mute: !!p.mute })),
      pattern: s.pattern, bits: s.bits,
      loudness: { target_lufs: s.loud ? s.target : null, ceiling_dbtp: s.ceiling, stems_follow: s.follow },
      render: s.render, draft: s.draft, score: c.score(), title: c.title(),
    };
  }

  function problem() {
    if (!c.pid()) return 'Open a project first';
    const r = rangeSec();
    if (!r) return 'There is no loop: set one on the timeline (drag in the ruler) or pick another range';
    if (r.a != null && r.b != null && r.b - r.a < 0.05) return 'The range is empty: its end is before its start';
    const n = (s.mix ? 1 : 0) + (s.tracks === 'all' ? parts().length : s.tracks === 'some' ? s.picked.size : 0) + s.roles.size;
    if (!n) return 'Choose something to write: the mix, parts or roles';
    return '';
  }

  function paintForm() {
    const ms = c.markers(), dur = c.duration();
    if (s.range === 'custom' && !s.b) s.b = dur || 0;
    if (s.to > ms.length) s.to = ms.length;
    const rangeRow = [seg(RANGES, () => s.range, (v) => { s.range = v; }, 'Range')];
    if (s.range === 'loop') { const l = c.loop(); rangeRow.push(h('span', { class: 'sub' }, l ? `${fmtT(l.a)} to ${fmtT(l.b)}` : 'no loop set')); }
    if (s.range === 'markers') {
      if (!ms.length) rangeRow.push(h('span', { class: 'sub' }, 'no markers yet (M on the timeline adds one)'));
      else {
        const opt = (i, label, sel) => h('option', { value: String(i), selected: sel }, label);
        rangeRow.push(
          h('select', { 'aria-label': 'From marker', onchange: (e) => { s.from = +e.target.value; refreshNames(); } }, ...ms.map((m, i) => opt(i, `${m.name || 'Marker ' + (i + 1)} (${fmtT(m.t)})`, i === s.from))),
          h('span', { class: 'sub' }, 'to'),
          h('select', { 'aria-label': 'To marker', onchange: (e) => { s.to = +e.target.value; refreshNames(); } },
            ...ms.map((m, i) => opt(i, `${m.name || 'Marker ' + (i + 1)} (${fmtT(m.t)})`, i === s.to)), opt(ms.length, `the end (${fmtT(dur)})`, s.to >= ms.length)));
      }
    }
    if (s.range === 'custom') rangeRow.push(num(s.a, (v) => { s.a = Math.max(0, v); }, { step: '0.1', min: '0', 'aria-label': 'Start in seconds' }), h('span', { class: 'sub' }, 'to'),
      num(s.b, (v) => { s.b = Math.max(0, v); }, { step: '0.1', min: '0', 'aria-label': 'End in seconds' }), h('span', { class: 'sub' }, 's'));

    const ps = parts(), roles = rolesAll();
    const check = (label, on, set, title) => h('label', { class: 'rv-check', title: title || '' }, h('input', { type: 'checkbox', checked: on, onchange: (e) => { set(e.target.checked); keep(); paintForm(); refreshNames(); } }), label);
    const partList = s.tracks === 'some' ? h('div', { class: 'rv-picks' }, ...ps.map((p) => h('label', { class: 'rv-chip' + (s.picked.has(p.name) ? ' on' : '') },
      h('input', { type: 'checkbox', checked: s.picked.has(p.name), onchange: (e) => { if (e.target.checked) s.picked.add(p.name); else s.picked.delete(p.name); paintForm(); refreshNames(); } }), p.name))) : null;

    const pat = h('input', { class: 'rv-pattern', value: s.pattern, spellcheck: 'false', 'aria-label': 'File name pattern',
      oninput: (e) => { s.pattern = e.target.value; keep(); refreshNames(); } });
    const tokens = h('div', { class: 'rv-tokens' }, ...TOKENS.map((t) => h('button', { class: 'rv-token', title: `Insert {${t}}`,
      onclick: () => { const at = pat.selectionStart ?? pat.value.length; pat.value = pat.value.slice(0, at) + `{${t}}` + pat.value.slice(pat.selectionEnd ?? at); pat.dispatchEvent(new Event('input')); pat.focus(); } }, `{${t}}`)));

    form.replaceChildren(
      field('Range', ...rangeRow),
      field('Write',
        check('Mix', s.mix, (v) => { s.mix = v; }, 'The newest mix in out/, or the parts summed when there is none'),
        seg([['none', 'No parts'], ['all', 'Every part'], ['some', 'Chosen parts']], () => s.tracks, (v) => { s.tracks = v; }, 'Parts')),
      partList ? field('', partList) : null,
      field('Roles', roles.length ? h('div', { class: 'rv-picks' }, ...roles.map((r) => h('label', { class: 'rv-chip' + (s.roles.has(r) ? ' on' : '') },
        h('input', { type: 'checkbox', checked: s.roles.has(r), onchange: (e) => { if (e.target.checked) s.roles.add(r); else s.roles.delete(r); paintForm(); refreshNames(); } }), r))) : h('span', { class: 'sub' }, 'no parts yet')),
      field('Names', pat, tokens),
      field('', names.length ? h('div', { class: 'rv-names mono' }, ...names.slice(0, 6).map((n) => h('div', {}, n.name)), names.length > 6 ? h('div', { class: 'sub' }, `and ${names.length - 6} more`) : null)
        : h('div', { class: namesErr ? 'rv-err' : 'sub' }, namesErr || 'The file names show here')),
      field('Format', seg([[16, '16-bit'], [24, '24-bit'], [32, '32-bit float']], () => s.bits, (v) => { s.bits = v; keep(); }, 'Bit depth'), h('span', { class: 'sub' }, 'WAV at the stems\' own rate')),
      field('Loudness', check('Match', s.loud, (v) => { s.loud = v; }, 'One plain gain on the mix to reach the target; nothing is limited'),
        num(s.target, (v) => { s.target = Math.max(-40, Math.min(0, v)); }, { step: '0.5', disabled: !s.loud, 'aria-label': 'Target loudness in LUFS' }), h('span', { class: 'sub' }, 'LUFS, ceiling'),
        num(s.ceiling, (v) => { s.ceiling = Math.max(-12, Math.min(0, v)); }, { step: '0.1', disabled: !s.loud, 'aria-label': 'True-peak ceiling in dBTP' }), h('span', { class: 'sub' }, 'dBTP'),
        check('Stems follow', s.follow, (v) => { s.follow = v; }, 'Give the stems the mix\'s gain, so they still add up to it')),
      field('Engine', check('Render first', s.render, (v) => { s.render = v; }, 'Run the engine on the saved score before packaging (the same as the Render button)'),
        s.render ? check('Draft', s.draft, (v) => { s.draft = v; }, 'Faster: skips tier-2 checks and does not publish to out/') : null,
        h('span', { class: 'sub' }, s.render ? (c.unsaved() ? 'Unsaved changes are not in it: save first' : 'Uses the saved score') : 'Packages what is on disk now')),
    );
    const p = problem();
    addBtn.disabled = !!p; addBtn.title = p || 'Queue this render; it runs in the background';
  }

  function refreshNames() {
    clearTimeout(namesTimer);
    namesTimer = setTimeout(async () => {
      if (problem()) { names = []; namesErr = problem(); paintForm(); return; }
      try { const r = await api.renders.names(c.pid(), request()); names = r.files || []; namesErr = ''; }
      catch (e) { names = []; namesErr = e.message; }
      paintForm();
    }, 180);
  }

  // ------------------------------------------------------------------------------------------- queue and renders
  const STATE = { queued: 'Waiting', running: 'Rendering', done: 'Done', failed: 'Failed', cancelled: 'Cancelled' };
  function play(folder, name) {
    if (!player) return;
    const key = folder + '/' + name;
    if (playing === key) { player.pause(); playing = null; paintList(); return; }
    c.stopMain();
    player.src = api.renders.fileUrl(c.pid(), folder, name); player.play().catch(() => {});
    playing = key; paintList();
  }
  function fileRow(folder, f) {
    if (f.skipped) return h('div', { class: 'rv-file skipped' }, h('span', {}), h('span', { class: 'rv-fname' }, f.name), h('span', { class: 'sub' }, f.skipped));
    const key = folder + '/' + f.name;
    return h('div', { class: 'rv-file' + (playing === key ? ' playing' : '') },
      h('button', { class: 'rv-play', title: playing === key ? 'Stop' : 'Hear it', 'aria-label': `Hear ${f.name}`, onclick: () => play(folder, f.name) }, playing === key ? '■' : '▶'),
      h('a', { class: 'rv-fname', href: api.renders.fileUrl(c.pid(), folder, f.name), download: f.name, title: 'Download' }, f.name),
      h('span', { class: 'mono sub' }, `${f.lufs} LUFS · ${f.true_peak_dbtp} dBTP${f.clipped_samples ? ` · ${f.clipped_samples} clipped` : ''}`));
  }
  function paintList() {
    const q = data.queue.filter((i) => i.state === 'queued' || i.state === 'running' || i.state === 'failed');
    const busy = data.queue.filter((i) => i.state === 'queued' || i.state === 'running').length;
    status.textContent = busy ? `${busy} in the queue` : '';
    side.replaceChildren(
      h('div', { class: 'rv-head' }, 'Queue'),
      q.length ? h('div', {}, ...q.map((i) => h('div', { class: `rv-job ${i.state}` },
        h('div', { class: 'rv-jobline' }, h('span', { class: 'mono' }, `v${String(i.version).padStart(2, '0')}`), h('span', {}, STATE[i.state] || i.state),
          h('span', { class: 'sub' }, `${i.planned.length} file${i.planned.length === 1 ? '' : 's'}${i.request.render ? ', engine first' : ''}`), h('span', { class: 'grow' }),
          h('button', { title: 'Open the render window: its stages, the quality gate and the log', onclick: () => details(i) }, 'Details'),
          i.state === 'queued' || i.state === 'running' ? h('button', { onclick: () => cancel(i.id) }, i.state === 'running' ? 'Stop' : 'Remove') : null),
        i.state === 'running' ? h('div', { class: 'rv-prog', role: 'progressbar', 'aria-valuenow': String(Math.round(i.progress * 100)), 'aria-valuemin': '0', 'aria-valuemax': '100' }, h('span', { style: `width:${Math.round(i.progress * 100)}%` })) : null,
        i.state === 'running' && i.log.length ? h('div', { class: 'sub mono rv-log' }, i.log[i.log.length - 1]) : null,
        i.error ? h('div', { class: 'rv-err' }, i.error) : null)))
        : h('div', { class: 'sub rv-empty' }, 'Nothing waiting.'),
      h('div', { class: 'rv-head' }, 'Finished'),
      err ? h('div', { class: 'rv-err' }, err) : null,
      data.renders.length ? h('div', {}, ...data.renders.map((r) => h('div', { class: 'rv-done' },
        h('div', { class: 'rv-jobline' }, h('span', { class: 'mono' }, `v${String(r.version).padStart(2, '0')}`), h('span', { class: 'sub' }, `${r.range}, ${new Date((r.finished || 0) * 1000).toLocaleString()}`)),
        ...r.files.map((f) => fileRow(r.folder, f)))))
        : h('div', { class: 'sub rv-empty' }, 'No renders yet.'));
  }

  // the render window (renderdialog.js) for a queue item: the engine's stages when it runs the engine first, then
  // the files being written; the quality gate when the engine ran
  function details(i) {
    const dl = c.dialog && c.dialog(); if (!dl) return;
    const engine = !!(i.request && i.request.render);
    dl.open({ owner: `q:${i.id}`, title: `Render v${String(i.version).padStart(2, '0')}`, files: true, stages: engine ? undefined : false, started: i.started,
      sub: `${i.planned.length} file${i.planned.length === 1 ? '' : 's'}${engine ? ', engine first' : ''}`, now: i.state === 'queued' ? 'Waiting in the queue…' : undefined });
    sync();
  }
  function sync() {
    const dl = c.dialog && c.dialog(); if (!dl) return;
    for (const i of data.queue) {
      const owner = `q:${i.id}`;
      if (i.state === 'running') dl.update(i, owner);
      else if (i.state !== 'queued') dl.finish(i, owner, !!(i.request && i.request.render));
    }
  }

  async function refresh() {
    const pid = c.pid();
    if (!pid) { data = { queue: [], renders: [] }; paintList(); return data; }
    try { data = await api.renders.list(pid); err = ''; } catch (e) { err = `The renders could not be read: ${e.message}`; }
    paintList(); sync();
    const busy = data.queue.some((i) => i.state === 'queued' || i.state === 'running');
    clearInterval(poll); poll = null;
    if (busy) poll = setInterval(async () => {
      const before = data.queue.filter((i) => i.state === 'done').length;
      try { data = await api.renders.list(c.pid()); } catch { return; }
      paintList(); sync();
      if (data.queue.filter((i) => i.state === 'done').length > before) c.onRendered(data);
      if (!data.queue.some((i) => i.state === 'queued' || i.state === 'running')) { clearInterval(poll); poll = null; }
    }, 1500);
    return data;
  }

  async function add(over) {
    if (over) set(over);
    const p = problem();
    if (p) throw new Error(p);
    const item = await api.renders.add(c.pid(), request());
    toast(`Render v${String(item.version).padStart(2, '0')} queued: ${item.planned.length} file${item.planned.length === 1 ? '' : 's'}`);
    await refresh();
    return item;
  }
  async function cancel(id) {
    try { await api.renders.cancel(c.pid(), id); } catch (e) { toast(e.message, true); }
    return refresh();
  }

  // the settings an AI panel or a command can change, all at once or a few
  function set(o) {
    if (!o) return state();
    if (o.range != null) {
      if (!RANGES.some(([v]) => v === o.range)) throw new Error(`range is one of ${RANGES.map(([v]) => v).join(', ')}`);
      s.range = o.range;
    }
    if (o.from != null) s.from = Math.max(0, Math.round(+o.from));
    if (o.to != null) s.to = Math.max(0, Math.round(+o.to));
    if (o.a != null) s.a = Math.max(0, +o.a);
    if (o.b != null) s.b = Math.max(0, +o.b);
    if (o.mix != null) s.mix = !!o.mix;
    if (o.tracks != null) {
      if (o.tracks === 'all' || o.tracks === 'none') s.tracks = o.tracks;
      else if (Array.isArray(o.tracks)) { const known = new Set(parts().map((p) => p.name)); const bad = o.tracks.filter((t) => !known.has(t)); if (bad.length) throw new Error(`no part named ${bad.join(', ')}`); s.tracks = 'some'; s.picked = new Set(o.tracks); }
      else throw new Error('tracks is "all", "none" or a list of part names');
    }
    if (o.roles != null) s.roles = new Set(o.roles === 'all' ? rolesAll() : o.roles);
    if (o.pattern != null) s.pattern = String(o.pattern);
    if (o.bits != null) { if (![16, 24, 32].includes(+o.bits)) throw new Error('bits is 16, 24 or 32'); s.bits = +o.bits; }
    if (o.loudness != null) s.loud = !!o.loudness;
    if (o.target_lufs != null) { s.target = Math.max(-40, Math.min(0, +o.target_lufs)); s.loud = true; }
    if (o.ceiling_dbtp != null) s.ceiling = Math.max(-12, Math.min(0, +o.ceiling_dbtp));
    if (o.stems_follow != null) s.follow = !!o.stems_follow;
    if (o.render != null) s.render = !!o.render;
    if (o.draft != null) s.draft = !!o.draft;
    keep(); paintForm(); refreshNames();
    return state();
  }
  function state() {
    return { range: s.range, range_sec: rangeSec(), from: s.from, to: s.to, mix: s.mix, tracks: s.tracks === 'some' ? [...s.picked] : s.tracks,
      roles: [...s.roles], pattern: s.pattern, bits: s.bits, loudness: s.loud, target_lufs: s.target, ceiling_dbtp: s.ceiling, stems_follow: s.follow,
      render: s.render, draft: s.draft, problem: problem() || null, names: names.map((n) => n.name) };
  }
  async function previewNames(over) {
    if (over) set(over);
    const p = problem();
    if (p) throw new Error(p);
    const r = await api.renders.names(c.pid(), request());
    names = r.files || []; paintForm();
    return r;
  }

  let shownFor = null;
  function show() {
    if (shownFor !== c.pid()) { s.picked = new Set(); s.roles = new Set(); names = []; shownFor = c.pid(); }
    paintForm(); refreshNames(); return refresh();
  }
  function forget() { clearInterval(poll); poll = null; data = { queue: [], renders: [] }; names = []; s.picked = new Set(); s.roles = new Set(); paintList(); }

  paintForm(); paintList();
  return { show, refresh, forget, set, state, add, cancel, request, previewNames, list: () => data };
}
