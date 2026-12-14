// copilot.js - the AI co-pilot: a chat panel beside the mix that does what it is asked ("duck the strings under the
// vocal in the chorus", "write a cello counter-line for the second verse", "make the hall darker") by driving the page
// through its own commands (control.js), the same ones its buttons call.
//
//   the model    any model: an OpenAI-style service (OpenAI, OpenRouter, Groq, Ollama, LM Studio, ...), Anthropic or
//                Gemini, chosen in the panel's settings; the server makes the calls (mixer-ui/api/copilot.py) and keeps
//                the key in the user's own config folder, never in the page or the repository
//   the loop     here: the page sends the conversation and the tools, runs each tool call the model asks for, sends
//                the results back, until the model answers in words (or the step limit, or Stop)
//   the tools    mixer_context (the project, its parts, form, chords, patterns, buses, modulation, render and the
//                latest quality report), list_commands, run_command, read_rules (AGENTS.md, SKILL.md, CHECKLIST.md
//                and the references), wait
//   on screen    a command opens the tab or designer it belongs to before it runs, so the person sees the change
//   safety       every edit is an undo step ("Undo this reply" steps back over all of a reply's edits); a command
//                marked danger (save, render, placing a new part, a designer's save) asks first unless the person
//                turned that off; ui.click / ui.set are not offered (they could press Save without asking)
//
// The chat is kept per project in localStorage (no keys in it). Alt+I or the Co-pilot button opens the panel.
import { api } from './api.js';
import * as control from './control.js';
import { h } from './strip.js';
import { choose, toast } from './ui.js';

const STORE = 'copilot.';
const MAX_RESULT = 12000;              // characters of a tool result kept in the conversation
const MAX_CONVO = 350000;              // characters of conversation sent; older tool results are shortened first
const BLOCKED = new Set(['ui.click', 'ui.set']);            // they press any button, Save included, past the danger ask
const ASK_ANYWAY = new Set(['edit.clear_history']);          // not marked danger, but it takes the undo away
// a command's group -> the bottom-panel tab that shows it
const TAB_OF = { mod: 'mods', macro: 'mods', pattern: 'pattern', chord: 'pattern', bus: 'mixer', route: 'mixer', send: 'mixer',
  console: 'mixer', render: 'render', instruments: 'instruments', library: 'instruments', browser: 'browser', sfx: 'browser',
  editor: 'editor', notes: 'editor', clip: 'editor', lane: 'editor' };
const READS = /\.(list|get|state|values|history|names|queue|jobs|where|lanes|layers\.list|catalog)$/;
const CONTEXT_PARTS = ['project', 'parts', 'markers', 'chords', 'patterns', 'buses', 'mods', 'macros', 'render', 'history', 'layout', 'studio', 'qa'];

const TOOLS = [
  { name: 'mixer_context', description: 'The project open in the mixer as it is now: project (name, tempo, key, length, unsaved edits), parts (every part with its level, pan, mute, bus, preset), markers (the form: sections and cue points), chords, patterns, buses and routing, mods and macros (modulation), render (the render window and queue), history (the undo steps), layout (open panels), studio (the designers and what they edit) and qa (the latest quality report: the gate\'s failing and warning rows with their root causes). Ask for the parts you need; all of them by default.',
    parameters: { type: 'object', properties: { include: { type: 'array', items: { type: 'string', enum: CONTEXT_PARTS }, description: 'which parts of the context; leave out for all' } } } },
  { name: 'list_commands', description: 'The mixer\'s commands with their arguments (name, title, args {type, desc, required, enum, default}, danger). Give a group (track, notes, chord, pattern, marker, bus, route, send, mod, macro, automation, lane, clip, editor, timeline, instruments, library, browser, sfx, render, project, studio, panel, layout, transport, loop, edit, console, monitor, spatial, mix) or leave out for the list of groups.',
    parameters: { type: 'object', properties: { group: { type: 'string', description: 'a command group' } } } },
  { name: 'run_command', description: 'Run one mixer command, exactly as its button would. Returns its result or its error. Every edit is an undo step. A danger command may be refused by the person: then do not try another way to do the same thing.',
    parameters: { type: 'object', properties: { name: { type: 'string', description: 'the command, e.g. track.set' }, args: { type: 'object', description: 'its arguments as list_commands gives them' } }, required: ['name'] } },
  { name: 'read_rules', description: 'Read the skill\'s rules: with no file, the files and their headings; with file (AGENTS.md, SKILL.md, CHECKLIST.md, or a .md under references/, knowledgebase/ or docs/), its text, or one section by heading, or the lines matching search. Long text comes in parts: pass offset for the next one.',
    parameters: { type: 'object', properties: { file: { type: 'string' }, heading: { type: 'string' }, search: { type: 'string' }, offset: { type: 'number' } } } },
  { name: 'wait', description: 'Wait some seconds (at most 60), for a render or a background job, then look again.',
    parameters: { type: 'object', properties: { seconds: { type: 'number' } }, required: ['seconds'] } },
];

const esc = (s) => String(s == null ? '' : s);
const clip = (s, n = MAX_RESULT) => (s.length > n ? `${s.slice(0, n)}\n[... ${s.length - n} more characters cut; ask for less]` : s);
const json = (v) => { try { return JSON.stringify(v === undefined ? null : v); } catch { return String(v); } };
const sleep = (ms, signal) => new Promise((res, rej) => {
  const t = setTimeout(res, ms);
  if (signal) signal.addEventListener('abort', () => { clearTimeout(t); rej(new DOMException('stopped', 'AbortError')); }, { once: true });
});

export function createCopilot({ studio } = {}) {
  let open = localStorage.getItem(`${STORE}open`) === '1';
  let pid = null, messages = [], busy = null, allowAll = false, settings = null;
  const askDanger = () => localStorage.getItem(`${STORE}ask`) !== '0';
  const maxSteps = () => Math.max(1, Math.min(200, Number(localStorage.getItem(`${STORE}steps`)) || 40));

  // ------------------------------------------------------------------------------------------------ the panel
  const log = h('div', { class: 'cp-log', 'aria-live': 'polite' });
  const input = h('textarea', { id: 'copilot-input', rows: 3, placeholder: 'Ask the co-pilot: "duck the strings under the vocal in the chorus"' });
  const sendBtn = h('button', { id: 'copilot-send', class: 'primary', title: 'Send (Enter; Shift+Enter for a new line)' }, 'Send');
  const stopBtn = h('button', { id: 'copilot-stop', hidden: true, title: 'Stop after the step running now' }, 'Stop');
  const who = h('span', { class: 'cp-who sub' });
  const setBtn = h('button', { id: 'copilot-settings-btn', title: 'Model, key and how the co-pilot asks' }, 'Settings');
  const newBtn = h('button', { id: 'copilot-new', title: 'Start a new chat (the edits stay; undo them from the history)' }, 'New chat');
  const closeBtn = h('button', { class: 'cp-x', title: 'Close (Alt+I)' }, '×');
  const form = h('div', { class: 'cp-settings', hidden: true });
  const el = h('aside', { id: 'copilot', hidden: true, 'aria-label': 'AI co-pilot' },
    h('header', { class: 'cp-head' }, h('b', {}, 'Co-pilot'), who, h('span', { class: 'grow' }), newBtn, setBtn, closeBtn),
    form, log,
    h('div', { class: 'cp-input' }, input, h('div', { class: 'cp-actions' }, h('span', { class: 'grow' }), stopBtn, sendBtn)));
  document.body.append(el);

  const toggleBtn = h('button', { id: 'copilotbtn', title: 'AI co-pilot: ask it to mix, arrange, compose or design (Alt+I)' }, 'Co-pilot');
  const undoBtn = document.getElementById('undo');
  if (undoBtn && undoBtn.parentNode) undoBtn.parentNode.insertBefore(toggleBtn, undoBtn);

  function show(on) {
    open = on; el.hidden = !on; document.body.classList.toggle('copilot-open', on); toggleBtn.classList.toggle('on', on);
    localStorage.setItem(`${STORE}open`, on ? '1' : '0');
    window.dispatchEvent(new Event('resize'));          // the canvases take the new width
    if (on) { refreshSettings(); syncProject(); setTimeout(() => input.focus(), 0); }
  }
  toggleBtn.addEventListener('click', () => show(!open));
  closeBtn.addEventListener('click', () => show(false));
  window.addEventListener('keydown', (e) => {
    if (e.altKey && !e.ctrlKey && !e.metaKey && e.code === 'KeyI') { e.preventDefault(); e.stopPropagation(); show(!open); }
  }, true);
  input.addEventListener('keydown', (e) => {
    e.stopPropagation();                                  // the mixer's own keys (Space, Delete...) stay out of the box
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); submit(); }
  });
  sendBtn.addEventListener('click', submit);
  stopBtn.addEventListener('click', () => { if (busy) busy.abort(); });
  newBtn.addEventListener('click', () => { if (busy) return; messages = []; allowAll = false; persist(); draw(); });
  setBtn.addEventListener('click', () => { form.hidden = !form.hidden; if (!form.hidden) drawSettings(); });

  // ------------------------------------------------------------------------------------------------ the chat, per project
  const projectState = () => (control.state('project').project || null);
  function syncProject() {
    const p = projectState(), id = p ? p.id : null;
    if (id === pid) return;
    if (busy) busy.abort();
    pid = id; allowAll = false;
    try { messages = JSON.parse(localStorage.getItem(`${STORE}chat.${pid || '-'}`) || '[]'); } catch { messages = []; }
    if (!Array.isArray(messages)) messages = [];
    draw();
  }
  function persist() {
    const key = `${STORE}chat.${pid || '-'}`;
    let keep = messages;
    for (let i = 0; i < 6; i++) {
      try { localStorage.setItem(key, JSON.stringify(keep)); return; } catch { keep = keep.slice(Math.ceil(keep.length / 3)); while (keep.length && keep[0].role !== 'user') keep = keep.slice(1); }
    }
  }
  setInterval(() => { if (open && !busy) syncProject(); }, 1000);

  // ------------------------------------------------------------------------------------------------ drawing
  function bubble(m) {
    if (m.role === 'user') return h('div', { class: 'cp-msg cp-user' }, esc(m.content));
    if (m.role === 'assistant') {
      const parts = [];
      if (m.content) parts.push(h('div', { class: 'cp-msg cp-bot' }, esc(m.content)));
      for (const c of m.tool_calls || []) {
        const res = messages.find((x) => x.role === 'tool' && x.tool_call_id === c.id);
        const label = c.name === 'run_command' ? `${(c.args || {}).name || '?'} ${json((c.args || {}).args || {})}` : `${c.name} ${json(c.args || {})}`;
        const mark = !res ? '…' : res.is_error ? '✗' : '✓';
        parts.push(h('details', { class: `cp-step${res && res.is_error ? ' bad' : ''}` },
          h('summary', {}, h('span', { class: 'cp-mark' }, mark), ' ', label.length > 140 ? `${label.slice(0, 137)}…` : label),
          h('pre', {}, res ? clip(esc(res.content), 4000) : 'running…')));
      }
      return parts;
    }
    if (m.role === 'note') return h('div', { class: `cp-note${m.bad ? ' bad' : ''}` }, esc(m.content), ...(m.undo ? [' ', undoButton(m)] : []));
    return [];
  }
  function undoButton(m) {
    return h('button', { class: 'cp-undo', title: 'Step back over every edit of this reply (the undo history keeps them for Redo)', onclick: () => undoReply(m) },
      `Undo this reply (${m.undo.steps} step${m.undo.steps > 1 ? 's' : ''})`);
  }
  function draw() {
    log.replaceChildren();
    if (!messages.length) {
      log.append(h('div', { class: 'cp-empty sub' },
        settings && !settings.ready ? 'Choose a model in Settings to start. ' : '',
        'Ask for a change to the mix, the arrangement, the notes or a design. Every edit lands in the undo history.'));
    }
    for (const m of messages) { const b = bubble(m); log.append(...(Array.isArray(b) ? b : [b])); }
    if (busy) log.append(h('div', { class: 'cp-note cp-working' }, busy.status || 'Working…'));
    log.scrollTop = log.scrollHeight;
    sendBtn.disabled = !!busy; stopBtn.hidden = !busy; input.disabled = !!busy;
  }
  function status(text) { if (busy) { busy.status = text; draw(); } }

  // ------------------------------------------------------------------------------------------------ settings
  async function refreshSettings() {
    try { settings = await api.copilot.settings(); } catch (e) { settings = null; who.textContent = `settings unreadable: ${e.message}`; return; }
    const p = settings.providers.find((x) => x.id === settings.provider);
    who.textContent = settings.model ? `${p ? p.label : settings.provider} · ${settings.model}` : 'no model chosen';
    if (!settings.ready && open && !messages.length) form.hidden = false;
    if (!form.hidden) drawSettings();
    if (!messages.length) draw();
  }
  function drawSettings() {
    if (!settings) { form.replaceChildren(h('p', { class: 'sub' }, 'The settings could not be read.')); return; }
    const S = settings;
    const prov = h('select', { id: 'copilot-provider' }, ...S.providers.map((p) => h('option', { value: p.id }, p.label)));
    prov.value = S.provider;
    const base = h('input', { id: 'copilot-base', type: 'url', value: S.base_url || '', placeholder: 'base address' });
    const models = h('datalist', { id: 'copilot-models' });
    const model = h('input', { id: 'copilot-model', value: S.model || '', list: 'copilot-models', placeholder: 'model name (List shows what the service offers)', autocomplete: 'off', spellcheck: 'false' });
    const listBtn = h('button', { title: 'Ask the service which models it has' }, 'List');
    const key = h('input', { id: 'copilot-key', type: 'password', autocomplete: 'off', placeholder: '' });
    const clearKey = h('button', { title: 'Forget the saved key for this service' }, 'Forget key');
    const mode = h('select', { id: 'copilot-toolmode' }, h('option', { value: 'native' }, 'Tool calls (the service\'s own)'), h('option', { value: 'text' }, 'Tool calls in text (for models without them)'));
    mode.value = S.tool_mode;
    const steps = h('input', { id: 'copilot-steps', type: 'number', min: 1, max: 200, value: maxSteps() });
    const ask = h('input', { id: 'copilot-ask', type: 'checkbox' }); ask.checked = askDanger();
    const save = h('button', { class: 'primary', id: 'copilot-save' }, 'Save settings');
    const note = h('p', { class: 'sub cp-keynote' });
    const keyNote = () => {
      const p = S.providers.find((x) => x.id === prov.value);
      key.placeholder = p && p.key ? `set (${p.key}); type to replace` : p && !p.needs_key ? 'not needed (optional)' : 'paste the API key';
      clearKey.disabled = !(p && p.key === 'saved');
      if (prov.value !== S.provider) base.value = p ? p.base_url : '';
    };
    prov.addEventListener('change', keyNote); keyNote();
    note.textContent = `Keys are kept on this computer in ${S.config} (readable by you only), never in the project or the page. An environment variable such as ANTHROPIC_API_KEY or OPENAI_API_KEY works too.`;
    listBtn.addEventListener('click', async () => {
      listBtn.disabled = true;
      try {
        const r = await api.copilot.models({ provider: prov.value, base_url: base.value.trim() || undefined });
        models.replaceChildren(...r.models.map((m) => h('option', { value: m })));
        toast(r.models.length ? `${r.models.length} models: pick one in the Model box` : 'The service listed no models');
      } catch (e) { toast(e.message, true); }
      listBtn.disabled = false;
    });
    clearKey.addEventListener('click', async () => {
      try { settings = await api.copilot.saveSettings({ provider: prov.value, clear_key: true }); drawSettings(); refreshSettings(); } catch (e) { toast(e.message, true); }
    });
    save.addEventListener('click', async () => {
      save.disabled = true;
      try {
        const body = { provider: prov.value, base_url: base.value.trim(), model: model.value.trim(), tool_mode: mode.value };
        if (key.value.trim()) body.api_key = key.value.trim();
        settings = await api.copilot.saveSettings(body);
        key.value = '';
        localStorage.setItem(`${STORE}steps`, String(Math.max(1, Math.min(200, Number(steps.value) || 40))));
        localStorage.setItem(`${STORE}ask`, ask.checked ? '1' : '0');
        toast('Co-pilot settings saved'); form.hidden = true; refreshSettings();
      } catch (e) { toast(e.message, true); }
      save.disabled = false;
    });
    const row = (label, ...kids) => h('label', { class: 'cp-row' }, h('span', {}, label), ...kids);
    form.replaceChildren(
      row('Service', prov), row('Address', base), row('Model', model, listBtn, models), row('API key', key, clearKey), row('Tools', mode),
      row('Most steps per reply', steps),
      h('label', { class: 'cp-check' }, ask, ' Ask me before it saves, renders, places a new part or saves a design'),
      note, h('div', { class: 'cp-actions' }, h('span', { class: 'grow' }), save));
  }

  // ------------------------------------------------------------------------------------------------ the tools
  async function context(include) {
    const want = new Set(Array.isArray(include) && include.length ? include : CONTEXT_PARTS);
    const out = {}, tryRun = async (name, args) => { if (!control.has(name)) return undefined; try { return await control.run(name, args || {}); } catch (e) { return { error: e.message }; } };
    const s = control.state(['project', 'transport', 'selection', 'layout', 'patterns']);
    if (want.has('project')) Object.assign(out, { project: s.project, transport: s.transport, selection: s.selection });
    if (!s.project) { out.note = 'No project is open: project.list and project.open open one.'; return out; }
    if (want.has('parts')) out.parts = await tryRun('track.list');
    if (want.has('markers')) out.markers = await tryRun('marker.list');
    if (want.has('chords')) out.chords = await tryRun('chord.list');
    if (want.has('patterns')) out.patterns = await tryRun('pattern.list');
    if (want.has('buses')) out.buses = await tryRun('bus.list');
    if (want.has('mods')) out.mods = await tryRun('mod.list');
    if (want.has('macros')) out.macros = await tryRun('macro.list');
    if (want.has('render')) out.render = { window: await tryRun('render.state'), queue: await tryRun('render.queue') };
    if (want.has('history')) { const hist = await tryRun('edit.history'); out.history = hist && hist.undo ? { undo: hist.undo.slice(0, 20), redo_steps: (hist.redo || []).length, unsaved: hist.unsaved } : hist; }
    if (want.has('layout')) out.layout = s.layout;
    if (want.has('studio')) out.studio = await tryRun('studio.state');
    if (want.has('qa')) {
      try { out.qa = await api.gate(s.project.id); } catch (e) { out.qa = { error: e.message, note: 'no quality report yet: it comes with a render (project.render or render.add)' }; }
    }
    return out;
  }

  function groups() {
    const by = {};
    for (const c of control.list()) if (!BLOCKED.has(c.name) && c.group !== 'copilot') (by[c.group] = by[c.group] || []).push(c.name.split('.').slice(1).join('.'));
    return by;
  }

  async function showFor(name) {
    if (READS.test(name)) return;
    const g = name.split('.')[0], tab = TAB_OF[g];
    try {
      const sOpen = studio && studio() && studio().isOpen();
      if (tab && !sOpen && control.has('panel.open')) await control.run('panel.open', { panel: tab });
    } catch { /* showing the tab is a courtesy */ }
  }

  async function confirmDanger(name, args) {
    if (!askDanger() || allowAll) return true;
    const cmd = control.list().find((c) => c.name === name);
    const r = await choose('The co-pilot asks', h('div', {},
      h('p', {}, `It wants to run "${cmd ? cmd.title : name}" (${name}).`),
      h('pre', { class: 'cp-args' }, clip(JSON.stringify(args || {}, null, 2), 1500)),
      h('p', { class: 'sub' }, 'This writes files or starts a job, so it asks first.')), [
      { label: 'Skip', value: 'no' }, { label: 'Allow all in this chat', value: 'all' }, { label: 'Allow', value: 'yes', primary: true }]);
    if (r === 'all') allowAll = true;
    return r === 'yes' || r === 'all';
  }

  async function runTool(call, signal) {
    const a = call.args || {};
    switch (call.name) {
      case 'mixer_context': return context(a.include);
      case 'list_commands': {
        if (!a.group) return { groups: groups(), note: 'list_commands {group} gives each command\'s arguments' };
        const cmds = control.list(a.group).filter((c) => !BLOCKED.has(c.name));
        if (!cmds.length) throw new Error(`no command group "${a.group}" (groups: ${Object.keys(groups()).join(', ')})`);
        return cmds.map(({ name, title, args, danger }) => (danger ? { name, title, args, danger } : { name, title, args }));
      }
      case 'run_command': {
        const name = String(a.name || '');
        let args = a.args;
        if (typeof args === 'string') { try { args = JSON.parse(args); } catch { throw new Error('args must be an object'); } }
        if (BLOCKED.has(name) || name.startsWith('copilot.')) throw new Error(`${name} is not open to the co-pilot: use the command that does the job (list_commands)`);
        if (!control.has(name)) throw new Error(`no command "${name}": list_commands shows them`);
        const cmd = control.list().find((c) => c.name === name);
        if ((cmd.danger || ASK_ANYWAY.has(name)) && !(await confirmDanger(name, args))) {
          return { refused: true, note: 'The person said no to this step. Do not do it another way; say what you would have done and carry on with the rest.' };
        }
        await showFor(name);
        if (signal.aborted) throw new DOMException('stopped', 'AbortError');
        return control.run(name, args || {});
      }
      case 'read_rules': {
        const q = new URLSearchParams();
        for (const k of ['file', 'heading', 'search', 'offset']) if (a[k] != null && a[k] !== '') q.set(k, String(a[k]));
        return api.copilot.rules(q.toString());
      }
      case 'wait': {
        const s = Math.max(0, Math.min(60, Number(a.seconds) || 0));
        status(`Waiting ${s} s…`);
        await sleep(s * 1000, signal);
        return { waited_s: s };
      }
      default: throw new Error(`no tool "${call.name}"`);
    }
  }

  // ------------------------------------------------------------------------------------------------ the loop
  // the conversation sent: the newest whole, older tool results shortened, then the oldest turns dropped
  function outgoing() {
    let msgs = messages.filter((m) => m.role !== 'note').map((m) => {
      const c = Object.assign({}, m); delete c.at; return c;
    });
    let size = json(msgs).length;
    for (let i = 0; i < msgs.length && size > MAX_CONVO; i++) {
      const m = msgs[i];
      if (m.role === 'tool' && m.content.length > 400) { size -= m.content.length - 200; msgs[i] = Object.assign({}, m, { content: `${m.content.slice(0, 200)} [older result shortened]` }); }
    }
    while (size > MAX_CONVO && msgs.length > 2) {
      let cut = msgs.findIndex((m, i) => i > 0 && m.role === 'user');
      if (cut < 0) break;
      msgs = msgs.slice(cut); size = json(msgs).length;
    }
    return msgs;
  }

  async function post(path, body, signal) {
    const res = await fetch(api.url(path), { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body), signal });
    let data = null;
    try { data = await res.json(); } catch { /* */ }
    if (!res.ok) throw new Error((data && data.error) || `${res.status} ${res.statusText}`);
    return data;
  }

  function pageNote() {
    const p = projectState();
    const sv = studio && studio() ? studio().views().join(', ') : '';
    return [
      `The page: ${p ? `project "${p.name}" (id ${p.id}) is open` : 'no project is open'}.`,
      sv ? `Its designers (studio.open {view}): ${sv}.` : '',
      'Bottom-panel tabs (panel.open {panel}): browser, instruments, editor, mixer, fx, pattern, mods, render, spectrum, picture, spotting.',
    ].filter(Boolean).join('\n');
  }

  const undoCount = () => { const p = projectState(); return p ? p.can_undo : 0; };

  async function ask(text) {
    if (busy) throw new Error('the co-pilot is still working on the last request');
    syncProject();
    text = String(text || '').trim();
    if (!text) return null;
    const ctl = new AbortController();
    busy = ctl; busy.status = 'Thinking…';
    const startProject = pid, before = undoCount();
    messages.push({ role: 'user', content: text, at: Date.now() });
    persist(); draw();
    let answer = null, steps = 0;
    try {
      for (;;) {
        if (steps >= maxSteps()) { messages.push({ role: 'note', content: `Stopped after ${steps} steps (the limit in Settings). Say "go on" to continue.` }); break; }
        steps++;
        status('Thinking…');
        const turn = await post(api.copilot.chatPath, { messages: outgoing(), tools: TOOLS, system: pageNote() }, ctl.signal);
        const m = Object.assign({ role: 'assistant' }, turn.message, { at: Date.now() });
        messages.push(m); persist(); draw();
        if (!m.tool_calls || !m.tool_calls.length) { answer = m.content || ''; break; }
        for (const c of m.tool_calls) {
          if (ctl.signal.aborted) throw new DOMException('stopped', 'AbortError');
          status(c.name === 'run_command' ? `Running ${(c.args || {}).name || ''}…` : `${c.name.replace('_', ' ')}…`);
          let content, isErr = false;
          try { content = json(await runTool(c, ctl.signal)); } catch (e) {
            if (e && e.name === 'AbortError') throw e;
            content = String((e && e.message) || e); isErr = true;
          }
          messages.push({ role: 'tool', tool_call_id: c.id, name: c.name, content: clip(content), is_error: isErr || undefined });
          persist(); draw();
        }
        if (pid !== startProject) { messages.push({ role: 'note', content: 'Another project was opened, so the co-pilot stopped.' }); break; }
      }
    } catch (e) {
      // a tool call left without its result would break the next request: close every one
      const last = [...messages].reverse().find((x) => x.role === 'assistant');
      for (const c of (last && last.tool_calls) || []) {
        if (!messages.some((x) => x.role === 'tool' && x.tool_call_id === c.id)) messages.push({ role: 'tool', tool_call_id: c.id, name: c.name, content: 'not run: stopped', is_error: true });
      }
      messages.push({ role: 'note', bad: e.name !== 'AbortError', content: e.name === 'AbortError' ? 'Stopped.' : `The co-pilot stopped: ${e.message}` });
    } finally {
      const after = undoCount(), n = pid === startProject ? Math.max(0, after - before) : 0;
      if (n) messages.push({ role: 'note', content: `${n} edit${n > 1 ? 's' : ''} in the undo history.`, undo: { steps: n, at: after } });
      busy = null; persist(); draw();
    }
    return answer;
  }

  async function undoReply(m) {
    if (busy) return;
    const now = undoCount();
    if (now !== m.undo.at) {
      const r = await choose('Undo this reply', `Other edits were made since this reply (the history moved from ${m.undo.at} to ${now} steps). Undo the last ${m.undo.steps} steps anyway?`, [
        { label: 'Keep', value: false }, { label: `Undo ${m.undo.steps} steps`, value: true, danger: true }]);
      if (!r) return;
    }
    try { await control.run('edit.jump', { steps: -m.undo.steps }); m.content = `Undid ${m.undo.steps} step${m.undo.steps > 1 ? 's' : ''} (Redo brings them back).`; delete m.undo; persist(); draw(); } catch (e) { toast(e.message, true); }
  }

  function submit() {
    const t = input.value.trim();
    if (!t || busy) return;
    input.value = '';
    ask(t).catch((e) => toast(e.message, true));
  }

  // ------------------------------------------------------------------------------------------------ commands
  control.command('copilot.toggle', { title: 'Open or close the AI co-pilot panel', group: 'copilot', keys: 'Alt+I', args: { open: { type: 'boolean', desc: 'leave out to toggle' } },
    run: ({ open: on }) => { show(on == null ? !open : !!on); return { open }; } });
  control.command('copilot.ask', { title: 'Ask the co-pilot something; returns its answer when it is done', group: 'copilot', args: { text: { type: 'string', required: true } },
    run: async ({ text }) => { if (!open) show(true); return { answer: await ask(text) }; } });
  control.command('copilot.stop', { title: 'Stop the co-pilot after the step running now', group: 'copilot', run: () => { if (busy) busy.abort(); return { stopped: true }; } });
  control.command('copilot.state', { title: 'The co-pilot: open, working, the model, the chat', group: 'copilot', run: () => ({
    open, working: !!busy, model: settings ? { provider: settings.provider, model: settings.model, ready: settings.ready } : null,
    messages: messages.map((m) => ({ role: m.role, content: m.content, tool_calls: m.tool_calls, is_error: m.is_error })),
  }) });
  control.command('copilot.clear', { title: 'Start a new co-pilot chat (the edits stay)', group: 'copilot', run: () => { if (busy) busy.abort(); messages = []; persist(); draw(); return { messages: 0 }; } });

  if (open) show(true);
  else refreshSettings();
  return { show, ask, isOpen: () => open };
}
