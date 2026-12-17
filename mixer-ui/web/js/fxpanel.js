// fxpanel.js - the FX tab: one part's effect chain, built from the engine's library and heard through the engine itself.
//   left    the parts (with what each runs now) and the chain presets: the project's own (edit) and the shipped ones
//           (a starting point only: AGENTS.md §1 says a shipped chain is copied, renamed and retimed, never placed as is)
//   middle  the rack: effects in order, each with its parameters (ranges from effects.json), its time range, its mix and
//           its automation; the simulated microphones of a modelled part (micpanel.js)
//   right   the preview: the stem's segment rendered by scripts/fx_engine (POST fx/preview), played against the dry stem at
//           the same level with a Dry / Wet switch; and the save, as presets/fx/<name>.json with its own character
// The browser approximations of the main mix (fx.js) stay where they are; this tab plays what the render will play.
import { api } from './api.js';
import { h, paramCtl, chainStep, BADGE } from './strip.js';
import { SUPPORT, withDefaults } from './fx.js';
import { createMicPanel } from './micpanel.js';
import { choose } from './ui.js';
import { knob, seg, fmt as skFmt } from './synthkit.js';
import { specOf, paramKnob, labelOf, unitOf } from './rackkit.js';
import { ensureName } from './naming.js';

const AUTO_MS = 450;          // a change re-renders the preview this long after the last edit
const MAX_SEG = 30;           // fxpanel.MAX_PREVIEW_S on the API
const clone = (x) => JSON.parse(JSON.stringify(x));
const fmt = (s) => (s == null ? '' : `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, '0')}`);
const rmsDb = (b) => {
  if (!b) return null;
  let acc = 0, n = 0;
  for (let c = 0; c < b.numberOfChannels; c++) { const d = b.getChannelData(c); for (let i = 0; i < d.length; i += 4) { acc += d[i] * d[i]; n++; } }
  return n ? 10 * Math.log10(acc / n + 1e-12) : null;
};

export function createFxPanel(el, cb) {
  const S = () => cb.session();
  const state = { track: null, chain: [], from: null, seg: null, dry: null, wet: null, hearing: 'wet', src: null, t0: 0, off: 0,
    loop: true, auto: true, busy: false, problems: [], ms: null, dirty: false, chains: null, name: '', character: '', assign: true };
  let timer = null, raf = 0;
  el.classList.add('fxp');
  const left = h('div', { class: 'fxp-col fxp-left' }), mid = h('div', { class: 'fxp-col fxp-mid' }), right = h('div', { class: 'fxp-col fxp-right' });
  el.append(left, mid, right);
  const mics = createMicPanel(cb);

  // ---------------------------------------------------------------- what a part runs now
  const tr = () => (S() ? S().tracks.find((t) => t.name === state.track) : null);
  function currentChain(t) {
    const raw = t.fx_mix_raw;
    if (typeof raw === 'string') {
      const c = (state.chains || []).find((x) => x.name === raw);
      return { chain: c ? clone(c.chain) : clone(t.fx_mix || []), from: raw, origin: c ? c.origin : null };
    }
    return { chain: clone(t.fx_mix || []), from: null };
  }
  function load(t) {
    stop();
    state.track = t ? t.name : null; state.wet = null; state.dry = null; state.dirty = false; state.problems = [];
    if (t) {
      const c = currentChain(t);
      state.chain = c.chain; state.from = c.from;
      state.name = c.origin === 'project' ? c.from : ''; state.character = c.origin === 'project' ? ((state.chains.find((x) => x.name === c.from) || {}).character || '') : '';
      if (!state.seg) state.seg = defaultSeg();
    }
    draw();
  }
  function defaultSeg() {
    const s = S(), lp = cb.loop && cb.loop();
    if (lp && lp.b > lp.a) return { a: lp.a, b: Math.min(lp.b, lp.a + MAX_SEG) };
    const now = cb.now ? cb.now() : 0;
    const sec = (s.sections || []).find((x) => now >= x.start_s && (x.end_s == null || now < x.end_s));
    if (sec) return { a: sec.start_s, b: Math.min(sec.end_s ?? s.duration_s, sec.start_s + MAX_SEG) };
    return { a: 0, b: Math.min(s.duration_s || 12, 12) };
  }

  // ---------------------------------------------------------------- left: parts + chains
  function drawLeft() {
    const s = S();
    const parts = h('div', { class: 'fxp-parts' }, ...s.tracks.map((t) => {
      const n = (t.fx_preset || []).length + (t.fx_shared || []).reduce((a, x) => a + x.chain.length, 0) + (t.fx_mix || []).length;
      const raw = typeof t.fx_mix_raw === 'string' ? t.fx_mix_raw : null;
      return h('button', { class: `fxp-part ${t.name === state.track ? 'on' : ''}`, title: `${t.instrument} · ${t.role || ''}`,
        onclick: () => { cb.select(t); load(t); } },
      h('span', { class: 'dot', style: `background:${cb.colorOf(t)}` }), h('span', { class: 'nm' }, t.name),
      h('span', { class: 'ct' }, raw || (n ? `${n} fx` : 'dry')));
    }));
    const lib = state.chains || [];
    const own = lib.filter((c) => c.origin === 'project'), shipped = lib.filter((c) => c.origin === 'shipped'), mine = lib.filter((c) => c.origin === 'library');
    const chainBtn = (c) => h('button', { class: 'fxp-chain', title: c.character, onclick: () => startFrom(c) },
      h('b', {}, c.name.replace(/_/g, ' ')), h('span', {}, c.character));
    left.replaceChildren(
      h('div', { class: 'ds-h' }, 'Parts'), parts,
      h('div', { class: 'ds-h' }, `This project's chains (${own.length})`),
      own.length ? h('div', { class: 'fxp-chains' }, ...own.map(chainBtn)) : h('div', { class: 'fxp-hint' }, 'None yet. Build one in the rack and save it.'),
      mine.length ? h('div', { class: 'ds-h' }, `My library (${mine.length})`) : '',
      mine.length ? h('div', { class: 'fxp-chains' }, ...mine.map(chainBtn)) : '',
      h('details', { class: 'fxp-ship' }, h('summary', {}, `Shipped starting points (${shipped.length})`),
        h('div', { class: 'fxp-hint' }, 'Loading one copies it into the rack, timed to the segment. Save it under its own name, with your own character.'),
        h('div', { class: 'fxp-chains' }, ...shipped.map(chainBtn))));
  }
  function startFrom(c) {
    if (!tr()) return cb.toast('Choose a part first', true);
    const s = S(), seg = state.seg || defaultSeg();
    const steps = c.relative ? c.chain.map((st) => {
      const o = Object.assign({}, st), span = seg.b - seg.a;
      if ('at' in o) { o.start_s = +(seg.a + o.at * span).toFixed(2); delete o.at; }
      if ('from' in o || 'to' in o) { o.start_s = +(seg.a + (o.from ?? 0) * span).toFixed(2); o.end_s = +(seg.a + (o.to ?? 1) * span).toFixed(2); delete o.from; delete o.to; }
      return o;
    }) : c.chain.map((st) => chainStep(st, s, seg.a));
    state.chain = clone(steps);
    if (c.origin === 'project') { state.name = c.name; state.character = c.character; state.from = c.name; }
    else { state.name = `${state.track}_${c.name}`.replace(/[^a-z0-9_]/g, '_').slice(0, 40); state.character = ''; state.from = c.name; }
    changed();
  }

  // ---------------------------------------------------------------- middle: the rack
  function drawMid() {
    const t = tr(), lib = cb.library();
    if (!t) { mid.replaceChildren(h('div', { class: 'ds-empty' }, h('b', {}, 'Effects, through the engine'), h('p', {}, 'Choose a part on the left. Its chain is rendered by the fx engine on the part\'s stem, so the preview is what the render will do.'))); return; }
    const fixed = [...(t.fx_preset || []).map((fx) => ({ fx, from: 'instrument preset' })),
      ...(t.fx_shared || []).flatMap((x) => x.chain.map((fx) => ({ fx, from: `mix fx "${x.key}"` })))];
    const add = h('select', { class: 'fxp-add', onchange: (e) => {
      const v = e.target.value; e.target.value = '';
      if (!v) return;
      const seg = state.seg || defaultSeg();
      state.chain.push({ type: v, start_s: +seg.a.toFixed(2), end_s: +seg.b.toFixed(2) }); changed();
    } }, h('option', { value: '' }, '+ Add an effect…'),
    ...groups(lib).map(([g, names]) => h('optgroup', { label: g }, ...names.map((n) => h('option', { value: n, title: lib.effects[n].character || '' }, n.replace(/_/g, ' '))))));
    mid.replaceChildren(
      h('div', { class: 'fxp-rackhead' }, h('b', {}, t.name), h('span', { class: 'sub' }, t.instrument),
        state.from ? h('span', { class: 'fxp-from', title: 'the chain this rack started from' }, `from ${state.from}`) : '',
        h('div', { class: 'grow' }), add,
        h('button', { title: 'Empty the rack (the part plays dry)', onclick: () => { state.chain = []; changed(); } }, 'Clear')),
      fixed.length ? h('details', { class: 'fxp-fixed' }, h('summary', {}, `${fixed.length} effect(s) set elsewhere run before this rack`),
        ...fixed.map(({ fx, from }) => h('div', { class: 'fxp-ro' }, h('b', {}, fx.type.replace(/_/g, ' ')), ` · ${from}`))) : '',
      h('div', { class: 'fxp-rack' }, ...(state.chain.length ? state.chain.map((fx, i) => card(fx, i, lib))
        : [h('div', { class: 'fxp-hint' }, 'Dry. That is a decision too: the fx plan in STATUS.md says why.')])),
      mics.el);
    mics.setTrack(t, state.seg);
  }
  function groups(lib) {
    const g = { 'Heard live in the mix': [], 'Close in the mix': [], 'Engine only': [] };
    for (const n of Object.keys(lib.effects).sort()) {
      if (n === 'external' || n === 'custom') continue;          // a plugin file or code: not something a panel offers
      g[{ live: 'Heard live in the mix', approx: 'Close in the mix' }[SUPPORT[n]] || 'Engine only'].push(n);
    }
    return Object.entries(g).filter(([, v]) => v.length);
  }
  // one effect as a module of the rack: its numbers as knobs (the library's ranges and units), its choices as a row, an
  // automated number as a "from → to" pair, its time range and mix; fold, bypass, drag the header to reorder
  const folded = new WeakSet();
  let dragFrom = null;
  function card(fx, i, lib) {
    const meta = lib.effects[fx.type] || { params: {} };
    const full = withDefaults(fx, lib);
    const sup = SUPPORT[fx.type] || 'offline', [btxt, btitle] = BADGE[sup];
    const auto = fx.automate || {};
    const knobs = [], picks = [], others = [];
    const numSpec = (k, m) => specOf(k, m.default ?? m.min, { range: [m.min, m.max], unit: m.unit || unitOf(k), help: m.text || '', label: labelOf(k) });
    for (const [k, m] of Object.entries(meta.params || {})) {
      const numeric = m.min != null && m.max != null && !m.choices && m.type !== 'list' && m.type !== 'object' && m.type !== 'string';
      if (!numeric) {
        if (m.choices) picks.push(h('label', { class: 'rk-pick', title: `${k}: ${m.text || ''}` }, h('span', { class: 'rk-pl' }, labelOf(k)),
          h('select', { onchange: (e) => { if (e.target.value === String(m.default)) delete fx[k]; else fx[k] = e.target.value; changed(false); } }, ...m.choices.map((c) => h('option', { value: c, selected: c === full[k] }, String(c).replace(/_/g, ' '))))));
        else others.push(paramCtl(k, m, full[k], (val) => { if (val === undefined) delete fx[k]; else fx[k] = val; changed(false); }));
        continue;
      }
      const sp = numSpec(k, m), a = auto[k];
      const autoBtn = meta.automatable ? h('button', { class: `fxp-auto ${a ? 'on' : ''}`, title: a ? 'Stop automating this parameter' : 'Automate: move it from one value to another across the effect\'s time range',
        onclick: () => { fx.automate = Object.assign({}, fx.automate); if (a) delete fx.automate[k]; else fx.automate[k] = { from: full[k] ?? m.default ?? m.min, to: m.max, curve: 'linear' };
          if (!Object.keys(fx.automate).length) delete fx.automate; changed(); } }, '⤴') : null;
      if (a) {
        const end = (key, lab) => knob({ label: `${sp.label} ${lab}`, value: a[key], def: a[key], min: m.min, max: m.max, unit: sp.unit, help: `${sp.help}\nAutomated: the value at the ${key === 'from' ? 'start' : 'end'} of the effect's time range`, size: 34, log: sp.log,
          onChange: (v) => { a[key] = v; changed(false); } });
        knobs.push(h('div', { class: 'fxp-kw auto' }, h('div', { class: 'sk-row' }, end('from', '▸'), end('to', '◂')),
          h('div', { class: 'sk-row' }, seg([['linear', 'lin'], ['exp', 'exp']], a.curve || 'linear', (c) => { a.curve = c; changed(); }, 'How it moves'), autoBtn)));
      } else {
        knobs.push(h('div', { class: 'fxp-kw' }, paramKnob({ obj: fx, key: k, spec: Object.assign({}, sp, { def: m.default ?? sp.def }), size: 38, onChange: () => changed(false) }), autoBtn));
      }
    }
    const mixM = lib.common.mix;
    knobs.push(h('div', { class: 'fxp-kw mix' }, paramKnob({ obj: fx, key: 'mix', spec: specOf('mix', mixM.default ?? 1, { range: [mixM.min ?? 0, mixM.max ?? 1], help: mixM.text || 'Dry / wet', label: 'Mix' }), size: 38, onChange: () => changed(false) })));
    const secs = S().sections || [];
    const when = h('div', { class: 'fxp-when' }, h('span', { class: 'lbl' }, 'When'),
      h('input', { type: 'number', class: 'num', step: 0.1, min: 0, value: fx.start_s ?? '', placeholder: '0', title: 'start_s', onchange: (e) => { setNum(fx, 'start_s', e.target.value); changed(false); } }), '→',
      h('input', { type: 'number', class: 'num', step: 0.1, min: 0, value: fx.end_s ?? '', placeholder: 'end', title: 'end_s (empty: to the end)', onchange: (e) => { setNum(fx, 'end_s', e.target.value); changed(false); } }), 's',
      secs.length ? h('select', { title: 'Take the times from a section', onchange: (e) => { const s = secs[+e.target.value]; if (s) { fx.start_s = +s.start_s.toFixed(2); if (s.end_s != null) fx.end_s = +(+s.end_s).toFixed(2); changed(); } } },
        h('option', { value: '' }, 'section…'), ...secs.map((s, j) => h('option', { value: j }, s.name))) : '');
    const n = state.chain.length, fold = folded.has(fx);
    const head = h('div', { class: 'fxp-chead', draggable: 'true', title: 'Drag to move this effect in the chain' },
      h('button', { class: 'fxp-fold', title: fold ? 'Show the controls' : 'Fold', onclick: () => { if (fold) folded.delete(fx); else folded.add(fx); drawMid(); } }, fold ? '▸' : '▾'),
      h('span', { class: 'idx' }, i + 1),
      h('b', { title: meta.character || '' }, fx.type.replace(/_/g, ' ')),
      h('span', { class: `badge ${sup}`, title: `In the main mix: ${btitle}. This tab always plays the engine.` }, btxt),
      fold ? h('span', { class: 'sub fxp-sum' }, Object.keys(meta.params || {}).filter((k) => k in fx).map((k) => `${labelOf(k)} ${typeof fx[k] === 'number' ? fmt2(fx[k], numSpec(k, meta.params[k]).unit) : fx[k]}`).slice(0, 4).join(' · ')) : null,
      h('div', { class: 'grow' }),
      h('button', { title: 'Bypass while previewing (a bypassed effect is not saved)', class: `fxp-byp ${fx._bypass ? 'on' : ''}`, onclick: () => { fx._bypass = !fx._bypass; changed(); } }, '⏻'),
      h('button', { title: 'Move earlier', disabled: i === 0, onclick: () => { [state.chain[i - 1], state.chain[i]] = [state.chain[i], state.chain[i - 1]]; changed(); } }, '↑'),
      h('button', { title: 'Move later', disabled: i === n - 1, onclick: () => { [state.chain[i + 1], state.chain[i]] = [state.chain[i], state.chain[i + 1]]; changed(); } }, '↓'),
      h('button', { title: 'Duplicate', onclick: () => { state.chain.splice(i + 1, 0, clone(fx)); changed(); } }, '⧉'),
      h('button', { title: 'Remove', onclick: () => { state.chain.splice(i, 1); changed(); } }, '×'));
    const box = h('div', { class: `fxp-card ds-card sk-module fx-${sup} ${fx._bypass ? 'off' : ''}`, 'data-i': i }, head,
      fold ? null : h('div', { class: 'fxp-char' }, meta.character || ''),
      fold ? null : h('div', { class: 'fxp-body' }, picks.length ? h('div', { class: 'rk-picks' }, ...picks) : null,
        h('div', { class: 'sk-knobs fxp-knobs' }, ...knobs), others.length ? h('div', { class: 'fxp-params' }, ...others) : null, when));
    head.addEventListener('dragstart', (e) => { dragFrom = i; e.dataTransfer.effectAllowed = 'move'; box.classList.add('dragging'); });
    head.addEventListener('dragend', () => { dragFrom = null; box.classList.remove('dragging'); });
    box.addEventListener('dragover', (e) => { if (dragFrom == null || dragFrom === i) return; e.preventDefault(); box.classList.add('dropto'); });
    box.addEventListener('dragleave', () => box.classList.remove('dropto'));
    box.addEventListener('drop', (e) => { e.preventDefault(); if (dragFrom == null || dragFrom === i) return; const [x] = state.chain.splice(dragFrom, 1); state.chain.splice(i, 0, x); dragFrom = null; changed(); });
    return box;
  }
  const fmt2 = (v, u) => skFmt(v, u);
  const setNum = (o, k, v) => { if (v === '' || v == null) delete o[k]; else o[k] = +v; };

  // ---------------------------------------------------------------- right: preview + save
  const wave = h('canvas', { class: 'fxp-wave', title: 'Grey: the dry stem. Colour: through the chain. Click to play from there.' });
  wave.addEventListener('pointerdown', (e) => {
    if (!state.dry) return;
    const r = wave.getBoundingClientRect(), f = (e.clientX - r.left) / r.width;
    play(f * state.dry.duration);
  });
  function drawRight() {
    const t = tr();
    if (!t) { right.replaceChildren(); return; }
    const s = S(), seg = state.seg;
    const secs = s.sections || [];
    const hasStem = !!cb.stemBuffer(t.name);
    const segRow = h('div', { class: 'fxp-seg' },
      h('label', { class: 'ds-f' }, 'From', h('input', { type: 'number', class: 'ds-num', step: 0.1, min: 0, value: +seg.a.toFixed(2), onchange: (e) => setSeg(+e.target.value, seg.b) })),
      h('label', { class: 'ds-f' }, 'To', h('input', { type: 'number', class: 'ds-num', step: 0.1, min: 0, value: +seg.b.toFixed(2), onchange: (e) => setSeg(seg.a, +e.target.value) })),
      h('label', { class: 'ds-f' }, 'Section', h('select', { onchange: (e) => { const x = secs[+e.target.value]; if (x) setSeg(x.start_s, x.end_s ?? s.duration_s); } },
        h('option', { value: '' }, '—'), ...secs.map((x, j) => h('option', { value: j }, x.name)))),
      h('button', { title: 'Use the loop region (or the section under the playhead)', onclick: () => { const d = (state.seg = null, defaultSeg()); setSeg(d.a, d.b); } }, 'Loop'));
    const ab = h('div', { class: 'fxp-ab' },
      h('button', { class: `big ${state.src ? 'on' : ''}`, disabled: !hasStem, title: 'Render through the engine and play (Space in this tab)', onclick: () => (state.src ? stop() : render(true)) }, state.src ? '■ Stop' : '▶ Preview'),
      h('div', { class: 'seg2' },
        h('button', { class: state.hearing === 'dry' ? 'on' : '', title: 'Hear the stem without this rack', onclick: () => hear('dry') }, 'Dry'),
        h('button', { class: state.hearing === 'wet' ? 'on' : '', title: 'Hear it through the rack', onclick: () => hear('wet') }, 'Wet')),
      h('label', { class: 'chk', title: 'Repeat the segment' }, h('input', { type: 'checkbox', checked: state.loop, onchange: (e) => { state.loop = e.target.checked; if (state.src) play(pos()); } }), 'loop'),
      h('label', { class: 'chk', title: 'Re-render a moment after each change' }, h('input', { type: 'checkbox', checked: state.auto, onchange: (e) => { state.auto = e.target.checked; } }), 'auto'));
    const dDb = rmsDb(state.dry), wDb = rmsDb(state.wet);
    const meters = h('div', { class: 'fxp-meter' },
      h('span', {}, `dry ${dDb == null ? '—' : dDb.toFixed(1)} dB`), h('span', {}, `wet ${wDb == null ? '—' : wDb.toFixed(1)} dB`),
      h('span', { class: Math.abs((wDb ?? 0) - (dDb ?? 0)) > 3 ? 'warn' : '' , title: 'A chain that changes the level as well as the colour makes an A/B unfair; the mixer level-matches nothing here' },
        wDb != null && dDb != null ? `Δ ${(wDb - dDb >= 0 ? '+' : '')}${(wDb - dDb).toFixed(1)} dB` : ''),
      h('span', { class: 'sub' }, state.busy ? 'rendering…' : state.ms != null ? `engine ${state.ms} ms` : ''));
    const probs = state.problems.length ? h('div', { class: 'fxp-probs' }, ...state.problems.map((p) => h('div', { class: 'ds-p' }, p))) : '';
    const save = h('div', { class: 'fxp-save' },
      h('div', { class: 'ds-h' }, 'Save as a project chain'),
      h('label', { class: 'ds-f wide' }, 'Name', h('input', { value: state.name, placeholder: `${t.name}_build`, oninput: (e) => { state.name = e.target.value.trim(); } })),
      h('label', { class: 'ds-f wide' }, 'Character (one sentence: what it does to this part, here)',
        h('textarea', { rows: 2, value: state.character, oninput: (e) => { state.character = e.target.value; } })),
      h('label', { class: 'chk' }, h('input', { type: 'checkbox', checked: state.assign, onchange: (e) => { state.assign = e.target.checked; } }), `play it on ${t.name} (mix preset fx)`),
      h('div', { class: 'ds-row' },
        h('button', { class: 'primary', onclick: () => saveChain() }, 'Save chain'),
        h('button', { title: 'Save the chain to your own library (~/.config/music-generator/presets/fx/), read by every project. No part is changed.', onclick: () => saveChain('library') }, 'Save to my library'),
        h('button', { title: 'Put this rack on the part in the session (the main mix plays its browser approximation; Save in the bar writes it)', onclick: () => cb.applyToPart(t, state.chain.filter((x) => !x._bypass).map(strip)) }, 'Use in mix')),
      state.from && !(state.chains || []).some((c) => c.name === state.from && c.origin === 'project')
        ? h('div', { class: 'fxp-hint' }, `Started from the shipped "${state.from}": it is saved as a copy under your name and character, never in place.`) : '');
    right.replaceChildren(
      h('div', { class: 'ds-h' }, 'Engine preview'),
      hasStem ? '' : h('div', { class: 'warn' }, 'This part has no rendered stem yet: render the project once, then preview here.'),
      segRow, wave, ab, meters, probs, save);
    drawWave();
  }
  const strip = (fx) => { const o = {}; for (const [k, v] of Object.entries(fx)) if (!k.startsWith('_')) o[k] = v; return o; };
  function setSeg(a, b) {
    const d = S().duration_s || b;
    a = Math.max(0, Math.min(a, d)); b = Math.max(a + 0.2, Math.min(b, d, a + MAX_SEG));
    state.seg = { a, b }; state.dry = null; state.wet = null; stop(); drawRight(); mics.setTrack(tr(), state.seg);
  }

  // ---------------------------------------------------------------- audio
  function sliceDry() {
    const t = tr(), b = t && cb.stemBuffer(t.name);
    if (!b) return null;
    const ctx = cb.ctx(), sr = b.sampleRate, i0 = Math.floor(state.seg.a * sr), i1 = Math.min(b.length, Math.floor(state.seg.b * sr));
    const out = ctx.createBuffer(2, Math.max(1, i1 - i0), sr);
    for (let c = 0; c < 2; c++) out.getChannelData(c).set(b.getChannelData(Math.min(c, b.numberOfChannels - 1)).subarray(i0, i1));
    return out;
  }
  async function render(andPlay) {
    const t = tr();
    if (!t || state.busy) { if (state.busy) state.again = andPlay || state.again; return; }
    state.busy = true; drawRight();
    const at = state.src ? pos() : 0, myTrack = t.name;
    try {
      state.dry = state.dry || sliceDry();
      const t0 = performance.now();
      const wav = await api.fx.preview(cb.pid(), { track: t.name, chain: state.chain.map(strip).filter((x, i) => !state.chain[i]._bypass), start_s: state.seg.a, end_s: state.seg.b });
      if (state.track !== myTrack) return;
      state.wet = await cb.ctx().decodeAudioData(wav);
      if (state.track !== myTrack) return;
      state.ms = Math.round(performance.now() - t0); state.problems = [];
      if (andPlay || state.src) await play(at);
    } catch (e) { if (state.track === myTrack) state.problems = [String(e.message || e)]; }
    if (state.track === myTrack) {
      state.busy = false; drawRight();
      if (state.again) { state.again = false; render(true); }
    } else state.busy = false;
  }
  function pos() {
    if (!state.src) return state.off;
    const d = state.dry ? state.dry.duration : 1, p = state.off + (cb.ctx().currentTime - state.t0);
    return state.loop ? p % d : Math.min(p, d);
  }
  async function play(at = 0) {
    if (!state.dry || !state.wet) return render(true);
    stopSources();
    cb.stopMain && cb.stopMain();
    const ctx = cb.ctx();
    if (ctx.state === 'suspended') await ctx.resume();
    const out = ctx.createGain();
    out.connect(ctx.monitor || ctx.destination);
    const mk = (buf, on) => { const s = ctx.createBufferSource(), g = ctx.createGain(); s.buffer = buf; s.loop = state.loop; g.gain.value = on ? 1 : 0; s.connect(g).connect(out); return { s, g }; };
    const dry = mk(state.dry, state.hearing === 'dry'), wet = mk(state.wet, state.hearing === 'wet');
    const when = ctx.currentTime + 0.02;
    dry.s.start(when, at); wet.s.start(when, at);
    state.src = { dry, wet, out }; state.t0 = when; state.off = at;
    dry.s.onended = () => { if (state.src && state.src.dry === dry) { state.src = null; state.off = 0; drawRight(); } };
    cancelAnimationFrame(raf); const tick = () => { drawWave(); if (state.src) raf = requestAnimationFrame(tick); }; tick();
    drawRight();
  }
  function hear(which) {
    state.hearing = which;
    if (state.src) {
      const now = cb.ctx().currentTime;
      state.src.dry.g.gain.setTargetAtTime(which === 'dry' ? 1 : 0, now, 0.008);
      state.src.wet.g.gain.setTargetAtTime(which === 'wet' ? 1 : 0, now, 0.008);
    }
    drawRight();
  }
  function stopSources() {
    if (!state.src) return;
    const { dry, wet, out } = state.src; state.src = null;
    for (const x of [dry, wet]) { x.s.onended = null; try { x.s.stop(); } catch { /* ended */ } }
    out.disconnect();
  }
  function stop() { state.off = 0; stopSources(); cancelAnimationFrame(raf); }

  function drawWave() {
    const k = devicePixelRatio || 1, W = Math.max(10, wave.clientWidth), H = Math.max(10, wave.clientHeight);
    if (wave.width !== Math.round(W * k) || wave.height !== Math.round(H * k)) { wave.width = Math.round(W * k); wave.height = Math.round(H * k); }
    const g = wave.getContext('2d'); g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, W, H);
    g.fillStyle = '#141518'; g.fillRect(0, 0, W, H);
    const env = (b, color, alpha) => {
      if (!b) return;
      const d0 = b.getChannelData(0), d1 = b.getChannelData(Math.min(1, b.numberOfChannels - 1)), step = Math.max(1, Math.floor(b.length / W));
      g.fillStyle = color; g.globalAlpha = alpha;
      for (let x = 0; x < W; x++) {
        let m = 0; const i0 = x * step;
        for (let i = i0; i < Math.min(b.length, i0 + step); i += 8) { const v = Math.max(Math.abs(d0[i]), Math.abs(d1[i])); if (v > m) m = v; }
        const y = Math.min(1, m) * (H / 2 - 2); g.fillRect(x, H / 2 - y, 1, Math.max(1, 2 * y));
      }
      g.globalAlpha = 1;
    };
    env(state.dry, '#6b7290', 0.9);
    env(state.wet, (tr() && cb.colorOf(tr())) || '#4f8cff', 0.7);
    if (!state.dry) { g.fillStyle = '#7d869f'; g.font = '11px system-ui'; g.fillText(`${fmt(state.seg && state.seg.a)} – ${fmt(state.seg && state.seg.b)}: press Preview`, 8, H / 2 + 4); }
    if (state.src && state.dry) { const x = pos() / state.dry.duration * W; g.fillStyle = '#fff'; g.fillRect(x, 0, 1, H); }
  }

  // ---------------------------------------------------------------- edits, check, save
  function changed(redraw = true) {
    state.dirty = true;
    if (redraw) { drawMid(); drawRight(); }
    clearTimeout(timer);
    const myTrack = state.track;
    timer = setTimeout(async () => {
      if (state.track !== myTrack) return;
      try { state.problems = (await api.fx.check(cb.pid(), { chain: state.chain.map(strip).filter((x, i) => !state.chain[i]._bypass) })).problems; } catch (e) { state.problems = [String(e.message || e)]; }
      if (state.track !== myTrack) return;
      if (!state.problems.length && state.auto && (state.src || state.wet)) render(false);
      else drawRight();
    }, AUTO_MS);
  }
  async function saveChain(to) {
    const t = tr();
    const where = to === 'library' ? 'library' : 'project';
    try {
      // the chain this panel opened is replaced in place; another chain of the typed name is only replaced on a yes
      const own = (state.chains || []).some((c) => c.name === state.name && c.origin === where);
      let overwrite = own && state.from === state.name && !to;
      if (own && !overwrite) {
        overwrite = !!(await choose('Replace the chain?', `${to ? 'Your library' : 'The project'} already has a chain named "${state.name}". Replace it? The old file is backed up to .ui_backups/.`,
          [{ label: 'Cancel', value: false }, { label: 'Replace', value: true, primary: true }]));
        if (!overwrite) return;
      }
      const r = await api.fx.save(cb.pid(), { name: state.name, character: state.character, chain: state.chain.filter((x) => !x._bypass).map(strip),
        derived_from: state.from && state.from !== state.name ? state.from : undefined, assign: state.assign && !to ? t.name : undefined, overwrite, to });
      if (!to) state.from = state.name;
      cb.toast(`Saved ${r.file}${state.assign && !to ? ` · ${t.name} plays it` : ''}`);
      state.dirty = false;
      state.chains = (await api.fx.chains(cb.pid())).chains; state.chains.pid = cb.pid();
      if (state.assign && !to) await cb.onSaved(t.name);
      draw();
    } catch (e) { state.problems = (e.data && e.data.problems) || String(e.message || e).split('; '); drawRight(); }
  }

  function draw() { if (!S()) return; drawLeft(); drawMid(); drawRight(); }
  el.addEventListener('keydown', (e) => {
    if (e.code === 'Space' && !/INPUT|TEXTAREA|SELECT/.test(e.target.tagName)) { e.preventDefault(); e.stopPropagation(); state.src ? stop() : render(true); drawRight(); }
  });
  el.tabIndex = -1;

  return {
    async show() {
      if (!S()) return;
      if (!state.chains || state.chains.pid !== cb.pid()) { state.chains = (await api.fx.chains(cb.pid())).chains; state.chains.pid = cb.pid(); state.seg = null; }
      const sel = cb.selected();
      if (sel && sel !== state.track) load(S().tracks.find((t) => t.name === sel));
      else if (!state.track && S().tracks.length) load(S().tracks[0]);
      else draw();
    },
    reset() { stop(); state.track = null; state.chains = null; state.seg = null; mics.reset(); left.replaceChildren(); mid.replaceChildren(); right.replaceChildren(); },
    hide() { stop(); mics.stop(); },
    select(name) { if (name !== state.track && S()) load(S().tracks.find((t) => t.name === name)); },
    // what the studio's FX view reads (a full-screen copy of this tab among the designers)
    title: () => state.name || (state.track ? `${state.track} chain` : ''),
    dirty: () => !!state.dirty,
    problems: () => state.problems,
    chain: () => state.chain,
    setChain(c) { state.chain = Array.isArray(c) ? c : []; state.dirty = true; draw(); },
    revert() { const t = tr(); if (t) load(t); },
    async save(to) {
      if (!tr()) return false;
      const nm = await ensureName(state.name, { character: state.character, chain: state.chain }, 'fx', (state.chains || []).map((c) => c.name).filter((n) => n !== state.from));
      if (!nm) return false;
      state.name = nm;
      await saveChain(to);
      return !state.dirty;
    },
  };
}
