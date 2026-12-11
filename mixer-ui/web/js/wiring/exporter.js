// exporter.js - DAWproject + versions wiring (engine: daw_export, version_manager).
import { h } from '../strip.js';
export function exportSection(o) {
  return h('div', { class: 'row' },
    h('button', { title: 'Export .dawproject (dry stems + room IR; run the OpenDAW Convolver script for reverb)', onclick: o.onDawExport || (() => {}) }, '⇩ DAWproject'),
    h('button', { title: 'List render versions', onclick: o.onVersions || (() => {}) }, 'Versions'));
}
