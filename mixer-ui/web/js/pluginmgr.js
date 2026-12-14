// pluginmgr.js - the Plugins tab of the bottom panel: the plugin manager (docs/PLUGINS.md, "The plugin manager").
//
// Every installed plugin in one list: on or off, what kind it is, where it came from, its version and its settings
// (parameters, latency, the corrective law it stands for, what it reads). A folder can be added to the search path
// and taken off again; nothing is copied, and a plugin found in an added folder starts off until it is turned on here,
// because a plugin is code that runs with the user's permissions. The same actions are control commands
// (plugins.js: plugin.manager, plugin.info, plugin.enable, plugin.add_folder, ...), so a panel or the co-pilot can
// drive them; turning a plugin on or adding a folder by command still asks the person at the page first.
import { api } from './api.js';
import { h } from './strip.js';
import { pluginList, refreshPlugins, openPanel, reportTable } from './plugins.js';

const KIND = { processor: 'Processor', analyzer: 'Analyzer', panel: 'Panel' };
const SOURCE = { repo: 'shipped', project: 'project', env: 'MUSICGEN_PLUGIN_PATH', added: 'added folder' };

function how(p) {
  if (p.kind === 'processor') return p.wasm ? 'live in the preview and in the render' : 'render only (the preview plays it dry)';
  if (p.kind === 'analyzer') return p.input === 'stems' ? 'reads the stems' : 'reads a render';
  return 'a page of its own';
}

function paramText(q) {
  if (q.type === 'choice') return `${q.choices.join(' / ')}; default ${q.default}`;
  if (q.type === 'bool') return `on or off; default ${q.default ? 'on' : 'off'}`;
  return `${q.min} to ${q.max}${q.unit ? ` ${q.unit}` : ''}; default ${q.default}`;
}

// The settings of one plugin, read only: what it is and what each of its parameters does.
function details(p) {
  const facts = [
    ['Id', p.id], ['Version', p.version], ['Vendor', p.vendor || '–'], ['Licence', p.licence || '–'],
    ['Kind', `${KIND[p.kind] || p.kind}: ${how(p)}`], ['From', `${SOURCE[p.source] || p.source}: ${p.folder}`],
  ];
  if (p.latency_samples) facts.push(['Latency', `${p.latency_samples} samples (the render lines it up; the preview plays it late)`]);
  if (p.corrective_law) facts.push(['Corrective law', `${p.corrective_law}: it takes the place of the stem-wide ${p.corrective_law} stand-in, and a part that already has one refuses it`]);
  const rows = facts.map(([k, v]) => h('tr', {}, h('td', {}, k), h('td', {}, String(v))));
  const params = (p.params || []).map((q) => h('tr', {}, h('td', {}, q.name || q.id), h('td', {}, `${paramText(q)}${q.text ? `. ${q.text}` : ''}`)));
  const probs = (p.problems || []).map((t) => h('li', {}, t));
  return h('div', { class: 'pm-detail' },
    h('p', {}, p.description || ''),
    h('table', { class: 'pl-report' }, ...rows),
    params.length ? h('div', { class: 'pm-sub' }, 'Parameters') : '', params.length ? h('table', { class: 'pl-report' }, ...params) : '',
    probs.length ? h('div', { class: 'pm-sub warn' }, 'Problems') : '', probs.length ? h('ul', { class: 'warn' }, ...probs) : '');
}

// Turning a plugin on, or adding a folder, runs code that is not the engine's: the page asks first, every time.
export function confirmOn(p) {
  const where = p.source === 'added' ? `from ${p.folder}, a folder you added` : `from ${p.folder}`;
  return window.confirm(`Turn on ${p.name} ${p.version}?\n\nIt runs ${where}, with your permissions. Turn it on only if you trust where it came from.`);
}
export function confirmFolder(path) {
  return window.confirm(`Add ${path} to the plugin folders?\n\nNothing is copied. Its plugins start turned off; each one runs only once you turn it on here.`);
}

export function createPluginManager(root, cb) {
  const pid = () => (cb && cb.pid ? cb.pid() : null);
  const note = h('div', { class: 'note' },
    'Plugins extend the engine without changing it. A plugin is code that runs with your permissions: turn on only what you trust. ',
    'Shipped plugins are on until you turn them off; a plugin in a folder you add starts off.');
  const msg = h('div', { class: 'note' });
  const pathIn = h('input', { type: 'text', class: 'pm-path', placeholder: '/full/path/to/a/plugin/folder', 'aria-label': 'Folder to add', 'data-key': 'pluginmgr.folder' });
  const addBtn = h('button', { class: 'ds-x', title: 'Add this folder to the plugin search path (nothing is copied)', 'data-key': 'pluginmgr.add' }, 'Add folder');
  const rescan = h('button', { class: 'ds-x', title: 'Read the plugin folders again', 'data-key': 'pluginmgr.rescan' }, 'Rescan');
  const folders = h('div', { class: 'pm-folders' });
  const list = h('div', { class: 'pm-list' });
  const out = h('div', { class: 'pl-out' });
  const open = new Set();
  root.classList.add('pm');
  root.append(note, h('div', { class: 'pl-head' }, pathIn, addBtn, rescan), msg, folders, list, out);

  const say = (text, warn) => { msg.textContent = text || ''; msg.classList.toggle('warn', !!warn); };

  async function act(fn, ok) {
    try { const r = await fn(); await refreshPlugins(r); await show(); if (ok) say(ok); return r; }
    catch (e) { say(e.message, true); throw e; }
  }

  async function toggle(p, on) {
    if (on && !confirmOn(p)) { await show(); return; }
    await act(() => api.pluginEnable(p.id, on), `${p.name} is ${on ? 'on' : 'off'}`).catch(() => {});
  }

  function row(p) {
    const sw = h('input', { type: 'checkbox', 'aria-label': `${p.name} on`, 'data-key': `pluginmgr.on.${p.id}` });
    sw.checked = !!p.enabled;
    sw.addEventListener('change', () => toggle(p, sw.checked));
    const acts = [];
    const more = h('button', { class: 'ds-x', title: 'Show its settings', 'data-key': `pluginmgr.settings.${p.id}` }, open.has(p.id) ? 'Hide' : 'Settings');
    more.addEventListener('click', () => { if (open.has(p.id)) open.delete(p.id); else open.add(p.id); show(); });
    acts.push(more);
    if (p.panel && p.enabled) {
      const b = h('button', { class: 'ds-x', 'data-key': `pluginmgr.panel.${p.id}` }, 'Open panel');
      b.addEventListener('click', () => openPanel(p)); acts.push(b);
    }
    if (p.kind === 'analyzer' && p.enabled) {
      const b = h('button', { class: 'ds-x', title: p.input === 'stems' ? 'Run it on the stems' : 'Run it on the newest render', 'data-key': `pluginmgr.analyze.${p.id}` }, 'Analyze');
      b.addEventListener('click', async () => {
        const id = pid(); if (!id) { say('Open a project first', true); return; }
        b.disabled = true;
        try { const r = await api.pluginAnalyze(id, p.id); out.replaceChildren(h('div', { class: 'note' }, `${p.name} on ${r.file} (${r.seconds} s)`), reportTable(r.report)); }
        catch (e) { out.replaceChildren(h('div', { class: 'note warn' }, e.message)); } finally { b.disabled = false; }
      });
      acts.push(b);
    }
    const bad = (p.problems || []).length;
    const line = h('div', { class: `pm-row${bad ? ' warn' : ''}${p.enabled ? '' : ' off'}` },
      h('label', { class: 'pm-on', title: p.enabled ? 'On: turn it off' : 'Off: turn it on' }, sw),
      h('b', {}, p.name), h('span', { class: 'sub' }, `${p.version} · ${KIND[p.kind] || p.kind} · ${how(p)} · ${SOURCE[p.source] || p.source}${bad ? ` · ${bad} problem${bad > 1 ? 's' : ''}` : ''}`),
      h('span', { class: 'grow' }), ...acts);
    return open.has(p.id) ? h('div', {}, line, details(p)) : line;
  }

  async function show(force) {
    const r = await pluginList(force);
    const fs = r.folders || [];
    folders.replaceChildren(...(fs.length ? [h('div', { class: 'pm-sub' }, 'Added folders')] : []), ...fs.map((f) => {
      const b = h('button', { class: 'ds-x', title: 'Take it off the search path (nothing on disk changes)', 'data-key': `pluginmgr.remove.${f.path}` }, 'Remove');
      b.addEventListener('click', () => act(() => api.pluginFolders({ remove: f.path }), `${f.path} is off the search path`).catch(() => {}));
      return h('div', { class: `pm-row${f.exists ? '' : ' warn'}` }, h('code', {}, f.path),
        h('span', { class: 'sub' }, f.exists ? `${f.plugins.length} plugin${f.plugins.length === 1 ? '' : 's'}${f.plugins.length ? `: ${f.plugins.join(', ')}` : ''}` : 'missing'), h('span', { class: 'grow' }), b);
    }));
    const order = { processor: 0, analyzer: 1, panel: 2 };
    const ps = [...r.plugins].sort((a, b) => (order[a.kind] ?? 3) - (order[b.kind] ?? 3) || a.name.localeCompare(b.name));
    list.replaceChildren(...(ps.length ? ps.map(row) : [h('div', { class: 'note' }, 'No plugins installed.')]));
    return r;
  }

  addBtn.addEventListener('click', async () => {
    const path = pathIn.value.trim();
    if (!path) { say('Type the full path of a plugin folder, or of a folder that holds plugin folders', true); return; }
    if (!confirmFolder(path)) return;
    const r = await act(() => api.pluginFolders({ add: path }), `Added ${path}; its plugins are off until you turn them on`).catch(() => null);
    if (r) pathIn.value = '';
  });
  rescan.addEventListener('click', () => act(() => api.pluginRescan(), 'Read the plugin folders again').catch(() => {}));

  return { show: () => show(true), element: root };
}
