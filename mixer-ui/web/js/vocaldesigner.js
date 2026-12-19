// vocaldesigner.js - the Vocal designer (a full-screen studio view): a vocals preset - one singer or a choir of sections -
// built on a rack the way the instrument designer is (synthkit.js knobs, tabbed modules, macros) and heard through the
// vocal engine (designer.py, kind "vocal": render_natural renders a phrase with the unsaved preset, the path a render takes).
//
//   macros         named knobs that each drive several settings (vocal_engine.config applies them before it resolves)
//   Voice          the vowel on an F1/F2 chart (the engine's formant table; click a vowel, or drag your own formants), the
//                  register on a keyboard, the tract and the technique
//   Source         the glottal model, the register and the source's numbers
//   Expression     vibrato (a curve you drag: delay, onset, depth), articulation (attack / release you drag), performance,
//                  phrasing
//   Dynamics       the velocity response (drawn), breathing, consonants, humming
//   Choir          the ensemble, and its sections as zones on a register × velocity map (drag a section to shift it, its
//                  top and bottom edges to change the dynamics it sings)
//   Post           the engine's own polish: EQ bands, compressor, saturation, chorus, harmonies, its space
// Every knob's range is the engine's clamp range (data `ranges`), else the schema's bounds, else a guide around the default;
// a setting left at the engine's default is drawn "unset" and is not written. The engine's check runs after every change.
// Saved to presets/vocals/<name>.json; a part plays it by naming the preset as its instrument.
import { api } from './api.js';
import { h } from './strip.js';
import { jsonBox } from './jsonbox.js';
import { fixRow } from './fixkit.js';
import { check, sel, text } from './formkit.js';
import { treeForm } from './treeform.js';
import { stats as audStats, drawAudition } from './analysis.js';
import { expressiveView } from './expressive.js';
import { choose, startPreview } from './ui.js';
import { downloadWav } from './wavfile.js';
import { knob, seg, sv, keymap, macroBar, learn, setLearn } from './synthkit.js';
import { specOf, paramKnob, blockRack, tabbed, rackModule, toggle, labelOf, describePath, getPath, setPath } from './rackkit.js';
import { ensureName, suggestName } from './naming.js';

const NOTE = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };
const toMidi = (s) => { const m = /^([A-G])([#b]?)(-?\d)$/.exec(String(s || '')); return m ? 12 * (+m[3] + 1) + NOTE[m[1]] + (m[2] === '#' ? 1 : m[2] === 'b' ? -1 : 0) : null; };
const NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
const toName = (m) => `${NAMES[m % 12]}${Math.floor(m / 12) - 1}`;
const SELECTS = ['highest', 'middle', 'lowest', 'all'];
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
const clone = (x) => JSON.parse(JSON.stringify(x));
// where each section lives in the rack (anything not listed lands in "More")
const PLACE = { tract: 'voice', technique: 'voice', source: 'source', vibrato: 'expr', articulation: 'expr', performance: 'expr', phrasing: 'expr',
  dynamics: 'dyn', breathing: 'dyn', consonants: 'dyn', humming: 'dyn', ensemble: 'choir', dsp: 'post' };

export function createVocalDesigner(cb) {
  const el = h('div', { class: 'rd vd' });
  const left = h('div', { class: 'rd-left' }), mid = h('div', { class: 'rd-mid' }), right = h('div', { class: 'rd-right' });
  el.append(left, mid, right);
  let cat = null, V = null, P = null, saved = null, isNew = false, openedAs = null, note = '', chk = null, timer = null;
  let playing = null, busy = false, lastBuf = null, phrase = 'line', pitch = 60, then = 'none', assignTo = '', newPart = { name: '', role: 'melody' };
  const cache = new Map(), tabs = new Map();

  const view = {
    el, label: 'Vocal', noun: 'Vocal', hint: 'Design a voice or a choir on a rack: vowel, register, source, vibrato, sections, macros; heard through the vocal engine',
    title: () => (P ? P.name || 'new voice' : ''),
    dirty: () => !!P && JSON.stringify(P) !== saved,
    isNew: () => !!P && isNew,
    status: () => ({ problems: chk ? chk.problems.length + chk.rules.length : 0 }),
    // what the co-pilot and the control API read and write (wiring/studiocmds.js): the design open now, as JSON
    design: { get: () => P, set(d) { P = d; changed(true); }, problems: () => chk },
    async show(arg) { await ensure(); if (arg && arg.from && arg.from !== openedAs) await begin({ from: arg.from }, true); drawAll(); },
    hide() { stop(); if (learn.macro != null) setLearn(null); },
    revert() { if (saved) { P = JSON.parse(saved); cache.clear(); drawAll(); recheck(); } },
    reset() { stop(); cat = null; V = null; P = null; saved = null; openedAs = null; chk = null; cache.clear(); tabs.clear(); },
    save,
    onKey(e) {
      if (e.key === 'Escape' && learn.macro != null) { e.preventDefault(); setLearn(null); rebuild(); return; }
      if (e.code === 'Space') { e.preventDefault(); playing || busy ? stop() : hear(); }
    },
  };

  async function ensure() {
    if (cat && cat.pid === cb.pid()) return;
    cat = await api.design.catalog(cb.pid()); cat.pid = cb.pid(); V = cat.vocal;
  }

  async function begin(body, quiet) {
    if (!quiet && !(await cb.guard('Open another voice anyway?'))) return;
    const r = await api.design.start(cb.pid(), Object.assign({ kind: 'vocal' }, body));
    stop(); if (learn.macro != null) setLearn(null);
    P = r.preset; note = r.note || ''; chk = null; cache.clear(); lastBuf = null;
    const e = V.presets.find((x) => x.name === body.from);
    if (!e || e.origin === 'shipped') {
      P.name = body.blank ? '' : suggestName(P, 'vocal', V.presets.map((x) => x.name)); isNew = true; openedAs = body.from || null;
    } else { openedAs = body.from; isNew = false; }
    saved = JSON.stringify(P);
    const lo = toMidi((P.register_range || [])[0]), hi = toMidi((P.register_range || [])[1]);
    if (lo != null && hi != null) pitch = Math.round((lo + hi) / 2);
    const t = cat.tracks.find((x) => x.instrument === body.from);
    then = t ? 'assign' : 'none'; assignTo = t ? t.name : (cat.tracks[0] || {}).name || '';
    drawAll(); recheck();
  }
  function rebuild() { const y = mid.scrollTop; drawMid(); mid.scrollTop = y; }
  // redraw: the rack is drawn again (a choice changed what is shown); otherwise only the pictures follow the change
  function changed(redraw) {
    cache.clear();
    if (redraw) { rebuild(); drawRight(); } else drawVoice();
    cb.update(); clearTimeout(timer); timer = setTimeout(recheck, 300);
  }
  async function recheck() {
    if (!P) return;
    try { chk = await api.design.check(cb.pid(), { kind: 'vocal', preset: P }); } catch (e) { chk = { problems: [e.message], rules: [] }; }
    drawStatus(); cb.update();
  }

  // ------------------------------------------------------------------ the engine's tables, per setting
  const secSchema = (sec) => ((V.schema || {})[sec] || {}).properties || {};
  function spec(sec, path, def, leaf) {
    const key = leaf || path.split('.').pop();
    const sc = path.includes('.') ? {} : secSchema(sec)[path] || {};
    return specOf(key, def, { range: V.ranges[`${sec}.${path}`], schema: sc, help: sc.description || (path.includes('.') ? '' : (V.defaults[sec] || {})._about) });
  }
  const own = (sec) => P[sec] || (P[sec] = {});
  const tidy = () => { for (const s of V.sections) if (P[s] && typeof P[s] === 'object' && !Array.isArray(P[s]) && !Object.keys(P[s]).length) delete P[s]; };
  const setBadge = (secs) => secs.some((s) => P[s] && Object.keys(P[s]).length);
  // a block of a section that is not a number (a list, a table): shown as the default, copied in to be overridden
  function restBlock(sec, k, dv) {
    const o = own(sec), has = k in o;
    if (typeof dv === 'string' || dv == null) {
      const enumv = (secSchema(sec)[k] || {}).enum;
      if (enumv) return h('div', { class: 'rk-pick' }, h('span', { class: 'rk-pl' }, labelOf(k)), seg(enumv.map((c) => [c, String(c)]), o[k] ?? dv, (v) => { if (v === dv) delete o[k]; else o[k] = v; tidy(); changed(true); }));
      return text(labelOf(k), () => o[k], (v) => { if (v === '') delete o[k]; else o[k] = v; tidy(); changed(); }, { placeholder: String(dv ?? '') });
    }
    const title = `${labelOf(k)}${has ? '' : ' (engine default)'}`;
    if (!has) return h('button', { class: 'rk-ovr', title: `Engine default: ${JSON.stringify(dv).slice(0, 300)}`, onclick: () => { o[k] = clone(dv); changed(true); } }, `⊕ ${labelOf(k)}`);
    return h('details', { class: 'rk-tree' }, h('summary', {}, title, h('button', { class: 'ds-x', title: 'Back to the engine\'s default', onclick: (e) => { e.preventDefault(); delete o[k]; tidy(); changed(true); } }, '×')),
      treeForm(o[k], { onChange: () => changed(), openDepth: 0 }));
  }
  function secRack(sec, extra = {}) {
    const D = V.defaults[sec] || {}, o = P[sec] || {};
    const node = blockRack({ own: o, defs: D, path: sec, skip: extra.skip, choices: extra.choices,
      spec: (k, d, leaf) => (typeof d === 'number' || d == null && (V.ranges[`${sec}.${k}`] || (secSchema(sec)[k] || {}).type === 'number') ? spec(sec, k, d ?? (V.ranges[`${sec}.${k}`] || [0])[0], leaf) : null),
      help: (k) => (secSchema(sec)[k] || {}).description,
      onInput: () => { if (!P[sec]) P[sec] = o; extra.onInput && extra.onInput(); },
      onChange: (re) => { if (!P[sec]) P[sec] = o; tidy(); extra.onInput && extra.onInput(); changed(re); },
      rest: extra.noRest ? null : (k, d) => restBlock(sec, k, d) });
    return node;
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
      h('div', { class: 'note' }, 'Saved to presets/vocals/<name>.json; a part sings it by naming the preset as its instrument. Every setting not set here is the vocal engine\'s default.'));
  }

  // ------------------------------------------------------------------ middle: hear bar, macros, the rack
  const statusBox = h('div', { class: 'rd-status' });
  const vowelCv = h('canvas', { class: 'vd-vowels', title: 'The vowels of the engine\'s formant table: F1 (openness) down, F2 (frontness) across. Click one to sing it; drag the yellow ring to place your own formants' });
  const kb = h('div', { class: 'vd-kb' });
  const aud = h('canvas', { class: 'ds-aud vd-aud' }), readout = h('div', { class: 'ds-read' }), info = h('span', { class: 'sub' });
  const singBtn = h('button', { class: 'primary', onclick: () => (playing || busy ? stop() : hear()) }, '▶ Sing');
  function drawAll() { drawLeft(); drawMid(); drawRight(); }
  function drawMid() {
    if (!P) {
      mid.replaceChildren(h('div', { class: 'ds-empty' }, h('b', {}, 'Design a voice'),
        h('p', {}, 'Start from a voice on the left or a blank solo singer. The rack holds every part of the vocal engine: the vowel and the register, the glottal source, the tract, vibrato and articulation you shape by dragging, the dynamics, a choir of sections that enter with the dynamics, and the engine\'s own polish. Macros turn several settings with one knob. Every audition is the vocal engine\'s own render.'),
        h('p', { class: 'sub' }, 'Nothing is written until you Save.')));
      return;
    }
    learn.mapped.clear();
    (P.macros || []).forEach((m, i) => (m.targets || []).forEach((t) => learn.mapped.set(t.path, i)));
    const phSel = h('select', { title: 'What the audition sings' }, ...[['line', 'A sung line'], ['softline', 'A soft, breathy line'], ['syllables', 'Syllables (consonants)'], ['one', 'One long note'], ['swell', 'A swell pp → ff (the sections enter)'], ['chord', 'A held chord'], ['range', 'Across the register'], ['part', 'The selected part, from the playhead']].map(([v, t]) => h('option', { value: v }, t)));
    phSel.value = phrase; phSel.addEventListener('change', () => { phrase = phSel.value; });
    const hearBar = h('div', { class: 'rd-hear vd-hear' }, h('b', {}, 'Hear'), phSel, singBtn,
      h('button', { title: 'Save the last thing you heard (the vocal engine\'s render) as a 24-bit WAV', onclick: () => { if (lastBuf) downloadWav(lastBuf, `${P.name || 'vocal'}_${phrase}`); else cb.toast('Press Sing first, then Export WAV saves what you heard.', true); } }, '⇩ Export WAV'),
      info, h('span', { class: 'grow' }), statusBox);
    mid.replaceChildren(note ? h('div', { class: 'ds-note' }, note) : '', hearBar, h('div', { class: 'vd-audrow', hidden: !lastBuf }, aud, readout),
      macrosModule(), voiceModule(), sourceModule(), exprModule(), dynModule(), choirModule(), postModule(), moreModule());
    syncBtn();
    requestAnimationFrame(() => { drawVoice(); drawStatus(); if (lastBuf) drawAudition(aud, lastBuf, '#ff6fa8'); });
  }
  function drawStatus() {
    if (!chk) { statusBox.replaceChildren(h('span', { class: 'sub' }, 'checking…')); return; }
    const bad = [...chk.problems, ...chk.rules];
    statusBox.replaceChildren(bad.length ? h('details', { class: 'vd-bad' }, h('summary', { class: 'ds-p' }, `✗ ${bad.length} problem${bad.length > 1 ? 's' : ''}`), ...bad.map((p) => h('div', { class: 'ds-p' }, p, fixRow(p, () => P, (c) => { P = c; changed(true); }, { from: isNew && openedAs ? openedAs : null }))))
      : h('span', { class: 'ds-ok' }, '✓ The vocal engine accepts this voice'));
  }

  // ------------------------------------------------------------------ macros
  function macrosModule() {
    const take = (path, k) => {
      const m = (P.macros || [])[learn.macro]; if (!m) return;
      m.targets = (m.targets || []).filter((t) => t.path !== path);
      if (m.targets.length >= V.limits.macro_targets) { cb.toast(`A macro drives at most ${V.limits.macro_targets} settings`, true); return; }
      const v = +k.value, lo = +k.min, hi = +k.max, log = lo > 0 && hi / lo >= 20;
      const top = log ? Math.min(hi, v * 3) : Math.min(hi, v + (hi - lo) * 0.35), bot = log ? Math.max(lo, v / 3) : Math.max(lo, v - (hi - lo) * 0.35);
      m.targets.push({ path, min: +bot.toPrecision(4), max: +top.toPrecision(4) });
      setPath(P, path, +(bot + (top - bot) * m.value).toPrecision(5));
      cb.toast(`${m.name} → ${describePath(path)}: ${+bot.toPrecision(4)} … ${+top.toPrecision(4)} ${k.unit || ''}`);
      changed(true);
    };
    const arm = (i) => { setLearn(i, take); rebuild(); };
    const M = P.macros || [];
    return rackModule('Macros', macroBar({ macros: M, max: V.limits.macros, maxTargets: V.limits.macro_targets, describe: describePath,
      set: (path, v) => setPath(P, path, v), arm,
      onCommit: (re) => { if (M.length) P.macros = M; else delete P.macros; changed(re); } }),
    { cls: 'rk-macros', sub: 'one knob, several settings: ⊕ Assign, then click the knobs it should drive (Esc stops)' });
  }

  // ------------------------------------------------------------------ Voice: vowel, register, tract, technique
  function voiceModule() {
    const [strip, body] = tabbed(tabs, 'voice', [
      ['vowel', 'Vowel & register', () => {
        const cur = Array.isArray(P.vowel) ? P.vowel.join(' → ') : P.vowel || 'a', fm = (P.tract || {}).formants;
        return [h('div', { class: 'rd-views vd-views' },
          h('div', { class: 'rd-vw' }, h('div', { class: 'rd-vt' }, 'Vowel', h('span', { class: 'sub' }, ` ${cur} · F1 × F2 of the engine's table`)), vowelCv,
            h('div', { class: 'sk-row' },
              Array.isArray(fm) ? h('button', { class: 'ds-x', title: 'Sing the vowel table again', onclick: () => { delete P.tract.formants; tidy(); changed(true); } }, '× My formants')
                : h('button', { class: 'ds-x', title: 'Start your own formants from this vowel, then drag the yellow ring', onclick: () => { own('tract').formants = clone(V.vowels[Array.isArray(P.vowel) ? P.vowel[0] : P.vowel || 'a'] || V.vowels.a); changed(true); } }, '⊕ My own formants'),
              Array.isArray(fm) ? h('div', { class: 'sk-knobs' }, ...fm.map((f, i) => knob({ label: `F${i + 1}`, value: f, def: f, min: [150, 500, 1400, 2500, 3500][i] || 200, max: [1200, 3000, 4000, 5000, 6000][i] || 8000, unit: 'Hz', size: 32, help: `Formant ${i + 1} of your own tract (the vowel table is not read while these are set)`,
                onInput: (v) => { fm[i] = Math.round(v); drawVoice(); }, onChange: (v) => { fm[i] = Math.round(v); changed(); } }))) : null)),
          h('div', { class: 'rd-vw' }, h('div', { class: 'rd-vt' }, 'Register', h('span', { class: 'sub' }, ' click the low end, Shift+click the high end, Alt+click the audition pitch')), kb,
            h('div', { class: 'vd-sel' },
              sel('Vowel', () => (Array.isArray(P.vowel) ? '' : P.vowel || 'a'), (v) => { P.vowel = v; changed(true); }, Object.keys(V.vowels).map((x) => [x, `${x}  (F1 ${V.vowels[x][0]}, F2 ${V.vowels[x][1]})`])),
              sel('Expression', () => P.expression || '', (v) => { if (v) P.expression = v; else delete P.expression; changed(true); }, [['', '(none)'], ...V.expressions.map((x) => [x, x])]),
              sel('Style', () => P.style || '', (v) => { if (v) P.style = v; else delete P.style; changed(true); }, [['', '(none)'], ...V.styles.map((x) => [x, x.replace(/_/g, ' ')])], { title: 'A singing tradition from the vocal engine\'s style table' }),
              P.expression ? h('div', { class: 'sk-knobs' }, paramKnob({ obj: P, key: 'expression_intensity', spec: specOf('expression_intensity', 1, { range: [0, 2], help: 'How far the expression moves the voice from its own settings' }), onChange: () => changed() })) : null)))];
      }],
      ['tract', 'Tract', () => secRack('tract', { onInput: drawVoice }), setBadge(['tract'])],
      ['technique', 'Technique', () => secRack('technique'), setBadge(['technique'])],
    ]);
    return rackModule('Voice', [strip, body], { id: 'voice', cls: 'vd-m-voice', sub: 'what is sung, where, by which tract' });
  }
  let vowelPts = [], fmGeo = null;
  function drawVoice() {
    if (!P) return;
    if (vowelCv.isConnected) {
      const r = vowelCv.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
      if (r.width >= 20) {
        vowelCv.width = r.width * dpr; vowelCv.height = r.height * dpr;
        const g = vowelCv.getContext('2d'); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, r.width, r.height);
        const L = 40, R = r.width - 12, T = 14, B = r.height - 24;
        const X = (f2) => R - (Math.log(f2) - Math.log(500)) / (Math.log(3000) - Math.log(500)) * (R - L);   // front vowels left, as phoneticians draw it
        const Y = (f1) => T + (Math.log(f1) - Math.log(200)) / (Math.log(1000) - Math.log(200)) * (B - T);
        fmGeo = { r, X, Y, F2: (x) => Math.exp(Math.log(500) + (R - x) / (R - L) * (Math.log(3000) - Math.log(500))), F1: (y) => Math.exp(Math.log(200) + (y - T) / (B - T) * (Math.log(1000) - Math.log(200))) };
        g.strokeStyle = '#2e3035'; g.fillStyle = '#5c6580'; g.font = '10px system-ui';
        for (const f of [500, 1000, 2000, 3000]) { g.beginPath(); g.moveTo(X(f), T); g.lineTo(X(f), B); g.stroke(); g.fillText(`${f}`, X(f) - 10, r.height - 8); }
        for (const f of [200, 400, 700, 1000]) { g.beginPath(); g.moveTo(L, Y(f)); g.lineTo(R, Y(f)); g.stroke(); g.fillText(`${f}`, 4, Y(f) + 3); }
        g.fillText('F2 →  (back)', R - 70, r.height - 8); g.fillText('F1', 4, T - 2);
        const fm = (P.tract || {}).formants, cur = Array.isArray(P.vowel) ? P.vowel : [P.vowel || 'a'];
        vowelPts = [];
        for (const [v, F] of Object.entries(V.vowels)) {
          const x = X(F[1]), y = Y(F[0]), on = cur.includes(v) && !Array.isArray(fm);
          vowelPts.push([v, x, y]);
          g.fillStyle = on ? '#ff6fa8' : '#3a3d44'; g.beginPath(); g.arc(x, y, on ? 13 : 11, 0, 7); g.fill();
          g.fillStyle = '#fff'; g.font = `${on ? 'bold ' : ''}12px system-ui`; g.textAlign = 'center'; g.fillText(v, x, y + 4); g.textAlign = 'start';
        }
        if (Array.isArray(fm) && fm.length > 1) {
          const x = X(fm[1]), y = Y(fm[0]);
          g.fillStyle = 'rgba(255,210,63,.25)'; g.beginPath(); g.arc(x, y, 12, 0, 7); g.fill();
          g.strokeStyle = '#ffd23f'; g.lineWidth = 2; g.beginPath(); g.arc(x, y, 9, 0, 7); g.stroke();
          g.fillStyle = '#ffd23f'; g.font = '11px system-ui'; g.fillText(`F1 ${Math.round(fm[0])} · F2 ${Math.round(fm[1])}`, x + 14, y + 4);
        }
      }
    }
    drawKb();
  }
  vowelCv.addEventListener('pointerdown', (e) => {
    if (!fmGeo || !P) return;
    const r = vowelCv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top, fm = (P.tract || {}).formants;
    if (Array.isArray(fm) && Math.hypot(fmGeo.X(fm[1]) - x, fmGeo.Y(fm[0]) - y) < 14) {
      e.preventDefault(); vowelCv.setPointerCapture(e.pointerId);
      const mv = (m) => { fm[0] = Math.round(clamp(fmGeo.F1(m.clientY - r.top), 150, 1200)); fm[1] = Math.round(clamp(fmGeo.F2(m.clientX - r.left), 500, 3000)); drawVoice(); };
      const up = () => { vowelCv.removeEventListener('pointermove', mv); vowelCv.removeEventListener('pointerup', up); changed(true); };
      vowelCv.addEventListener('pointermove', mv); vowelCv.addEventListener('pointerup', up);
      return;
    }
    const hit = vowelPts.find(([, px, py]) => Math.hypot(px - x, py - y) < 14);
    if (hit) { P.vowel = hit[0]; if (Array.isArray(fm)) { delete P.tract.formants; tidy(); } changed(true); }
  });
  function drawKb() {
    if (!kb.isConnected) return;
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
    kb.replaceChildren(...keys, h('div', { class: 'sub vd-kbn' }, `register ${(P.register_range || ['—', '—']).join(' – ')} · audition from ${toName(pitch)}`));
  }

  // ------------------------------------------------------------------ Source
  function sourceModule() {
    const D = V.defaults.source || {}, o = P.source || {};
    const regs = h('div', { class: 'rk-pick' }, h('span', { class: 'rk-pl' }, 'Register'),
      seg(V.registers.map((r) => [r, r]), o.register ?? D.register, (v) => { const s = own('source'); if (v === D.register) delete s.register; else s.register = v; tidy(); changed(true); }, 'The register the source sings in (each has its own open quotient, tilt and noise)'));
    const lf = (o.model ?? D.model) === 'lf';
    return rackModule('Source', [regs, secRack('source', { skip: new Set(['register', ...(lf ? [] : ['rd'])]), choices: { model: ['pulse', 'lf'], oversample: [1, 2, 4] } })],
      { id: 'source', cls: 'vd-m-src', sub: 'the glottis: pulse shape, breath, jitter, registers' });
  }

  // ------------------------------------------------------------------ Expression: vibrato curve, articulation, performance, phrasing
  function vibratoGraph() {
    const W = 900, H = 120, SEC = 3, P0 = 8;
    const svg = sv('svg', { viewBox: `0 0 ${W} ${H}`, class: 'sk-graph vd-vib' });
    const D = V.defaults.vibrato, g = (k) => (P.vibrato || {})[k] ?? D[k];
    const X = (t) => P0 + (W - 2 * P0) * t / SEC, maxC = 100, Y = (c) => H / 2 - (H / 2 - P0) * c / maxC;
    function draw() {
      const dl = g('delay_s'), on = Math.max(0.05, g('onset_s')), dep = g('depth_cents'), hz = g('rate_hz');
      let d = '';
      for (let x = 0; x <= W - 2 * P0; x += 2) {
        const t = SEC * x / (W - 2 * P0), env = t < dl ? 0 : Math.min(1, (t - dl) / on);
        d += `${x ? 'L' : 'M'}${(x + P0).toFixed(1)} ${Y(dep * env * Math.sin(2 * Math.PI * hz * Math.max(0, t - dl))).toFixed(1)}`;
      }
      const hd = (cls, x, y, t) => sv('circle', { class: `sk-h ${cls}`, cx: x, cy: y, r: 6 }, sv('title', {}, t));
      svg.replaceChildren(sv('line', { class: 'sk-grid z', x1: 0, x2: W, y1: H / 2, y2: H / 2 }),
        sv('line', { class: 'sk-grid', x1: 0, x2: W, y1: Y(dep), y2: Y(dep) }), sv('line', { class: 'sk-grid', x1: 0, x2: W, y1: Y(-dep), y2: Y(-dep) }),
        sv('text', { class: 'sk-gtx', x: 4, y: Y(dep) - 3 }, `±${Math.round(dep)} ct · ${hz.toFixed(1)} Hz`), sv('text', { class: 'sk-gtx', x: W - 24, y: H - 4 }, '3 s'),
        sv('path', { class: 'sk-line', d }),
        hd('hdl', X(dl), H / 2, 'Delay: drag sideways (when the vibrato starts)'),
        hd('hon', X(dl + on), Y(dep), 'Onset (sideways: how long it takes to reach full depth) and depth (up/down)'));
    }
    svg.addEventListener('pointerdown', (ev) => {
      const t = ev.target; if (!t.classList || !t.classList.contains('sk-h')) return;
      ev.preventDefault(); svg.setPointerCapture(ev.pointerId);
      const rect = svg.getBoundingClientRect(), which = t.classList.contains('hdl') ? 'd' : 'o', o = own('vibrato');
      const R = (k) => V.ranges[`vibrato.${k}`] || [0, 100];
      const tAt = (cx) => clamp(((cx - rect.left) / rect.width * W - P0) / (W - 2 * P0), 0, 1) * SEC;
      const mv = (m) => {
        const tt = tAt(m.clientX);
        if (which === 'd') o.delay_s = +clamp(tt, ...R('delay_s')).toFixed(2);
        else {
          o.onset_s = +clamp(tt - g('delay_s'), ...R('onset_s')).toFixed(2);
          o.depth_cents = +clamp(((H / 2) - (m.clientY - rect.top) / rect.height * H) / (H / 2 - P0) * maxC, ...R('depth_cents')).toFixed(1);
        }
        draw();
      };
      const up = () => { svg.removeEventListener('pointermove', mv); svg.removeEventListener('pointerup', up); changed(true); };
      svg.addEventListener('pointermove', mv); svg.addEventListener('pointerup', up);
    });
    draw(); svg.redraw = draw;
    return svg;
  }
  function articGraph() {
    const W = 900, H = 100, P0 = 8, D = V.defaults.articulation, g = (k) => (P.articulation || {})[k] ?? D[k];
    const svg = sv('svg', { viewBox: `0 0 ${W} ${H}`, class: 'sk-graph vd-art' });
    const SPAN = 1600, X = (ms) => P0 + (W - 2 * P0) * ms / SPAN, Y = (y) => H - P0 - (H - 2 * P0) * y;
    function draw() {
      const a = g('attack_ms'), r = g('release_ms'), held = Math.max(200, SPAN - a - r - 200), off = a + held;
      const pts = [[0, 0], [a, 1], [off, 1], [off + r, 0], [SPAN, 0]];
      const d = pts.map(([t, y], i) => `${i ? 'L' : 'M'}${X(t).toFixed(1)} ${Y(y).toFixed(1)}`).join(' ');
      svg.replaceChildren(sv('line', { class: 'sk-gate', x1: X(off), x2: X(off), y1: P0, y2: H - P0 }), sv('text', { class: 'sk-gtx', x: X(off) + 4, y: P0 + 12 }, 'note off'),
        sv('path', { class: 'sk-area', d: `${d} L${X(SPAN)} ${Y(0)} L${X(0)} ${Y(0)} Z` }), sv('path', { class: 'sk-line', d }),
        sv('circle', { class: 'sk-h ha', cx: X(a), cy: Y(1), r: 6 }, sv('title', {}, 'Attack: drag sideways')),
        sv('circle', { class: 'sk-h hr', cx: X(off + r), cy: Y(0), r: 6 }, sv('title', {}, 'Release: drag sideways')));
      svg._off = off;
    }
    svg.addEventListener('pointerdown', (ev) => {
      const t = ev.target; if (!t.classList || !t.classList.contains('sk-h')) return;
      ev.preventDefault(); svg.setPointerCapture(ev.pointerId);
      const rect = svg.getBoundingClientRect(), which = t.classList.contains('ha') ? 'a' : 'r', o = own('articulation'), off0 = svg._off;
      const R = (k) => V.ranges[`articulation.${k}`] || [0, 2000];
      const ms = (cx) => clamp(((cx - rect.left) / rect.width * W - P0) / (W - 2 * P0), 0, 1) * SPAN;
      const mv = (m) => { if (which === 'a') o.attack_ms = Math.round(clamp(ms(m.clientX), ...R('attack_ms'))); else o.release_ms = Math.round(clamp(ms(m.clientX) - off0, ...R('release_ms'))); draw(); };
      const up = () => { svg.removeEventListener('pointermove', mv); svg.removeEventListener('pointerup', up); changed(true); };
      svg.addEventListener('pointermove', mv); svg.addEventListener('pointerup', up);
    });
    draw(); svg.redraw = draw;
    return svg;
  }
  function exprModule() {
    const [strip, body] = tabbed(tabs, 'expr', [
      ['vibrato', 'Vibrato', () => { const gph = vibratoGraph(); return [gph, secRack('vibrato', { onInput: () => gph.redraw() })]; }, setBadge(['vibrato'])],
      ['artic', 'Articulation', () => {
        const gph = articGraph(), D = V.defaults.articulation, o = P.articulation || {};
        return [h('div', { class: 'rk-pick' }, h('span', { class: 'rk-pl' }, 'Mode'), seg([['legato', 'Legato'], ['non_legato', 'Non-legato'], ['staccato', 'Staccato']], o.mode ?? D.mode, (v) => { const a = own('articulation'); if (v === D.mode) delete a.mode; else a.mode = v; tidy(); changed(true); })),
          gph, secRack('articulation', { skip: new Set(['mode']), onInput: () => gph.redraw() })];
      }, setBadge(['articulation'])],
      ['perf', 'Performance', () => secRack('performance'), setBadge(['performance'])],
      ['phrasing', 'Phrasing', () => secRack('phrasing'), setBadge(['phrasing'])],
    ]);
    return rackModule('Expression', [strip, body], { id: 'expr', cls: 'vd-m-expr', sub: 'vibrato, articulation, the performer, the phrase' });
  }

  // ------------------------------------------------------------------ Dynamics & breath
  function velGraph() {
    const W = 300, H = 110, P0 = 8, D = V.defaults.dynamics, g = (k) => (P.dynamics || {})[k] ?? D[k];
    const svg = sv('svg', { viewBox: `0 0 ${W} ${H}`, class: 'sk-graph vd-velg' });
    function draw() {
      const fl = g('velocity_floor'), ex = g('velocity_exponent');
      let d = '';
      for (let i = 0; i <= 60; i++) { const v = i / 60, y = fl + (1 - fl) * Math.pow(v, ex); d += `${i ? 'L' : 'M'}${(P0 + (W - 2 * P0) * v).toFixed(1)} ${(H - P0 - (H - 2 * P0) * y).toFixed(1)}`; }
      svg.replaceChildren(sv('path', { class: 'sk-area', d: `${d} L${W - P0} ${H - P0} L${P0} ${H - P0} Z` }), sv('path', { class: 'sk-line', d }),
        sv('text', { class: 'sk-gtx', x: P0 + 2, y: P0 + 10 }, 'level'), sv('text', { class: 'sk-gtx', x: W - 56, y: H - 12 }, 'velocity →'));
    }
    draw(); svg.redraw = draw;
    return svg;
  }
  function dynModule() {
    const pressureTab = () => {
      // Lung pressure under the folds, mouth pressure for consonants, tongue slide time.
      const sub = () => { if (!P.breathing) P.breathing = {}; if (!P.breathing.subglottal) P.breathing.subglottal = {}; return P.breathing.subglottal; };
      const cons = () => { if (!P.consonants) P.consonants = {}; return P.consonants; };
      const phr = () => { if (!P.phrasing) P.phrasing = {}; if (!P.phrasing.formants) P.phrasing.formants = {}; return P.phrasing.formants; };
      const D = V.defaults || {};
      const dSub = (D.breathing || {}).subglottal || {}, dCons = D.consonants || {}, dPhr = ((D.phrasing || {}).formants) || {};
      const knobOf = (obj, key, def, range, label, help) => paramKnob({ obj, key, spec: specOf(key, def, { range, label, help }), onChange: () => changed() });
      return [h('div', { class: 'vd-pressure' },
        h('div', { class: 'sk-knobs' },
          knobOf(sub(), 'amount', dSub.amount ?? 0, [0, 1], 'Lung pressure', 'Air pressure under the folds. Higher pitch and louder singing need higher pressure. 0 is off.'),
          knobOf(sub(), 'depth', dSub.depth ?? 0.2, [0, 0.5], 'Depth', 'How far pressure moves level and brightness around unity.'),
          knobOf(cons(), 'pressure_drive', dCons.pressure_drive ?? 0, [0, 1], 'Mouth pressure', 'Mouth pressure for stops and fricatives. The stop holds air, then the burst releases it.'),
          knobOf(phr(), 'tongue_inertia_ms', dPhr.tongue_inertia_ms ?? 0, [0, 300], 'Tongue slide ms', 'The tongue cannot jump. A larger value slows vowel slides. 0 is instant.'),
          paramKnob({ obj: sub(), key: 'pitch_gain_per_octave_cmH2O', spec: specOf('pitch_gain_per_octave_cmH2O', dSub.pitch_gain_per_octave_cmH2O ?? 2, { range: [0, 6], label: 'Pitch gain', help: 'Extra pressure per octave up.' }), onChange: () => changed() }))),
        h('div', { class: 'sub' }, 'Solo samples: vocal_solo_female (C4-C6), vocal_solo_male (C2-C5), vocal_dynamic_ensemble (sections by dynamics). Hear them in demo_vocals/.')];
    };
    const [strip, body] = tabbed(tabs, 'dyn', [
      ['dyn', 'Dynamics', () => { const gph = velGraph(); return [h('div', { class: 'vd-dynrow' }, gph, secRack('dynamics', { onInput: () => gph.redraw() }))]; }, setBadge(['dynamics'])],
      ['breath', 'Breathing', () => secRack('breathing'), setBadge(['breathing'])],
      ['cons', 'Consonants', () => secRack('consonants'), setBadge(['consonants'])],
      ['pressure', 'Pressure', pressureTab, (P.breathing || {}).subglottal || (P.consonants || {}).pressure_drive != null || (P.phrasing || {}).formants],
      ['hum', 'Humming', () => [h('div', { class: 'sk-row' }, toggle('Hum (closed mouth)', P.hum, false, (v) => { if (v) P.hum = true; else delete P.hum; changed(true); }, 'The voice hums: nasal tract, lips closed')), secRack('humming')], setBadge(['humming']) || !!P.hum],
    ]);
    return rackModule('Dynamics & breath', [strip, body], { id: 'dyn', cls: 'vd-m-dyn', sub: 'how velocity, breath, lung pressure and syllables shape the line' });
  }

  // ------------------------------------------------------------------ Choir: the ensemble and its sections
  function choirModule() {
    const ens = P.ensemble || {}, L = ens.layers || [];
    const attach = () => { if (!P.ensemble) P.ensemble = ens; if (L.length) ens.layers = L; else delete ens.layers; tidy(); };
    const lo = toMidi((P.register_range || [])[0]) ?? 48, hi = toMidi((P.register_range || [])[1]) ?? 72;
    const sectionTabs = L.map((ly, i) => {
      const kn = (k, label, def, range, unit, help, extra = {}) => paramKnob({ obj: ly, key: k, keep: extra.keep, spec: specOf(k, def, { range, unit, label, help }), size: 34,
        path: `ensemble.layers.${ly.name || i}.${k}`, onChange: () => { attach(); changed(extra.redraw); } });
      return [`s${i}`, ly.name || `section ${i + 1}`, () => [
        h('div', { class: 'vd-secrow' },
          text('Name', () => ly.name, (v) => { const was = ly.name; ly.name = v.trim(); for (const m of P.macros || []) for (const t of m.targets || []) t.path = t.path.replace(`ensemble.layers.${was}.`, `ensemble.layers.${ly.name}.`); attach(); changed(); }),
          h('div', { class: 'rk-pick' }, h('span', { class: 'rk-pl' }, 'Sings'), seg(SELECTS.map((s) => [s, s]), ly.select || 'all', (v) => { ly.select = v; attach(); changed(true); }, 'Which notes of a chord this section takes')),
          sel('Vowel', () => ly.vowel || '', (v) => { if (v) ly.vowel = v; else delete ly.vowel; attach(); changed(); }, [['', '(the voice\'s)'], ...Object.keys(V.vowels).map((x) => [x, x])]),
          h('span', { class: 'grow' }),
          h('button', { class: 'ds-x', title: 'Remove this section (and the macro targets on it)', onclick: () => {
            const nm = ly.name; L.splice(i, 1);
            for (const m of P.macros || []) m.targets = (m.targets || []).filter((t) => !t.path.startsWith(`ensemble.layers.${nm}.`) && !t.path.startsWith(`ensemble.layers.${i}.`));
            attach(); changed(true);
          } }, '× Remove')),
        h('div', { class: 'sk-knobs' },
          kn('voices', 'Voices', 4, [1, 64], '', 'Singers in this section', { keep: true }),
          kn('shift', 'Shift', 0, [-24, 24], 'st', 'Sings this many semitones off the written note', { redraw: true }),
          kn('level_db', 'Level', 0, [-24, 12], 'dB', 'The section\'s level in the choir'),
          kn('pan_width', 'Width', 0.6, [0, 1], '', 'How wide the section spreads'),
          kn('distance_m', 'Distance', 3, [0.3, 30], 'm', 'How far the section stands from the listener')),
        h('details', { class: 'rk-tree' }, h('summary', {}, `Overrides for this section${ly.overrides && Object.keys(ly.overrides).length ? ` (${Object.keys(ly.overrides).length})` : ''}`),
          (() => { const ov = ly.overrides || {}; return treeForm(ov, { onChange: () => { if (Object.keys(ov).length) ly.overrides = ov; else delete ly.overrides; attach(); changed(); }, openDepth: 1 }); })())]];
    });
    const map = L.length ? keymap({ range: [lo, hi],
      items: L.map((ly) => ({ label: `${ly.name || 'section'} ×${ly.voices || 1}`, keys: [clamp(lo + (ly.shift || 0), 0, 127), clamp(hi + (ly.shift || 0), 0, 127)], vels: [...(ly.vel || [1, 127])] })),
      onPick: (i) => { tabs.set('choir', `s${i}`); rebuild(); },
      onChange: (i, keys, vels, final) => {
        const ly = L[i], sh = Math.round(keys[0] - lo);
        if (sh) ly.shift = clamp(sh, -24, 24); else delete ly.shift;
        ly.vel = [Math.max(1, vels[0]), vels[1]];
        if (final) { attach(); tabs.set('choir', `s${i}`); changed(true); }
      } }) : null;
    const [strip, body] = tabbed(tabs, 'choir', [
      ['ens', 'Ensemble', () => secRack('ensemble', { skip: new Set(['layers']) }), Object.keys(ens).some((k) => k !== 'layers')],
      ...sectionTabs]);
    const add = h('button', { class: 'ds-x', title: 'A section sings a velocity window: a choir made of sections changes its make-up as it swells', onclick: () => {
      const taken = new Set(L.map((x) => x.name)); let n = L.length + 1; while (taken.has(`section${n}`)) n++;
      L.push({ name: `section${n}`, voices: 4, select: 'all', vel: [1, 127], level_db: 0, pan_width: 0.6, distance_m: 3, overrides: {} });
      attach(); tabs.set('choir', `s${L.length - 1}`); changed(true);
    } }, '+ Section');
    return rackModule(`Choir${L.length ? ` · ${L.length} section${L.length > 1 ? 's' : ''}` : ''}`, [
      map ? h('div', { class: 'vd-map' }, h('div', { class: 'sk-gt' }, 'Each section on the register it sings (sideways: its shift) and the velocities it sings (top and bottom edges)'), map) : null,
      strip, body], { id: 'choir', cls: 'vd-m-choir', sub: 'singers, spread, sections that enter with the dynamics', tools: add });
  }

  // ------------------------------------------------------------------ Post: the engine's polish
  function postModule() {
    const D = V.defaults.dsp || {};
    const sub = (keys) => { const d = {}; for (const k of keys) if (k in D) d[k] = D[k]; return d; };
    const rack = (keys) => {
      const o = P.dsp || {};
      return blockRack({ own: o, defs: sub(keys), path: 'dsp',
        spec: (k, d, leaf) => (typeof d === 'number' ? spec('dsp', k, d, leaf) : null),
        onInput: () => { if (!P.dsp) P.dsp = o; },
        onChange: (re) => { if (!P.dsp) P.dsp = o; tidy(); changed(re); },
        rest: (k, d) => restBlock('dsp', k, d) });
    };
    const dsp = P.dsp || {};
    const [strip, body] = tabbed(tabs, 'post', [
      ['tone', 'EQ & dynamics', () => rack(['highpass_hz', 'presence', 'air', 'compressor', 'saturation_db', 'intensity']), ['highpass_hz', 'presence', 'air', 'compressor', 'saturation_db', 'intensity'].some((k) => k in dsp)],
      ['mod', 'Chorus & harmonies', () => rack(['chorus', 'harmonies']), 'chorus' in dsp || 'harmonies' in dsp],
      ['space', 'Space', () => rack(['space']), 'space' in dsp],
    ]);
    return rackModule('Post', [strip, body], { id: 'post', cls: 'vd-m-post', sub: 'the vocal engine\'s own polish, before the mix' });
  }
  function moreModule() {
    const rest = V.sections.filter((s) => !PLACE[s] && V.defaults[s] != null);
    if (!rest.length) return null;
    const [strip, body] = tabbed(tabs, 'more', rest.map((s) => [s, labelOf(s), () => {
      const D = V.defaults[s];
      if (D && typeof D === 'object' && !Array.isArray(D)) return secRack(s);
      return restBlockTop(s, D);
    }, s in P]));
    return rackModule('More', [strip, body], { id: 'more', sub: 'the rest of the engine: singer variation and anything new' });
  }
  function restBlockTop(s, D) {
    if (!(s in P)) return h('button', { class: 'rk-ovr', title: `Engine default: ${JSON.stringify(D).slice(0, 400)}`, onclick: () => { P[s] = clone(D); changed(true); } }, `⊕ Override ${labelOf(s)}`);
    return h('div', {}, h('button', { class: 'ds-x', onclick: () => { delete P[s]; changed(true); } }, '× Back to the engine\'s default'), treeForm(P[s], { onChange: () => changed(), openDepth: 1 }));
  }

  // ------------------------------------------------------------------ hear
  function notes() {
    const lo = toMidi((P.register_range || [])[0]) ?? pitch - 7, hi = toMidi((P.register_range || [])[1]) ?? pitch + 12, p = pitch;
    if (phrase === 'part') return cb.partNotes ? cb.partNotes() : null;
    if (phrase === 'one') return [[0, 4, p, 0.7]];
    if (phrase === 'swell') return [0, 1, 2, 3, 4, 5].map((i) => [i * 1.5, 1.4, p, 0.15 + i * 0.16]);
    if (phrase === 'chord') return [0, 4, 7, 12].map((d) => [0, 4, Math.min(hi, p + d), 0.65]);
    if (phrase === 'range') return [0, 1, 2, 3, 4].map((i) => [i * 1.2, 1.1, Math.round(lo + (hi - lo) * i / 4), 0.7]);
    if (phrase === 'softline') return [[0, 1.2, p, 0.38, { syl: 'la', breath: 0.12 }], [1.2, 0.8, p + 2, 0.44, { syl: 'ma', breath: 0.14 }], [2, 1.4, p, 0.4, { syl: 'sha', breath: 0.18 }], [3.4, 2, p - 2, 0.34, { syl: 'la', breath: 0.22 }]];
    if (phrase === 'syllables') return [['la', 0], ['sha', 2], ['ta', 4], ['ma', 7], ['sa', 4], ['ka', 2], ['da', 0]].map(([syl, d], i) => [i * 1.1, 0.9, Math.min(hi, p + d), 0.6, { syl }]);
    return [[0, 1, p, 0.6], [1, 0.5, p + 2, 0.65], [1.5, 0.5, p + 4, 0.7], [2, 1.5, p + 7, 0.8], [3.5, 0.5, p + 5, 0.7], [4, 2, p + 4, 0.65]];
  }
  function syncBtn() {
    singBtn.classList.toggle('playing', !!(playing || busy));
    singBtn.textContent = busy ? '… Cancel' : playing ? '■ Stop' : '▶ Sing';
    singBtn.title = busy ? 'Singing through the engine: click (or Space) to cancel' : playing ? 'Stop (Space)' : 'Sing the phrase through the vocal engine (Space)';
  }
  // stop also cancels a take still being sung by the engine: its result is cached, not played
  let hearSeq = 0;
  function stop() {
    ++hearSeq;
    if (busy) { busy = false; info.textContent = ''; }
    if (playing) { try { playing.stop(); } catch { /* */ } playing = null; }
    syncBtn();
  }
  async function hear() {
    if (!P) return;
    if (busy) { stop(); return; }
    let ns = notes(), bpm = 84;
    if (ns && !Array.isArray(ns)) { bpm = ns.bpm; ns = ns.notes; }
    if (!ns || !ns.length) { cb.toast('Select a part that plays notes after the playhead', true); return; }
    stop(); cb.stopMain(); busy = true; info.textContent = 'singing through the engine…'; syncBtn();
    const my = ++hearSeq;
    try {
      const key = JSON.stringify([P, ns, bpm]), t0 = performance.now();
      let buf = cache.get(key);
      if (!buf) { const ctx = await cb.ctx(), wav = await api.design.audition(cb.pid(), { kind: 'vocal', preset: P, notes: ns, bpm, role: P.role || 'melody' }), meta = wav.expressive; buf = await ctx.decodeAudioData(wav); buf.expressive = meta; cache.set(key, buf); }
      if (my !== hearSeq) return;
      busy = false;
      const ctx = await cb.ctx(), s = ctx.createBufferSource(); s.buffer = buf; s.connect(ctx.monitor || ctx.destination); playing = s;
      s.onended = () => { if (playing === s) { playing = null; syncBtn(); } };
      startPreview(s);
      lastBuf = buf; if (aud.parentNode) aud.parentNode.hidden = false; drawAudition(aud, buf, '#ff6fa8');
      const a = audStats(buf), f = (v, d = 1) => (v == null ? '—' : v.toFixed(d));
      readout.replaceChildren(...[['peak', `${f(a.peakDb)} dB`], ['rms', `${f(a.rmsDb)} dB`], ['attack', `${f(a.attackMs, 0)} ms`], ['brightness', `${f(a.centroidHz, 0)} Hz`], ['decay', a.decayS == null ? 'past the end' : `${f(a.decayS, 2)} s`]].map(([k, v]) => h('span', {}, `${k} `, h('b', {}, v))), expressiveView(buf.expressive));
      info.textContent = `${buf.duration.toFixed(1)} s${performance.now() - t0 > 50 ? ` · rendered in ${((performance.now() - t0) / 1000).toFixed(1)} s` : ''}`;
    } catch (e) { if (my === hearSeq) { info.textContent = ''; cb.toast(e.message, true); } } finally {
      if (my === hearSeq) busy = false;
      syncBtn();
    }
  }

  // ------------------------------------------------------------------ right: identity, save, raw JSON
  function drawRight() {
    if (!P) { right.replaceChildren(); return; }
    const roles = ['melody', 'lead', 'vocal', 'counter', 'pad', 'chord', 'texture', 'drone'];
    const card = (title, kids, closed) => { const d = h('details', { class: 'fk-card', open: closed ? undefined : true }); d.append(h('summary', {}, title), ...kids.filter(Boolean)); return d; };
    right.replaceChildren(
      card('Raw JSON', [rawJson()], true),
      card('Identity', [
        text('Name', () => P.name, (v) => { P.name = v.trim(); changed(); }, { placeholder: 'lowercase_name', title: 'presets/vocals/<name>.json; a part sings it as instrument "<name>"' }),
        text('Character', () => P.character, (v) => { P.character = v; changed(); }, { rows: 3, placeholder: 'One sentence: who sings, how, and why this voice for this piece' }),
        sel('Role', () => P.role || 'melody', (v) => { P.role = v; changed(); }, roles),
        text('Category', () => P.category, (v) => { P.category = v; changed(); }, { placeholder: 'solo, choir_layered, chant…' }),
        text('Sound', () => P.phonetic_sound, (v) => { P.phonetic_sound = v; changed(); }, { placeholder: 'what is sung: "oo / ah", a syllable, a hum' }),
        text('Range low', () => (P.register_range || [])[0], (v) => { P.register_range = [v, (P.register_range || [])[1] || 'C5']; changed(true); }, { placeholder: 'A3' }),
        text('Range high', () => (P.register_range || [])[1], (v) => { P.register_range = [(P.register_range || [])[0] || 'C3', v]; changed(true); }, { placeholder: 'E5' }),
        text('Sources', () => P.sources, (v) => { P.sources = v; changed(); }, { rows: 2, lines: true, placeholder: 'Knowledge-base ids or research notes it rests on' })]),
      saveCard(card));
  }
  function saveCard(card) {
    const opts = [['none', 'Only save the preset'], ...(cat.tracks.length ? [['assign', 'Sing a part of the score with it']] : []), ['add', 'Add a new part on it']];
    const kids = [sel('Then', () => then, (v) => { then = v; drawRight(); }, opts)];
    if (then === 'assign') kids.push(sel('Part', () => assignTo, (v) => { assignTo = v; }, cat.tracks.map((t) => [t.name, `${t.name} (${t.instrument})`])));
    if (then === 'add') kids.push(text('Part name', () => newPart.name, (v) => { newPart.name = v.trim(); }), sel('Role', () => newPart.role, (v) => { newPart.role = v; }, ['melody', 'lead', 'counter', 'pad', 'chord', 'texture', 'drone']));
    kids.push(h('div', { class: 'note' }, `presets/vocals/${P.name || '<name>'}.json in this project; a file it replaces is backed up to .ui_backups/.`), h('div', { class: 'row' }, h('button', { title: 'Save this voice to your own library (~/.config/music-generator/presets/), read by every project. The score is not changed.', onclick: () => save(false, 'library') }, 'Save to my library')));
    return card('Save', kids);
  }
  function rawJson() {
    return jsonBox({ get: () => P, set: (d) => { P = d; changed(true); }, toast: cb.toast, example: () => api.design.example(cb.pid(), 'vocal'), kind: 'vocal', pid: cb.pid });
  }


  async function save(overwrite, to) {
    if (!P) return false;
    const nm = await ensureName(P.name, P, 'vocal', V.presets.map((x) => x.name).filter((x) => x !== openedAs));
    if (!nm) return false;
    if (nm !== P.name) { P.name = nm; drawAll(); }
    const mine = !to && openedAs && openedAs === P.name && V.presets.some((e) => e.name === P.name && e.origin === 'project');
    const body = { kind: 'vocal', preset: P, overwrite: overwrite || mine, to };
    if (!to && then === 'assign' && assignTo) body.assign = assignTo;
    if (!to && then === 'add') body.add_track = { name: newPart.name, role: newPart.role };
    try {
      const r = await api.design.save(cb.pid(), body);
      saved = JSON.stringify(P); openedAs = P.name; isNew = false;
      cb.toast(`Saved ${r.written.join(', ')}${r.note ? ` — ${r.note}` : ''}`);
      cat = null; await ensure(); drawLeft(); cb.update();
      await cb.onSaved(r, body.assign || body.add_track ? body : { assign: P.name });
      return true;
    } catch (e) {
      if ((e.data && e.data.exists) || /exists in (this project|your library)/.test(e.message)) {
        const ok = await choose('Replace the voice?', `${e.message}. Replace it? The old file is backed up to .ui_backups/.`, [{ label: 'Cancel', value: false }, { label: 'Replace', value: true, primary: true }]);
        return ok ? save(true, to) : false;
      }
      cb.toast(e.message, true); return false;
    }
  }

  window.addEventListener('resize', () => { if (!el.hidden && P) drawVoice(); });
  // getPath is kept for the page tests (window.__mixer.studio) and a console look at what a macro drives
  view.valueAt = (path) => (P ? getPath(P, path) : undefined);
  return view;
}
