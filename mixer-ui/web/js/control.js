// control.js - one way to drive the whole page by name, for keyboard shortcuts, the command palette, page tests
// and AI panels.
//
// Every action the page offers is a named command with described arguments (`transport.play`, `track.set`,
// `panel.open`...), registered by the module that owns it. Three doors lead to the same registry:
//
//   in the page        window.mixer.run('track.set', {name: 'Cello', gain_db: -3})      (console, scripts, tests)
//   from a frame       postMessage({type: 'mixer.run', id, name, args}) from a same-origin <iframe> panel; the answer
//                      comes back as {type: 'mixer.result', id, ok, result | error}
//   from outside       the API's UI bridge (mixer-ui/api/uibridge.py): an agent POSTs /api/ui/command, the page picks
//                      it up, runs it and posts the result back; GET /api/ui/commands lists what the page offers
//
// Besides the named commands, `ui.elements` lists every visible control with a stable key, and `ui.click`,
// `ui.set` and `ui.read` act on any of them, so nothing on the page is out of reach even before it has a command.
// Nothing here decides anything: a command calls the same function the button calls, with the same checks.

const commands = new Map();          // name -> {name, title, group, args, run, danger}
const states = new Map();            // key -> () => value
const listeners = new Map();         // event -> Set(fn)
let changed = null;                  // debounce timer for 'commands' announcements

function emit(ev, data) {
  for (const fn of listeners.get(ev) || []) { try { fn(data); } catch (e) { console.warn('mixer control listener', ev, e); } }
}

export function on(ev, fn) {
  if (!listeners.has(ev)) listeners.set(ev, new Set());
  listeners.get(ev).add(fn);
  return () => listeners.get(ev).delete(fn);
}

// args: {argName: {type: 'string'|'number'|'boolean'|'object'|'array'|'any', desc, required, enum, default}}
export function command(name, spec) {
  if (!/^[a-z][\w]*(\.[a-z][\w-]*)+$/i.test(name)) throw new Error(`command name "${name}" must look like group.action`);
  const c = { name, title: spec.title || name, group: spec.group || name.split('.')[0], args: spec.args || {},
    run: spec.run, danger: !!spec.danger, keys: spec.keys || null };
  commands.set(name, c);
  clearTimeout(changed); changed = setTimeout(() => emit('commands', list()), 50);
  return c;
}

export function commandsOf(specs) { for (const [n, s] of Object.entries(specs)) command(n, s); }

export function provideState(key, fn) { states.set(key, fn); }

export function list(group) {
  return [...commands.values()].filter((c) => !group || c.group === group)
    .map(({ name, title, group: g, args, danger, keys }) => ({ name, title, group: g, args, danger, keys }));
}

export function has(name) { return commands.has(name); }

function check(c, args) {
  const a = Object.assign({}, args || {});
  for (const [k, spec] of Object.entries(c.args)) {
    if (a[k] === undefined && spec.default !== undefined) a[k] = spec.default;
    const v = a[k];
    if (v === undefined || v === null) { if (spec.required) throw new Error(`${c.name}: "${k}" is required`); continue; }
    const t = spec.type || 'any';
    if (t === 'number') { const n = Number(v); if (!Number.isFinite(n)) throw new Error(`${c.name}: "${k}" must be a number`); a[k] = n; }
    else if (t === 'boolean') a[k] = v === true || v === 'true' || v === 1 || v === '1';
    else if (t === 'string') a[k] = String(v);
    else if (t === 'array' && !Array.isArray(v)) throw new Error(`${c.name}: "${k}" must be a list`);
    else if (t === 'object' && (typeof v !== 'object' || Array.isArray(v))) throw new Error(`${c.name}: "${k}" must be an object`);
    if (spec.enum && !spec.enum.includes(a[k])) throw new Error(`${c.name}: "${k}" must be one of ${spec.enum.join(', ')}`);
  }
  const extra = Object.keys(a).filter((k) => !(k in c.args));
  if (extra.length && !c.args['*']) throw new Error(`${c.name}: unknown argument${extra.length > 1 ? 's' : ''} ${extra.join(', ')}`);
  return a;
}

export async function run(name, args) {
  const c = commands.get(name);
  if (!c) throw new Error(`no command "${name}" (mixer.list() shows them)`);
  const a = check(c, args);
  const result = await c.run(a);
  emit('ran', { name, args: a, result });
  return result === undefined ? null : result;
}

export function state(keys) {
  const want = keys ? (Array.isArray(keys) ? keys : [keys]) : [...states.keys()];
  const out = {};
  for (const k of want) { const f = states.get(k); if (f) { try { out[k] = f(); } catch (e) { out[k] = { error: String(e.message || e) }; } } }
  return out;
}

// ------------------------------------------------------------------------------------------ every element by key
// A control's key: its id, else its data-cmd, else a path of the nearest ids and the control's label. Stable across
// reloads for anything the page builds the same way.
const CONTROLS = 'button, input, select, textarea, summary, [data-cmd], [role="button"], [role="tab"], [tabindex="0"]';
function visible(el) { for (let n = el; n && n.nodeType === 1; n = n.parentNode) { if (n.hidden || (n.style && n.style.display === 'none')) return false; if (n.localName === 'details' && !n.open && n !== el.parentNode && !el.closest('summary')) { /* inside a closed menu */ return false; } } return true; }
function labelOf(el) {
  const t = el.getAttribute('aria-label') || el.getAttribute('title') || el.getAttribute('placeholder') || (el.textContent || '').trim()
    || (el.labels && el.labels[0] && el.labels[0].textContent) || el.getAttribute('name') || el.localName;
  return String(t).replace(/\s+/g, ' ').slice(0, 80);
}
export function keyOf(el) {
  if (el.id) return '#' + el.id;
  if (el.dataset && el.dataset.cmd) return 'cmd:' + el.dataset.cmd;
  let scope = el.parentNode;
  while (scope && scope.nodeType === 1 && !scope.id) scope = scope.parentNode;
  const sid = scope && scope.id ? '#' + scope.id : 'page';
  const same = (scope && scope.querySelectorAll ? [...scope.querySelectorAll(el.localName)] : []).filter((x) => labelOf(x) === labelOf(el));
  const n = same.indexOf(el);
  return `${sid} ${el.localName}:${labelOf(el)}${n > 0 ? `#${n + 1}` : ''}`;
}
function find(key) {
  if (!key) return null;
  const k = String(key);
  if (k.startsWith('#')) return document.getElementById(k.slice(1));
  if (k.startsWith('cmd:')) return document.querySelector(`[data-cmd="${k.slice(4)}"]`);
  const all = [...document.querySelectorAll(CONTROLS)];
  return all.find((el) => keyOf(el) === k) || all.find((el) => visible(el) && labelOf(el).toLowerCase() === k.toLowerCase()) || null;
}
export function elements(opts = {}) {
  const out = [];
  for (const el of document.querySelectorAll(CONTROLS)) {
    const vis = visible(el);
    if (!vis && !opts.all) continue;
    const kind = el.localName === 'input' ? (el.type || 'text') : el.localName;
    const e = { key: keyOf(el), kind, label: labelOf(el), disabled: !!el.disabled, visible: vis };
    if (['input', 'select', 'textarea'].includes(el.localName)) e.value = el.type === 'checkbox' || el.type === 'radio' ? !!el.checked : el.value;
    if (el.localName === 'select') e.options = [...el.options].map((o) => o.value);
    if (el.classList && el.classList.contains('on')) e.on = true;
    out.push(e);
  }
  return out;
}

commandsOf({
  'ui.elements': { title: 'List every control on the page', args: { all: { type: 'boolean', desc: 'include hidden controls' } },
    run: (a) => elements(a) },
  'ui.click': { title: 'Click a control by its key or label', args: { key: { type: 'string', required: true } },
    run: ({ key }) => { const el = find(key); if (!el) throw new Error(`no control "${key}"`); if (el.disabled) throw new Error(`"${key}" is disabled`); el.click(); return { clicked: keyOf(el) }; } },
  'ui.set': { title: 'Set an input, slider, checkbox or menu by its key', args: { key: { type: 'string', required: true }, value: { type: 'any', required: true } },
    run: ({ key, value }) => {
      const el = find(key); if (!el) throw new Error(`no control "${key}"`);
      if (el.type === 'checkbox' || el.type === 'radio') el.checked = value === true || value === 'true' || value === 1;
      else el.value = String(value);
      el.dispatchEvent(new Event('input', { bubbles: true })); el.dispatchEvent(new Event('change', { bubbles: true }));
      return { key: keyOf(el), value: el.type === 'checkbox' ? el.checked : el.value };
    } },
  'ui.read': { title: 'Read a control or any element\'s text by key', args: { key: { type: 'string', required: true } },
    run: ({ key }) => { const el = find(key); if (!el) throw new Error(`no control "${key}"`); return { key: keyOf(el), text: (el.textContent || '').trim().slice(0, 2000), value: el.value ?? null }; } },
  'ui.state': { title: 'Read the page\'s state (all keys, or the named ones)', args: { keys: { type: 'any' } }, run: ({ keys }) => state(keys) },
  'ui.commands': { title: 'List the commands', args: { group: { type: 'string' } }, run: ({ group }) => list(group) },
});

// ------------------------------------------------------------------------------------------ frames and the server
// A panel frame is the page's own origin, or the API's when the page is hosted apart from it (a plugin's panel is
// served by the API: GET /api/plugins/<id>/file/<name>).
function frameOrigin(o) {
  if (o === window.location.origin) return true;
  try { return !!window.__apiBase && o === new URL(window.__apiBase).origin; } catch { return false; }
}

function installFrames() {
  // The listener must stay synchronous: an async listener returns a promise, and the browser then
  // holds the message channel open waiting for it, warning "a listener indicated an asynchronous
  // response" when the port closes first. The work is awaited inside instead.
  window.addEventListener('message', (ev) => {
    const d = ev.data;
    if (!d || d.type !== 'mixer.run' || !ev.source || !frameOrigin(ev.origin)) return;
    const source = ev.source, origin = ev.origin;
    (async () => {
      try { source.postMessage({ type: 'mixer.result', id: d.id, ok: true, result: await run(d.name, d.args) }, origin); }
      catch (e) { source.postMessage({ type: 'mixer.result', id: d.id, ok: false, error: String(e.message || e) }, origin); }
    })();
  });
}

// The page's side of the UI bridge: say hello with the command list, then wait for work. A failure backs off and
// retries quietly; the page works the same without the bridge.
export function startBridge(base = '') {
  if (typeof fetch !== 'function') return () => {};
  const client = (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2)).slice(0, 12);
  let stopped = false, delay = 1000;
  const post = (path, body) => fetch(base + path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  const hello = () => post('/api/ui/hello', { client, title: document.title, commands: list() }).catch(() => {});
  on('commands', hello);
  (async function loop() {
    await hello();
    while (!stopped) {
      try {
        const res = await fetch(`${base}/api/ui/next?client=${client}&wait=25`);
        if (!res.ok) throw new Error(String(res.status));
        delay = 1000;
        const job = await res.json();
        if (!job || !job.id) continue;
        let out;
        try { out = { id: job.id, ok: true, result: await run(job.name, job.args) }; }
        catch (e) { out = { id: job.id, ok: false, error: String(e.message || e) }; }
        try { JSON.stringify(out.result); } catch { out.result = String(out.result); }
        await post('/api/ui/done', Object.assign({ client }, out)).catch(() => {});
      } catch {
        await new Promise((r) => setTimeout(r, delay)); delay = Math.min(30000, delay * 2);
        await hello();
      }
    }
  })();
  return () => { stopped = true; };
}

export const mixer = { run, list, state, on, has, elements, command };

export function install({ bridge = true, base = '' } = {}) {
  window.mixer = mixer;
  installFrames();
  const q = new URLSearchParams((window.location && window.location.search) || '');
  if (bridge && q.get('bridge') !== '0') return startBridge(base);
  return () => {};
}
