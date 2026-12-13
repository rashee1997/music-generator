// patternview.js - the Pattern tab: the chord lane and the pattern clips of a part.
//
//   Chords    the score's chord lane: a chord from a bar on, held until the next one. The picker offers the key's own
//             chords (plain and with sevenths); any chord can be typed (a roman numeral in the key, or a name like Bbmaj7).
//             "Read from the score" proposes a lane from the parts that already play harmony.
//   Patterns  per part: an arpeggio, chords, a bass line, a melody or a step grid, made from the chord lane, with its
//             rate, octave, note length, velocity, style and seed, placed from a bar for a number of bars.
//
// A pattern writes ordinary notes into its part (each marked as the pattern's), so the render needs nothing new. The notes
// are edited in the Editor like any other; changing the pattern here makes it again and keeps those hand edits (the
// server works them out, scripts/patterns.py). Every change is one undo step; the patterns and the lane are saved with
// the score.
import { h } from './strip.js';

const MODE_LABEL = { arp: 'Arpeggio', chords: 'Chords', bass: 'Bass line', melody: 'Melody', steps: 'Step grid' };
const MODE_HELP = {
  arp: 'The chord of the moment, one note at a time',
  chords: 'The chord of the moment, voiced so each change moves as little as it can',
  bass: 'The root of each chord, with fifths, octaves or a walk into the next chord',
  melody: 'A seeded line on the chord tones and the scale: change the seed for another',
  steps: 'A grid of steps you click: one row per pitch (drums, a riff), repeated over the placement',
};
const STYLE_LABEL = {
  up: 'Up', down: 'Down', updown: 'Up and down', random: 'Random', outside: 'Outside in',
  block: 'Held', stab: 'Short stabs', offbeat: 'Off the beat',
  root: 'Roots', root5: 'Root and fifth', octave: 'Octaves', walk: 'Walking',
  steps: 'Steps', leaps: 'Leaps', sparse: 'Sparse', grid: 'Grid',
};
const RATES = [[0.125, '1/32'], [0.25, '1/16'], [1 / 3, '1/8 triplet'], [0.5, '1/8'], [2 / 3, '1/4 triplet'], [1, '1/4'], [2, '1/2'], [4, 'Whole']];
const NOTE = ['C', 'C#', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'Ab', 'A', 'Bb', 'B'];
export const pitchName = (p) => `${NOTE[p % 12]}${Math.floor(p / 12) - 1}`;
const near = (a, b) => Math.abs(a - b) < 1e-6;
const clone = (x) => JSON.parse(JSON.stringify(x));

export function freshPattern(mode, id, at, bars, barBeats) {
  const p = { id, mode, place: [{ at, length: bars * barBeats }] };
  if (mode === 'steps') {
    p.rate = 0.25;
    const n = Math.max(4, Math.round(barBeats / 0.25));
    p.rows = [{ p: 36, cells: Array.from({ length: n }, (_, i) => (i % 4 === 0 ? 1 : 0)) },
      { p: 42, cells: Array.from({ length: n }, (_, i) => (i % 2 === 1 ? 0.6 : 0)) }];
  }
  return p;
}
export function nextPatternId(list, mode) { let i = 1; while (list.some((p) => p.id === `${mode}${i}`)) i++; return `${mode}${i}`; }

export function createPatternView(root, c) {
  // c: { parts() -> [{name, role}], selected(), select(name), patternsOf(name), chords(), setChords(list, label),
  //      keyInfo() -> {triads, sevenths, resolved, key, mode} | null, refreshKey(), make(name, pattern, label) -> Promise,
  //      remove(name, id), guess() -> Promise<[{t, chord}]>, barBeats(), playheadBeat(), noteCount(name, id), toast }
  let pinned = null, busy = false;
  const partSel = h('select', { class: 'pat-part', title: 'The part whose patterns are shown', onchange: (e) => { pinned = e.target.value; c.select(pinned); show(); } });
  const addMenu = h('div', { class: 'pat-addmenu', role: 'group', 'aria-label': 'Add a pattern' },
    ...Object.keys(MODE_LABEL).map((m) => h('button', { title: MODE_HELP[m], onclick: () => add(m) }, `+ ${MODE_LABEL[m]}`)));
  const lane = h('div', { class: 'pat-lane' }), cards = h('div', { class: 'pat-cards' });
  root.replaceChildren(h('div', { class: 'pat-bar' }, h('strong', {}, 'Patterns'), partSel, h('span', { class: 'grow' }), addMenu),
    h('div', { class: 'pat-body' }, lane, cards));

  const current = () => {
    const names = c.parts().map((p) => p.name), sel = c.selected();
    if (sel && names.includes(sel)) return sel;
    if (pinned && names.includes(pinned)) return pinned;
    return names[0] || null;
  };
  const bb = () => Math.max(0.5, c.barBeats ? c.barBeats() : 4);
  const barOf = (beat) => Math.round(beat / bb()) + 1;
  const beatOf = (bar) => Math.max(0, (Math.round(bar) - 1) * bb());

  async function run(fn) {
    if (busy) return;
    busy = true; root.classList.add('busy');
    try { await fn(); } catch (e) { c.toast && c.toast(e.message || String(e), true); } finally { busy = false; root.classList.remove('busy'); show(); }
  }
  function add(mode) {
    const name = current();
    if (!name) return;
    const list = c.patternsOf(name) || [];
    const at = Math.floor(Math.max(0, c.playheadBeat ? c.playheadBeat() : 0) / bb()) * bb();
    run(() => c.make(name, freshPattern(mode, nextPatternId(list, mode), at, 4, bb()), `add ${MODE_LABEL[mode].toLowerCase()}`));
  }
  // one change to the pattern `id` of the shown part, made again with the hand edits kept
  function change(id, label, fn) {
    const name = current(), list = clone(c.patternsOf(name) || []), p = list.find((x) => x.id === id);
    if (!p) return;
    fn(p);
    run(() => c.make(name, p, `${id} ${label}`));
  }

  // ---------------------------------------------------------------------------------------------------- chord lane
  function paintLane() {
    const info = c.keyInfo ? c.keyInfo() : null, list = clone(c.chords() || []).sort((a, b) => a.t - b.t);
    const picks = info ? [...new Set([...(info.triads || []), ...(info.sevenths || [])])] : [];
    const res = new Map(((info && info.resolved) || []).map((r) => [`${r.t}|${r.chord}`, r]));
    const set = (next, label) => { try { c.setChords(next, label); } catch (e) { c.toast && c.toast(e.message, true); } show(); };
    const chip = (ch, i) => {
      const r = res.get(`${ch.t}|${ch.chord}`);
      const sel = h('select', { title: 'The chord: the key\'s own chords, or type another below', onchange: (e) => { const n = clone(list); n[i].chord = e.target.value; set(n, `chord at bar ${barOf(ch.t)}`); } },
        ...[...new Set([ch.chord, ...picks])].map((s) => h('option', { value: s, selected: s === ch.chord ? '' : null }, s)));
      const typed = h('input', { class: 'pat-typed', value: ch.chord, title: 'Type a chord: a roman numeral in the key (V7/V, bVI) or a name (Bbmaj7, F#sus4)', spellcheck: 'false',
        onchange: (e) => { const v = e.target.value.trim(); if (!v || v === ch.chord) return; const n = clone(list); n[i].chord = v; set(n, `chord at bar ${barOf(ch.t)}`); } });
      const bar = h('input', { type: 'number', min: 1, step: 1, value: barOf(ch.t), class: 'pat-num', title: 'The bar the chord starts on',
        onchange: (e) => { const n = clone(list); n[i].t = beatOf(+e.target.value); set(n, 'move chord'); } });
      const out = r && (r.error || !r.in_key);
      return h('div', { class: `pat-chip${out ? ' out' : ''}`, title: r ? (r.error || (r.in_key ? `Notes: ${r.pcs.map((p) => NOTE[p]).join(' ')}` : `Outside the key: ${r.pcs.map((p) => NOTE[p]).join(' ')}`)) : '' },
        h('span', { class: 'pat-sub' }, 'Bar'), bar, sel, typed,
        h('button', { class: 'pat-x', title: 'Remove this chord', 'aria-label': 'Remove this chord', onclick: () => set(list.filter((_, j) => j !== i), 'remove chord') }, '×'));
    };
    const addChord = () => {
      const last = list.length ? list[list.length - 1].t + bb() : 0;
      set([...list, { t: last, chord: (picks[0] || 'I') }], 'add chord');
    };
    const guess = () => run(async () => {
      const g = await c.guess();
      if (!g.length) throw new Error('No harmony to read: the score has no pitched notes');
      c.setChords(g, 'chords read from the score');
    });
    lane.replaceChildren(
      h('div', { class: 'pat-lanehead' }, h('span', { class: 'pat-sub' }, 'Chord lane'),
        h('span', { class: 'pat-key' }, info && info.key ? `${info.key} ${String(info.mode || '').replace(/_/g, ' ')}` : ''),
        h('span', { class: 'grow' }),
        h('button', { onclick: addChord, title: 'Add a chord a bar after the last one' }, '+ Chord'),
        h('button', { onclick: guess, title: 'Propose a lane from the parts that already play harmony (you can undo it)' }, 'Read from the score'),
        list.length ? h('button', { onclick: () => set([], 'clear chords'), title: 'Remove every chord: patterns then follow the key\'s home chord' }, 'Clear') : null),
      list.length ? h('div', { class: 'pat-chips' }, ...list.map(chip))
        : h('div', { class: 'pat-empty' }, 'No chords yet. Patterns follow the key\'s home chord until you add some.'));
  }

  // ---------------------------------------------------------------------------------------------------- one pattern
  function grid(p) {
    const n = Math.max(...p.rows.map((r) => r.cells.length));
    const cell = (ri, ci, v) => h('button', {
      class: `pat-cell${v > 0 ? ' on' : ''}${ci % 4 === 0 ? ' beat' : ''}`, style: v > 0 ? `--v:${v}` : null,
      title: `${pitchName(p.rows[ri].p)}, step ${ci + 1}: ${v > 0 ? `velocity ${Math.round(v * 100)}%` : 'off'} (click: on, accent, off)`,
      'aria-pressed': v > 0 ? 'true' : 'false',
      onclick: () => change(p.id, 'step', (q) => { const cur = q.rows[ri].cells[ci] || 0; q.rows[ri].cells[ci] = cur === 0 ? 1 : cur >= 1 ? 0.55 : 0; }),
    });
    const rows = p.rows.map((r, ri) => h('div', { class: 'pat-grow' },
      h('input', { type: 'number', min: 0, max: 127, value: r.p, class: 'pat-num', title: `Pitch of this row (${pitchName(r.p)})`, onchange: (e) => change(p.id, 'row pitch', (q) => { q.rows[ri].p = Math.max(0, Math.min(127, Math.round(+e.target.value))); }) }),
      h('span', { class: 'pat-pname' }, pitchName(r.p)),
      h('div', { class: 'pat-cells', style: `--n:${n}` }, ...Array.from({ length: n }, (_, ci) => cell(ri, ci, +(r.cells[ci] || 0)))),
      p.rows.length > 1 ? h('button', { class: 'pat-x', title: 'Remove this row', 'aria-label': 'Remove this row', onclick: () => change(p.id, 'remove row', (q) => { q.rows.splice(ri, 1); }) }, '×') : null));
    const lens = [8, 12, 16, 24, 32, 48, 64];
    return h('div', { class: 'pat-grid' }, ...rows,
      h('div', { class: 'pat-row' },
        h('button', { title: 'Add a row', onclick: () => change(p.id, 'add row', (q) => { const top = Math.max(...q.rows.map((r) => r.p)); q.rows.push({ p: Math.min(127, top + 2), cells: Array(n).fill(0) }); }) }, '+ Row'),
        h('label', {}, 'Steps ', h('select', { onchange: (e) => change(p.id, 'steps', (q) => { const m = +e.target.value; q.rows.forEach((r) => { r.cells = Array.from({ length: m }, (_, i) => r.cells[i % r.cells.length] || 0).slice(0, m); }); }) },
          ...[...new Set([n, ...lens])].sort((a, b) => a - b).map((m) => h('option', { value: m, selected: m === n ? '' : null }, String(m)))))));
  }
  function card(p) {
    const meta = (c.meta && c.meta()) || {}, styles = (meta.styles && meta.styles[p.mode]) || [];
    const q = Object.assign({ rate: 0.5, octave: { bass: 2, chords: 3, arp: 4, melody: 5, steps: 3 }[p.mode], gate: 0.8, velocity: 0.6, seed: 1, span: 1, density: 0.7 }, p);
    const place = (p.place && p.place[0]) || { at: 0, length: 16 };
    const count = c.noteCount ? c.noteCount(current(), p.id) : null;
    const field = (label, el) => h('label', { class: 'pat-field' }, h('span', { class: 'pat-sub' }, label), el);
    const num = (key, min, max, step, label, title) => field(label, h('input', { type: 'number', min, max, step, value: q[key], class: 'pat-num', title,
      onchange: (e) => change(p.id, label.toLowerCase(), (x) => { x[key] = Math.max(min, Math.min(max, +e.target.value)); }) }));
    const slide = (key, min, max, label, title) => field(label, h('span', { class: 'pat-sl' },
      h('input', { type: 'range', min, max, step: 0.01, value: q[key], title, 'aria-label': label,
        onchange: (e) => change(p.id, label.toLowerCase(), (x) => { x[key] = +e.target.value; }) }),
      h('span', { class: 'pat-val' }, `${Math.round(q[key] * 100)}%`)));
    const rateSel = h('select', { title: 'How often a note comes', onchange: (e) => change(p.id, 'rate', (x) => { x.rate = +e.target.value; }) },
      ...RATES.map(([v, t]) => h('option', { value: v, selected: near(v, q.rate) ? '' : null }, t)));
    const overrides = (p.overrides || []).length;
    return h('div', { class: 'pat-card', 'data-pattern': p.id },
      h('div', { class: 'pat-head' },
        h('span', { class: 'pat-type' }, MODE_LABEL[p.mode] || p.mode), h('code', { class: 'pat-id' }, p.id),
        h('span', { class: 'pat-sub' }, count == null ? '' : `${count} note${count === 1 ? '' : 's'}`),
        h('span', { class: 'grow' }),
        overrides ? h('button', { class: 'pat-small', title: 'Drop your note edits to this pattern and make it fresh', onclick: () => change(p.id, 'without hand edits', (x) => { x.overrides = []; x._fresh = 1; }) }, `${overrides} hand edit${overrides === 1 ? '' : 's'} · Reset`) : null,
        h('button', { class: 'pat-small', title: 'Make the notes again (after editing the chord lane)', onclick: () => change(p.id, 'made again', () => {}) }, 'Make again'),
        h('button', { class: 'pat-x', title: 'Remove the pattern and its notes', 'aria-label': 'Remove the pattern', onclick: () => run(async () => c.remove(current(), p.id)) }, '×')),
      h('div', { class: 'pat-row' },
        styles.length > 1 ? field('Style', h('select', { onchange: (e) => change(p.id, 'style', (x) => { x.style = e.target.value; }) },
          ...styles.map((s) => h('option', { value: s, selected: s === (p.style || styles[0]) ? '' : null }, STYLE_LABEL[s] || s)))) : null,
        field('Rate', rateSel),
        p.mode !== 'steps' ? num('octave', 0, 8, 1, 'Octave', 'Where it sits: the octave of its lowest notes') : null,
        p.mode === 'arp' ? num('span', 1, 4, 1, 'Octaves', 'How many octaves the arpeggio climbs') : null,
        p.mode === 'melody' || p.mode === 'arp' && p.style === 'random' ? num('seed', 0, 9999, 1, 'Seed', 'Another number gives another take') : null),
      h('div', { class: 'pat-row' },
        slide('gate', 0.05, 1.5, 'Length', 'Note length as a share of a step'),
        slide('velocity', 0.05, 1, 'Velocity', 'How hard the notes play'),
        p.mode === 'melody' ? slide('density', 0.1, 1, 'Density', 'How many steps get a note') : null),
      h('div', { class: 'pat-row' },
        field('From bar', h('input', { type: 'number', min: 1, step: 1, value: barOf(place.at), class: 'pat-num',
          onchange: (e) => change(p.id, 'move', (x) => { x.place = [{ at: beatOf(+e.target.value), length: place.length }]; }) })),
        field('Bars', h('input', { type: 'number', min: 1, max: 256, step: 1, value: Math.max(1, Math.round(place.length / bb())), class: 'pat-num',
          onchange: (e) => change(p.id, 'length', (x) => { x.place = [{ at: place.at, length: Math.max(1, Math.round(+e.target.value)) * bb() }]; }) }))),
      p.mode === 'steps' ? grid(p) : null);
  }

  function show() {
    const parts = c.parts(), name = current();
    partSel.replaceChildren(...parts.map((p) => h('option', { value: p.name, selected: p.name === name ? '' : null }, p.name)));
    paintLane();
    const list = name ? (c.patternsOf(name) || []) : [];
    cards.replaceChildren(...(list.length ? list.map(card)
      : [h('div', { class: 'pat-empty' }, name ? `${name} has no patterns. Add one above: it starts at the playhead's bar and runs four bars.` : 'Open a project to add patterns.')]));
  }
  return { show, state: () => ({ part: current(), patterns: clone(c.patternsOf(current()) || []), chords: clone(c.chords() || []), busy }) };
}
