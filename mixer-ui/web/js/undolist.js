// undolist.js - the undo history kept with the project, and the History menu beside Undo and Redo.
//
// createHistoryStore writes the page's unsaved edits and its undo and redo steps to the project (api/undohistory.py),
// a moment after the last change, so a reload or a closed tab loses nothing. The page puts them back when it opens the
// same project at the same version; a save clears them.
//
// createHistoryMenu fills a <details class="menu"> with the steps: the redo steps on top (greyed), the undo steps under
// them, newest first. A click on a step jumps there in one move.

import { h } from './strip.js';

export function createHistoryStore({ api, body, delay = 1200 }) {
  let timer = null, last = '', pausedUntil = 0, pid = null;
  async function flush() {
    clearTimeout(timer); timer = null;
    const b = body();
    if (!b || !b.pid) return;
    const text = JSON.stringify(b.data);
    if (b.pid === pid && text === last) return;          // nothing new since the last write
    try { await api.history.put(b.pid, b.data); pid = b.pid; last = text; } catch (e) { console.warn('undo history not kept', e); }
  }
  return {
    schedule() { if (Date.now() < pausedUntil) return; clearTimeout(timer); timer = setTimeout(flush, delay); },
    flush,
    // while a project is being opened or put back, the page's state is half-made: no write until it settles
    pause(ms = 1500) { pausedUntil = Date.now() + ms; clearTimeout(timer); timer = null; },
    resume() { pausedUntil = 0; },
    // what the server holds now, so the first write after an open is only sent when something changed
    known(p, data) { pid = p; last = data ? JSON.stringify(data) : ''; },
    async load(p) { try { return await api.history.get(p); } catch { return { found: false }; } },
  };
}

const ago = (at) => {
  if (!at) return '';
  const s = Math.max(0, Math.round((Date.now() - at) / 1000));
  if (s < 60) return `${s}s ago`;
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return new Date(at).toLocaleDateString();
};

export function createHistoryMenu(menu, { steps, jump, clear }) {
  const body = menu.querySelector('.menubody');
  function fill() {
    const { past, future } = steps();
    const row = (m, n, redo) => h('button', {
      class: `lm-item hm-step${redo ? ' hm-redo' : ''}`, title: redo ? `Redo up to here (${n} step${n > 1 ? 's' : ''})` : `Undo back to before this (${n} step${n > 1 ? 's' : ''})`,
      onclick: () => { menu.open = false; jump(redo ? n : -n); },
    }, h('span', {}, h('span', { class: 'hm-label' }, m.label || 'Edit'), h('span', { class: 'lm-key' }, ago(m.at))));
    const kids = [];
    if (future.length) {
      kids.push(h('div', { class: 'lm-head' }, `Redo (${future.length})`));
      // future is a stack: its last entry is the next redo, so the list reads top down from the furthest
      future.forEach((m, i) => kids.push(row(m, future.length - i, true)));
    }
    kids.push(h('div', { class: 'hm-now' }, past.length || future.length ? 'Now' : 'Nothing to undo yet'));
    if (past.length) {
      kids.push(h('div', { class: 'lm-head' }, `Undo (${past.length})`));
      for (let i = past.length - 1; i >= 0; i--) kids.push(row(past[i], past.length - i, false));
    }
    kids.push(h('div', { class: 'hm-foot' }, 'Kept with the project until you save. Saving starts a new history.'));
    if (past.length || future.length) kids.push(h('button', { class: 'lm-item hm-clear', title: 'Forget every step. Your unsaved changes stay as they are.', onclick: () => { menu.open = false; clear(); } }, h('span', {}, 'Clear the history')));
    body.replaceChildren(...kids);
  }
  // the summary's click comes before the menu opens and is placed, so the list is drawn at its real size
  menu.querySelector('summary').addEventListener('click', () => { if (!menu.open) fill(); });
  return { fill };
}
