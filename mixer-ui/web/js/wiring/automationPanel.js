// automationPanel.js - automation points + clip fades, persist via Save sidecars.
import { h } from '../strip.js';
export function automationSection(o) {
  const auto = o.automation || { points: (n, p) => [] };
  const t = o.track;
  const name = t ? t.name : 'Master';
  const pts = auto.points ? auto.points(name, 'vol') : [];
  return h('details', { open: false }, h('summary', {}, `Automation + fades · ${name}`),
    h('div', { class: 'note' }, pts.length ? `${pts.length} vol points: ` + pts.map((p) => `${p.t.toFixed(1)}s→${p.v.toFixed(2)}`).join(' · ') : 'No points yet — add at playhead from the Automate button.'),
    h('div', { class: 'note' }, 'Clip fades (recorded parts): in/out seconds per clip, saved with Save.'));
}
