// engine.js - editable mix preset engine settings in the Master inspector (validated by mix_schema on Save).
import { h } from '../strip.js';

const GROUPS = [['gain_staging', 'Gain staging'], ['stereo_stage', 'Stereo stage (spaudiopy)'], ['space', 'Room depth'], ['sidechain', 'Ducking'], ['mastering', 'Mastering'],
  ['immersive', 'Immersive'], ['distance_law', 'Distance law'], ['recorded_wet', 'Recorded parts'], ['diagnostics', 'Mess thresholds']];
const label = (k) => k.replace(/_/g, ' ').replace(/\bdb\b/g, 'dB').replace(/\bhz\b/g, 'Hz').replace(/\bms\b/g, 'ms');

function summaryValue(v) {
  if (v == null) return '';
  if (Array.isArray(v)) return v.every((x) => typeof x !== 'object') ? v.join(' – ') : `${v.length} items`;
  if (typeof v === 'object') {
    const parts = Object.entries(v).map(([k, x]) => `${label(k)} ${typeof x === 'object' && x ? JSON.stringify(x) : summaryValue(x)}`);
    return parts.join(' · ');
  }
  return String(v);
}

const EDITABLE_SUBDICTS = new Set(['return', 'send_by_role', 'ref_by_role']);

export function engineSection(o) {
  const mix = (o.session && o.session.mix) || {};
  const schema = mix.schema || {};
  const ranges = schema.ranges || {};
  const enums = schema.enums || {};
  const edits = o.mixEdits || {};
  const canEdit = !!mix.path && typeof o.onMixSetting === 'function';

  const makeCtrl = (k, kk, v, schemaKey, onSet) => {
    const rng = ranges[schemaKey];
    const enm = enums[schemaKey];
    if (typeof v === 'boolean') {
      return h('input', { type: 'checkbox', checked: v, onchange: (e) => onSet(e.target.checked) });
    }
    if (enm && enm.length) {
      return h('select', { onchange: (e) => onSet(e.target.value) },
        ...enm.map((opt) => h('option', { value: opt, selected: String(v) === String(opt) }, opt)));
    }
    if (typeof v === 'number') {
      const step = Math.abs(v) < 2 && v !== 0 ? 0.05 : 0.5;
      return h('input', {
        type: 'number',
        class: 'num',
        value: Math.round(v * 1000) / 1000,
        step,
        ...(rng ? { min: rng[0], max: rng[1] } : {}),
        onchange: (e) => {
          let num = Number(e.target.value);
          if (Number.isNaN(num)) return;
          if (rng) num = Math.max(rng[0], Math.min(rng[1], num));
          onSet(num);
        },
      });
    }
    return h('input', { type: 'text', value: String(v), style: 'width:110px;', onchange: (e) => onSet(e.target.value) });
  };

  const groups = GROUPS.map(([k, name]) => {
    const baseSec = mix[k] || {};
    const editSec = edits[k] || {};
    const keys = [...new Set([...Object.keys(baseSec), ...Object.keys(editSec)])];
    const rows = [];
    for (const kk of keys) {
      const v = kk in editSec ? editSec[kk] : baseSec[kk];
      if (v == null || v === '' || kk === 'fx' || kk === 'tones' || kk === 'profiles') continue;
      const schemaKey = `${k === 'distance_law' ? 'spatial' : k}.${kk}`;

      if (canEdit && EDITABLE_SUBDICTS.has(kk) && typeof v === 'object' && !Array.isArray(v)) {
        const subMerged = Object.assign({}, baseSec[kk] || {}, editSec[kk] || {});
        for (const [sk, sv] of Object.entries(subMerged)) {
          if (sv == null || typeof sv === 'object') continue;
          const subSchemaKey = `${k}.${kk}.${sk}`;
          rows.push(h('div', { class: 'eng-row' },
            h('span', { title: subSchemaKey }, `${label(kk)}.${label(sk)}`),
            makeCtrl(k, sk, sv, subSchemaKey, (nv) => {
              const nextSub = Object.assign({}, subMerged, { [sk]: nv });
              o.onMixSetting(k, kk, nextSub);
            })));
        }
        continue;
      }

      let ctrl;
      if (!canEdit || (typeof v === 'object' && v !== null)) {
        const txt = summaryValue(v);
        if (!txt) continue;
        ctrl = h('b', { class: 'mono', title: txt }, txt);
      } else {
        ctrl = makeCtrl(k, kk, v, schemaKey, (nv) => o.onMixSetting(k, kk, nv));
      }
      rows.push(h('div', { class: 'eng-row' }, h('span', { title: schemaKey }, label(kk)), ctrl));
    }
    return rows.length ? h('div', { class: 'eng-grp' }, h('div', { class: 'eng-h' }, name), ...rows) : null;
  }).filter(Boolean);

  if (!groups.length) return '';
  return h('details', {}, h('summary', {}, canEdit ? 'Engine settings (mix preset)' : 'Engine settings (read-only)'),
    h('div', { class: 'note' }, mix.path
      ? `Saved into ${mix.path} on Save (validated by mix_schema).`
      : 'No project mix preset: settings are read-only.'),
    ...groups);
}
