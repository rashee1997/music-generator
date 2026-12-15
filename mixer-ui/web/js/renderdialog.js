// renderdialog.js - the render window: the pipeline's stages while it runs, then the quality gate's rows.
//
//   Stages   read from the "[CI/CD Stage <n>: <name>]" lines scripts/pipeline.py prints (Stage.log), grouped into
//            seven steps a person follows: score, pre-flight, stems, stem gate, mix and master, quality gate,
//            packaging. The current step is marked; a step the run went past without printing it shows as skipped.
//   Gate     the rows of reports/ci_report.json (GET /api/project/<p>/gate), grouped as Failed, Warnings and Passed
//            (Passed folded). Each row keeps the message the gate wrote; a row about one part links to it in the
//            mixer. Nothing is re-judged here: a musical row the gate reports as a warning stays a warning.
//   Log      the raw engine log, behind "Show log".
//
// One <dialog> for the page. Esc or Close hides it; a running render keeps going and the Render button opens it again.
import { h } from './strip.js';

export const STAGES = [
  { key: 'score', label: 'Read the score', test: (n) => /^1[a-z]?$/.test(n) },
  { key: 'prep', label: 'Pre-flight checks and phrasing', test: (n) => n === '2' || n === '3' },
  { key: 'stems', label: 'Render the stems', test: (n) => n === '4' },
  { key: 'stemgate', label: 'Stem gate', test: (n) => n === '4b' },
  { key: 'mix', label: 'Mix and master', test: (n) => n === '5' },
  { key: 'gate', label: 'Quality gate', test: (n) => n === '6' },
  { key: 'package', label: 'Package the release', test: (n) => n === '7' || n === '5a' || n === '5b' },
];
const FILES = { key: 'files', label: 'Write the files', test: () => false };
const MARK = /^\[CI\/CD Stage ([0-9]+[a-z]?): ([^\]]*)\]/i;

// The step index reached in a log, and which steps printed a marker. Monotonic: a log trimmed at the top keeps
// what an earlier read saw (pass `seen` back in).
export function readStages(lines, stages = STAGES, seen = new Set()) {
  for (const raw of lines || []) {
    const line = String(raw).trim();
    const m = MARK.exec(line);
    if (m) { const i = stages.findIndex((s) => s.test(m[1].toLowerCase())); if (i >= 0) seen.add(i); continue; }
    const f = stages.indexOf(FILES);
    if (f >= 0 && /^\[render\] (wrote|mix gain|.*: skipped)/.test(line)) seen.add(f);
  }
  return { at: seen.size ? Math.max(...seen) : -1, seen };
}

// The part a gate row is about: a name quoted in the message ("strings"), or a segment of the row id.
export function rowTrack(row, names) {
  const ids = String(row.id || '').split(/[.:/]/);
  const msg = String(row.detail || '');
  for (const n of [...names].sort((a, b) => b.length - a.length)) {
    if (!n) continue;
    if (msg.includes(`"${n}"`) || msg.includes(`'${n}'`) || ids.includes(n)) return n;
  }
  return null;
}

const when = (s) => (s ? new Date(s * 1000).toLocaleString() : 'unknown');

export function createRenderDialog(c) {
  const d = h('dialog', { class: 'rd', 'aria-labelledby': 'rd-title', 'aria-describedby': 'rd-now' });
  document.body.append(d);
  let opener = null, s = null;

  d.addEventListener('close', () => { if (opener && opener.isConnected) opener.focus(); opener = null; });
  // the page behind is inert while the dialog is modal; Tab and Shift+Tab also wrap inside it
  d.addEventListener('keydown', (e) => {
    if (e.key !== 'Tab') return;
    const f = [...d.querySelectorAll('button, a[href], summary, [tabindex]:not([tabindex="-1"])')].filter((x) => !x.disabled && x.offsetParent !== null);
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  });

  // One state per render (owner: 'job:<id>' for the Render button, 'q:<id>' for a queue item), so a render that is
  // still running keeps its stages while the window shows another, and opening it again shows where it is.
  const states = new Map();
  function open(o) {
    const fresh = () => ({ title: o.title || 'Render', sub: o.sub || '', stages: o.stages === false ? null : [...STAGES, ...(o.files ? [FILES] : [])],
      seen: new Set(), at: -1, groups: { fail: true, warn: true, pass: false, info: false },
      state: o.report ? 'report' : 'running', log: [], progress: null, showLog: false, gate: null, gateErr: '',
      started: o.started || null, now: o.report ? '' : o.now || 'Starting the engine…' });
    s = (o.owner && !o.report && states.get(o.owner)) || fresh();
    if (o.owner) states.set(o.owner, s);
    if (states.size > 20) states.delete(states.keys().next().value);
    paint();
    if (!d.open) { opener = document.activeElement; d.showModal(); }
    const btn = d.querySelector('.rd-close'); if (btn) btn.focus();
    if (o.report) loadGate(s);
  }
  const of = (owner) => (owner ? states.get(owner) : s);

  function update(job, owner) {
    const t = of(owner);
    if (!t) return;
    t.log = job.log || [];
    if (job.progress != null) t.progress = job.progress;
    if (job.started) t.started = job.started;
    if (t.stages) { const r = readStages(t.log, t.stages, t.seen); t.at = r.at; }
    const last = [...t.log].reverse().find((l) => String(l).trim());
    t.now = t.at >= 0 ? `${t.stages[t.at].label}…` : (last ? String(last).trim() : t.now);
    if (t === s && d.open) paint();
  }

  async function finish(job, owner, withGate = true) {
    const t = of(owner);
    if (!t || t.state !== 'running') return;             // finished once: the queue's poll calls this again
    update(job, owner);
    t.state = job.state === 'done' ? 'done' : job.state === 'cancelled' ? 'cancelled' : 'failed';
    t.now = t.state === 'done' ? 'The render finished.' : t.state === 'cancelled' ? 'The render was stopped.' : 'The render stopped with an error.';
    if (t === s && d.open) paint();
    if (withGate) await loadGate(t);
  }

  async function loadGate(t) {
    try { t.gate = await c.gate(); t.gateErr = ''; } catch (e) { t.gate = null; t.gateErr = e.message; }
    if (t === s && d.open) paint();
  }

  // ------------------------------------------------------------------------------------------------- painting
  function stageList() {
    if (!s.stages) return null;
    const running = s.state === 'running';
    return h('ol', { class: 'rd-stages', 'aria-label': 'Render stages' }, ...s.stages.map((st, i) => {
      let k = 'todo';
      if (i < s.at || (i === s.at && !running)) k = s.seen.has(i) ? 'done' : 'skip';
      if (i === s.at && running) k = 'now';
      if (i === s.at && s.state === 'failed') k = 'stopped';
      const word = { done: 'done', skip: 'skipped', now: 'running', stopped: 'stopped here', todo: 'waiting' }[k];
      return h('li', { class: `rd-stage ${k}`, 'aria-current': k === 'now' ? 'step' : false },
        h('span', { class: 'rd-dot', 'aria-hidden': 'true' }, k === 'done' ? '✓' : k === 'stopped' ? '!' : k === 'skip' ? '–' : ''),
        h('span', { class: 'rd-slabel' }, st.label), h('span', { class: 'sr-only' }, `, ${word}`));
    }));
  }

  function bar() {
    if (s.state === 'report') return null;
    let v;
    if (s.state === 'done') v = 1;
    else if (s.stages && s.stages[s.at] === FILES && s.progress != null) v = (s.at + s.progress) / s.stages.length;
    else if (s.stages) v = Math.max(0, (s.at + (s.state === 'running' ? 0.5 : 1)) / s.stages.length);
    else v = s.progress || 0;
    const pct = Math.round(Math.min(1, v) * 100);
    const label = s.stages && s.at >= 0 ? `Step ${s.at + 1} of ${s.stages.length}` : `${pct}%`;
    return h('div', { class: `rd-bar ${s.state}`, role: 'progressbar', 'aria-label': 'Render progress', 'aria-valuemin': '0', 'aria-valuemax': '100',
      'aria-valuenow': String(pct), 'aria-valuetext': label }, h('span', { style: `width:${pct}%` }));
  }

  function gateView() {
    if (s.state === 'running') return null;
    if (s.gateErr) return h('div', { class: 'rd-note bad' }, `The quality report could not be read: ${s.gateErr}`);
    const g = s.gate;
    if (!g) return h('div', { class: 'rd-note' }, 'Reading the quality report…');
    if (!g.has_report) return h('div', { class: 'rd-note' }, 'There is no quality report yet: it is written when a render reaches the quality gate.');
    const rows = g.rows || [];
    const stale = s.started && g.written && g.written < s.started - 1;
    const names = c.tracks ? c.tracks() : [];
    const group = (level) => rows.filter((r) => r.level === level);
    const fails = group('FAIL'), warns = group('WARN'), passes = group('PASS'), other = rows.filter((r) => !['FAIL', 'WARN', 'PASS'].includes(r.level));
    const row = (r) => {
      const t = rowTrack(r, names);
      return h('li', { class: `rd-row ${r.level.toLowerCase()}` },
        h('span', { class: 'rd-badge' }, r.level || '?'),
        h('div', { class: 'rd-rowmain' },
          h('div', { class: 'rd-rowhead' }, h('code', { class: 'rd-id' }, r.id || '(no id)'), r.tier ? h('span', { class: 'rd-tier' }, `tier ${r.tier}`) : null,
            t ? h('button', { class: 'rd-track', 'data-k': `t:${r.id}`, title: `Select ${t} in the mixer`, onclick: () => { d.close(); c.select(t); } }, `${t} ›`) : null),
          r.detail ? h('div', { class: 'rd-detail' }, r.detail) : null));
    };
    const section = (title, list, cls) => (list.length ? h('details', { class: `rd-group ${cls}`, open: !!s.groups[cls], ontoggle: (e) => { s.groups[cls] = e.target.open; } },
      h('summary', { 'data-k': `g:${cls}` }, h('span', {}, title), h('span', { class: 'rd-count' }, String(list.length))),
      h('ul', { class: 'rd-rows' }, ...list.map(row))) : null);
    const sum = g.summary || {};
    return h('section', { class: 'rd-gate', 'aria-label': 'Quality gate results' },
      h('div', { class: 'rd-gatehead' }, h('strong', {}, 'Quality gate'),
        h('span', { class: 'rd-chip fail' }, `${sum.fail ?? fails.length} failed`),
        h('span', { class: 'rd-chip warn' }, `${sum.warn ?? warns.length} warnings`),
        h('span', { class: 'rd-chip pass' }, `${sum.pass ?? passes.length} passed`)),
      stale ? h('div', { class: 'rd-note warn' }, `This render stopped before the quality gate wrote a new report. The rows below are from the last report, written ${when(g.written)}.`)
        : h('div', { class: 'rd-note' }, `Report written ${when(g.written)}.${fails.length ? '' : ' Nothing failed: the master is certified.'}`),
      section('Failed', fails, 'fail'),
      section('Warnings', warns, 'warn'),
      section('Passed', passes, 'pass'),
      section('Other', other, 'info'),
      (g.rca || []).length ? h('details', { class: 'rd-group info', open: !!s.groups.rca, ontoggle: (e) => { s.groups.rca = e.target.open; } }, h('summary', { 'data-k': 'g:rca' }, h('span', {}, 'Root-cause notes'), h('span', { class: 'rd-count' }, String(g.rca.length))),
        h('ul', { class: 'rd-rows' }, ...g.rca.slice(0, 20).map((x) => h('li', { class: 'rd-row info' }, h('div', { class: 'rd-rowmain' },
          h('code', { class: 'rd-id' }, x.row || x.id || '?'), h('div', { class: 'rd-detail' }, `${x.verdict || ''} ${x.cause || x.summary || ''}`.trim())))))) : null,
      s.state === 'report' && g.sfz_installed ? h('div', { class: 'rd-note' }, `Installed SFZ libraries: ${g.sfz_installed.join(', ') || 'none'}`) : null);
  }

  function paint() {
    const logBtn = h('button', { class: 'rd-logbtn', 'data-k': 'log', 'aria-expanded': String(s.showLog), 'aria-controls': 'rd-log',
      onclick: () => { s.showLog = !s.showLog; paint(); } }, s.showLog ? 'Hide log' : 'Show log');
    const pill = { running: 'Rendering', done: 'Finished', failed: 'Failed', cancelled: 'Stopped', report: 'Last report' }[s.state];
    // a repaint keeps the focus where it was (the poll repaints every 1.5 s while a render runs)
    const a = document.activeElement, keyed = d.contains(a) && a.dataset ? a.dataset.k : null;
    const logEl = h('pre', { id: 'rd-log', class: 'rd-log', hidden: !s.showLog }, s.log.join('\n'));
    d.replaceChildren(
      h('header', { class: 'rd-head' },
        h('div', {}, h('h3', { id: 'rd-title' }, s.title), s.sub ? h('div', { class: 'sub' }, s.sub) : null),
        h('span', { class: `rd-pill ${s.state}` }, pill),
        h('button', { class: 'rd-close', 'data-k': 'close', 'aria-label': 'Close', title: s.state === 'running' ? 'Close (the render keeps going)' : 'Close', onclick: () => d.close() }, '×')),
      s.state === 'report' ? null : h('p', { id: 'rd-now', class: 'rd-now', 'aria-live': 'polite' }, s.now),
      bar(), stageList(), gateView(),
      s.log.length ? h('div', { class: 'rd-logwrap' }, logBtn, logEl) : null,
      h('footer', { class: 'row end' }, h('button', { 'data-k': 'foot', class: s.state === 'running' ? '' : 'primary', onclick: () => d.close() }, s.state === 'running' ? 'Hide' : 'Close')));
    if (s.showLog) logEl.scrollTop = logEl.scrollHeight;
    if (keyed) { const b = [...d.querySelectorAll('[data-k]')].find((x) => x.dataset.k === keyed); if (b) b.focus(); }
  }

  return { open, update, finish, showReport: (o) => open({ ...(o || {}), report: true, stages: false }), close: () => d.close(), get isOpen() { return d.open; } };
}
