// diagnostics.js - all 10 engine diagnostics shown (not just overlap).
import { h } from '../strip.js';
export function diagnosticsSection(o) {
  const d = (o.session && ((o.session.mix || {}).diagnostics) || {});
  const rows = [['mud_db','Mud'],['harsh_db','Harsh'],['dull_db','Dull'],['overlap_db','Clash (dB)'],['overlap_bands','Clash bands'],['stem_spread_db','Stem spread'],['drum_crest_min_db','Drum crest'],['crest_min_db','Crest min'],['env_wet_db','Env wet'],['env_over_median_db','Env over median'],['lead_over_beds_db','Lead over beds']];
  return h('details', { open: false }, h('summary', {}, 'Diagnostics (all 10)'),
    h('div', { class: 'note' }, '“Is it a mess?” uses these thresholds. Measured from stems; estimated from notes until telemetry.'),
    ...rows.map(([k, label]) => h('div', { class: 'ctl' }, h('span', { class: 'lbl' }, label), h('span', {}, String(d[k] ?? '—')))));
}
