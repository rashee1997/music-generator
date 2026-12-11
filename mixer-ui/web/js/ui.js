// ui.js - the page's small shared pieces: element lookup, toasts, the busy veil, a modal dialog, time and value text.
import { h } from './strip.js';

export const $ = (id) => document.getElementById(id);
export const fmt = (s) => `${Math.floor(s / 60)}:${(s % 60).toFixed(1).padStart(4, '0')}`;
export const short = (v) => { const s = v == null ? '—' : JSON.stringify(v); return s.length > 80 ? s.slice(0, 77) + '…' : s; };

export function toast(msg, bad) {
  const t = h('div', { class: `toast ${bad ? 'bad' : ''}` }, msg);
  $('toasts').append(t); setTimeout(() => t.remove(), bad ? 7000 : 3000);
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
