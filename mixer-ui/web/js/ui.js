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

// A preview's sound ends where it falls silent: an engine render can carry seconds of silent tail, so the button would
// keep saying Stop long after the sound is gone. startPreview plays a source to that point and always runs its ended
// handler (also if the browser drops the event), so every Hear / Play button goes back from Stop once the sound stops.
const ENDS = new WeakMap();
export function audibleEnd(buf) {
  if (ENDS.has(buf)) return ENDS.get(buf);
  let peak = 0;
  for (let c = 0; c < buf.numberOfChannels; c++) { const d = buf.getChannelData(c); for (let i = 0; i < d.length; i++) { const a = Math.abs(d[i]); if (a > peak) peak = a; } }
  const thr = Math.max(Math.pow(10, -70 / 20), peak * Math.pow(10, -54 / 20));   // 54 dB under the peak, never above -70 dBFS
  let last = 0;
  for (let c = 0; c < buf.numberOfChannels; c++) { const d = buf.getChannelData(c); for (let i = d.length - 1; i > last; i--) if (Math.abs(d[i]) > thr) { last = i; break; } }
  const t = Math.min(buf.duration, (last + 1) / buf.sampleRate + 0.2);
  ENDS.set(buf, t);
  return t;
}
export function startPreview(s, when = 0) {
  if (s.loop || !s.buffer) { s.start(when); return; }
  const dur = audibleEnd(s.buffer), wait = Math.max(0, when - s.context.currentTime);
  s.start(when, 0, dur);
  setTimeout(() => { if (typeof s.onended === 'function') s.onended(); }, (wait + dur / (s.playbackRate.value || 1)) * 1000 + 300);
}
