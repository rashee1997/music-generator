// expressive.js - GigaMIDI's expressive-performance detectors for one audition (the server's X-Expressive header,
// computed by scripts/expressive_metrics.py): NOMML, DNVR and DNODR of the notes as the humanize engine played them,
// and NOMML / DNODR of the onsets found in the dry audio (the instrument's attack moves those too). A star marks a value
// at or above the paper's threshold (Lee et al., TISMIR 2025): "the paper's detector would call this played".
import { h } from './strip.js';

const TIP = 'GigaMIDI expressive-performance detectors (Lee et al., TISMIR 2025), measured by the engine:\n'
  + 'NOMML: median metric level of the onsets, 0 = on the beat … 11 = 32nd triplet, 12 = on no grid (played).\n'
  + 'DNVR: distinct velocities / 127.  DNODR: distinct onset positions inside the beat / ticks per beat.\n'
  + 'performed = the notes as the humanize engine played them; audio = onsets found in the dry render.\n'
  + '★ = at or above the paper\'s threshold. Advisory: a detector, not a listening test.';

export function expressiveView(meta) {
  if (!meta) return null;
  const th = meta.thresholds || {};
  const star = (v, k) => (v != null && th[k] != null && v >= th[k] ? '★' : '');
  const val = (v, k, pct) => (v == null ? '—' : `${pct ? (+v).toFixed(1) + '%' : v}${star(v, k)}`);
  const kids = [h('span', { class: 'ds-xh' }, 'GigaMIDI')];
  for (const [name, m] of Object.entries(meta.performed || {})) {
    kids.push(h('span', { title: `${m.notes} notes as the humanize engine played them` },
      `${name === 'part' ? 'performed' : name}: NOMML ${val(m.nomml, 'nomml')} · DNVR ${val(m.dnvr, 'dnvr', 1)} · DNODR ${val(m.dnodr, 'dnodr', 1)}`));
  }
  const played = Object.values(meta.performed || {}).reduce((n, m) => Math.max(n, m.notes || 0), 0);
  if (meta.audio && played && (meta.audio.notes > played * 1.5 + 2 || meta.audio.notes < played * 0.5)) {
    // a swell, a tremolo or a legato line makes onsets the audio detector cannot count right: say so, show no number
    kids.push(h('span', { class: 'sub', title: 'Onset detection counts attacks. A sustained, swelling or legato sound gives far more or far fewer onsets than notes, so its audio NOMML / DNODR would measure the envelope, not the timing.' },
      `audio: ${meta.audio.notes} onsets for ${played} notes, not measured`));
  } else if (meta.audio) {
    kids.push(h('span', { title: `${meta.audio.notes} onsets found in the dry audio at ${meta.audio.onset_resolution_ms} ms resolution (no velocity in audio; DNODR is a lower bound)` },
      `audio: NOMML ${val(meta.audio.nomml, 'nomml')} · DNODR ${val(meta.audio.dnodr, 'dnodr', 1)}`));
  } else if (meta.audio_error) kids.push(h('span', { class: 'sub' }, `audio: ${meta.audio_error}`));
  return h('div', { class: 'ds-expr', title: TIP }, ...kids);
}

// a one-word summary for a takes list
export function expressiveShort(meta) {
  const m = meta && Object.values(meta.performed || {})[0];
  if (!m) return '';
  return m.nomml >= (meta.thresholds || {}).nomml ? 'played' : 'quantised';
}
