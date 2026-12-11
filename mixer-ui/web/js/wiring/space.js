// space.js - room depth: DRR / early reflections / IR / tail guard (engine: mix_defaults.space).
import { h } from '../strip.js';
export function spaceSection(o) {
  const sp = (o.session && ((o.session.mix || {}).space) || {});
  const ret = sp.return || {};
  return h('details', { open: false }, h('summary', {}, 'Room depth (DRR / ER / tail)'),
    h('div', { class: 'note' }, `DRR: ${sp.drr ?? '—'} · ER: ${sp.er ? 'on' : 'off'} · IR cache: ${sp.cache_ir ? 'on' : 'off'} · tail guard: ${sp.tail_guard_db ?? '—'} dB · return HP ${ret.highpass_hz ?? 150} / LP ${ret.lowpass_hz ?? 7500} · auto-env: ${sp.auto_env_blend ?? '—'}`));
}
