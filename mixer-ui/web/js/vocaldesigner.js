// vocaldesigner.js - the Vocal designer (a full-screen studio view): a vocals preset - one singer or a choir of sections -
// edited section by section and heard through the vocal engine (designer.py, kind "vocal": render_natural renders a phrase
// with the unsaved preset, the path a render takes).
//
//   the voice      the vowel on an F1/F2 chart (the engine's own formant table; click a vowel), the register range on a
//                  keyboard, the expression and the style
//   sections       every section of the vocal engine (source, tract, vibrato, dynamics, ensemble, ...) with the engine's
//                  defaults shown as placeholders and its clamp ranges as limits: a value set here overrides the default
//   choir layers   the ensemble's sections (who sings at which dynamic, shifted, with which vowel and overrides)
// The engine's own check (vocal_engine.config.validate) runs after every change. Saved to presets/vocals/<name>.json; a
// part plays it by naming the preset as its instrument.
import { api } from './api.js';
import { h } from './strip.js';
import { card, check, num, sel, text } from './formkit.js';
import { treeForm } from './treeform.js';
import { stats as audStats, drawAudition } from './analysis.js';
import { expressiveView } from './expressive.js';
import { choose } from './ui.js';

const NOTE = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };
const toMidi = (s) => { const m = /^([A-G])([#b]?)(-?\d)$/.exec(String(s || '')); return m ? 12 * (+m[3] + 1) + NOTE[m[1]] + (m[2] === '#' ? 1 : m[2] === 'b' ? -1 : 0) : null; };
const NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
const toName = (m) => `${NAMES[m % 12]}${Math.floor(m / 12) - 1}`;
const SELECTS = ['highest', 'middle', 'lowest', 'all'];

export function createVocalDesigner(cb) {
  const el = h('div', { class: 'rd vd' });
  const left = h('div', { class: 'rd-left' }), mid = h('div', { class: 'rd-mid' }), right = h('div', { class: 'rd-right' });
  el.append(left, mid, right);
  let cat = null, V = null, P = null, saved = null, isNew = false, openedAs = null, note = '', chk = null, timer = null;
  let playing = null, busy = false, lastBuf = null, phrase = 'line', pitch = 60, then = 'none', assignTo = '', newPart = { name: '', role: 'melody' };
  const cache = new Map();

  const view = {
    el, label: 'Vocal', noun: 'Vocal', hint: 'Design a voice or a choir: vowel, register, vibrato, sections; heard through the vocal engine',
    title: () => (P ? P.name || 'new voice' : ''),
    dirty: () => !!P && JSON.stringify(P) !== saved,
    isNew: () => !!P && isNew,
    status: () => ({ problems: chk ? chk.problems.length + chk.rules.length : 0 }),
    async show(arg) { await ensure(); if (arg && arg.from && arg.from !== openedAs) await begin({ from: arg.from }, true); drawAll(); },
    hide() { stop(); },
    revert() { if (saved) { P = JSON.parse(saved); cache.clear(); drawAll(); recheck(); } },
    reset() { stop(); cat = null; V = null; P = null; saved = null; openedAs = null; chk = null; cache.clear(); },
    save,
    onKey(e) { if (e.code === 'Space') { e.preventDefault(); playing ? stop() : hear(); } },
  };

  async function ensure() {
    if (cat && cat.pid === cb.pid()) return;
    cat = await api.design.catalog(cb.pid()); cat.pid = cb.pid(); V = cat.vocal;
  }

  async function begin(body, quiet) {
    if (!quiet && !(await cb.guard('Open another voice anyway?'))) return;
    const r = await api.design.start(cb.pid(), Object.assign({ kind: 'vocal' }, body));
    stop(); P = r.preset; note = r.note || ''; chk = null; cache.clear(); lastBuf = null;
    const e = V.presets.find((x) => x.name === body.from);
    if (!e || e.origin === 'shipped') {
      const taken = new Set(V.presets.map((x) => x.name)); const base = P.name || 'voice'; let nm = e ? `${base}_mine` : base, i = 2;
      while (!nm || taken.has(nm)) nm = `${base}_${i++}`;
      P.name = body.blank ? '' : nm; isNew = true; openedAs = body.from || null;
    } else { openedAs = body.from; isNew = false; }
    saved = JSON.stringify(P);
    const lo = toMidi((P.register_range || [])[0]), hi = toMidi((P.register_range || [])[1]);
    if (lo != null && hi != null) pitch = Math.round((lo + hi) / 2);
    const t = cat.tracks.find((x) => x.instrument === body.from);
    then = t ? 'assign' : 'none'; assignTo = t ? t.name : (cat.tracks[0] || {}).name || '';
    drawAll(); recheck();
  }
  function changed(redraw) { cache.clear(); if (redraw) drawAll(); else drawVoice(); cb.update(); clearTimeout(timer); timer = setTimeout(recheck, 300); }
  async function recheck() {
    if (!P) return;
    try { chk = await api.design.check(cb.pid(), { kind: 'vocal', preset: P }); } catch (e) { chk = { problems: [e.message], rules: [] }; }
    drawStatus(); cb.update();
  }

  // ------------------------------------------------------------------ left
  function drawLeft() {
    if (!V) { left.replaceChildren(h('div', { class: 'sub' }, 'Loading…')); return; }
    const used = new Set(cat.tracks.map((t) => t.instrument));
    const item = (e) => h('button', { class: `rd-item${openedAs === e.name ? ' on' : ''}`, title: e.character, onclick: () => begin({ from: e.name }) },
      h('b', {}, e.name, used.has(e.name) ? h('span', { class: 'rd-star', title: 'A part of this score sings it' }, ' ★') : ''),
      h('span', { class: 'sub' }, [e.category, e.role, e.voices && `${e.voices} voice${e.voices > 1 ? 's' : ''}`].filter(Boolean).join(' · ')));
    const mine = V.presets.filter((x) => x.origin === 'project'), shipped = V.presets.filter((x) => x.origin !== 'project');
    left.replaceChildren(
      h('button', { class: 'primary', onclick: () => begin({ blank: true }) }, '＋ New voice (one singer)'),
      h('div', { class: 'ds-h' }, "This project's voices"), ...(mine.length ? mine.map(item) : [h('div', { class: 'sub' }, 'None yet.')]),
      h('div', { class: 'ds-h' }, 'Shipped (opened as a copy)'), ...shipped.map(item),
      h('div', { class: 'note' }, 'Saved to presets/vocals/<name>.json; a part sings it by naming the preset as its instrument. Every number not set here is the vocal engine\'s default.'));
  }

  // ------------------------------------------------------------------ middle: the voice, the audition
  const statusBox = h('div', { class: 'rd-status' });
  const vowelCv = h('canvas', { class: 'vd-vowels', title: 'The vowels of the engine\'s formant table: F1 (openness) down, F2 (frontness) across. Click one to sing it' });
  const kb = h('div', { class: 'vd-kb' });
  const aud = h('canvas', { class: 'ds-aud vd-aud' }), readout = h('div', { class: 'ds-read' }), info = h('span', { class: 'sub' });
  function drawAll() { drawLeft(); drawMid(); drawRight(); }
  function drawMid() {
    if (!P) {
      mid.replaceChildren(h('div', { class: 'ds-empty' }, h('b', {}, 'Design a voice'),
        h('p', {}, 'Start from a voice on the left or a blank solo singer. Choose the vowel and the register, shape the source, the vibrato and the dynamics, or build a choir of sections that enter with the dynamics. Every audition is the vocal engine\'s own render.'),
        h('p', { class: 'sub' }, 'Nothing is written until you Save.')));
      return;
    }
    const phSel = h('select', {}, ...[['line', 'A sung line'], ['one', 'One long note'], ['swell', 'A swell pp → ff (the sections enter)'], ['chord', 'A held chord'], ['range', 'Across the register'], ['part', 'The selected part, from the playhead']].map(([v, t]) => h('option', { value: v }, t)));
    phSel.value = phrase; phSel.addEventListener('change', () => { phrase = phSel.value; });
    mid.replaceChildren(note ? h('div', { class: 'ds-note' }, note) : '', statusBox,
      h('div', { class: 'rd-views' },
        h('div', { class: 'rd-vw' }, h('div', { class: 'rd-vt' }, 'Vowel', h('span', { class: 'sub' }, ' F1 × F2 of the engine\'s table · click to choose')), vowelCv),
        h('div', { class: 'rd-vw' }, h('div', { class: 'rd-vt' }, 'Register', h('span', { class: 'sub' }, ' click the low end, Shift+click the high end · the dot is the audition pitch')), kb,
          h('div', { class: 'rd-hear' }, h('b', {}, 'Hear'), phSel, h('button', { class: 'primary', onclick: () => hear() }, '▶ Sing'), h('button', { onclick: stop }, '■'), info),
          aud, readout)));
    vowelCv.onclick = vowelClick;
    requestAnimationFrame(() => { drawVoice(); drawStatus(); if (lastBuf) drawAudition(aud, lastBuf, '#ff6fa8'); });
  }
  function drawStatus() {
    if (!chk) { statusBox.replaceChildren(h('span', { class: 'sub' }, 'checking…')); return; }
    statusBox.replaceChildren(...chk.problems.map((p) => h('div', { class: 'ds-p' }, '✗ ', p)), ...chk.rules.map((p) => h('div', { class: 'ds-r' }, '✗ ', p)),
      !chk.problems.length && !chk.rules.length ? h('div', { class: 'ds-ok' }, '✓ The vocal engine accepts this voice') : '');
  }
  let vowelPts = [];
  function drawVoice() {
    if (!P || !vowelCv.isConnected) return;
    const r = vowelCv.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    if (r.width < 20) return;
    vowelCv.width = r.width * dpr; vowelCv.height = r.height * dpr;
    const g = vowelCv.getContext('2d'); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, r.width, r.height);
    const L = 40, R = r.width - 12, T = 14, B = r.height - 24;
    const X = (f2) => R - (Math.log(f2) - Math.log(500)) / (Math.log(3000) - Math.log(500)) * (R - L);   // front vowels left, as phoneticians draw it
    const Y = (f1) => T + (Math.log(f1) - Math.log(200)) / (Math.log(1000) - Math.log(200)) * (B - T);
    g.strokeStyle = '#262c40'; g.fillStyle = '#5c6580'; g.font = '10px system-ui';
    for (const f of [500, 1000, 2000, 3000]) { g.beginPath(); g.moveTo(X(f), T); g.lineTo(X(f), B); g.stroke(); g.fillText(`${f}`, X(f) - 10, r.height - 8); }
    for (const f of [200, 400, 700, 1000]) { g.beginPath(); g.moveTo(L, Y(f)); g.lineTo(R, Y(f)); g.stroke(); g.fillText(`${f}`, 4, Y(f) + 3); }
    g.fillText('F2 →  (back)', R - 70, r.height - 8); g.fillText('F1', 4, T - 2);
    const own = (P.tract || {}).formants, cur = Array.isArray(P.vowel) ? P.vowel : [P.vowel || 'a'];
    vowelPts = [];
    for (const [v, F] of Object.entries(V.vowels)) {
      const x = X(F[1]), y = Y(F[0]), on = cur.includes(v);
      vowelPts.push([v, x, y]);
      g.fillStyle = on ? '#ff6fa8' : '#3b4466'; g.beginPath(); g.arc(x, y, on ? 13 : 11, 0, 7); g.fill();
      g.fillStyle = '#fff'; g.font = `${on ? 'bold ' : ''}12px system-ui`; g.textAlign = 'center'; g.fillText(v, x, y + 4); g.textAlign = 'start';
    }
    if (Array.isArray(own) && own.length > 1) { g.strokeStyle = '#ffd23f'; g.lineWidth = 2; g.beginPath(); g.arc(X(own[1]), Y(own[0]), 8, 0, 7); g.stroke(); g.fillStyle = '#ffd23f'; g.fillText('tract.formants', X(own[1]) + 10, Y(own[0])); }
    drawKb();
  }
  function vowelClick(e) {
    const r = vowelCv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    const hit = vowelPts.find(([, px, py]) => Math.hypot(px - x, py - y) < 14);
    if (hit) { P.vowel = hit[0]; changed(true); }
  }
  function drawKb() {
    const lo = toMidi((P.register_range || [])[0]), hi = toMidi((P.register_range || [])[1]);
    const keys = [];
    for (let m = 33; m <= 96; m++) {
      const black = [1, 3, 6, 8, 10].includes(m % 12), inR = lo != null && hi != null && m >= lo && m <= hi;
      keys.push(h('div', { class: `k${black ? ' b' : ''}${inR ? ' in' : ''}${m === pitch ? ' at' : ''}`, title: toName(m),
        onclick: (e) => {
          const rr = (P.register_range || [toName(48), toName(72)]).slice();
          if (e.altKey) { pitch = m; drawKb(); return; }
          if (e.shiftKey) rr[1] = toName(m); else rr[0] = toName(m);
          if (toMidi(rr[0]) > toMidi(rr[1])) rr.reverse();
          P.register_range = rr; pitch = Math.max(toMidi(rr[0]), Math.min(toMidi(rr[1]), pitch)); changed(true);
        } }, m % 12 === 0 ? toName(m) : ''));
    }
    kb.replaceChildren(...keys, h('div', { class: 'sub vd-kbn' }, `register ${(P.register_range || ['—', '—']).join(' – ')} · audition from ${toName(pitch)} (Alt+click a key to move it)`));
  }

  // ------------------------------------------------------------------ hear
  function notes() {
    const lo = toMidi((P.register_range || [])[0]) ?? pitch - 7, hi = toMidi((P.register_range || [])[1]) ?? pitch + 12, p = pitch;
    if (phrase === 'part') return cb.partNotes ? cb.partNotes() : null;
    if (phrase === 'one') return [[0, 4, p, 0.7]];
    if (phrase === 'swell') return [0, 1, 2, 3, 4, 5].map((i) => [i * 1.5, 1.4, p, 0.15 + i * 0.16]);
    if (phrase === 'chord') return [0, 4, 7, 12].map((d) => [0, 4, Math.min(hi, p + d), 0.65]);
    if (phrase === 'range') return [0, 1, 2, 3, 4].map((i) => [i * 1.2, 1.1, Math.round(lo + (hi - lo) * i / 4), 0.7]);
    return [[0, 1, p, 0.6], [1, 0.5, p + 2, 0.65], [1.5, 0.5, p + 4, 0.7], [2, 1.5, p + 7, 0.8], [3.5, 0.5, p + 5, 0.7], [4, 2, p + 4, 0.65]];
  }
  // stop also cancels a take still being sung by the engine: its result is cached, not played
  let hearSeq = 0;
  function stop() {
    ++hearSeq;
    if (busy) { busy = false; info.textContent = ''; }
    if (playing) { try { playing.stop(); } catch { /* */ } playing = null; }
  }
  async function hear() {
    if (!P) return;
    if (busy) { stop(); return; }                  // a second click while it renders cancels it
    let ns = notes(), bpm = 84;
    if (ns && !Array.isArray(ns)) { bpm = ns.bpm; ns = ns.notes; }
    if (!ns || !ns.length) { cb.toast('Select a part that plays notes after the playhead', true); return; }
    stop(); cb.stopMain(); busy = true; info.textContent = 'singing through the engine… (■ or ▶ again cancels)';
    const my = ++hearSeq;
    try {
      const key = JSON.stringify([P, ns, bpm]), t0 = performance.now();
      let buf = cache.get(key);
      if (!buf) { const ctx = await cb.ctx(), wav = await api.design.audition(cb.pid(), { kind: 'vocal', preset: P, notes: ns, bpm, role: P.role || 'melody' }), meta = wav.expressive; buf = await ctx.decodeAudioData(wav); buf.expressive = meta; cache.set(key, buf); }
      if (my !== hearSeq) return;                  // stopped while it rendered
      const ctx = await cb.ctx(), s = ctx.createBufferSource(); s.buffer = buf; s.connect(ctx.monitor || ctx.destination); s.start(); playing = s;
      s.onended = () => { if (playing === s) playing = null; };
      lastBuf = buf; drawAudition(aud, buf, '#ff6fa8');
      const a = audStats(buf), f = (v, d = 1) => (v == null ? '—' : v.toFixed(d));
      readout.replaceChildren(...[['peak', `${f(a.peakDb)} dB`], ['rms', `${f(a.rmsDb)} dB`], ['attack', `${f(a.attackMs, 0)} ms`], ['brightness', `${f(a.centroidHz, 0)} Hz`], ['decay', a.decayS == null ? 'past the end' : `${f(a.decayS, 2)} s`]].map(([k, v]) => h('span', {}, `${k} `, h('b', {}, v))), expressiveView(buf.expressive));
      info.textContent = `${buf.duration.toFixed(1)} s${performance.now() - t0 > 50 ? ` · rendered in ${((performance.now() - t0) / 1000).toFixed(1)} s` : ''}`;
    } catch (e) { if (my === hearSeq) { info.textContent = ''; cb.toast(e.message, true); } } finally {
      if (my === hearSeq) busy = false;
    }
  }

  // ------------------------------------------------------------------ right: every section
  function sectionCard(sec) {
    const D = V.defaults[sec] || {}, own = P[sec] || {};
    const attach = () => { if (!P[sec]) P[sec] = own; if (!Object.keys(own).length) delete P[sec]; };
    const kids = [];
    for (const [k, dv] of Object.entries(D)) {
      if (k.startsWith('_') || (sec === 'ensemble' && k === 'layers')) continue;
      const rg = V.ranges[`${sec}.${k}`], has = k in own;
      const reset = has ? h('button', { class: 'ds-x', title: 'Back to the engine\'s default', onclick: () => { delete own[k]; attach(); changed(true); } }, '×') : '';
      let f;
      if (typeof dv === 'number') f = num(k, () => own[k], (v) => { if (v === undefined) delete own[k]; else own[k] = v; attach(); changed(); }, { optional: true, placeholder: String(dv), min: rg && rg[0], max: rg && rg[1], step: 'any', title: rg ? `range ${rg[0]} … ${rg[1]}` : '' });
      else if (typeof dv === 'boolean') f = check(`${k}${has ? '' : ` (default ${dv})`}`, () => (has ? own[k] : dv), (v) => { own[k] = v; attach(); changed(true); });
      else if (k === 'register' || (typeof dv === 'string' && k === 'expression')) {
        const opts = k === 'register' ? V.registers : V.expressions;
        f = sel(k, () => own[k] ?? '', (v) => { if (v) own[k] = v; else delete own[k]; attach(); changed(true); }, [['', `(default: ${dv})`], ...opts.map((o) => [o, o])]);
      } else if (typeof dv === 'string' || dv == null) f = text(k, () => own[k], (v) => { if (v === '') delete own[k]; else own[k] = v; attach(); changed(); }, { placeholder: String(dv ?? '') });
      else {                                                   // a block: shown as the default, copied in to be overridden
        f = has ? h('div', { class: 'vd-blk' }, h('div', { class: 'fk-l' }, k), treeForm(own[k], { onChange: () => changed(), openDepth: 0 }))
          : h('div', { class: 'vd-blk' }, h('span', { class: 'fk-l' }, k), h('button', { class: 'ds-x', title: JSON.stringify(dv).slice(0, 300), onclick: () => { own[k] = JSON.parse(JSON.stringify(dv)); attach(); changed(true); } }, 'override the default'));
      }
      kids.push(h('div', { class: 'ad-pf' }, f, reset));
    }
    const set = Object.keys(own).filter((k) => !(k in D));
    if (set.length) kids.push(h('div', { class: 'ds-h' }, 'Other keys'), treeForm(own, { skip: new Set(Object.keys(D)), onChange: () => changed(), noAdd: true }));
    const n = Object.keys(own).length;
    return card(sec[0].toUpperCase() + sec.slice(1).replace('_', ' '), kids, { closed: !['source', 'vibrato', 'ensemble'].includes(sec), badge: n ? `${n} set` : '' });
  }
  function layersCard() {
    const ens = P.ensemble || {}, L = ens.layers || [];
    const own = () => { if (!P.ensemble) P.ensemble = ens; if (!ens.layers) ens.layers = L; };
    const kids = L.map((ly, i) => h('div', { class: 'fk-card vd-layer' },
      h('div', { class: 'ds-ct' }, h('b', {}, ly.name || `section ${i + 1}`), h('span', { class: 'grow' }),
        h('button', { class: 'ds-x', title: 'Remove this section', onclick: () => { L.splice(i, 1); if (!L.length) delete ens.layers; changed(true); } }, '×')),
      text('Name', () => ly.name, (v) => { ly.name = v; changed(); }),
      num('Voices', () => ly.voices, (v) => { ly.voices = Math.round(v); changed(); }, { min: 1, max: 64, step: 1 }),
      sel('Sings', () => ly.select || 'all', (v) => { ly.select = v; changed(); }, SELECTS, { title: 'Which notes of a chord this section takes' }),
      num('Shift', () => ly.shift, (v) => { if (v === undefined) delete ly.shift; else ly.shift = Math.round(v); changed(); }, { min: -24, max: 24, step: 1, unit: 'st', optional: true, placeholder: '0' }),
      sel('Vowel', () => ly.vowel || '', (v) => { if (v) ly.vowel = v; else delete ly.vowel; changed(); }, [['', '(the voice\'s)'], ...Object.keys(V.vowels).map((x) => [x, x])]),
      num('From velocity', () => (ly.vel || [1, 127])[0], (v) => { ly.vel = [Math.round(v), (ly.vel || [1, 127])[1]]; changed(); }, { min: 1, max: 127, step: 1 }),
      num('To velocity', () => (ly.vel || [1, 127])[1], (v) => { ly.vel = [(ly.vel || [1, 127])[0], Math.round(v)]; changed(); }, { min: 1, max: 127, step: 1 }),
      num('Level', () => ly.level_db, (v) => { ly.level_db = v; changed(); }, { min: -24, max: 12, step: 0.5, unit: 'dB', optional: true }),
      num('Width', () => ly.pan_width, (v) => { ly.pan_width = v; changed(); }, { min: 0, max: 1, step: 0.05, optional: true }),
      num('Distance', () => ly.distance_m, (v) => { ly.distance_m = v; changed(); }, { min: 0.3, max: 30, step: 0.1, unit: 'm', optional: true }),
      h('div', { class: 'ds-h' }, 'Overrides (any section, for this section only)'),
      (() => { const ov = ly.overrides || {}; return treeForm(ov, { onChange: () => { if (Object.keys(ov).length) ly.overrides = ov; else delete ly.overrides; changed(); }, openDepth: 1 }); })()));
    return card(`Choir sections (${L.length})`, [...kids,
      h('button', { class: 'ds-x', onclick: () => { own(); L.push({ name: `section${L.length + 1}`, voices: 4, select: 'all', vel: [1, 127], level_db: 0, pan_width: 0.6, distance_m: 3, overrides: {} }); changed(true); } }, '+ section'),
      h('div', { class: 'note' }, 'A choir made of sections enters with the dynamics: each section sings a velocity window, so the make-up changes as it swells.')], { closed: !L.length });
  }
  function drawRight() {
    if (!P) { right.replaceChildren(); return; }
    const roles = ['melody', 'lead', 'vocal', 'counter', 'pad', 'chord', 'texture', 'drone'];
    right.replaceChildren(
      card('Identity', [
        text('Name', () => P.name, (v) => { P.name = v.trim(); changed(); }, { placeholder: 'lowercase_name', title: 'presets/vocals/<name>.json; a part sings it as instrument "<name>"' }),
        text('Character', () => P.character, (v) => { P.character = v; changed(); }, { rows: 3, placeholder: 'One sentence: who sings, how, and why this voice for this piece' }),
        sel('Role', () => P.role || 'melody', (v) => { P.role = v; changed(); }, roles),
        text('Category', () => P.category, (v) => { P.category = v; changed(); }, { placeholder: 'solo, choir_layered, chant…' }),
        text('Sound', () => P.phonetic_sound, (v) => { P.phonetic_sound = v; changed(); }, { placeholder: 'what is sung: "oo / ah", a syllable, a hum' }),
        text('Sources', () => P.sources, (v) => { P.sources = v; changed(); }, { rows: 2, lines: true, placeholder: 'Knowledge-base ids or research notes it rests on' })]),
      card('The voice', [
        sel('Vowel', () => (Array.isArray(P.vowel) ? '' : P.vowel || 'a'), (v) => { P.vowel = v; changed(true); }, Object.keys(V.vowels).map((x) => [x, `${x}  (F1 ${V.vowels[x][0]}, F2 ${V.vowels[x][1]})`])),
        sel('Expression', () => P.expression || '', (v) => { if (v) P.expression = v; else delete P.expression; changed(); }, [['', '(none)'], ...V.expressions.map((x) => [x, x])]),
        sel('Style', () => P.style || '', (v) => { if (v) P.style = v; else delete P.style; changed(); }, [['', '(none)'], ...V.styles.map((x) => [x, x.replace(/_/g, ' ')])], { title: 'A singing tradition from the vocal engine\'s style table' }),
        text('Range low', () => (P.register_range || [])[0], (v) => { P.register_range = [v, (P.register_range || [])[1] || 'C5']; changed(true); }, { placeholder: 'A3' }),
        text('Range high', () => (P.register_range || [])[1], (v) => { P.register_range = [(P.register_range || [])[0] || 'C3', v]; changed(true); }, { placeholder: 'E5' })]),
      ...V.sections.filter((s) => V.defaults[s]).map(sectionCard),
      layersCard(),
      saveCard(),
      card('Raw JSON', [rawJson()], { closed: true }));
  }
  function saveCard() {
    const opts = [['none', 'Only save the preset'], ...(cat.tracks.length ? [['assign', 'Sing a part of the score with it']] : []), ['add', 'Add a new part on it']];
    const kids = [sel('Then', () => then, (v) => { then = v; drawRight(); }, opts)];
    if (then === 'assign') kids.push(sel('Part', () => assignTo, (v) => { assignTo = v; }, cat.tracks.map((t) => [t.name, `${t.name} (${t.instrument})`])));
    if (then === 'add') kids.push(text('Part name', () => newPart.name, (v) => { newPart.name = v.trim(); }), sel('Role', () => newPart.role, (v) => { newPart.role = v; }, ['melody', 'lead', 'counter', 'pad', 'chord', 'texture', 'drone']));
    kids.push(h('div', { class: 'note' }, `presets/vocals/${P.name || '<name>'}.json in this project; a file it replaces is backed up to .ui_backups/.`));
    return card('Save', kids);
  }
  function rawJson() {
    const ta = h('textarea', { class: 'mono rd-raw', rows: 18, spellcheck: 'false' }, JSON.stringify(P, null, 2));
    ta.addEventListener('keydown', (e) => e.stopPropagation());
    return h('div', {}, ta, h('div', { class: 'row' }, h('button', { onclick: () => { try { P = JSON.parse(ta.value); changed(true); } catch (e) { ta.classList.add('bad'); cb.toast(`Not JSON: ${e.message}`, true); } } }, 'Apply'),
      h('button', { onclick: () => { ta.value = JSON.stringify(P, null, 2); ta.classList.remove('bad'); } }, 'Refresh')));
  }

  async function save(overwrite) {
    if (!P) return false;
    const own = openedAs && openedAs === P.name && V.presets.some((e) => e.name === P.name && e.origin === 'project');
    const body = { kind: 'vocal', preset: P, overwrite: overwrite || own };
    if (then === 'assign' && assignTo) body.assign = assignTo;
    if (then === 'add') body.add_track = { name: newPart.name, role: newPart.role };
    try {
      const r = await api.design.save(cb.pid(), body);
      saved = JSON.stringify(P); openedAs = P.name; isNew = false;
      cb.toast(`Saved ${r.written.join(', ')}${r.note ? ` — ${r.note}` : ''}`);
      cat = null; await ensure(); drawLeft(); cb.update();
      await cb.onSaved(r, body.assign || body.add_track ? body : { assign: P.name });
      return true;
    } catch (e) {
      if ((e.data && e.data.exists) || /exists in this project/.test(e.message)) {
        const ok = await choose('Replace the voice?', `${e.message}. Replace it? The old file is backed up to .ui_backups/.`, [{ label: 'Cancel', value: false }, { label: 'Replace', value: true, primary: true }]);
        return ok ? save(true) : false;
      }
      cb.toast(e.message, true); return false;
    }
  }

  window.addEventListener('resize', () => { if (!el.hidden && P) drawVoice(); });
  return view;
}
