// plugins.js - the installed MGP plugins on the page (docs/PLUGINS.md).
//
//   * a processor with a WebAssembly build plays live in the preview: its .wasm runs in plugin-worklet.js and the
//     effect `plugin:<id>` gets a builder in fx.js, so a chain hears it like any built-in effect;
//   * a processor with only Python is badged offline (dry in the preview, applied by the render);
//   * an analyzer runs on a deliverable in out/ and its report is shown as a table;
//   * a plugin's panel (panel.html) opens in a frame and drives the page through the control API's frame door;
//   * a plugin that is turned off in the manager (pluginmgr.js) plays dry, runs no report and opens no panel.
import { api } from './api.js';
import { registerEffect } from './fx.js';
import { command } from './control.js';
import { h } from './strip.js';

let listing = null;                  // the /api/plugins answer, once
let lastCtx = null;                  // the context loadPlugins last set up, so a change in the manager reaches it
const wasmBytes = new Map();         // id -> ArrayBuffer of its .wasm
const ready = new WeakSet();         // contexts with plugin-worklet.js added
const fileUrl = (id, name) => api.url(`/api/plugins/${encodeURIComponent(id)}/file/${encodeURIComponent(name)}`);

// The parameters as the WASM ABI takes them, in manifest order: a bool is 0/1, a choice its index.
export function numericParams(plugin, p) {
  return plugin.params.map((q) => {
    const v = p[q.id] ?? q.default;
    if (q.type === 'choice') return Math.max(0, q.choices.indexOf(v));
    if (q.type === 'bool') return v ? 1 : 0;
    return +v;
  });
}

function builder(plugin) {
  return (ctx, p, inp, out) => {
    const bytes = wasmBytes.get(plugin.id);
    if (!bytes || !ready.has(ctx)) { inp.connect(out); return []; }
    const node = new AudioWorkletNode(ctx, 'mgp-plugin', {
      numberOfInputs: 1, numberOfOutputs: 1, outputChannelCount: [2], channelCount: 2, channelCountMode: 'explicit',
      processorOptions: { bytes, id: plugin.id, params: numericParams(plugin, p) },
    });
    node.port.onmessage = (ev) => { if (ev.data && ev.data.type === 'error') console.warn(`plugin ${plugin.id}: ${ev.data.message} (passed dry)`); };
    inp.connect(node); node.connect(out);
    return [() => { try { node.disconnect(); } catch { /* gone */ } }];
  };
}

// Another context (the offline print of a part's effects in audio.js) gets the plugin worklet too, so its live
// plugins run there as they do in the mix; the registry is left as it is.
export async function pluginContext(ctx) {
  if (!ctx || !ctx.audioWorklet || ready.has(ctx) || !wasmBytes.size) return;
  try { await ctx.audioWorklet.addModule('./js/plugin-worklet.js'); ready.add(ctx); } catch (e) { console.warn('plugin worklet', e); }
}

export async function pluginList(force = false) {
  if (!listing || force) {
    try { listing = await api.plugins(); } catch (e) { console.warn('plugins', e); listing = { plugins: [] }; }
  }
  return listing;
}

// Before a context builds its graph: fetch each live plugin's .wasm once, add the worklet to this context once, and
// register every processor's effect. A plugin that fails to load stays offline (passed dry), never breaks the mix.
export async function loadPlugins(ctx) {
  if (ctx) lastCtx = ctx;
  const { plugins } = await pluginList();
  const all = plugins.filter((p) => p.kind === 'processor');
  const procs = all.filter((p) => p.enabled !== false && !p.problems.length);
  await Promise.all(procs.filter((p) => p.wasm && !wasmBytes.has(p.id)).map(async (p) => {
    try {
      const res = await fetch(fileUrl(p.id, p.wasm_file));
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const buf = await res.arrayBuffer();
      if (!WebAssembly.validate(buf)) throw new Error('not a WebAssembly module');
      wasmBytes.set(p.id, buf);
    } catch (e) { console.warn(`plugin ${p.id}: its WebAssembly build did not load (${e.message}); it is heard only in a render`); }
  }));
  if (ctx && ctx.audioWorklet && !ready.has(ctx) && wasmBytes.size) {
    try { await ctx.audioWorklet.addModule('./js/plugin-worklet.js'); ready.add(ctx); } catch (e) { console.warn('plugin worklet', e); }
  }
  for (const p of all) {
    const on = procs.includes(p);
    const live = on && wasmBytes.has(p.id) && (!ctx || ready.has(ctx));
    registerEffect(`plugin:${p.id}`, live ? 'live' : 'offline', live ? builder(p) : null);
  }
  return plugins;
}

// After the manager changed something: take its new listing (or read it again) and register the effects afresh, so
// a plugin turned off is passed dry from the next graph on, and one turned on plays.
export async function refreshPlugins(newListing) {
  if (newListing && Array.isArray(newListing.plugins)) listing = newListing; else await pluginList(true);
  return loadPlugins(lastCtx);
}

// A plugin's panel in a frame over the page. The frame is the API's origin, which the control API accepts.
export function openPanel(plugin) {
  if (!plugin.panel) throw new Error(`plugin ${plugin.id} has no panel`);
  if (plugin.enabled === false) throw new Error(`plugin ${plugin.id} is turned off; turn it on in the Plugins tab first`);
  const frame = h('iframe', { class: 'pl-frame', src: fileUrl(plugin.id, plugin.panel), title: `${plugin.name} panel` });
  const close = h('button', { class: 'ds-x', title: 'Close the panel' }, 'Close');
  const dlg = h('dialog', { class: 'pl-dialog' }, h('div', { class: 'pl-head' }, h('b', {}, plugin.name), ` ${plugin.version}`, close), frame);
  close.addEventListener('click', () => dlg.close());
  dlg.addEventListener('close', () => dlg.remove());
  document.body.append(dlg);
  dlg.showModal();
  return dlg;
}

export function reportTable(rep) {
  const rows = [];
  const walk = (prefix, v) => {
    if (v && typeof v === 'object' && !Array.isArray(v)) { for (const [k, w] of Object.entries(v)) walk(prefix ? `${prefix}.${k}` : k, w); return; }
    rows.push(h('tr', {}, h('td', {}, prefix), h('td', {}, Array.isArray(v) ? v.join(', ') : String(v))));
  };
  walk('', rep);
  return h('table', { class: 'pl-report' }, ...rows);
}

// The project page's card: every installed plugin, what it is, and its actions.
export function pluginsPanel(pid) {
  const root = h('div', { class: 'pl' });
  const note = h('div', { class: 'note' }, 'Plugins extend the engine without changing it: plugins/<id>/ in this repository or the project, a folder added in the mixer\'s Plugins tab, or one in MUSICGEN_PLUGIN_PATH. A plugin is code that runs with your permissions; turn on only what you trust. Turn plugins on or off in the mixer\'s Plugins tab.');
  const list = h('div', { class: 'pl-list' });
  const out = h('div', { class: 'pl-out' });
  async function show(force) {
    const { plugins } = await pluginList(force);
    list.replaceChildren(...(plugins.length ? plugins.map((p) => {
      const acts = [];
      const on = p.enabled !== false;
      if (p.kind === 'analyzer' && on) {
        const b = h('button', { class: 'ds-x', title: 'Run it on the newest WAV in out/' }, 'Analyze');
        b.addEventListener('click', async () => {
          b.disabled = true;
          try { const r = await api.pluginAnalyze(pid, p.id); out.replaceChildren(h('div', { class: 'note' }, `${p.name} on ${r.file} (${r.seconds} s)`), reportTable(r.report)); }
          catch (e) { out.replaceChildren(h('div', { class: 'note warn' }, e.message)); } finally { b.disabled = false; }
        });
        acts.push(b);
      }
      if (p.panel && on) { const b = h('button', { class: 'ds-x' }, 'Open panel'); b.addEventListener('click', () => openPanel(p)); acts.push(b); }
      const how = p.kind === 'processor' ? (p.wasm ? 'live in the preview' : 'render only') : p.kind === 'panel' ? 'panel' : 'report';
      return h('div', { class: `pl-row${p.problems.length ? ' warn' : ''}${on ? '' : ' off'}`, title: p.problems.join('\n') || p.description },
        h('b', {}, p.name), ` ${p.version} · ${p.kind} · ${how}${on ? '' : ' · off'}${p.problems.length ? ` · ${p.problems.length} problem(s)` : ''}`, ...acts);
    }) : [h('div', { class: 'note' }, 'No plugins installed.')]));
  }
  const reload = h('button', { class: 'ds-x', title: 'Read the plugin folders again' }, 'Rescan');
  reload.addEventListener('click', () => show(true));
  root.append(note, h('div', { class: 'pl-head' }, reload), list, out);
  show(false);
  return root;
}

async function find(id) {
  const p = (await pluginList()).plugins.find((q) => q.id === id);
  if (!p) throw new Error(`no plugin "${id}"`);
  return p;
}

// What a change in the manager answers a command with: the plugin's summary after it, or the folders.
async function applied(r, id) {
  await refreshPlugins(r);
  return id ? (r.plugins || []).find((q) => q.id === id) : { folders: r.folders || [] };
}

// Control commands, so a panel, a script or an agent reaches plugins by name. Turning a plugin on and adding a folder
// run code that is not the engine's, so the page asks the person first whoever sent the command (pluginmgr.js).
export function registerPluginCommands(projectId, openManager) {
  command('plugin.list', { title: 'The installed plugins: id, kind, parameters, whether it plays live, its problems',
    run: async () => (await pluginList(true)).plugins });
  command('plugin.analyze', { title: 'Run an analyzer plugin on a WAV in out/ (the newest by default) and return its report',
    args: { id: { type: 'string', required: true }, file: { type: 'string' }, params: { type: 'object' } },
    run: async (a) => { const pid = projectId(); if (!pid) throw new Error('no project is open'); return api.pluginAnalyze(pid, a.id, { file: a.file, params: a.params }); } });
  command('plugin.panel', { title: 'Open a plugin\'s panel', args: { id: { type: 'string', required: true } },
    run: async ({ id }) => { openPanel(await find(id)); return { open: id }; } });
  command('plugin.info', { title: 'One plugin\'s settings: version, kind, whether it is on, its parameters, latency, law, folder and problems',
    args: { id: { type: 'string', required: true } }, run: async ({ id }) => { await pluginList(true); return find(id); } });
  command('plugin.files', { title: 'The renders an analyzer can read (newest first, with their version) and the stems',
    run: async () => { const pid = projectId(); if (!pid) throw new Error('no project is open'); return api.pluginFiles(pid); } });
  command('plugin.enable', { title: 'Turn a plugin on or off (turning one on asks the person at the page first)', danger: true,
    args: { id: { type: 'string', required: true }, on: { type: 'boolean', required: true } },
    run: async ({ id, on }) => {
      const p = await find(id);
      if (on && !p.enabled) {
        const { confirmOn } = await import('./pluginmgr.js');
        if (!confirmOn(p)) throw new Error(`the person at the page kept ${id} off`);
      }
      return applied(await api.pluginEnable(id, !!on), id);
    } });
  command('plugin.folders', { title: 'The folders added to the plugin search path, and the plugins in each',
    run: async () => ({ folders: (await pluginList(true)).folders || [] }) });
  command('plugin.add_folder', { title: 'Add a folder (an absolute path) to the plugin search path; its plugins start off (asks the person first)', danger: true,
    args: { path: { type: 'string', required: true } },
    run: async ({ path }) => {
      const { confirmFolder } = await import('./pluginmgr.js');
      if (!confirmFolder(path)) throw new Error('the person at the page did not add the folder');
      return applied(await api.pluginFolders({ add: path }));
    } });
  command('plugin.remove_folder', { title: 'Take a folder off the plugin search path (nothing on disk changes)',
    args: { path: { type: 'string', required: true } }, run: async ({ path }) => applied(await api.pluginFolders({ remove: path })) });
  command('plugin.rescan', { title: 'Read the plugin folders again; answers each plugin with whether it is on and its problems',
    run: async () => {
      const r = await api.pluginRescan();
      await refreshPlugins(r);
      return (r.plugins || []).map((p) => ({ id: p.id, enabled: p.enabled, problems: p.problems }));
    } });
  command('plugin.manager', { title: 'Open the plugin manager (the Plugins tab of the bottom panel)',
    run: () => { if (!openManager) throw new Error('the plugin manager is not on this page'); openManager(); return { open: 'plugins' }; } });
}
