// rolechain.js - role chain defaults (engine: mix_defaults.role_chains). Read-only overview.
import { h } from '../strip.js';
export function roleChainSection(o) {
  const rc = (o.session && ((o.session.mix || {}).role_chains) || {});
  const roles = Object.keys(rc);
  return h('details', { open: false }, h('summary', {}, 'Role chains (15)'),
    h('div', { class: 'note' }, `${roles.length} roles: ${roles.slice(0, 8).join(', ')}${roles.length > 8 ? '…' : ''}`),
    h('div', { class: 'note' }, 'Per-track tone lives in Tone (saved); chain defaults live in the mix preset.'));
}
