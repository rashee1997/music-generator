// performance.js - performance presets (engine: presets/performance).
import { h } from '../strip.js';
export function performanceSection(o) {
  return h('details', { open: false }, h('summary', {}, 'Performance'),
    h('div', { class: 'note' }, 'Round-robin · key-off · mic array · takes/slur live in presets/performance/ (per-project preset files). Bundled banks carry these as banks; models declare takes.'));
}
