// busfx.js - the effect rack of one aux or group bus, under the mixer console (mixerview.js).
//
// A bus chain has the same form as a part's (routing.js, "bus effects"): each effect from the fx library with its
// parameters (knobs with the library's ranges), its mix, its key (`sidechain`: a part or another bus that the effect
// listens to) and, when set, its time range. The render runs the chain on the summed bus; the WASM preview runs the
// effects it has (routing.previewFx: compressors, gate, delays, reverb, width, tilt), so a card says "live" or "render".
// Under the rack, the bus's sends: a level per other aux or group, before or after this bus's level.
// Every change is handed to onChange(chain, label) as one undoable routing edit; a knob hands it over when let go.
import { h, paramCtl } from './strip.js';
import { SUPPORT } from './fx.js';
import { specOf, paramKnob, labelOf, unitOf } from './rackkit.js';
import { previewFx, GAIN } from './routing.js';

// dynamics that listen to their key; every other effect with a key ducks its wet under it (fx_engine)
const KEYED = ['compressor', 'gate', 'parallel_comp', 'upward_comp'];

const clone = (x) => JSON.parse(JSON.stringify(x));

// the library's effects for the Add menu, grouped the way the FX tab groups them
export function fxChoices(lib) {
  const g = { 'Heard live in a part\'s mix': [], 'Close in a part\'s mix': [], 'Engine only': [] };
  for (const n of Object.keys((lib && lib.effects) || {}).sort()) {
    if (n === 'external' || n === 'custom') continue;              // a plugin file or code: not something a panel offers
    g[{ live: 'Heard live in a part\'s mix', approx: 'Close in a part\'s mix' }[SUPPORT[n]] || 'Engine only'].push(n);
  }
  return Object.entries(g).filter(([, v]) => v.length);
}

// o: { bus, lib, sections, parts: [names], buses: [every bus], onChange(chain, label), onSends(sends, label), onClose }
export function busFxPanel(o) {
  const { bus, lib } = o, chain = clone(bus.fx || []);
  const set = (next, label) => o.onChange(next, `${bus.name}: ${label}`);
  const add = h('select', { class: 'bfx-add', 'aria-label': `Add an effect to ${bus.name}`, onchange: (e) => {
    const v = e.target.value; e.target.value = '';
    if (v) set([...chain, { type: v }], `${v.replace(/_/g, ' ')} added`);
  } }, h('option', { value: '' }, '+ Add an effect…'),
  ...fxChoices(lib).map(([g, names]) => h('optgroup', { label: g },
    ...names.map((n) => h('option', { value: n, title: lib.effects[n].character || '' }, n.replace(/_/g, ' '))))));
  const cards = chain.map((fx, i) => card(fx, i));
  return h('div', { class: 'mx-routebox bfx', role: 'region', 'aria-label': `Effects of ${bus.name}`, 'data-bus': bus.name },
    h('div', { class: 'mx-rhead' }, h('strong', {}, `Effects · ${bus.name}`),
      h('span', { class: 'sub' }, bus.kind === 'aux' ? 'after the room, on everything sent here' : 'on the sum of the parts in this group'),
      h('span', { class: 'grow' }), add,
      chain.length ? h('button', { title: 'Remove every effect of this bus', onclick: () => set([], 'effects cleared') }, 'Clear') : '',
      h('button', { class: 'icon', title: 'Close', 'aria-label': 'Close the bus effects', onclick: () => o.onClose() }, '×')),
    cards.length ? h('div', { class: 'bfx-rack' }, ...cards)
      : h('div', { class: 'sub' }, 'No effects on this bus yet. Add one from the list: it runs on the whole bus.'),
    sendRows(),
    h('div', { class: 'sub' }, 'Effects marked live play in the preview; the others, and any time range, are heard in a render.'));

  // this bus into other auxes and groups (a loop is refused when it is saved)
  function sendRows() {
    if (!o.onSends) return '';
    const targets = (o.buses || []).filter((x) => x.name !== bus.name && ['aux', 'submix'].includes(x.kind || 'submix'));
    if (!targets.length) return '';
    const sends = clone(bus.sends || []);
    const put = (name, level, pre, label) => {
      const next = sends.filter((x) => x.bus !== name);
      if (level !== null) { const sd = { bus: name, level_db: level }; if (pre) sd.pre = true; next.push(sd); }
      o.onSends(next, `${bus.name}: ${label}`);
    };
    return h('div', { class: 'mx-rgrid bfx-sends' }, ...targets.map((b) => {
      const sd = sends.find((x) => x.bus === b.name);
      const out = h('span', { class: 'mono mx-rval' }, sd ? `${(+sd.level_db || 0).toFixed(1)} dB` : 'off');
      return h('div', { class: 'mx-rrow' }, h('span', { title: `Send ${bus.name} to ${b.name}` }, `→ ${b.name}`),
        h('input', { type: 'range', min: GAIN[0], max: GAIN[1], step: 0.5, value: sd ? sd.level_db : GAIN[0], 'aria-label': `Send ${bus.name} to ${b.name}`,
          oninput: (e) => { out.textContent = +e.target.value <= GAIN[0] ? 'off' : `${(+e.target.value).toFixed(1)} dB`; },
          onchange: (e) => put(b.name, +e.target.value <= GAIN[0] ? null : +e.target.value, sd && sd.pre, `send to ${b.name}`) }),
        out,
        h('label', { class: 'mx-pre', title: 'Before this bus\'s level: the send keeps its level when the fader moves' },
          h('input', { type: 'checkbox', checked: !!(sd && sd.pre), disabled: !sd, onchange: (e) => put(b.name, sd.level_db, e.target.checked, `send to ${b.name}`) }), 'Pre'));
    }));
  }

  function card(fx, i) {
    const meta = (lib && lib.effects && lib.effects[fx.type]) || null;
    const change = (label) => { const next = chain.slice(); next[i] = fx; set(next, label); };
    const name = fx.type.replace(/_/g, ' ');
    const knobs = [], picks = [], others = [];
    for (const [k, m] of Object.entries((meta && meta.params) || {})) {
      const numeric = m.min != null && m.max != null && !m.choices && m.type !== 'list' && m.type !== 'object' && m.type !== 'string';
      if (numeric) {
        const sp = specOf(k, m.default ?? m.min, { range: [m.min, m.max], unit: m.unit || unitOf(k), help: m.text || '', label: labelOf(k) });
        knobs.push(paramKnob({ obj: fx, key: k, spec: Object.assign({}, sp, { def: m.default ?? sp.def }), size: 36, onChange: () => change(`${name} ${labelOf(k)}`) }));
      } else if (m.choices) {
        picks.push(h('label', { class: 'rk-pick', title: `${k}: ${m.text || ''}` }, h('span', { class: 'rk-pl' }, labelOf(k)),
          h('select', { onchange: (e) => { if (e.target.value === String(m.default)) delete fx[k]; else fx[k] = e.target.value; change(`${name} ${labelOf(k)}`); } },
            ...m.choices.map((c) => h('option', { value: c, selected: c === (fx[k] ?? m.default) }, String(c).replace(/_/g, ' '))))));
      } else {
        others.push(paramCtl(k, m, fx[k] ?? m.default, (v) => { if (v === undefined) delete fx[k]; else fx[k] = v; change(`${name} ${labelOf(k)}`); }));
      }
    }
    const mixM = (lib && lib.common && lib.common.mix) || { default: 1, min: 0, max: 1 };
    knobs.push(paramKnob({ obj: fx, key: 'mix', spec: specOf('mix', mixM.default ?? 1, { range: [mixM.min ?? 0, mixM.max ?? 1], help: mixM.text || 'Dry / wet', label: 'Mix' }),
      size: 36, onChange: () => change(`${name} mix`) }));
    const num = (k, ph, title) => h('input', { type: 'number', class: 'num', step: 0.1, min: 0, value: fx[k] ?? '', placeholder: ph, title,
      onchange: (e) => { if (e.target.value === '') delete fx[k]; else fx[k] = +e.target.value; change(`${name} time`); } });
    const secs = o.sections || [];
    const when = h('div', { class: 'fxp-when' }, h('span', { class: 'lbl' }, 'When'),
      num('start_s', 'start', 'start_s (empty: from the start)'), '→', num('end_s', 'end', 'end_s (empty: to the end)'), 's',
      secs.length ? h('select', { title: 'Take the times from a section', onchange: (e) => {
        const s = secs[+e.target.value]; if (!s) return;
        fx.start_s = +(+s.start_s).toFixed(2); if (s.end_s != null) fx.end_s = +(+s.end_s).toFixed(2); else delete fx.end_s;
        change(`${name} time`);
      } }, h('option', { value: '' }, 'section…'), ...secs.map((s, j) => h('option', { value: j }, s.name))) : '',
      (fx.start_s != null || fx.end_s != null) ? h('button', { title: 'Run on the whole bus again', onclick: () => { delete fx.start_s; delete fx.end_s; change(`${name} time`); } }, 'Whole song') : '');
    const keyNames = [...(o.parts || []), ...(o.buses || []).filter((x) => x.name !== bus.name && (x.kind || 'submix') !== 'vca').map((x) => x.name)];
    const keyed = KEYED.includes(fx.type);
    const keyRow = h('div', { class: 'fxp-when' }, h('span', { class: 'lbl', title: keyed ? 'The part or bus this effect listens to instead of the bus itself' : 'The part or bus that pulls this effect\'s wet signal down while it plays' }, 'Key'),
      h('select', { 'aria-label': `Key of ${name}`, onchange: (e) => { if (e.target.value) fx.sidechain = e.target.value; else { delete fx.sidechain; delete fx.sidechain_db; } change(`${name} key`); } },
        h('option', { value: '' }, keyed ? 'This bus' : 'None'), ...keyNames.map((k) => h('option', { value: k, selected: fx.sidechain === k }, k))),
      fx.sidechain && !keyed ? h('input', { type: 'number', class: 'num', min: -40, max: 0, step: 1, value: fx.sidechain_db ?? -12, title: 'How far the wet signal dips under the key, in dB',
        onchange: (e) => { fx.sidechain_db = Math.max(-40, Math.min(0, +e.target.value || 0)); change(`${name} key depth`); } }) : '',
      fx.sidechain && !keyed ? 'dB' : '');
    const live = !!previewFx(fx);
    const n = chain.length;
    return h('div', { class: 'bfx-card ds-card sk-module', 'data-i': i },
      h('div', { class: 'fxp-chead' },
        h('span', { class: 'idx' }, i + 1),
        h('b', { title: (meta && meta.character) || '' }, name),
        live ? h('span', { class: 'badge live', title: 'Plays in the preview (its time range only in a render)' }, 'live')
          : h('span', { class: 'badge offline', title: 'This effect plays in a render, not in the preview' }, 'render'),
        h('div', { class: 'grow' }),
        h('button', { title: 'Move earlier', 'aria-label': `Move ${name} earlier`, disabled: i === 0, onclick: () => { const c = chain.slice(); [c[i - 1], c[i]] = [c[i], c[i - 1]]; set(c, `${name} moved`); } }, '↑'),
        h('button', { title: 'Move later', 'aria-label': `Move ${name} later`, disabled: i === n - 1, onclick: () => { const c = chain.slice(); [c[i + 1], c[i]] = [c[i], c[i + 1]]; set(c, `${name} moved`); } }, '↓'),
        h('button', { title: 'Duplicate', 'aria-label': `Duplicate ${name}`, onclick: () => { const c = chain.slice(); c.splice(i + 1, 0, clone(fx)); set(c, `${name} duplicated`); } }, '⧉'),
        h('button', { title: 'Remove', 'aria-label': `Remove ${name}`, onclick: () => { const c = chain.slice(); c.splice(i, 1); set(c, `${name} removed`); } }, '×')),
      meta ? h('div', { class: 'fxp-char' }, meta.character || '') : h('div', { class: 'warn' }, `"${fx.type}" is not in the fx library: the render will refuse it. Remove it or pick another.`),
      h('div', { class: 'fxp-body' },
        picks.length ? h('div', { class: 'rk-picks' }, ...picks) : '',
        h('div', { class: 'sk-knobs fxp-knobs' }, ...knobs),
        others.length ? h('div', { class: 'fxp-params' }, ...others) : '',
        keyRow,
        when));
  }
}
