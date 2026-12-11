// engine.js - the mix preset's engine settings that the render uses, read-only, exactly as the API resolved them
// (session.py `mix`). Only what the session carries is listed; nothing is shown as a placeholder. To change one, edit
// the project's mix preset (its path is named here) and render.
import { h } from '../strip.js';

const GROUPS = [['gain_staging', 'Gain staging'], ['space', 'Room depth'], ['sidechain', 'Ducking'], ['mastering', 'Mastering'],
  ['immersive', 'Immersive'], ['distance_law', 'Distance law'], ['recorded_wet', 'Recorded parts'], ['diagnostics', 'Mess thresholds']];
const label = (k) => k.replace(/_/g, ' ').replace(/\bdb\b/g, 'dB').replace(/\bhz\b/g, 'Hz').replace(/\bms\b/g, 'ms');
function value(v) {
  if (v == null) return null;
  if (typeof v === 'boolean') return v ? 'on' : 'off';
  if (typeof v === 'number') return String(Math.round(v * 1000) / 1000);
  if (Array.isArray(v)) return v.every((x) => typeof x !== 'object') ? v.join(' – ') : `${v.length} items`;
  if (typeof v === 'object') {                 // one level down, written out: "bass 0.1 · pad 0.4 …"
    const parts = Object.entries(v).map(([k, x]) => `${label(k)} ${typeof x === 'object' && x ? JSON.stringify(x) : value(x)}`);
    return parts.length ? parts.join(' · ') : null;
  }
  return String(v);
}

export function engineSection(o) {
  const mix = (o.session && o.session.mix) || {};
  const groups = GROUPS.map(([k, name]) => {
    const rows = Object.entries(mix[k] || {}).map(([kk, v]) => [kk, value(v)]).filter(([, v]) => v != null && v !== '');
    return rows.length ? h('div', { class: 'eng-grp' }, h('div', { class: 'eng-h' }, name),
      ...rows.map(([kk, v]) => h('div', { class: 'eng-row' }, h('span', {}, label(kk)), h('b', { class: 'mono', title: v }, v)))) : null;
  }).filter(Boolean);
  if (!groups.length) return '';
  return h('details', {}, h('summary', {}, 'Engine settings (read-only)'),
    h('div', { class: 'note' }, `What the render uses from the mix preset${mix.path ? ` ${mix.path}` : ''}. Edit that file to change them; the preview only approximates them.`),
    ...groups);
}
