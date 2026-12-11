// mastering.js - full mastering wiring (engine: mix_defaults.mastering).
import { h } from '../strip.js';
export function masteringSection(o) {
  const ms = (o.session && ((o.session.mix || {}).mastering) || {});
  return h('details', { open: false }, h('summary', {}, 'Mastering (engine)'),
    h('div', { class: 'note' }, `profile: ${ms.profile || 'default'} · standard: ${ms.standard || '—'} · peak guard: ${ms.true_peak_write_guard_db ?? '?'} · LRA: ${ms.lra_target_lu ?? '?'} · converge: ${ms.converge ? 'on' : 'off'} · virtual bass: ${ms.virtual_bass ? 'on' : 'off'} · repair clicks: ${ms.repair_clicks ? 'on' : 'off'} · rest dip: ${ms.rest_dip ? 'on' : 'off'}`),
    h('div', { class: 'note' }, 'These ride the render; the preview approximates glue + peak only.'));
}
