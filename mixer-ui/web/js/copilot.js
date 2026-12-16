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
//                and the references), plan (the project's direction/plan.json: show it, propose one, ask after the
//                sketch), wait
//   the plan     a new piece is planned with the person first (references/workflow/intake.md): the co-pilot proposes
//                a plan in everyday words, the page shows it with Approve / Change / Skip, and only the person's press
//                writes the approval (POST /api/project/<p>/plan, plan_gate.py). While the project has no plan, or
//                its plan is a draft or changed after approval, commands that write notes, place parts or render are
//                refused (the server's plan_gate.hold, the same check pipeline.py's plan gate makes before a render),
//                and every save of the plan rewrites direction/plan_sheet.md, the page the person reads
//   on screen    a command opens the tab or designer it belongs to before it runs, so the person sees the change
//   the project  project_files reads the whole project for the agent (mixer-ui/api/agentctx.py): the plan sheet the
//                person approved, the direction documents, the research notes, the presets, STATUS.md and the latest
//                quality report (reports/ci_report.json); read-only
//   the steps    the agent can post its own checklist (the steps tool), drawn live at the top of its reply; each
//                command shows as a line with its reason ("why") and its result
//   autonomy     the dial in the panel's header: Suggest (reads only, nothing changes), Review (every change is
//                staged as a change set the person reads, ticks and applies or discards), Ask (changes run, a danger
//                command asks first) and Auto (no asks). The commands go through agentbridge.js, the adapter that
//                will switch to the phase-1 JSON command layer once it is merged
//   safety       every edit is an undo step ("Undo this reply" steps back over all of a reply's edits; an applied
//                change set gets its own undo); ui.click / ui.set reach any control on the page, so they run only in
//                Review (staged, seen before they run) and Auto (the person chose no asks)
//
// The chat is kept per project in localStorage (no keys in it). Alt+I or the Co-pilot button opens the panel.
import { api } from './api.js';
import * as control from './control.js';
import * as bridge from './agentbridge.js';
import { h } from './strip.js';
import { choose, toast } from './ui.js';

const STORE = 'copilot.';
const MAX_RESULT = 12000;              // characters of a tool result kept in the conversation
const MAX_CONVO = 350000;              // characters of conversation sent; older tool results are shortened first
const MODES = { suggest: 'Suggest', review: 'Review', ask: 'Ask', auto: 'Auto' };   // the autonomy dial
const MODE_HINT = {
  suggest: 'Suggest: it reads the project and says what it would do; nothing changes',
  review: 'Review: every change is staged; you read, tick and apply it (it can then reach any control on the page)',
  ask: 'Ask: changes run at once; saving, rendering and placing new parts ask first',
  auto: 'Auto: changes run at once with no asks, page controls included',
};
const ASK_ANYWAY = new Set(['edit.clear_history']);          // not marked danger, but it takes the undo away
// a command's group -> the bottom-panel tab that shows it
const TAB_OF = { mod: 'mods', macro: 'mods', pattern: 'pattern', chord: 'pattern', bus: 'mixer', route: 'mixer', send: 'mixer',
  console: 'mixer', render: 'render', instruments: 'instruments', library: 'instruments', browser: 'browser', sfx: 'browser',
  editor: 'editor', notes: 'editor', clip: 'editor', lane: 'editor' };
// commands that write notes, place a new part or render: held while the project's plan waits for the person's yes
const NEEDS_PLAN = /^(notes\.(set|transform)|pattern\.(add|set)|chord\.(set|replace)|browser\.place|project\.render|render\.add)$/;
const READS = bridge.READS;
const CONTEXT_PARTS = ['project', 'parts', 'markers', 'chords', 'patterns', 'buses', 'mods', 'macros', 'render', 'history', 'layout', 'studio', 'qa', 'files'];
const FILE_PARTS = ['plan', 'direction', 'research', 'presets', 'status', 'gate'];

const TOOLS = [
  { name: 'mixer_context', description: 'The project open in the mixer as it is now: project (name, tempo, key, length, unsaved edits), parts (every part with its level, pan, mute, bus, preset), markers (the form: sections and cue points), chords, patterns, buses and routing, mods and macros (modulation), render (the render window and queue), history (the undo steps), layout (open panels), studio (the designers and what they edit), qa (the latest quality report: the gate\'s failing and warning rows with their root causes) and files (the project\'s plan sheet, direction documents, research notes, presets and STATUS.md, short; project_files reads them whole). Ask for the parts you need; all of them by default.',
    parameters: { type: 'object', properties: { include: { type: 'array', items: { type: 'string', enum: CONTEXT_PARTS }, description: 'which parts of the context; leave out for all' } } } },
  { name: 'list_commands', description: 'The mixer\'s commands with their arguments (name, title, args {type, desc, required, enum, default}, danger). Give a group (track, notes, chord, pattern, marker, bus, route, send, mod, macro, automation, lane, clip, editor, timeline, instruments, library, browser, sfx, render, project, studio, panel, layout, transport, loop, edit, console, monitor, spatial, mix) or leave out for the list of groups (and the commands still pending, reached through ui.elements + ui.click / ui.set).',
    parameters: { type: 'object', properties: { group: { type: 'string', description: 'a command group' } } } },
  { name: 'run_command', description: 'Run one mixer command, exactly as its button would. Returns its result or its error. Every edit is an undo step. In Review mode a change is staged, not run: the result says staged, and the person applies the set after your answer. ui.click and ui.set reach any control on the page (ui.elements lists them). A refused step stays refused: do not try another way to do the same thing.',
    parameters: { type: 'object', properties: { name: { type: 'string', description: 'the command, e.g. track.set' }, args: { type: 'object', description: 'its arguments as list_commands gives them' },
      why: { type: 'string', description: 'one short line the person reads: why this step, tied to their request or the plan' } }, required: ['name'] } },
  { name: 'project_files', description: 'The project\'s own files, read-only: with no arguments an overview (plan: the plan sheet the person approved; direction: the direction documents; research: the research notes with their headings; presets: the preset files by kind; status: STATUS.md; gate: the latest quality report\'s failing and warning rows). part gives one section; file gives one .md or .json file whole (pass offset for the next part of a long one).',
    parameters: { type: 'object', properties: { part: { type: 'string', enum: FILE_PARTS }, file: { type: 'string', description: 'a path inside the project, e.g. reports/research_brief.md' }, offset: { type: 'number' } } } },
  { name: 'steps', description: 'Show the person your plan for this request as a short checklist, and update it as you go (send the whole list each time). Use it for any request of three steps or more.',
    parameters: { type: 'object', properties: { items: { type: 'array', items: { type: 'object', properties: { text: { type: 'string' }, status: { type: 'string', enum: ['todo', 'doing', 'done', 'skipped'] } }, required: ['text'] } } }, required: ['items'] } },
  { name: 'read_rules', description: 'Read the skill\'s rules: with no file, the files and their headings; with file (AGENTS.md, SKILL.md, CHECKLIST.md, or a .md under references/, knowledgebase/ or docs/), its text, or one section by heading, or the lines matching search. Long text comes in parts: pass offset for the next one.',
    parameters: { type: 'object', properties: { file: { type: 'string' }, heading: { type: 'string' }, search: { type: 'string' }, offset: { type: 'number' } } } },
  { name: 'plan', description: 'The project\'s plan (direction/plan.json, references/workflow/intake.md): what the piece will do, in everyday words, agreed with the person before any note is written. action show: the plan, its status (missing, draft, changed, approved, skipped), its problems and the text the person reads. action propose: write the plan from your questions and their answers, then the page shows it to the person with Approve, Change and Skip buttons and returns their answer; theory words they did not use come back as warnings to rewrite. action sketch: after you rendered the tune, bass and chords alone, ask the person whether it is the tune; returns go or change. You never approve a plan yourself.',
    parameters: { type: 'object', properties: {
      action: { type: 'string', enum: ['show', 'propose', 'sketch'] },
      request: { type: 'string', description: 'propose: the person\'s own words, as they wrote them' },
      questions: { type: 'array', description: 'propose: [{q, answer, from: "user" | "assumed"}]; assumed marks your guesses', items: { type: 'object' } },
      references: { type: 'array', description: 'propose: [{track, borrow, not_copy}] for a song they named', items: { type: 'object' } },
      directions_offered: { type: 'array', description: 'propose: [{name, in_plain_words}] when you offered choices', items: { type: 'object' } },
      plan: { type: 'object', description: 'propose: {in_one_sentence, where_it_plays, length_s, feel_start, feel_end, what_happens: [{at, what}], tune_carried_by, sound_like, avoid, singing: none | vowels | lyrics for a real singer, experiment: safe | balanced | bold, output_license: the person\'s pick of under what terms the finished audio goes out (all_rights_reserved | cc_by_4 | cc_by_sa_4 | cc_by_nc_4 | cc_by_nc_sa_4 | cc_by_nd_4 | cc_by_nc_nd_4 | cc0_1)}, every sentence in everyday words' },
    }, required: ['action'] } },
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
  const mode = () => { const m = localStorage.getItem(`${STORE}mode`); return MODES[m] ? m : (askDanger() ? 'ask' : 'auto'); };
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
  const dial = h('select', { id: 'copilot-mode', class: 'cp-mode', title: MODE_HINT[mode()], 'aria-label': 'How much the agent may do on its own' },
    ...Object.entries(MODES).map(([v, label]) => h('option', { value: v }, label)));
  dial.value = mode();
  dial.addEventListener('change', () => setMode(dial.value));
  function setMode(m) {
    if (!MODES[m]) throw new Error(`mode must be one of ${Object.keys(MODES).join(', ')}`);
    localStorage.setItem(`${STORE}mode`, m); dial.value = m; dial.title = MODE_HINT[m];
    return m;
  }
  const form = h('div', { class: 'cp-settings', hidden: true });
  const el = h('aside', { id: 'copilot', hidden: true, 'aria-label': 'AI co-pilot' },
    h('header', { class: 'cp-head' }, h('b', {}, 'Co-pilot'), who, h('span', { class: 'grow' }), dial, newBtn, setBtn, closeBtn),
    form, log,
    h('div', { class: 'cp-input' }, input, h('div', { class: 'cp-actions' }, h('span', { class: 'grow' }), stopBtn, sendBtn)));
  document.body.append(el);

  const toggleBtn = h('button', { id: 'copilotbtn', title: 'AI co-pilot: ask it to mix, arrange, compose or design (Alt+I)' }, 'Co-pilot');
  const undoBtn = document.getElementById('undo');
  if (undoBtn && undoBtn.parentNode) undoBtn.parentNode.insertBefore(toggleBtn, undoBtn);

  function show(on) {
    open = on; el.hidden = !on; document.body.classList.toggle('copilot-open', on); toggleBtn.classList.toggle('on', on);
    localStorage.setItem(`${STORE}open`, on ? '1' : '0');
    document.querySelectorAll('.copilot-toggle').forEach((b) => b.classList.toggle('on', on));
    window.dispatchEvent(new Event('resize'));          // the canvases take the new width
    if (on) { refreshSettings(); syncProject(); setTimeout(() => input.focus(), 0); }
  }
  toggleBtn.addEventListener('click', () => show(!open));
  // the designer pages cover the mixer's header (and its Co-pilot button): their own Co-pilot button sends this
  window.addEventListener('copilot-toggle', () => show(!open));
  // keys typed in the settings (a model name, a key) are not the mixer's or a designer's shortcuts (Space, Delete, Esc)
  form.addEventListener('keydown', (e) => e.stopPropagation());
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
  setBtn.addEventListener('click', async () => {
    form.hidden = !form.hidden;
    if (form.hidden) return;
    if (!settings) await refreshSettings();               // a first read that failed (server busy, page opened offline) is tried again
    drawSettings(); form.scrollIntoView({ block: 'nearest' });
  });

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
        if (c.name === 'steps') { parts.push(checklist((c.args || {}).items)); continue; }
        const res = messages.find((x) => x.role === 'tool' && x.tool_call_id === c.id);
        const label = c.name === 'run_command' ? `${(c.args || {}).name || '?'} ${json((c.args || {}).args || {})}` : `${c.name} ${json(c.args || {})}`;
        const staged = res && !res.is_error && /^\{"staged":true/.test(res.content || '');
        const mark = !res ? '…' : res.is_error ? '✗' : staged ? '◌' : '✓';
        const why = c.name === 'run_command' && (c.args || {}).why;
        parts.push(h('details', { class: `cp-step${res && res.is_error ? ' bad' : ''}${staged ? ' staged' : ''}` },
          h('summary', {}, h('span', { class: 'cp-mark' }, mark), ' ', label.length > 140 ? `${label.slice(0, 137)}…` : label),
          why ? h('div', { class: 'cp-why' }, esc(why)) : '',
          h('pre', {}, res ? clip(esc(res.content), 4000) : 'running…')));
      }
      return parts;
    }
    if (m.role === 'changes') return changeCard(m);
    if (m.role === 'note') return h('div', { class: `cp-note${m.bad ? ' bad' : ''}` }, esc(m.content), ...(m.undo ? [' ', undoButton(m)] : []));
    return [];
  }
  function checklist(items) {
    const icon = { done: '✓', doing: '▸', skipped: '–', todo: '○' };
    return h('ol', { class: 'cp-checklist', 'aria-label': 'The agent\'s steps' },
      ...(Array.isArray(items) ? items : []).map((it) => h('li', { class: `cp-ck ${it.status || 'todo'}` }, h('span', { class: 'cp-mark' }, icon[it.status] || '○'), ' ', esc(it.text))));
  }
  // a staged change set (Review mode): every step with its reason, ticked by default, Apply or Discard
  function changeCard(m) {
    const done = m.status !== 'pending';
    const rows = m.steps.map((st, i) => {
      const d = bridge.describe(st.name);
      const box = h('input', { type: 'checkbox', checked: st.on !== false, disabled: done, 'aria-label': `Include step ${i + 1}` });
      box.addEventListener('change', () => { st.on = box.checked; persist(); });
      const mark = st.result ? (st.result.ok ? '✓' : '✗') : '';
      return h('li', { class: `cp-change${st.result && !st.result.ok ? ' bad' : ''}${d && (d.danger || d.ui) ? ' danger' : ''}` },
        h('label', {}, box, ' ', h('b', {}, d ? d.title : st.name), mark ? ` ${mark}` : ''),
        st.why ? h('div', { class: 'cp-why' }, esc(st.why)) : '',
        h('code', {}, `${st.name} ${clip(json(st.args || {}), 300)}`),
        st.result && !st.result.ok ? h('div', { class: 'cp-why bad' }, esc(st.result.error)) : '');
    });
    const head = done ? (m.status === 'applied' ? `Applied ${m.steps.filter((x) => x.result && x.result.ok).length} of ${m.steps.length} changes` : 'Discarded; nothing changed')
      : `${m.steps.length} change${m.steps.length > 1 ? 's' : ''} to review`;
    const kids = [h('div', { class: 'cp-change-head' }, head), h('ol', { class: 'cp-changes' }, ...rows)];
    if (!done) {
      kids.push(h('div', { class: 'cp-actions' }, h('span', { class: 'grow' }),
        h('button', { class: 'cp-discard', onclick: () => discardChanges(m) }, 'Discard'),
        h('button', { class: 'primary cp-apply', onclick: () => applyChanges(m).catch((e) => toast(e.message, true)) }, 'Apply ticked')));
    } else if (m.undo) kids.push(h('div', { class: 'cp-actions' }, undoButton(m)));
    return h('div', { class: `cp-changeset ${m.status}` }, ...kids);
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
    const ask = h('select', { id: 'copilot-ask' }, ...Object.entries(MODE_HINT).map(([v, t]) => h('option', { value: v }, t))); ask.value = mode();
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
        setMode(ask.value);
        toast('Co-pilot settings saved'); form.hidden = true; refreshSettings();
      } catch (e) { toast(e.message, true); }
      save.disabled = false;
    });
    const row = (label, ...kids) => h('label', { class: 'cp-row' }, h('span', {}, label), ...kids);
    form.replaceChildren(
      row('Service', prov), row('Address', base), row('Model', model, listBtn, models), row('API key', key, clearKey), row('Tools', mode),
      row('Most steps per reply', steps),
      row('How much it does alone', ask),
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
    if (want.has('files')) {
      try { const f = await api.copilot.project(s.project.id); out.files = { plan: f.plan, research: (f.research || []).map((r) => ({ file: r.file, headings: r.headings })), presets: f.presets, direction: f.direction, status: f.status ? f.status.slice(0, 1500) : null }; } catch (e) { out.files = { error: e.message }; }
    }
    if (want.has('qa')) {
      try { out.qa = await api.gate(s.project.id); } catch (e) { out.qa = { error: e.message, note: 'no quality report yet: it comes with a render (project.render or render.add)' }; }
    }
    return out;
  }

  function groups() { return bridge.groups().groups; }

  async function showFor(name) {
    if (READS.test(name)) return;
    const g = name.split('.')[0], tab = TAB_OF[g];
    try {
      const sOpen = studio && studio() && studio().isOpen();
      if (tab && !sOpen && control.has('panel.open')) await control.run('panel.open', { panel: tab });
    } catch { /* showing the tab is a courtesy */ }
  }

  async function confirmDanger(name, args, why) {
    if (allowAll) return true;
    const cmd = bridge.describe(name);
    const r = await choose('The co-pilot asks', h('div', {},
      h('p', {}, `It wants to run "${cmd ? cmd.title : name}" (${name}).`),
      why ? h('p', {}, `Why: ${why}`) : '',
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
        if (!a.group) {
          const g = bridge.groups();
          return { groups: g.groups, pending: g.pending, note: 'list_commands {group} gives each command\'s arguments. A pending command is not there yet: ui.elements lists the page\'s controls and ui.click / ui.set use them.' };
        }
        const cmds = bridge.list(a.group);
        if (!cmds.length) throw new Error(`no command group "${a.group}" (groups: ${Object.keys(groups()).join(', ')})`);
        return cmds.map(({ name, title, args, danger }) => (danger ? { name, title, args, danger } : { name, title, args }));
      }
      case 'run_command': {
        const name = String(a.name || '');
        let args = a.args;
        if (typeof args === 'string') { try { args = JSON.parse(args); } catch { throw new Error('args must be an object'); } }
        if (name.startsWith('copilot.')) throw new Error(`${name} is not open to the co-pilot: use the command that does the job (list_commands)`);
        if (!bridge.has(name)) return bridge.run(name, args);          // throws: unknown, or pending (reach it through ui.*)
        const d = bridge.describe(name), m = mode();
        if (d.ui && (m === 'ask' || m === 'suggest')) {
          throw new Error(`${name} is not open to the co-pilot in ${MODES[m]} mode: use the command that does the job (list_commands); in Review mode it can be staged for the person to apply`);
        }
        if (d.writes && m === 'suggest') return { refused: true, note: 'The panel is in Suggest mode, so nothing changes. Say in your answer which command and arguments you would run, and why.' };
        if (NEEDS_PLAN.test(name)) {
          const held = await planHold();
          if (held) return { refused: true, note: held };
        }
        if (d.writes && m === 'review') {
          busy.staged.push({ name, args: args || {}, why: a.why ? String(a.why) : '' });
          return { staged: true, step: busy.staged.length, note: 'Staged for the person to review; it runs only when they press Apply. Stage the rest, then answer with a short summary of the change set. Do not read back a staged value: it has not changed yet.' };
        }
        if (m === 'ask' && (d.danger || ASK_ANYWAY.has(name)) && !(await confirmDanger(name, args, a.why))) {
          return { refused: true, note: 'The person said no to this step. Do not do it another way; say what you would have done and carry on with the rest.' };
        }
        await showFor(name);
        if (signal.aborted) throw new DOMException('stopped', 'AbortError');
        return bridge.run(name, args || {});
      }
      case 'read_rules': {
        const q = new URLSearchParams();
        for (const k of ['file', 'heading', 'search', 'offset']) if (a[k] != null && a[k] !== '') q.set(k, String(a[k]));
        return api.copilot.rules(q.toString());
      }
      case 'plan': return planTool(a);
      case 'project_files': {
        const p = projectState();
        if (!p) throw new Error('no project is open: project.list and project.open open one');
        const q = new URLSearchParams();
        for (const k of ['part', 'file', 'offset']) if (a[k] != null && a[k] !== '') q.set(k, String(a[k]));
        return api.copilot.project(p.id, q.toString());
      }
      case 'steps': return { shown: true, items: Array.isArray(a.items) ? a.items.length : 0 };
      case 'wait': {
        const s = Math.max(0, Math.min(60, Number(a.seconds) || 0));
        status(`Waiting ${s} s…`);
        await sleep(s * 1000, signal);
        return { waited_s: s };
      }
      default: throw new Error(`no tool "${call.name}"`);
    }
  }

  // ------------------------------------------------------------------------------------------------ the plan
  // Only the person's press writes an approval, a skip or a sketch verdict (api.planAct); the co-pilot only proposes.
  async function planDoc() {
    const p = projectState();
    if (!p) throw new Error('no project is open: project.list and project.open open one');
    return { p, doc: await api.doc(p.id, 'plan') };
  }
  async function planHold() {
    let doc;
    try { ({ doc } = await planDoc()); } catch { return null; }
    if (!doc) return null;
    // the server's reason (plan_gate.hold): the same check the pipeline's plan gate makes before it renders
    if ('hold' in doc) return doc.hold || null;
    if (!doc.exists) return 'This project has no plan yet, so notes, new parts and renders are held. Propose the plan (plan action propose) and wait for the person\'s answer.';
    if (doc.status === 'draft') return 'The project\'s plan is waiting for the person\'s approval, so notes, new parts and renders are held. Propose the plan (plan action propose) and wait for their answer.';
    if (doc.status === 'changed') return 'The plan changed after the person approved it, so notes, new parts and renders are held. Show it again (plan action propose) and wait for their answer.';
    return null;
  }
  function planCard(title, text, problems) {
    return h('div', { class: 'cp-plan' },
      h('pre', { class: 'cp-plan-text' }, text),
      problems && problems.length ? h('p', { class: 'sub' }, `Still to settle: ${problems.join('; ')}`) : '',
      h('p', { class: 'sub' }, title));
  }
  async function planTool(a) {
    const { p, doc } = await planDoc();
    if (a.action === 'show') return { exists: doc.exists, status: doc.status || 'missing', held: doc.hold || null, sheet: doc.sheet, text: doc.readable, problems: doc.problems, plan: doc.data };
    if (a.action === 'propose') {
      const base = (doc.exists && doc.data) || {};
      const data = Object.assign({}, base, { plan_version: 1 });
      for (const k of ['request', 'questions', 'references', 'directions_offered']) if (a[k] !== undefined) data[k] = a[k];
      if (a.plan) data.plan = Object.assign({}, base.plan || {}, a.plan);
      if (doc.exists) await api.docSave(p.id, { kind: 'plan', data, proposal: true });
      else { await api.docSave(p.id, { kind: 'plan', create: 'plan' }); await api.docSave(p.id, { kind: 'plan', data, proposal: true }); }
      const now = await api.doc(p.id, 'plan');
      const fails = (now.problems || []).filter((x) => x.level === 'FAIL').map((x) => x.text);
      const warns = (now.problems || []).filter((x) => x.level === 'WARN').map((x) => x.text);
      if (fails.length) return { shown: false, problems: fails, warnings: warns, note: 'The plan is not whole yet, so it was not shown. Fill what is missing (guess and mark it assumed) and propose again.' };
      if (warns.length) return { shown: false, warnings: warns, note: 'Rewrite these in everyday words and propose again; the person cannot check theory words.' };
      messages.push({ role: 'note', content: `The plan, as shown to you:\n${now.readable}` }); persist(); draw();
      const r = await choose('The plan for this piece', planCard('Nothing is composed until you approve it. Change sends you back to the chat to say what to change.', now.readable, []), [
        { label: 'Skip planning', value: 'skip' }, { label: 'Change something', value: 'change' }, { label: 'Approve the plan', value: 'approve', primary: true }]);
      if (r === 'approve') { await api.planAct(p.id, { approve: 'Approved with the Approve button in the co-pilot panel' }); return { answer: 'approved', note: 'Write the tune, bass and chords first, render them alone and ask with plan action sketch before the full arrangement.' }; }
      if (r === 'skip') { await api.planAct(p.id, { skip: 'Chose Skip planning in the co-pilot panel' }); return { answer: 'skipped', note: 'The person chose to skip planning: go on with your guesses as the plan states them.' }; }
      return { answer: 'change', note: 'The person wants something changed. Ask them in one short question what to change, then propose again. Nothing is composed meanwhile.' };
    }
    if (a.action === 'sketch') {
      if (!doc.exists || !['approved', 'skipped'].includes(doc.status)) return { refused: true, note: 'There is no approved plan to sketch against: propose the plan first.' };
      const r = await choose('Is this the tune?', planCard('This is only the tune, the bass and the chords on a piano. The full sound comes after.', doc.readable, []), [
        { label: 'Change it', value: 'change' }, { label: 'Yes, that is the tune', value: 'go', primary: true }]);
      if (!r) return { answer: 'none', note: 'The person closed the question without answering. Ask in the chat.' };
      await api.planAct(p.id, { sketch: { verdict: r, words: r === 'go' ? 'Yes, that is the tune (button in the co-pilot panel)' : 'Change it (button in the co-pilot panel)' } });
      return { answer: r, note: r === 'go' ? 'Go on with the full arrangement.' : 'Ask in one short question what to change in the tune, then sketch again.' };
    }
    throw new Error('action: show, propose or sketch');
  }

  // ------------------------------------------------------------------------------------------------ the loop
  // the conversation sent: the newest whole, older tool results shortened, then the oldest turns dropped
  function outgoing() {
    let msgs = messages.filter((m) => m.role !== 'note' && m.role !== 'changes').map((m) => {
      const c = Object.assign({}, m); delete c.at;
      if (c.extra) { c.content = `${c.content}\n\n(${c.extra})`; delete c.extra; }
      return c;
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
      `Autonomy: ${MODE_HINT[mode()]}.`,
      'Work from the whole project: mixer_context for the page, project_files for the plan sheet, research notes, presets and the quality report. Give each change a why. Post a steps checklist for any request of three steps or more.',
    ].filter(Boolean).join('\n');
  }

  const undoCount = () => { const p = projectState(); return p ? p.can_undo : 0; };

  async function ask(text) {
    if (busy) throw new Error('the co-pilot is still working on the last request');
    syncProject();
    text = String(text || '').trim();
    if (!text) return null;
    const ctl = new AbortController();
    busy = ctl; busy.status = 'Thinking…'; busy.staged = [];
    const startProject = pid, before = undoCount();
    const u = { role: 'user', content: text, at: Date.now() };
    if (report.length) { u.extra = `The panel since your last answer: ${report.join(' ')}`; report.length = 0; }
    messages.push(u);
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
      if (busy.staged.length && pid === startProject) messages.push({ role: 'changes', status: 'pending', steps: busy.staged, at: Date.now() });
      busy = null; persist(); draw();
    }
    return answer;
  }

  // ------------------------------------------------------------------------------------------------ change sets
  const report = [];                     // what the person did with a change set, told to the agent with their next message
  const pendingSet = () => [...messages].reverse().find((m) => m.role === 'changes' && m.status === 'pending') || null;
  async function applyChanges(m) {
    if (busy) throw new Error('the co-pilot is still working');
    if (!m || m.status !== 'pending') throw new Error('no change set waits to be applied');
    const before = undoCount();
    busy = new AbortController(); busy.status = 'Applying…'; busy.staged = []; draw();
    try {
      for (const st of m.steps) {
        if (st.on === false) { st.result = null; continue; }
        try {
          await showFor(st.name);
          st.result = { ok: true, value: await bridge.run(st.name, st.args) };
        } catch (e) { st.result = { ok: false, error: String((e && e.message) || e) }; }
      }
    } finally { busy = null; }
    const n = Math.max(0, undoCount() - before);
    m.status = 'applied';
    if (n) m.undo = { steps: n, at: undoCount() };
    const ok = m.steps.filter((x) => x.result && x.result.ok).map((x) => x.name);
    const bad = m.steps.filter((x) => x.result && !x.result.ok).map((x) => `${x.name} (${x.result.error})`);
    const off = m.steps.filter((x) => x.on === false).map((x) => x.name);
    report.push(`The person applied ${ok.length} staged change${ok.length === 1 ? '' : 's'}${ok.length ? `: ${ok.join(', ')}` : ''}.`
      + (off.length ? ` They left out: ${off.join(', ')}.` : '') + (bad.length ? ` Failed: ${bad.join('; ')}.` : ''));
    persist(); draw();
    return { applied: ok.length, failed: bad.length, skipped: off.length, undo_steps: n };
  }
  function discardChanges(m) {
    if (!m || m.status !== 'pending') throw new Error('no change set waits');
    m.status = 'discarded';
    report.push(`The person discarded the ${m.steps.length} staged change${m.steps.length === 1 ? '' : 's'}; nothing changed.`);
    persist(); draw();
    return { discarded: m.steps.length };
  }

  async function undoReply(m) {
    if (busy) return;
    const now = undoCount();
    if (now !== m.undo.at) {
      const r = await choose('Undo this reply', `Other edits were made since this reply (the history moved from ${m.undo.at} to ${now} steps). Undo the last ${m.undo.steps} steps anyway?`, [
        { label: 'Keep', value: false }, { label: `Undo ${m.undo.steps} steps`, value: true, danger: true }]);
      if (!r) return;
    }
    try { await control.run('edit.jump', { steps: -m.undo.steps }); if (m.role === 'changes') m.status = 'undone'; m.content = `Undid ${m.undo.steps} step${m.undo.steps > 1 ? 's' : ''} (Redo brings them back).`; delete m.undo; persist(); draw(); } catch (e) { toast(e.message, true); }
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
  control.command('copilot.mode', { title: 'Set how much the co-pilot may do on its own (suggest, review, ask, auto)', group: 'copilot',
    args: { mode: { type: 'string', enum: Object.keys(MODES), desc: 'leave out to read it' } },
    run: ({ mode: m }) => ({ mode: m ? setMode(m) : mode() }) });
  control.command('copilot.changes', { title: 'The change set waiting for review, if any', group: 'copilot',
    run: () => { const m = pendingSet(); return m ? { steps: m.steps.map(({ name, args, why, on }) => ({ name, args, why, on: on !== false })) } : { steps: [] }; } });
  control.command('copilot.apply', { title: 'Apply the waiting change set (its ticked steps)', group: 'copilot',
    args: { skip: { type: 'array', desc: 'step numbers (1 = first) to leave out' } },
    run: ({ skip }) => { const m = pendingSet(); if (m && Array.isArray(skip)) for (const i of skip) if (m.steps[i - 1]) m.steps[i - 1].on = false; return applyChanges(m); } });
  control.command('copilot.discard', { title: 'Discard the waiting change set', group: 'copilot', run: () => discardChanges(pendingSet()) });
  control.command('copilot.state', { title: 'The co-pilot: open, working, the model, the chat', group: 'copilot', run: () => ({
    open, working: !!busy, mode: mode(), model: settings ? { provider: settings.provider, model: settings.model, ready: settings.ready } : null,
    messages: messages.map((m) => ({ role: m.role, content: m.content, tool_calls: m.tool_calls, is_error: m.is_error, status: m.status, steps: m.steps })),
  }) });
  control.command('copilot.clear', { title: 'Start a new co-pilot chat (the edits stay)', group: 'copilot', run: () => { if (busy) busy.abort(); messages = []; persist(); draw(); return { messages: 0 }; } });

  if (open) show(true);
  else refreshSettings();
  return { show, ask, isOpen: () => open };
}
