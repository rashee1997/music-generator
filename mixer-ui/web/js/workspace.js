// workspace.js - which panels show and how big they are, as named layouts (the pattern of an image editor's
// Window > Workspace menu): five built-in layouts, the user's own saved ones, "Save current as…", "Reset" and a
// checkbox per panel. The timeline is the one panel that never hides. Sizes are fractions of the window, so a layout
// fits any screen it is opened on; app.js layout() turns them into the grid.

import { h } from './strip.js';

export const PRESETS = [
  { id: 'mix', label: 'Mix', hint: 'Stage, problems, timeline and inspector',
    v: { stage: 1, issues: 1, strip: 1, dock: 0, tab: 'editor', topF: 0.5, dockF: 0.38 } },
  { id: 'arrange', label: 'Arrange', hint: 'Timeline over the note editor, inspector at the side',
    v: { stage: 0, issues: 0, strip: 1, dock: 1, tab: 'editor', topF: 0.45, dockF: 0.45 } },
  { id: 'console', label: 'Console', hint: 'Timeline over the channel strips',
    v: { stage: 0, issues: 0, strip: 1, dock: 1, tab: 'mixer', topF: 0.45, dockF: 0.5 } },
  { id: 'timeline', label: 'Timeline', hint: 'Only the timeline, for editing on a small screen',
    v: { stage: 0, issues: 0, strip: 0, dock: 0, tab: 'editor', topF: 0.45, dockF: 0.4 } },
  { id: 'film', label: 'Film', hint: 'The picture over the timeline, the film\'s lanes and the cut review below',
    v: { stage: 0, film: 1, issues: 0, strip: 0, dock: 1, tab: 'picture', topF: 0.45, dockF: 0.3 } },
  { id: 'focus', label: 'Focus', hint: 'The timeline and the inspector; every other panel opens when you call it',
    v: { stage: 0, film: 0, issues: 0, strip: 1, dock: 0, tab: 'editor', topF: 0.45, dockF: 0.4 } },
];
// a first visit starts in Focus: panels open from the bar's view buttons, their keys, or a double-click on a part
const FIRST = 'focus';
export const PANELS = [['stage', '3D stage'], ['film', 'Picture'], ['issues', 'Problems'], ['dock', 'Bottom panel'], ['strip', 'Inspector']];
const KEYS = ['stage', 'film', 'issues', 'strip', 'dock', 'tab', 'topF', 'dockF', 'stripW', 'issuesW'];
const load = (k, d) => { try { return Object.assign(d, JSON.parse(localStorage.getItem(k) || '{}')); } catch { return d; } };
const pick = (v) => Object.fromEntries(KEYS.filter((k) => v[k] != null).map((k) => [k, v[k]]));

export function createWorkspace(menu, onApply) {
  const custom = load('mixer.layouts', {});
  const saved = load('mixer.view', {});
  const first = PRESETS.find((p) => p.id === FIRST);
  const view = Object.assign({ name: FIRST, custom: false, dirty: false, stripW: 320, issuesW: 260 }, first.v, saved);
  const summary = menu.querySelector('summary'), body = menu.querySelector('.menubody');

  const store = () => { localStorage.setItem('mixer.view', JSON.stringify(view)); localStorage.setItem('mixer.layouts', JSON.stringify(custom)); };
  const base = () => (view.custom ? custom[view.name] : (PRESETS.find((p) => p.id === view.name) || PRESETS[0]).v);
  const label = () => (view.custom ? view.name : (PRESETS.find((p) => p.id === view.name) || PRESETS[0]).label);

  function apply(name, isCustom) {
    const v = isCustom ? custom[name] : (PRESETS.find((p) => p.id === name) || PRESETS[0]).v;
    if (!v) return;
    Object.assign(view, v, { name, custom: !!isCustom, dirty: false });
    store(); render(); onApply(view, true);
  }
  // a panel toggle or a splitter: the layout keeps its name and shows it was changed (Reset brings it back)
  function change(patch) { Object.assign(view, patch, { dirty: true }); store(); render(); onApply(view, false); }
  function saveAs() {
    const name = (prompt('Name for this layout:', view.custom ? view.name : '') || '').trim();
    if (!name) return;
    if (PRESETS.some((p) => p.label.toLowerCase() === name.toLowerCase())) { alert(`"${name}" is a built-in layout: choose another name.`); return; }
    if (custom[name] && !confirm(`Replace your layout "${name}"?`)) return;
    custom[name] = pick(view); Object.assign(view, { name, custom: true, dirty: false }); store(); render();
  }
  function remove(name) {
    if (!confirm(`Delete your layout "${name}"?`)) return;
    delete custom[name];
    if (view.custom && view.name === name) Object.assign(view, { name: 'mix', custom: false, dirty: true });
    store(); render();
  }

  function render() {
    summary.textContent = `${label()}${view.dirty ? ' *' : ''} ▾`;
    summary.title = 'Layout: choose a built-in or a saved layout, save your own, show or hide panels';
    const item = (txt, on, hint, click, extra) => h('div', { class: 'lm-row' },
      h('button', { class: `lm-item ${on ? 'on' : ''}`, title: hint || '', onclick: () => { menu.open = false; click(); } },
        h('span', { class: 'lm-check' }, on ? '✓' : ''), txt), extra || '');
    const presets = PRESETS.map((p, i) => item(h('span', {}, p.label, h('span', { class: 'lm-key' }, `Alt+${i + 1}`)),
      !view.custom && view.name === p.id, p.hint, () => apply(p.id, false)));
    const mine = Object.keys(custom).sort().map((n) => item(n, view.custom && view.name === n, 'Your saved layout', () => apply(n, true),
      h('button', { class: 'lm-del', title: `Delete "${n}"`, onclick: (e) => { e.stopPropagation(); remove(n); } }, '✕')));
    const panels = PANELS.map(([k, txt]) => h('label', { class: 'lm-panel' },
      h('input', { type: 'checkbox', checked: !!view[k], onchange: (e) => change({ [k]: e.target.checked ? 1 : 0 }) }), txt));
    body.replaceChildren(
      h('div', { class: 'lm-head' }, 'Layouts'), ...presets,
      ...(mine.length ? [h('div', { class: 'lm-head' }, 'Yours'), ...mine] : []),
      h('div', { class: 'lm-sep' }),
      item('Save current layout as…', false, 'Keep the panels and sizes you have now under a name', saveAs),
      item(`Reset "${label()}"`, false, 'Back to how this layout was saved', () => apply(view.name, view.custom)),
      h('div', { class: 'lm-sep' }),
      h('div', { class: 'lm-head' }, 'Panels'),
      h('label', { class: 'lm-panel dis', title: 'The timeline is always shown' }, h('input', { type: 'checkbox', checked: true, disabled: true }), 'Timeline'),
      ...panels);
    if (!base()) Object.assign(view, { name: 'mix', custom: false });
  }
  render();
  return {
    get view() { return view; },
    apply, change,
    // Alt+1..6 picks a built-in layout
    key(e) {
      if (!e.altKey || e.ctrlKey || e.metaKey) return false;
      const i = '123456'.indexOf(e.key); if (i < 0) return false;
      e.preventDefault(); apply(PRESETS[i].id, false); return true;
    },
    setTab(tab) { view.tab = tab; store(); },
  };
}
