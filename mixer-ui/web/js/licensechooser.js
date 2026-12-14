// licensechooser.js - the person picks the output licence of a project's audio. Every choice is shown in plain words
// (references/data/licenses/output_licenses.json: what others may do, what it suits), with the engine's suggestion
// marked. The page never picks one: only the person's press writes it (POST /api/project/<p>/license, via "mixer").
// After the choice the engine's licence check comes back: a sample or soundfont whose own licence does not sit with
// the choice is a warning, and the credit lines the audio will carry are listed.
import { api } from './api.js';
import { h } from './strip.js';
import { choose, toast } from './ui.js';

let catalog = null;
export async function licenses() {
  if (!catalog) catalog = await api.licenses();
  return catalog;
}

export function licenseName(id) {
  const c = catalog && catalog.choices.find((x) => x.id === id);
  return c ? `${c.short}: ${c.name}` : id || 'Not chosen yet';
}

// -> the new manifest (and the check), or null when the person closed the dialog
export async function chooseLicense(pid, current) {
  const cat = await licenses();
  let picked = current || null;
  const words = h('input', { placeholder: 'optional: why, in your own words', spellcheck: 'false' });
  words.addEventListener('keydown', (e) => e.stopPropagation());
  const rows = cat.choices.map((c) => {
    const radio = h('input', { type: 'radio', name: 'outlic', value: c.id, checked: c.id === current });
    radio.addEventListener('change', () => { picked = c.id; });
    return h('label', { class: `lc-row${c.id === cat.recommended ? ' lc-rec' : ''}` }, radio,
      h('span', { class: 'lc-text' },
        h('b', {}, c.name, c.id === cat.recommended ? h('span', { class: 'lc-badge' }, ' suggested') : ''),
        h('span', { class: 'sub' }, ` ${c.short}`),
        h('span', { class: 'lc-plain' }, c.plain),
        c.best_for ? h('span', { class: 'sub lc-for' }, `Suits: ${c.best_for}`) : ''));
  });
  const body = h('div', { class: 'lc' },
    h('p', {}, 'Under what terms may the audio this project makes go out? You choose; nothing is picked for you.'),
    cat.recommended_why ? h('div', { class: 'note' }, `Suggested: ${licenseName(cat.recommended)}. ${cat.recommended_why}`) : '',
    h('div', { class: 'lc-list' }, ...rows), h('label', { class: 'fk fk-wide' }, h('span', { class: 'fk-l' }, 'Your words'), h('span', { class: 'fk-c' }, words)));
  const r = await choose('Output licence', body, [{ label: 'Cancel', value: null }, { label: 'Use this licence', value: 'ok', primary: true }]);
  if (r !== 'ok') return null;
  if (!picked) { toast('Pick one of the licences first', true); return null; }
  try {
    const res = await api.setLicense(pid, picked, words.value.trim());
    toast(`Output licence: ${licenseName(picked)}`);
    return res;
  } catch (e) { toast(e.message, true); return null; }
}
