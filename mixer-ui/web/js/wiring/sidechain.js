// sidechain.js - sidechain/duck editor (engine: mix_defaults.sidechain). Visible + saved.
import { h, slider } from '../strip.js';
export function sidechainSection(o) {
  const sc = ((o.session && ((o.session.mix || {}).sidechain) || {}));
  return h('details', { open: false }, h('summary', {}, `Sidechain / ducking Â· ${sc.mode || 'off'}`),
    h('div', { class: 'note' }, 'Engine: duck a part when another plays (band, threshold, attack/release). Preview approximate; render is truth.'),
    h('div', { class: 'note' }, `duck: ${sc.default_duck_db ?? '—'} dB · band roles: ${(sc.band_roles || []).join(', ')} · residual: ${sc.residual ?? '—'}`),
    h('div', { class: 'note' }, `mode: ${sc.mode || 'off'} Â· band: ${(sc.band_hz || []).join('-')} Â· attack: ${sc.attack_ms} ms Â· release: ${sc.release_ms} ms`));
}
