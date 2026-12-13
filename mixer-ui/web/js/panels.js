// panels.js - panels open when they are called and close with their own × : a row of view toggles in the bar, a close
// button on every panel's head, one key per panel, and the bottom panel's tabs closing it when the open tab is
// clicked again. Which panels show and their sizes stay in the workspace (workspace.js); this only changes them.
//
// Keys (outside a text field): V stage, P problems, I inspector, E note editor, X mixer, Shift+F effects, Shift+R render.

import { h } from './strip.js';
import { $ } from './ui.js';

// [id, label, key, title]: a panel of the grid, or "dock:<tab>" for a tab of the bottom panel
export const VIEWS = [
  ['stage', 'Stage', 'v', '3D stage'],
  ['issues', 'Problems', 'p', 'What clashes, crowds or bleeds'],
  ['dock:browser', 'Browser', 'B', 'Sounds and effects to put on the timeline'],
  ['dock:instruments', 'Instruments', 'N', 'Instruments for a part and free libraries to add'],
  ['dock:editor', 'Editor', 'e', 'Note editor of the selected part'],
  ['dock:mixer', 'Mixer', 'x', 'Channel strips'],
  ['dock:fx', 'FX', 'F', 'Effects rack of the selected part'],
  ['dock:pattern', 'Pattern', 'P', 'Chord lane and pattern clips of the selected part'],
  ['dock:mods', 'Modifiers', 'M', 'LFOs, steps, followers and mix macros of the selected part'],
  ['dock:render', 'Render', 'R', 'Render window and queue'],
  ['strip', 'Inspector', 'i', 'Settings of the selected part'],
];
const HEADS = { stage: '#stagewrap > .panelhead', film: '#filmwrap .panelhead', issues: '#issues > .panelhead', strip: '#strip > .panelhead' };

export function createPanels({ ws, showDock }) {
  const view = ws.view;
  const isOpen = (id) => (id.startsWith('dock:') ? !!view.dock && view.tab === id.slice(5) : !!view[id]);
  function set(id, on) {
    if (id.startsWith('dock:')) {
      const tab = id.slice(5);
      if (on) showDock(tab); else if (view.tab === tab || !tab) ws.change({ dock: 0 });
    } else ws.change({ [id]: on ? 1 : 0 });
    sync();
  }
  const toggle = (id) => set(id, !isOpen(id));

  const keyLabel = (k) => (k === k.toUpperCase() && k !== k.toLowerCase() ? `Shift+${k}` : k.toUpperCase());
  const group = h('div', { class: 'seg viewbtns', id: 'viewbtns', role: 'toolbar', 'aria-label': 'Panels' },
    ...VIEWS.map(([id, label, key, title]) => h('button', { 'data-view': id, title: `${title}: show or hide (${keyLabel(key)})`, 'aria-pressed': 'false', onclick: () => toggle(id) }, label)));
  const undo = $('undo');
  undo.parentNode.insertBefore(group, undo);
  undo.parentNode.insertBefore(h('span', { class: 'sep' }), undo);

  const closeBtn = (title, fn) => h('button', { class: 'pclose', title, 'aria-label': title, onclick: (e) => { e.stopPropagation(); fn(); } }, '×');
  function ensureClose() {
    for (const [id, sel] of Object.entries(HEADS)) {
      const head = document.querySelector(sel);
      if (head && !head.querySelector(':scope > .pclose')) head.appendChild(closeBtn(`Close ${id === 'strip' ? 'the inspector' : id === 'issues' ? 'problems' : id === 'film' ? 'the picture' : 'the stage'}`, () => set(id, false)));
    }
    const tabs = document.querySelector('#dock .dock-tabs');
    if (tabs && !tabs.querySelector(':scope > .pclose')) tabs.appendChild(closeBtn('Close the bottom panel', () => set('dock:', false)));
  }
  // the open tab clicked again closes the bottom panel (capture: before the tab's own handler opens it)
  document.querySelector('#dock .dock-tabs').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-tab]');
    if (b && view.dock && view.tab === b.dataset.tab && b.classList.contains('on')) { e.stopImmediatePropagation(); set('dock:', false); }
  }, true);

  // a double-click on the bottom panel's tab bar (not on a tab) makes it tall, and again brings it back
  document.querySelector('#dock .dock-tabs').addEventListener('dblclick', (e) => {
    if (e.target.closest('button')) return;
    ws.change({ dockF: (view.dockF || 0.4) >= 0.6 ? 0.4 : 0.65 });
  });

  function sync() {
    ensureClose();
    for (const b of group.querySelectorAll('button[data-view]')) {
      const on = isOpen(b.dataset.view);
      b.classList.toggle('on', on); b.setAttribute('aria-pressed', String(on));
    }
  }

  function key(e) {
    if (e.ctrlKey || e.metaKey || e.altKey) return false;
    const v = VIEWS.find(([, , k]) => k === e.key);
    if (!v) return false;
    e.preventDefault(); toggle(v[0]); return true;
  }

  return { sync, key, toggle, set, isOpen };
}
