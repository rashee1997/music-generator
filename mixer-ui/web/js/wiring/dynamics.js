// dynamics.js - dynamics depth (engine: mix_defaults.dynamics).
import { h } from '../strip.js';
export function dynamicsSection(o) {
  const dyn = (o.session && ((o.session.mix || {}).dynamics) || {});
  return h('details', { open: false }, h('summary', {}, 'Dynamics (engine)'),
    h('div', { class: 'note' }, `detector: ${dyn.detector || '—'} · stereo link: ${dyn.stereo_link || '—'} · lookahead: ${dyn.lookahead_ms ?? 0} ms · multiband: ${dyn.multiband ? 'on' : 'off'} · dynamic EQ: ${dyn.dynamic_eq ? 'on' : 'off'} · parallel: ${dyn.parallel ? 'on' : 'off'}`));
}
