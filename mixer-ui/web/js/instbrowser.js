// instbrowser.js - the Instruments tab: every instrument a part can play, and the free libraries a project can add.
//
//   Presets     the modelled instruments and hybrids the engine ships, plus the project's own (instlib.py)
//   In project  the patches of the SFZ libraries the project already has
//   Libraries   the free sample library catalog with its licence, size and parts. "Paid-music safe" (on by default)
//               keeps only licences that allow selling music made with them. Get… shows the licence and the credit
//               line, lets you pick parts, and downloads them into the project in the background.
//
// Use puts the row's instrument on the selected part; a row can also be dragged onto a part of the timeline.
// ↑ ↓ move through the rows, Enter uses the row on the selected part.
import { api } from './api.js';
import { h } from './strip.js';
import { modal, toast } from './ui.js';

export const INST_DRAG = 'application/x-mixer-instrument';
const LIC = { cc0: 'CC0', pd: 'Public domain', cc_by: 'CC BY', cc_by_sa: 'CC BY-SA', sampling_plus: 'Sampling Plus', mit: 'MIT', gpl: 'GPL', commercial: 'Commercial', unread: 'Licence unread' };
const VIEWS = [['presets', 'Presets'], ['installed', 'In project'], ['libraries', 'Libraries']];

export function createInstrumentBrowser(root, c) {
  let data = null, err = '', q = '', tab = 'presets', safe = true, cursor = -1, loading = null, loadedFor = null;
  const jobs = new Map();                                 // library id -> {id, state, line}

  const search = h('input', { type: 'search', class: 'br-search', placeholder: 'Search instruments and libraries', 'aria-label': 'Search instruments and libraries' });
  const seg = h('div', { class: 'seg br-groups', role: 'group', 'aria-label': 'Which instruments' });
  const safeBox = h('input', { type: 'checkbox', checked: true });
  const safeLbl = h('label', { class: 'ib-safe', title: 'Only libraries whose licence allows selling music made with them' }, safeBox, ' Paid-music safe');
  const list = h('div', { class: 'br-list', role: 'listbox', tabindex: '0', 'aria-label': 'Instruments' });
  const count = h('span', { class: 'sub br-count' });
  root.replaceChildren(
    h('div', { class: 'br-bar' }, search, seg, safeLbl, h('span', { class: 'grow' }), count,
      h('button', { title: 'Read the instruments and libraries again', onclick: () => load(true) }, 'Refresh')),
    list);
  search.addEventListener('input', () => { q = search.value.trim().toLowerCase(); cursor = -1; paint(); });
  search.addEventListener('keydown', (e) => { if (e.key === 'ArrowDown') { e.preventDefault(); list.focus(); move(1); } });
  safeBox.addEventListener('change', () => { safe = safeBox.checked; cursor = -1; paint(); });
  list.addEventListener('keydown', onKey);

  async function load(force) {
    const pid = c.pid();
    if (!pid) { data = null; err = ''; paint(); return null; }
    if (!force && data && loadedFor === pid) { paint(); return data; }
    if (loading) return loading;
    list.replaceChildren(h('div', { class: 'sub br-empty' }, 'Reading instruments…'));
    loading = api.instruments.list(pid)
      .then((d) => { data = d; err = ''; loadedFor = pid; })
      .catch((e) => { data = null; err = e.message; })
      .finally(() => { loading = null; paint(); });
    await loading;
    return data;
  }

  const hit = (...xs) => !q || xs.join(' ').toLowerCase().includes(q);
  function rows() {
    if (!data) return [];
    if (tab === 'presets') return data.presets.filter((p) => hit(p.name, p.group, p.summary)).map((it) => ({ kind: 'preset', it }));
    if (tab === 'installed') {
      const out = [];
      for (const lb of data.installed) for (const p of lb.patches) if (hit(lb.name, p.label, p.family)) out.push({ kind: 'patch', it: p, lib: lb });
      return out;
    }
    return data.libraries
      .filter((lb) => !safe || (lb.commercial_ok && lb.verified))
      .filter((lb) => hit(lb.name, lb.author, lb.description, lb.families.join(' '), LIC[lb.licence_class] || ''))
      .sort((a, b) => (b.installed - a.installed) || (b.fetchable - a.fetchable) || a.name.localeCompare(b.name))
      .map((it) => ({ kind: 'library', it }));
  }

  function paint() {
    seg.replaceChildren(...VIEWS.map(([id, label]) => {
      const n = !data ? '' : id === 'presets' ? data.presets.length : id === 'installed' ? data.installed.reduce((a, l) => a + l.patches.length, 0) : data.libraries.length;
      return h('button', { class: tab === id ? 'on' : '', 'aria-pressed': String(tab === id), onclick: () => { tab = id; cursor = -1; paint(); } }, label, n !== '' ? h('span', { class: 'sub' }, ` ${n}`) : '');
    }));
    safeLbl.hidden = tab !== 'libraries';
    if (!c.pid()) { list.replaceChildren(h('div', { class: 'sub br-empty' }, 'Open a project to see its instruments.')); count.textContent = ''; return; }
    if (err) { list.replaceChildren(h('div', { class: 'br-empty err' }, err)); count.textContent = ''; return; }
    if (!data) { list.replaceChildren(h('div', { class: 'sub br-empty' }, 'Reading instruments…')); return; }
    const rs = rows();
    count.textContent = `${rs.length} shown`;
    if (!rs.length) {
      const why = tab === 'installed' ? 'No sample library is in this project yet. Libraries lists free ones to add.'
        : q ? 'Nothing matches the search.' : 'Nothing to show.';
      list.replaceChildren(h('div', { class: 'sub br-empty' }, why));
      return;
    }
    list.replaceChildren(...rs.map(row));
  }

  const part = () => c.selected();
  function useBtn(value, sfz) {
    return h('button', { class: 'br-add', title: 'Play the selected part with this instrument', onclick: (e) => { e.stopPropagation(); use(value, sfz); } }, 'Use');
  }
  function drag(el, value, sfz, label) {
    el.setAttribute('draggable', 'true');
    el.addEventListener('dragstart', (e) => {
      e.dataTransfer.setData(INST_DRAG, JSON.stringify({ value, sfz: sfz || null, label }));
      e.dataTransfer.setData('text/plain', value);
      e.dataTransfer.effectAllowed = 'copy';
    });
  }

  function row(r, i) {
    const base = { class: `br-row${i === cursor ? ' cur' : ''}`, role: 'option', 'aria-selected': String(i === cursor), 'data-i': i };
    let el;
    if (r.kind === 'preset') {
      const it = r.it;
      el = h('div', { ...base, title: `${it.summary || it.name}: Use puts it on the selected part, or drag it onto a part` },
        h('span', { class: 'ib-tag' }, it.group),
        h('div', { class: 'br-name' }, h('span', {}, it.name), h('span', { class: 'sub' }, [it.summary, it.origin === 'project' ? 'this project' : ''].filter(Boolean).join(' · '))),
        useBtn(it.value));
      drag(el, it.value, null, it.name);
    } else if (r.kind === 'patch') {
      const it = r.it, lb = r.lib;
      el = h('div', { ...base, title: `${lb.name} · ${lb.licence}${lb.attribution ? ` · credit: ${lb.attribution}` : ''}` },
        h('span', { class: 'ib-tag' }, it.family || 'patch'),
        h('div', { class: 'br-name' }, h('span', {}, it.label), h('span', { class: 'sub' }, lb.name)),
        useBtn(it.value, it.sfz));
      drag(el, it.value, it.sfz, it.label);
    } else {
      const lb = r.it, job = jobs.get(lb.id);
      const state = job && job.state === 'running' ? h('span', { class: 'sub ib-job' }, job.line || 'Downloading…')
        : lb.installed ? h('span', { class: 'ib-ok' }, lb.playable ? 'In project' : 'Downloaded')
          : !lb.verified || !lb.commercial_ok ? h('span', { class: 'sub' }, lb.verified ? 'Not for paid music' : 'Licence not read')
            : !lb.fetchable ? h('a', { href: lb.homepage, target: '_blank', rel: 'noopener noreferrer', title: 'This library is downloaded by hand from its own page' }, 'Its page')
              : h('button', { class: 'br-add', title: 'See the licence and parts, then download it into this project', onclick: (e) => { e.stopPropagation(); get(lb); } }, 'Get…');
      el = h('div', { ...base, title: lb.description || lb.name },
        h('span', { class: `ib-lic ib-${lb.licence_class}` }, LIC[lb.licence_class] || lb.licence_class),
        h('div', { class: 'br-name' }, h('span', {}, lb.name), h('span', { class: 'sub' }, [lb.author, lb.families.slice(0, 4).join(', '), lb.size].filter(Boolean).join(' · '))),
        state);
    }
    el.addEventListener('click', () => { cursor = i; list.querySelectorAll('.br-row').forEach((x) => { const on = +x.dataset.i === i; x.classList.toggle('cur', on); x.setAttribute('aria-selected', String(on)); }); });
    return el;
  }

  async function use(value, sfz) {
    const t = part();
    if (!t) { toast('Select a part first, or drag the instrument onto a part', true); return null; }
    return c.assign(t, value, sfz || null);
  }

  // Get…: the licence, the credit line and the parts, then a background download (instlib.fetch).
  async function get(lb) {
    const read = h('input', { type: 'checkbox' });
    const boxes = lb.parts.map((p) => ({ p, box: h('input', { type: 'checkbox', checked: lb.parts.length === 1 }) }));
    const body = h('div', { class: 'ib-get' },
      h('div', { class: 'note' }, lb.description || lb.name),
      h('div', { class: 'ib-facts' },
        h('div', {}, h('b', {}, 'Licence: '), lb.licence || '—', ' ', lb.licence_url || lb.homepage ? h('a', { href: lb.licence_url || lb.homepage, target: '_blank', rel: 'noopener noreferrer' }, 'read it') : ''),
        h('div', {}, h('b', {}, 'Credit line: '), lb.credit ? (lb.attribution || 'required') : 'none required'),
        h('div', {}, h('b', {}, 'Size: '), lb.size || 'unknown'),
        lb.bank_redistribute_ok ? '' : h('div', { class: 'sub' }, 'Music made with it may be sold; the samples themselves may not be passed on.')),
      boxes.length > 1 ? h('div', { class: 'ib-parts' }, h('b', {}, 'Parts to download'),
        ...boxes.map(({ p, box }) => h('label', { class: 'ib-part' }, box, ` ${p.id}`, h('span', { class: 'sub' }, ` ${p.what}${p.size ? ` · ${p.size}` : ''}`)))) : '',
      h('label', { class: 'ib-read' }, read, ' I opened the licence and read it'),
      h('div', { class: 'sub' }, 'The samples go into this project\'s libs folder, not into git.'));
    if (!await modal(`Get ${lb.name}`, body, 'Download')) return null;
    const parts = boxes.length > 1 ? boxes.filter((b) => b.box.checked).map((b) => b.p.id) : [];
    if (boxes.length > 1 && !parts.length) { toast('Pick at least one part', true); return null; }
    if (!read.checked) { toast('Read the licence first, then tick the box', true); return null; }
    return start(lb, parts);
  }

  async function start(lb, parts, rethrow) {
    const pid = c.pid();
    try {
      const job = await api.instruments.fetch(pid, { id: lb.id, parts, licence_read: true });
      jobs.set(lb.id, { id: job.id, state: 'running', line: 'Starting…' });
      paint();
      poll(lb, job.id, pid);
      return job;
    } catch (e) { if (rethrow) throw e; toast(e.message, true); return null; }
  }
  async function poll(lb, jobId, pid) {
    for (;;) {
      await new Promise((r) => setTimeout(r, 1500));
      let j;
      try { j = await api.job(jobId); } catch (e) { jobs.set(lb.id, { id: jobId, state: 'failed', line: e.message }); break; }
      const line = (j.log || []).filter((x) => x.trim()).slice(-1)[0] || '';
      jobs.set(lb.id, { id: jobId, state: j.state, line: line.slice(0, 90) });
      if (j.state !== 'running') {
        if (j.state === 'done') toast(`${lb.name} is in the project: its patches are under In project`);
        else toast(`${lb.name} did not download: ${line || 'see the log'}`, true);
        if (c.pid() === pid) await load(true);
        break;
      }
      if (c.pid() === pid) paint();
    }
  }

  function onKey(e) {
    const rs = rows();
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); move(e.key === 'ArrowDown' ? 1 : -1); return; }
    if (cursor < 0 || cursor >= rs.length) return;
    const r = rs[cursor];
    if (e.key === 'Enter') {
      e.preventDefault();
      if (r.kind === 'library') { if (!r.it.installed && r.it.fetchable && r.it.verified && r.it.commercial_ok) get(r.it); }
      else use(r.it.value, r.it.sfz);
    }
  }
  function move(d) {
    const n = rows().length; if (!n) return;
    cursor = Math.max(0, Math.min(n - 1, cursor + d));
    paint();
    const el = list.querySelector(`.br-row[data-i="${cursor}"]`); if (el && el.scrollIntoView) el.scrollIntoView({ block: 'nearest' });
  }

  return {
    load, paint,
    tab: (t) => { if (VIEWS.some(([id]) => id === t)) { tab = t; cursor = -1; paint(); } return tab; },
    search: (text) => { search.value = text || ''; q = search.value.trim().toLowerCase(); cursor = -1; paint(); return rows().length; },
    safe: (on) => { if (on != null) { safe = !!on; safeBox.checked = safe; paint(); } return safe; },
    list: () => rows().map((r) => (r.kind === 'library'
      ? { kind: 'library', id: r.it.id, name: r.it.name, licence: r.it.licence_class, commercial_ok: r.it.commercial_ok, size: r.it.size, installed: r.it.installed, fetchable: r.it.fetchable, parts: r.it.parts.map((p) => p.id) }
      : { kind: r.kind, value: r.it.value, name: r.it.name || r.it.label, group: r.it.group || r.it.family || '', sfz: r.it.sfz || null })),
    use,
    // the control API's download: the same checks as Get… (licence read, parts known); the page asks nothing more
    fetch: (id, parts, licenceRead) => {
      const lb = data && data.libraries.find((x) => x.id === id);
      if (!lb) throw new Error(`no library ${id} in the catalog`);
      return licenceRead === true ? start(lb, parts || [], true) : Promise.reject(new Error('licence_read must be true: open the licence and read it first'));
    },
    jobs: () => [...jobs.entries()].map(([id, j]) => ({ library: id, ...j })),
    forget: () => { data = null; loadedFor = null; },
  };
}
