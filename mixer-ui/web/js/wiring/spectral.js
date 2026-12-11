// spectral.js - auto-carve (engine: mix_defaults.spectral). Visible; previews via master chain stand-in.
import { h } from '../strip.js';
export function spectralSection(o) {
  const sp = (o.session && ((o.session.mix || {}).spectral) || {});
  return h('details', { open: false }, h('summary', {}, 'Spectral carve'),
    h('div', { class: 'note' }, `profiles: ${(sp.profiles || []).join(', ') || '—'} · mid bands: ${(sp.mid_bands || []).length} · side bands: ${(sp.side_bands || []).length} · max cut: ${sp.max_auto_cut_db ?? '—'} dB · preserve: ${(sp.preserve_spectrum_roles || []).join(', ')}`),
    h('div', { class: 'note' }, 'Render applies the carve; preview shows the summed spectrum.'));
}
