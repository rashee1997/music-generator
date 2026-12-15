// modview.js - the Modifiers tab: what moves a part by itself, and the mix macros.
//
//   Modifiers  per part, up to eight: an LFO, steps, seeded random, a drawn breakpoint shape, an envelope follower
//              (the level of a part: duck a pad under the kick) or a note tracker (the part's own pitch or velocity).
//              Each has its timing (locked to the beat, restarted per note, or free in Hz), depth, phase and polarity,
//              and targets: the part's level, pan or room send, each with its own amount.
//   Macros     one knob for the whole mix that moves several settings on several parts, each by its own amount.
//
// Every change is one undo step and is saved in the score (scripts/modifiers.py), where the render plays it the same
// way the preview does. The rules and the curve are in modifiers.js.
import * as M from './modifiers.js';
import { h } from './strip.js';
import { knob, seg, sv } from './synthkit.js';

const PARAM_LABEL = (p) => (M.TARGETS[p] || [0, 0, 0, '', p])[4];
const unitOf = (p) => (M.TARGETS[p] || [])[3] || '';
const spanOf = (p) => { const r = M.TARGETS[p]; return r ? r[1] - r[0] : 1; };

export function createModView(root, c) {
  // c: { parts() -> [{name, role}], selected() -> name | null, select(name), modsOf(name), setMods(name, list, label),
  //      macros(), setMacros(list, label), hasAudio(name) -> bool, spb() -> seconds per beat, notes(name) }
  let pinned = null;                          // a part chosen here while nothing is selected on the timeline
  const body = h('div', { class: 'mod-body' });
  const partSel = h('select', { class: 'mod-part', title: 'The part whose modifiers are shown', onchange: (e) => { pinned = e.target.value; c.select(pinned); paint(); } });
  const addMenu = h('div', { class: 'mod-addmenu', role: 'group', 'aria-label': 'Add a modifier' },
    ...M.TYPES.map((t) => h('button', { title: M.TYPE_HELP[t], onclick: () => addMod(t) }, `+ ${M.TYPE_LABEL[t]}`)));
  root.replaceChildren(h('div', { class: 'mod-bar' }, h('strong', {}, 'Modifiers'), partSel, h('span', { class: 'grow' }), addMenu), body);

  const current = () => {
    const names = c.parts().map((p) => p.name), sel = c.selected();
    if (sel && names.includes(sel)) return sel;
    if (pinned && names.includes(pinned)) return pinned;
    return names[0] || null;
  };
  const list = (name) => JSON.parse(JSON.stringify(c.modsOf(name) || []));
  function nextId(mods, type) { let i = 1; while (mods.some((m) => m.id === `${type}${i}`)) i++; return `${type}${i}`; }
  function addMod(type) {
    const name = current();
    if (!name) return;
    const mods = list(name);
    if (mods.length >= M.MAX_MODS && c.toast) c.toast(`More than ${M.MAX_MODS} modifiers on one part: allowed, the render takes longer`);
    mods.push(M.fresh(type, nextId(mods, type)));
    c.setMods(name, mods, `add ${M.TYPE_LABEL[type]}`);   // the page repaints this tab after every change (app.js)
  }
  // one change to modifier i of the shown part, as one undo step
  function change(i, label, fn) {
    const name = current(), mods = list(name);
    if (!mods[i]) return;
    const who = mods[i].id || M.TYPE_LABEL[mods[i].type];
    fn(mods[i], mods);
    c.setMods(name, mods, `${who} ${label}`);
  }

  // ---------------------------------------------------------------------------------------------------- one modifier
  function graph(m, owner) {
    let rb = 1; try { rb = M.rateBeats(m.rate || '1/4'); } catch { /* the card shows the problem */ }
    const W = 360, H = 64, beats = m.sync === 'free' ? 4 : Math.max(4, Math.min(16, 2 * rb));
    const spb = c.spb ? c.spb() : 0.5;
    const nb = ((c.notes && c.notes(owner)) || []).slice().sort((a, b) => a[0] - b[0]);
    const ctx = { spb, starts: nb.map((n) => n[0]), notes: nb };
    let pts;
    try { pts = M.preview(m, beats, 240, ctx); } catch { pts = [[0, 0], [1, 0]]; }
    const y = (v) => (H / 2 - (H / 2 - 3) * v).toFixed(1);
    const d = pts.map(([x, v], i) => `${i ? 'L' : 'M'}${(x * W).toFixed(1)} ${y(v)}`).join('');
    const grid = [];
    for (let b = 1; b < beats; b++) grid.push(sv('line', { class: `mod-g${b % 4 ? '' : ' bar'}`, x1: W * b / beats, x2: W * b / beats, y1: 0, y2: H }));
    return sv('svg', { class: 'mod-graph', viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: 'none', role: 'img', 'aria-label': `${M.TYPE_LABEL[m.type]} over ${beats} beats` },
      ...grid, sv('line', { class: 'mod-g zero', x1: 0, x2: W, y1: H / 2, y2: H / 2 }), sv('path', { class: 'mod-line', d }),
      m.type === 'follower' ? sv('text', { class: 'mod-gtx', x: 6, y: 14 }, c.hasAudio(m.source || owner) ? 'follows the level as it plays' : 'needs the source\'s audio (render its stem)') : null);
  }

  function stepsEditor(m, i) {
    const W = 360, H = 56, n = m.steps.length;
    const bars = m.steps.map((v, j) => sv('rect', { class: 'mod-step', x: (W * j / n + 1).toFixed(1), width: Math.max(1, W / n - 2).toFixed(1),
      y: (v >= 0 ? H / 2 - (H / 2) * v : H / 2).toFixed(1), height: Math.max(1, Math.abs(v) * H / 2).toFixed(1) }));
    const svg = sv('svg', { class: 'mod-steps', viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: 'none', role: 'img', 'aria-label': `${n} steps; drag to draw` },
      sv('line', { class: 'mod-g zero', x1: 0, x2: W, y1: H / 2, y2: H / 2 }), ...bars);
    const vals = m.steps.slice();
    const at = (e) => {
      const r = svg.getBoundingClientRect(), x = (e.clientX - r.left) / Math.max(1, r.width), yv = 1 - 2 * (e.clientY - r.top) / Math.max(1, r.height);
      const j = Math.max(0, Math.min(n - 1, Math.floor(x * n))), v = Math.round(Math.max(-1, Math.min(1, yv)) * 20) / 20;
      vals[j] = v; const b = bars[j]; b.setAttribute('y', (v >= 0 ? H / 2 - (H / 2) * v : H / 2).toFixed(1)); b.setAttribute('height', Math.max(1, Math.abs(v) * H / 2).toFixed(1));
    };
    svg.addEventListener('pointerdown', (e) => {
      e.preventDefault(); svg.setPointerCapture && svg.setPointerCapture(e.pointerId); at(e);
      const mv = (ev) => at(ev);
      const up = () => { svg.removeEventListener('pointermove', mv); svg.removeEventListener('pointerup', up); change(i, 'steps', (x) => { x.steps = vals.slice(); }); };
      svg.addEventListener('pointermove', mv); svg.addEventListener('pointerup', up);
    });
    const count = h('select', { title: 'How many steps', onchange: (e) => change(i, 'step count', (x) => { const k = +e.target.value; x.steps = Array.from({ length: k }, (_, j) => x.steps[j % x.steps.length]); }) },
      ...[2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64].map((k) => h('option', { value: k, selected: k === n }, `${k} steps`)));
    return h('div', { class: 'mod-stepbox' }, svg, count);
  }

  function targetRow(m, i, j, owner) {
    const t = m.targets[j], span = spanOf(t.param);
    return h('div', { class: 'mod-target' },
      h('select', { title: 'The setting it moves', onchange: (e) => change(i, 'target', (x) => { x.targets[j] = { param: e.target.value, amount: e.target.value === 'gain_db' ? -4 : 0.3 }; }) },
        ...Object.keys(M.TARGETS).map((p) => h('option', { value: p, selected: p === t.param }, `${PARAM_LABEL(p)} of ${owner}`))),
      knob({ label: 'Amount', value: t.amount, def: 0, min: -span, max: span, unit: unitOf(t.param), size: 32, bipolar: true, free: false,
        help: 'How far the setting moves at full depth; negative turns the shape upside down',
        onChange: (v) => change(i, 'amount', (x) => { x.targets[j].amount = v; }) }),
      h('button', { class: 'ds-x', title: 'Remove this target', 'aria-label': 'Remove target', onclick: () => change(i, 'target removed', (x) => { x.targets.splice(j, 1); }) }, '×'));
  }

  function card(raw, i, owner) {
    const m = M.withDefaults(raw), prob = M.problem(m, c.parts().map((p) => p.name));
    const rows = [];
    // timing
    rows.push(h('div', { class: 'mod-row' },
      seg([['transport', 'Beat'], ['note', 'Note'], ['free', 'Hz']], m.sync, (v) => change(i, 'timing', (x) => { x.sync = v; if (v === 'free') x.rate_hz = x.rate_hz ?? 2; else x.rate = x.rate ?? '1/4'; }),
        'Beat: locked to the bar. Note: restarts at every note of the part. Hz: free running'),
      m.sync === 'free'
        ? knob({ label: 'Rate', value: m.rate_hz, def: 1, min: 0.01, max: 40, unit: 'Hz', size: 32, log: true, onChange: (v) => change(i, 'rate', (x) => { x.rate_hz = v; }) })
        : h('select', { title: 'One cycle (or one step) lasts this long', onchange: (e) => change(i, 'rate', (x) => { x.rate = e.target.value; }) },
          ...[...new Set([...M.RATES, String(m.rate)])].map((r) => h('option', { value: r, selected: String(m.rate) === r }, M.rateLabel({ rate: r })))),
      knob({ label: 'Depth', value: m.depth, def: 1, min: 0, max: 1, size: 32, help: 'How much of the shape reaches the targets', onChange: (v) => change(i, 'depth', (x) => { x.depth = v; }) }),
      knob({ label: 'Phase', value: m.phase, def: 0, min: 0, max: 1, size: 32, help: 'Where in its cycle the shape starts', onChange: (v) => change(i, 'phase', (x) => { x.phase = v; }) }),
      seg([[true, '±'], [false, '+']], m.bipolar, (v) => change(i, 'polarity', (x) => { x.bipolar = v; }), '±: swings both ways around the setting. +: only adds')));
    // the type's own controls
    if (m.type === 'lfo') rows.push(h('div', { class: 'mod-row' }, seg(M.WAVES.map((w) => [w, { sine: '∿ Sine', triangle: '△ Tri', saw: '⟋ Saw', ramp: '⟍ Ramp', square: '⊓ Square' }[w]]), m.wave, (v) => change(i, 'wave', (x) => { x.wave = v; }), 'The wave')));
    if (m.type === 'step') rows.push(stepsEditor(m, i));
    if (m.type === 'random') rows.push(h('div', { class: 'mod-row' },
      h('label', { class: 'rv-check', title: 'Glide to each new value instead of jumping' }, h('input', { type: 'checkbox', checked: m.smooth, onchange: (e) => change(i, 'smooth', (x) => { x.smooth = e.target.checked; }) }), 'Smooth'),
      h('label', { class: 'rv-check', title: 'The same seed gives the same values in every render' }, 'Seed', h('input', { type: 'number', class: 'rv-num', value: m.seed, onchange: (e) => change(i, 'seed', (x) => { x.seed = Math.trunc(+e.target.value) || 1; }) })),
      h('button', { title: 'A new random sequence', onclick: () => change(i, 'new seed', (x) => { x.seed = Math.floor(Math.random() * 1e6); }) }, 'New seed')));
    if (m.type === 'breakpoint') rows.push(h('div', { class: 'mod-row' }, h('label', { class: 'mod-pts', title: 'Points over one cycle: position 0..1 and value -1..1, as "0:-1, 0.25:1, 1:-1"' }, 'Points',
      h('input', { value: m.points.map((p) => `${p[0]}:${p[1]}`).join(', '), onchange: (e) => {
        const pts = e.target.value.split(',').map((s) => s.split(':').map(Number)).filter((p) => p.length === 2 && p.every(Number.isFinite));
        if (pts.length) change(i, 'points', (x) => { x.points = pts.map(([u, v]) => [Math.max(0, Math.min(1, u)), Math.max(-1, Math.min(1, v))]).slice(0, 16); });
      } }))));
    if (m.type === 'follower') rows.push(h('div', { class: 'mod-row' },
      h('select', { title: 'The part whose level it follows', onchange: (e) => change(i, 'source', (x) => { x.source = e.target.value === owner ? undefined : e.target.value; }) },
        ...c.parts().map((p) => h('option', { value: p.name, selected: (m.source || owner) === p.name }, p.name === owner ? `${p.name} (itself)` : p.name))),
      knob({ label: 'Attack', value: m.attack_ms, def: 10, min: 0.1, max: 2000, unit: 'ms', size: 32, log: true, onChange: (v) => change(i, 'attack', (x) => { x.attack_ms = v; }) }),
      knob({ label: 'Release', value: m.release_ms, def: 200, min: 1, max: 5000, unit: 'ms', size: 32, log: true, onChange: (v) => change(i, 'release', (x) => { x.release_ms = v; }) }),
      knob({ label: 'Sense', value: m.gain_db, def: 0, min: -24, max: 24, unit: 'dB', size: 32, help: 'Raises a quiet source so it reaches full swing', onChange: (v) => change(i, 'sensitivity', (x) => { x.gain_db = v; }) })));
    if (m.type === 'tracker') rows.push(h('div', { class: 'mod-row' },
      seg([['pitch', 'Pitch'], ['velocity', 'Velocity']], m.mode, (v) => change(i, 'follows', (x) => { x.mode = v; }), 'What of the notes it follows'),
      m.mode === 'pitch' ? h('label', { class: 'rv-check', title: 'The lowest and highest MIDI notes of the swing' }, 'Low',
        h('input', { type: 'number', class: 'rv-num', value: m.low, min: 0, max: 126, onchange: (e) => change(i, 'range', (x) => { x.low = Math.trunc(+e.target.value); }) }), 'High',
        h('input', { type: 'number', class: 'rv-num', value: m.high, min: 1, max: 127, onchange: (e) => change(i, 'range', (x) => { x.high = Math.trunc(+e.target.value); }) })) : null));
    // targets
    rows.push(h('div', { class: 'mod-targets' }, h('div', { class: 'mod-sub' }, 'Moves'),
      ...m.targets.map((_t, j) => targetRow(m, i, j, owner)),
      m.targets.length < 3 ? h('button', { class: 'mod-tadd', onclick: () => change(i, 'target added', (x) => { const used = new Set((x.targets || []).map((t) => t.param)); const p = Object.keys(M.TARGETS).find((k) => !used.has(k)) || 'gain_db'; (x.targets = x.targets || []).push({ param: p, amount: p === 'gain_db' ? -4 : 0.3 }); }) }, '+ Target') : null));
    const idIn = h('input', { class: 'mod-id', value: raw.id || '', title: 'Name', 'aria-label': 'Modifier name', onchange: (e) => change(i, 'renamed', (x) => { x.id = e.target.value.trim() || x.id; }) });
    return h('section', { class: `mod-card t-${m.type}`, 'data-mod': raw.id || String(i) },
      h('div', { class: 'mod-head' }, h('span', { class: 'mod-type' }, M.TYPE_LABEL[m.type]), idIn, prob ? h('span', { class: 'mod-warn', title: prob }, prob) : null,
        h('span', { class: 'grow' }),
        i > 0 ? h('button', { class: 'ds-x', title: 'Move up (the order is only for reading; modifiers add together)', 'aria-label': 'Move up', onclick: () => change(i, 'moved', (_x, all) => { all.splice(i - 1, 0, all.splice(i, 1)[0]); }) }, '↑') : null,
        h('button', { class: 'ds-x', title: 'Remove this modifier', 'aria-label': 'Remove modifier', onclick: () => change(i, 'removed', (_x, all) => { all.splice(i, 1); }) }, '×')),
      graph(m, owner), ...rows);
  }

  // ---------------------------------------------------------------------------------------------------- macros
  function macrosBox() {
    const macros = JSON.parse(JSON.stringify(c.macros() || []));
    const put = (label) => c.setMacros(macros, label);
    const names = c.parts().map((p) => p.name);
    const cards = macros.map((mc, i) => h('div', { class: 'mod-macro' },
      h('div', { class: 'mod-row' },
        knob({ label: mc.name, value: mc.value ?? 0, def: 0, min: 0, max: 1, size: 40, help: `Moves ${(mc.targets || []).length} setting(s)`, onChange: (v) => { mc.value = v; put(`Macro ${mc.name}`); } }),
        h('input', { class: 'mod-id', value: mc.name, 'aria-label': 'Macro name', onchange: (e) => { const n = e.target.value.trim(); if (n && !macros.some((x, k) => k !== i && x.name === n)) { mc.name = n; put('Macro renamed'); } else paint(); } }),
        h('span', { class: 'grow' }),
        h('button', { class: 'ds-x', title: 'Delete this macro', 'aria-label': 'Delete macro', onclick: () => { macros.splice(i, 1); put('Macro removed'); } }, '×')),
      ...(mc.targets || []).map((t, j) => h('div', { class: 'mod-target' },
        h('select', { onchange: (e) => { t.track = e.target.value; put('Macro target'); } }, ...names.map((n) => h('option', { value: n, selected: n === t.track }, n))),
        h('select', { onchange: (e) => { t.param = e.target.value; t.amount = t.param === 'gain_db' ? -6 : 0.5; put('Macro target'); } }, ...Object.keys(M.TARGETS).map((p) => h('option', { value: p, selected: p === t.param }, PARAM_LABEL(p)))),
        knob({ label: 'Amount', value: t.amount, def: 0, min: -spanOf(t.param), max: spanOf(t.param), unit: unitOf(t.param), size: 32, bipolar: true, help: 'How far the setting moves with the macro at 1',
          onChange: (v) => { t.amount = v; put('Macro amount'); } }),
        h('button', { class: 'ds-x', 'aria-label': 'Remove target', onclick: () => { mc.targets.splice(j, 1); put('Macro target removed'); } }, '×'))),
      h('button', { class: 'mod-tadd', onclick: () => { (mc.targets = mc.targets || []).push({ track: current() || names[0], param: 'gain_db', amount: -6 }); put('Macro target added'); } }, '+ Target')));
    return h('div', { class: 'mod-macros' }, h('div', { class: 'mod-head' }, h('strong', {}, 'Macros'), h('span', { class: 'sub' }, 'one knob, many settings'), h('span', { class: 'grow' }),
      h('button', { onclick: () => { let k = macros.length + 1; while (macros.some((x) => x.name === `Macro ${k}`)) k++; macros.push({ name: `Macro ${k}`, value: 0, targets: [] }); put('Macro added'); } }, '+ Macro')),
    macros.length ? null : h('div', { class: 'sub mod-empty' }, 'A macro turns several settings at once, on any parts: a build that lifts the pads and opens the room, say.'),
    ...cards);
  }

  function paint() {
    const parts = c.parts(), name = current();
    partSel.replaceChildren(...parts.map((p) => h('option', { value: p.name, selected: p.name === name }, p.name)));
    if (!name) { body.replaceChildren(h('div', { class: 'sub mod-empty' }, 'Open a project to add modifiers.')); return; }
    const mods = c.modsOf(name) || [];
    body.replaceChildren(
      h('div', { class: 'mod-cards' },
        mods.length ? null : h('div', { class: 'sub mod-empty' }, `Nothing moves ${name} by itself yet. Add a modifier above: an LFO for a slow swell, steps for a gate, a follower to duck it under another part.`),
        ...mods.map((m, i) => card(m, i, name))),
      macrosBox());
  }

  return {
    show: paint, refresh: paint,
    state: () => { const name = current(); return { part: name, modifiers: name ? c.modsOf(name) : [], macros: c.macros() }; },
  };
}
