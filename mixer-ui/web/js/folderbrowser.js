// folderbrowser.js - find a project anywhere on this computer. The server lists a folder's child folders
// (GET /api/browse), each with what the engine makes of it: a valid project, one whose manifest needs an upgrade
// (opening it upgrades it), an older project that is not adopted yet (scores but no project.mgproj.json), a broken
// manifest (with its errors), a film, or a plain folder. A project made offline (by Claude Code, Codex or by hand) opens
// like any other once its manifest is valid. Resolves to the folder the person picked, or null.
import { api } from './api.js';
import { h } from './strip.js';
import { $ } from './ui.js';

const BADGE = {
  valid: ['ok', 'project'],
  needs_upgrade: ['warn', 'needs upgrade'],
  not_adopted: ['warn', 'old: not adopted'],
  broken: ['bad', 'broken'],
};
const START = 'mixer.browse';

// opts.pick: pick any folder (a sample library…): a Use this folder button, no project buttons; opts.title, opts.note
export function browseFolders(startPath, opts = {}) {
  return new Promise((resolve) => {
    const d = $('modal');
    let hidden = false, path = startPath || localStorage.getItem(START) || '';
    const list = h('div', { class: 'fb-list' }), crumbs = h('div', { class: 'fb-path' }), rootsBox = h('div', { class: 'fb-roots' });
    const where = h('input', { class: 'fb-where', spellcheck: 'false', placeholder: 'a folder path, e.g. ~/work' });
    where.addEventListener('keydown', (e) => { e.stopPropagation(); if (e.key === 'Enter') { e.preventDefault(); go(where.value.trim()); } });
    const hid = h('input', { type: 'checkbox' });
    hid.addEventListener('change', () => { hidden = hid.checked; go(path); });
    const done = (v) => { d.removeEventListener('cancel', onCancel); d.close(); resolve(v); };
    const onCancel = (e) => { e.preventDefault(); done(null); };
    d.addEventListener('cancel', onCancel);

    async function go(p) {
      list.replaceChildren(h('div', { class: 'note' }, 'Reading the folder…'));
      try {
        const r = await api.browse(p, hidden);
        path = r.path; where.value = r.path; localStorage.setItem(START, r.path);
        rootsBox.replaceChildren(...(r.roots || []).map((x) => h('button', { class: 'pill', title: x.path, onclick: () => go(x.path) }, x.label)));
        const here = r.here || {};
        const hereBadge = BADGE[here.status];
        crumbs.replaceChildren(
          r.parent ? h('button', { class: 'ds-x', title: r.parent, onclick: () => go(r.parent) }, '↑ Up') : '',
          h('b', {}, ` ${r.path} `),
          hereBadge ? h('span', { class: `fb-badge ${hereBadge[0]}` }, hereBadge[1]) : '',
          here.type === 'film' ? h('span', { class: 'fb-badge ok' }, 'film') : '',
          opts.pick ? h('button', { class: 'primary', onclick: () => done(r.path) }, 'Use this folder') :
          (here.status || here.type === 'film') ? h('button', { class: 'primary', onclick: () => done(r.path) }, here.status === 'not_adopted' ? 'Adopt…' : 'Open') : '',
          !opts.pick && !here.status && here.type !== 'film' && r.entries.some((e) => e.status === 'valid' || e.type === 'film')
            ? h('button', { title: 'List every project in this folder (it becomes a project folder)', onclick: () => done(r.path) }, 'Add all projects here') : '');
        list.replaceChildren(...(r.entries.length ? r.entries.map(row) : [h('div', { class: 'note' }, 'No folders here.')]));
      } catch (e) {
        list.replaceChildren(h('div', { class: 'note bad' }, e.message));
      }
    }

    function row(e) {
      const b = BADGE[e.status];
      const can = !opts.pick && (e.status || e.type === 'film');
      return h('div', { class: `fb-row${e.status === 'broken' ? ' fb-broken' : ''}` },
        h('button', { class: 'fb-name', title: `Look inside ${e.path}`, onclick: () => go(e.path) },
          h('span', { class: 'fb-ico' }, e.type === 'film' ? '🎬' : e.status ? '♪' : '📁'), ` ${e.name}`),
        h('span', { class: 'sub fb-title' }, e.title && e.title !== e.name ? e.title : '', e.kind ? ` · ${e.kind}` : ''),
        b ? h('span', { class: `fb-badge ${b[0]}` }, b[1]) : e.type === 'film' ? h('span', { class: 'fb-badge ok' }, 'film') : '',
        can ? h('button', { onclick: () => done(e.path) }, e.status === 'not_adopted' ? 'Adopt…' : e.status === 'broken' ? 'Details' : 'Open') : '',
        e.problems && e.problems.length ? h('ul', { class: 'fb-problems' }, ...e.problems.map((t) => h('li', {}, t))) : '');
    }

    d.replaceChildren(h('h3', {}, opts.title || 'Open a project'),
      h('p', { class: 'sub' }, opts.note || 'Any folder on this computer. A project has a project.mgproj.json; an older project (scores but no manifest) can be adopted.'),
      rootsBox, h('div', { class: 'row' }, where, h('button', { onclick: () => go(where.value.trim()) }, 'Go')),
      crumbs, list,
      h('div', { class: 'row end' }, h('label', { class: 'sub' }, hid, ' show hidden folders'), h('span', { class: 'grow' }),
        h('button', { onclick: () => done(null) }, 'Close')));
    d.classList.add('fb');
    d.addEventListener('close', () => d.classList.remove('fb'), { once: true });
    d.showModal();
    go(path);
  });
}
