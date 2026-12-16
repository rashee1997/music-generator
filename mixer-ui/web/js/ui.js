// ui.js - the page's small shared pieces: element lookup, toasts, the busy veil, a modal dialog, time and value text.
import { h } from './strip.js';

export const $ = (id) => document.getElementById(id);
export const fmt = (s) => `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, '0')}`;
export const short = (v) => { const s = v == null ? '—' : JSON.stringify(v); return s.length > 80 ? s.slice(0, 77) + '…' : s; };

export function toast(msg, bad, ms) {
  const t = h('div', { class: `toast ${bad ? 'bad' : ''}` }, msg);
  $('toasts').append(t); setTimeout(() => t.remove(), ms || (bad ? 7000 : 3000));
}
export function setBusy(msg) { $('busy').hidden = !msg; $('busy').textContent = msg || ''; }

export function modal(title, body, okText) {
  return new Promise((res) => {
    const d = $('modal');
    d.replaceChildren(h('h3', {}, title), body, h('div', { class: 'row end' },
      h('button', { onclick: () => { d.close(); res(false); } }, 'Cancel'),
      okText ? h('button', { class: 'primary', onclick: () => { d.close(); res(true); } }, okText) : ''));
    d.showModal();
  });
}

// A dialog with its own buttons: [{label, value, primary?, danger?}]. Resolves to the chosen value (Esc: null).
export function choose(title, body, buttons) {
  return new Promise((res) => {
    const d = $('modal');
    const done = (v) => { d.removeEventListener('cancel', onCancel); d.close(); res(v); };
    const onCancel = (e) => { e.preventDefault(); done(null); };
    d.addEventListener('cancel', onCancel);
    d.replaceChildren(h('h3', {}, title), typeof body === 'string' ? h('p', {}, body) : body, h('div', { class: 'row end' },
      ...buttons.map((b) => h('button', { class: b.primary ? 'primary' : b.danger ? 'danger' : '', onclick: () => done(b.value) }, b.label))));
    d.showModal();
    const first = d.querySelector('button.primary'); if (first) first.focus();
  });
}
