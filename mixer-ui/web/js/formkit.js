// formkit.js - the small form pieces the full-screen designers share: a labelled number (with an optional range
// slider and an "auto" switch for the engine's "auto" values), a select, a text box, a checkbox and a card.
// Each piece reads its value through get() and writes through set(v); the designer decides what a change means.
import { h } from './strip.js';

const stop = (e) => e.stopPropagation();
const r2 = (v) => (v == null || v === '' || typeof v !== 'number' ? v : Math.abs(v) >= 100 ? Math.round(v * 10) / 10 : Math.round(v * 1000) / 1000);

// num(label, get, set, {min, max, step, unit, title, slider, auto: true (the value may be "auto"), placeholder})
export function num(label, get, set, o = {}) {
  const v = get(), isAuto = v === 'auto';
  const inp = h('input', { type: 'number', step: o.step ?? 'any', min: o.min, max: o.max, value: isAuto || v == null ? '' : r2(v), placeholder: o.placeholder ?? '', class: 'fk-num', disabled: isAuto || undefined });
  const rng = o.slider ? h('input', { type: 'range', min: o.min, max: o.max, step: o.step ?? 'any', value: typeof v === 'number' ? v : o.min, disabled: isAuto || undefined }) : null;
  const mark = () => inp.classList.toggle('bad', inp.value !== '' && ((o.min != null && +inp.value < o.min) || (o.max != null && +inp.value > o.max)));
  inp.addEventListener('input', () => { if (inp.value === '') { if (o.optional) set(undefined); return; } if (!isFinite(+inp.value)) return; mark(); if (rng) rng.value = inp.value; set(+inp.value); });
  inp.addEventListener('keydown', stop);
  if (rng) rng.addEventListener('input', () => { inp.value = r2(+rng.value); mark(); set(+rng.value); });
  let auto = '';
  if (o.auto) {
    const cb = h('input', { type: 'checkbox', checked: isAuto });
    cb.addEventListener('change', () => {
      if (cb.checked) { set('auto'); inp.disabled = true; inp.value = ''; if (rng) rng.disabled = true; }
      else { const nv = o.autoValue != null ? o.autoValue() : (o.min ?? 0); set(nv); inp.disabled = false; inp.value = r2(nv); if (rng) { rng.disabled = false; rng.value = nv; } }
    });
    auto = h('label', { class: 'fk-auto', title: 'Let the engine work it out from the room\'s geometry' }, cb, 'auto');
  }
  mark();
  return h('label', { class: `fk${rng ? ' fk-wide' : ''}`, title: o.title || '' }, h('span', { class: 'fk-l' }, label), h('span', { class: 'fk-c' }, rng || '', inp, o.unit ? h('i', { class: 'fk-u' }, o.unit) : '', auto));
}

export function sel(label, get, set, options, o = {}) {
  const s = h('select', {}, ...options.map((x) => (Array.isArray(x) ? h('option', { value: x[0] }, x[1]) : h('option', { value: x }, x))));
  s.value = get() ?? '';
  s.addEventListener('change', () => set(s.value));
  return h('label', { class: 'fk', title: o.title || '' }, h('span', { class: 'fk-l' }, label), h('span', { class: 'fk-c' }, s, o.after || ''));
}

export function text(label, get, set, o = {}) {
  const v = get();
  const inp = o.rows ? h('textarea', { rows: o.rows, placeholder: o.placeholder || '' }, o.lines ? (v || []).join('\n') : v ?? '')
    : h('input', { value: v ?? '', placeholder: o.placeholder || '', class: o.cls || '' });
  inp.addEventListener('input', () => set(o.lines ? inp.value.split('\n').map((x) => x.trim()).filter(Boolean) : inp.value));
  inp.addEventListener('keydown', stop);
  return h('label', { class: `fk fk-wide${o.rows ? ' fk-area' : ''}`, title: o.title || '' }, h('span', { class: 'fk-l' }, label), inp);
}

export function check(label, get, set, o = {}) {
  const cb = h('input', { type: 'checkbox', checked: !!get() });
  cb.addEventListener('change', () => set(cb.checked));
  return h('label', { class: 'fk fk-check', title: o.title || '' }, cb, h('span', {}, label));
}

export function card(title, kids, o = {}) {
  const d = h('details', { class: 'fk-card', open: o.closed ? undefined : true });
  d.append(h('summary', {}, title, o.badge ? h('span', { class: 'fk-badge' }, o.badge) : ''), ...[].concat(kids).filter(Boolean));
  return d;
}

export const db = (x) => 20 * Math.log10(Math.max(1e-9, x));
export const undb = (d) => Math.pow(10, d / 20);
