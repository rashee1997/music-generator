// immersive.js - height / bass-head / rotation / theatrical (engine: mix_defaults.immersive).
import { h } from '../strip.js';
export function immersiveSection(o) {
  const im = (o.session && ((o.session.mix || {}).immersive) || {});
  const th = (o.session && ((o.session.mix || {}).theatrical) || {});
  return h('details', { open: false }, h('summary', {}, 'Immersive (height / bass / rotation)'),
    h('div', { class: 'note' }, `height by role: ${(Object.keys(im.height_by_role || {}).length)} · max elev: ${im.max_elevation ?? '—'} · bass-head: ${im.bass_head ? 'on' : 'off'} · rotation: ${im.rotation ? 'on' : 'off'} · hrtf: ${im.hrtf || '—'} · theatrical: ${th.enabled ? 'on' : 'off'}`),
    h('div', { class: 'note' }, 'Route (Speakers/Headphones) in the header picks which of these you hear.'));
}
