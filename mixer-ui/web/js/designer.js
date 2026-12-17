// designer.js - the Instrument designer (a full-screen studio view, studio.js): build an instrument from what the engine already has, hear it, save it, play a part on it.
//   Hybrid: two to four layers of different kinds (a modelled voice, a General MIDI program, an SFZ library instrument) heard
//           as one stem (scripts/hybrid.py). Saved as presets/hybrids/<name>.json, played as hybrid:<name>.
//   Model:  an instrument/2 preset - voices, each an exciter into a chain of resonators (scripts/instrument_engine/).
//           Start from a shipped model or a world instrument's blueprint. Saved as presets/instruments/<name>.json (synth:<name>).
// The form is a rack (synthkit.js), laid out the way commercial instruments are: macros on top (one knob, several parameters),
// a key × velocity mapping of every voice / layer, then one module per voice / layer with tabs - a model voice's Source
// (exciter → resonators), Filter, Amp (DAHDSR), Mod (LFOs + a source → target matrix) and Zone; a hybrid layer's Source, Mix,
// Zone and Envelope - and the preset's insert effects. Ranges, units and help come from instrument_engine/shaping.ui_spec.
// Every number the form shows comes from the preset; the fields a model may declare come from the engine's schema
// (designer.catalog), so nothing here is a second list. The engine checks each change and renders each audition.
// Around the form: undo/redo of every edit, a map of the design (the layers over the keyboard range, or each voice's
// exciter → resonator chain), the takes heard so far with an A/B reference, a WAV of any take, and the computer keyboard
// as a piano (A W S E D F T G Y H U J K, Z/X octave).
import { api } from './api.js';
import { h } from './strip.js';
import { jsonBox } from './jsonbox.js';
import { fixRow } from './fixkit.js';
import { pitchName } from './beats.js';
import { modelNote, warm as warmModel } from './modelvoice.js';
import { wavBytes, downloadWav, downloadZip } from './wavfile.js';
import { testRack, buildChain, stateOf, roomConvolver } from './testrack.js';
import { browseFolders } from './folderbrowser.js';
import { $, startPreview } from './ui.js';
import { stats as audStats, drawAudition } from './analysis.js';
import { expressiveView, expressiveShort } from './expressive.js';
import { knob, bound, seg, envEditor, filterEditor, lfoEditor, modMatrix, keymap, macroBar, learn, setLearn } from './synthkit.js';
import { ensureName, suggestName } from './naming.js';

const ROLES = ['melody', 'lead', 'counter', 'chord', 'pad', 'bass', 'arp', 'texture', 'drone'];

const fmtVal = (v) => (v == null ? '' : Array.isArray(v) && v.every((x) => typeof x === 'number') ? v.join(', ')
  : typeof v === 'object' ? JSON.stringify(v) : String(v));
function parseVal(s) {
  s = String(s).trim();
  if (s === '') return undefined;
  if (/^[[{]/.test(s)) return JSON.parse(s);
  if (/^-?[\d.]+(e-?\d+)?$/i.test(s)) return Number(s);
  if (/^-?[\d.]+(\s*,\s*-?[\d.]+)+$/.test(s)) return s.split(',').map(Number);
  if (s === 'true' || s === 'false') return s === 'true';
  return s;
}

// the design kind a pasted preset is written in (designer.py detect_kind says the same): instrument/N or modal/N
// (or voices) is a model, layers a hybrid; a JSON that says neither keeps the page's choice
function guessKind(p, asked) {
  if (!p || typeof p !== 'object') return asked;
  if (/^(instrument|modal)\//.test(String(p.engine || '')) || Array.isArray(p.voices)) return 'model';
  if (Array.isArray(p.layers)) return 'hybrid';
  return asked;
}

export function createDesigner(el, cb) {
  let tbEditing = null;                             // the name of the test setup's instrument open here, if any
  // a design opened from a test setup: the setup's other inline instruments go with every check and audition, so a hybrid
  // layer can name one of its models ("source": "model", "instrument": "<inline name>") and is checked and heard as the setup plays it
  const inlineCtx = () => (tbEditing && P && P.name === tbEditing && Object.keys(tb.instruments || {}).length > 1 ? { instruments: tb.instruments } : {});
  const inlineModels = () => Object.entries(inlineCtx().instruments || {})
    .filter(([n, q]) => n !== tbEditing && q && (String(q.engine || '').startsWith('instrument/') || q.voices)).map(([n]) => n);
  let clean = null, fresh = false, openedAs = null, cat = null, kind = 'hybrid', P = null, note = '', status = { problems: [], rules: [] }, timer = null, playing = null, busy = false;
  let playingKey = null, pendingKey = null;                     // which preview button is heard now / still rendering: 'main', 'layer2', 'voice0', 'take5'
  const cache = new Map();
  let undo = [], redo = [], snap = null, lastPush = 0;          // edit history: JSON snapshots of P
  const takes = []; let refTake = null, takeSeq = 0;              // auditions heard, newest first; refTake: the A of an A/B
  let filter = '';
  const jump = new Map();                                          // map box -> the card it edits
  el.classList.add('ds');
  const left = h('div', { class: 'ds-col ds-left' }), mid = h('div', { class: 'ds-col ds-mid' }), right = h('div', { class: 'ds-col ds-right' });
  el.append(left, mid, right);

  async function ensure() {
    if (cat && cat.pid === cb.pid()) return;
    cat = await api.design.catalog(cb.pid()); cat.pid = cb.pid(); drawLeft(); drawMid(); drawRight();
  }

  // ---------------------------------------------------------------- start
  function drawLeft() {
    const seg = h('div', { class: 'seg' }, ...['hybrid', 'model'].map((k) => h('button', { class: k === kind ? 'on' : '', onclick: () => { kind = k; drawLeft(); } }, k === 'hybrid' ? 'Hybrid' : 'Model')));
    const sel = h('select', { size: 12, class: 'ds-from' });
    const q = filter.toLowerCase();
    const grp = (label, items) => {
      items = items.filter(([v, t, title]) => !q || v.startsWith('blank:') || v.startsWith('setup:') || `${t} ${title || ''}`.toLowerCase().includes(q));
      if (items.length) sel.append(h('optgroup', { label }, ...items.map(([v, t, title]) => h('option', { value: v, title: title || '' }, t))));
    };
    const search = h('input', { type: 'search', class: 'ds-search', placeholder: 'Filter (name, region, kind)…', value: filter });
    search.addEventListener('keydown', (e) => { e.stopPropagation(); if (e.key === 'Enter') begin(sel.value); });
    search.addEventListener('input', () => { filter = search.value; const at = search.selectionStart; drawLeft(); const n = left.querySelector('.ds-search'); n.focus(); n.setSelectionRange(at, at); });
    if (kind === 'hybrid') {
      grp('New', [['blank:', 'Blank hybrid (a model + a GM layer)']]);
      for (const o of ['project', 'shipped']) grp(o === 'project' ? "This project's hybrids" : 'Shipped hybrids', cat.hybrids.filter((x) => x.origin === o).map((x) => [`from:${x.name}`, x.name, `${x.character}\n${x.layers.join(' + ')}`]));
    } else {
      grp('New', [['blank:', 'Blank physical model (one struck voice)']]);
      for (const o of ['project', 'shipped']) grp(o === 'project' ? "This project's models" : 'Shipped models', cat.models.filter((x) => x.origin === o).map((x) => [`from:${x.name}`, x.name, x.summary]));
      grp(`World instruments (${cat.world.filter((w) => w.usable).length} modelled, others approximated)`, cat.world.map((w) => [`world:${w.id}`, `${w.usable ? '' : '≈ '}${w.name}`, `${w.region} · ${w.feasibility}`]));
    }
    grp('Arrangement', [['setup:multi_instrument_template', 'Multi-instrument arrangement (template)',
      'Several instruments playing together: an invented model, an invented hybrid and a GM cello, each with notes, a group, a rack and a place.\nOpens as a setup: the bar on top switches instruments and plays or exports the arrangement.']]);
    sel.selectedIndex = 0;
    const desc = h('div', { class: 'note' }, kind === 'hybrid'
      ? 'One written part played through 2–4 layers of different kinds — a physical model, a General MIDI program, a sampled library — summed into one stem. The way to build an instrument that does not exist.'
      : 'A physical model: each voice is an exciter (strike, bow, breath, reed) into resonators (string, bar, tube, membrane, formants). Start from a model or from the world-instrument database’s blueprint.');
    left.replaceChildren(h('div', { class: 'ds-h' }, 'New instrument'), seg, h('div', { class: 'lbl' }, 'Start from'), search, sel,
      h('button', { class: 'primary', onclick: () => begin(sel.value) }, 'Start designing'), desc);
    sel.addEventListener('dblclick', () => begin(sel.value));
  }

  async function begin(v) {
    if (!v) return;
    if (P && !(await cb.guard('Start another instrument anyway?'))) return;
    const [how, what] = v.split(/:(.*)/s);
    if (how === 'setup') {                            // a shipped arrangement template: opens as a setup, not one instrument
      try { cb.toast(await toSetup((await api.design.testbed.load(cb.pid(), what)).testbed)); } catch (e) { cb.toast(e.message, true); }
      return;
    }
    const body = { kind, ...(how === 'blank' ? { blank: true } : how === 'world' ? { world: what } : { from: what }) };
    try {
      const r = await api.design.start(cb.pid(), body);
      P = r.preset; note = r.note || '';
      const taken = [...cat.models, ...cat.hybrids].map((x) => x.name);
      if (how === 'from' && r.origin === 'project') { P.name = what; openedAs = what; }   // the project's own preset: Save replaces it
      else {                                       // a shipped preset, a world entry or a blank: a design of its own, under a name that says what it is
        openedAs = null;
        P.name = how === 'blank' ? '' : how === 'world' ? suggestName({ character: what }, kind, taken) : suggestName({ ...P, character: `${P.name || ''} ${P.character || ''}` }, kind, taken);
      }
      cache.clear(); drawMid(); drawRight(); recheck(true);
      clean = JSON.stringify(P); fresh = true; resetHistory(); cb.update();      // after the first draw: the form fills its defaults
    } catch (e) { cb.toast(e.message, true); }
  }

  // ---------------------------------------------------------------- form helpers
  function changed() {
    const now = JSON.stringify(P);
    if (snap != null && now !== snap) {
      // typing in one field is one step: edits less than 0.8 s apart are folded into the step before them
      if (!(Date.now() - lastPush < 800 && undo.length)) undo.push(snap);
      if (undo.length > 200) undo.shift();
      redo = []; lastPush = Date.now();
    }
    snap = now; cache.clear(); recheck(); drawMap(); drawTools(); cb.update();
    if (tbEditing && P && P.name === tbEditing) syncInline();   // an instrument of the test setup being edited: the setup follows
  }
  function resetHistory() { undo = []; redo = []; snap = JSON.stringify(P); lastPush = 0; drawTools(); }
  function step(from, to) {
    if (!from.length) return;
    to.push(JSON.stringify(P)); P = JSON.parse(from.pop()); snap = JSON.stringify(P); lastPush = 0;
    const y = mid.scrollTop; cache.clear(); drawMid(); mid.scrollTop = y; recheck(); drawTools(); cb.update();
  }
  const undoBtn = h('button', { title: 'Undo the last edit (Ctrl+Z)', onclick: () => step(undo, redo) }, '↶ Undo');
  const redoBtn = h('button', { title: 'Redo (Ctrl+Shift+Z or Ctrl+Y)', onclick: () => step(redo, undo) }, '↷ Redo');
  const histLbl = h('span', { class: 'sub' });
  function drawTools() {
    undoBtn.disabled = !undo.length; redoBtn.disabled = !redo.length;
    histLbl.textContent = undo.length ? `${undo.length} edit${undo.length > 1 ? 's' : ''} this session` : 'no edits yet';
  }
  const tools = h('div', { class: 'ds-tools' }, undoBtn, redoBtn, histLbl, h('span', { class: 'grow' }),
    h('button', { title: 'Fold every voice / layer card to its header', onclick: () => mid.querySelectorAll('.ds-card.fold-able').forEach((c) => c.classList.add('folded')) }, 'Fold all'),
    h('button', { title: 'Open every card', onclick: () => mid.querySelectorAll('.ds-card.folded').forEach((c) => c.classList.remove('folded')) }, 'Unfold all'),
    h('button', { title: 'Copy the preset JSON to the clipboard', onclick: async () => { try { await navigator.clipboard.writeText(JSON.stringify(P, null, 2)); cb.toast('Preset JSON copied'); } catch (e) { cb.toast(e.message, true); } } }, 'Copy JSON'));

  // ---------------------------------------------------------------- the map: what the design is, at a glance
  const map = h('div', { class: 'ds-map' });
  function goTo(key) {
    const c = jump.get(key); if (!c) return;
    c.classList.remove('folded'); c.scrollIntoView({ behavior: 'smooth', block: 'start' });
    c.classList.add('flash'); setTimeout(() => c.classList.remove('flash'), 900);
  }
  function drawMap() {
    if (!P || !cat) { map.replaceChildren(); return; }
    if (kind === 'hybrid') map.replaceChildren(...hybridMap()); else map.replaceChildren(...modelMap());
  }
  function hybridMap() {
    // each layer's notes over the instrument's range: a layer limited by pitch_range plays only its bar
    const r = P.range || [36, 84], lo = Math.max(0, Math.min(r[0], 127) - 6), hi = Math.min(127, Math.max(r[1], 0) + 6), span = Math.max(1, hi - lo);
    const pct = (p) => `${((Math.max(lo, Math.min(hi, p)) - lo) / span * 100).toFixed(2)}%`;
    const L = P.layers || [];
    const gains = L.map((ly) => +ly.gain_db || 0), top = Math.max(0, ...gains);
    const axis = h('div', { class: 'ds-axis' });
    for (let p = Math.ceil(lo / 12) * 12; p <= hi; p += 12) axis.append(h('span', { style: `left:${pct(p)}` }, pitchName(p)));
    const rows = L.map((ly, i) => {
      const pr = Array.isArray(ly.pitch_range) && ly.pitch_range.length === 2 ? ly.pitch_range : r;
      const a = Math.max(pr[0], r[0]), b = Math.min(pr[1], r[1]);
      const what = ly.source === 'sfz' ? `${ly.library}/${ly.instrument}` : ly.instrument;
      const g = gains[i], w = Math.max(4, 100 + (g - top) * 2.5);    // the level bar: 0 dB below the loudest layer = full, -40 dB = empty
      return h('div', { class: 'ds-mrow', title: 'Click: edit this layer', onclick: () => goTo(`layer${i}`) },
        h('span', { class: `ds-mname src-${ly.source}` }, ly.name || `layer${i + 1}`),
        h('div', { class: 'ds-mtrack' }, h('div', { class: 'ds-rangebar' , style: `left:${pct(r[0])};width:calc(${pct(r[1])} - ${pct(r[0])})` }),
          b >= a ? h('div', { class: `ds-mbar src-${ly.source}`, style: `left:${pct(a)};width:calc(${pct(b + 1)} - ${pct(a)})` }, `${ly.source === 'sf2' ? 'GM' : ly.source === 'sfz' ? 'SFZ' : 'model'} · ${what || '?'}`)
            : h('div', { class: 'ds-mnone' }, 'plays nothing inside the range')),
        h('span', { class: 'ds-mlvl', title: `${g} dB${ly.transpose ? `, ${ly.transpose > 0 ? '+' : ''}${ly.transpose} st` : ''}${ly.delay_ms ? `, ${ly.delay_ms} ms late` : ''}` },
          h('i', { style: `width:${Math.min(100, w)}%` }), `${g > 0 ? '+' : ''}${g} dB`));
    });
    const kinds = new Set(L.map((l) => l.source));
    return [h('div', { class: 'ds-mhead' }, h('b', {}, 'Layer map'), h('span', { class: 'sub' }, ` ${L.length} layer${L.length === 1 ? '' : 's'}, ${kinds.size} kind${kinds.size === 1 ? '' : 's'} · range ${pitchName(r[0])}–${pitchName(r[1])} · click a row to edit it`)),
      ...rows, h('div', { class: 'ds-mrow' }, h('span', { class: 'ds-mname' }), axis, h('span', { class: 'ds-mlvl' }))];
  }
  function modelMap() {
    // each voice: its exciter into its chain of resonators, then its level, summed into the instrument
    const V = P.voices || [];
    const pick = (o, keys) => keys.filter((k) => o[k] != null && typeof o[k] !== 'object').slice(0, 3).map((k) => `${k} ${fmtVal(o[k])}`).join(' · ');
    const rows = V.map((v, i) => {
      const ex = v.excite || {}, R = v.resonators || [];
      const box = (cls, head, sub, key) => h('div', { class: `ds-box ${cls}`, title: 'Click: edit it', onclick: () => goTo(key) }, h('b', {}, head), sub ? h('small', {}, sub) : null);
      const chain = [box('ex', ex.kind || 'exciter', pick(ex, ['f0', 'tau', 'attack', 'harmonics', 'noise_mix']), `voice${i}`)];
      R.forEach((r, j) => chain.push(h('span', { class: 'ds-arrow' }, '→'), box('res', r.kind, pick(r, ['law', 'f1', 'n', 't60', 'formants']), `voice${i}`)));
      if (v.vibrato) chain.push(h('span', { class: 'ds-arrow' }, '→'), box('mod', 'vibrato', pick(v.vibrato, ['hz', 'cents', 'delay_s']), `voice${i}`));
      chain.push(h('span', { class: 'ds-arrow' }, '→'), h('div', { class: 'ds-box gain' }, h('b', {}, `${v.gain_db ?? 0} dB`), h('small', {}, (v.events && v.events.kind) || '')));
      return h('div', { class: 'ds-flow' }, h('span', { class: 'ds-mname', onclick: () => goTo(`voice${i}`) }, v.name || `voice${i + 1}`), ...chain);
    });
    return [h('div', { class: 'ds-mhead' }, h('b', {}, 'Signal flow'), h('span', { class: 'sub' }, ` ${V.length} voice${V.length === 1 ? '' : 's'} summed into one instrument · click a box to edit it`)),
      ...(rows.length ? rows : [h('div', { class: 'sub' }, 'No voices yet: add one below.')]), V.length > 1 ? h('div', { class: 'ds-sum' }, `Σ ${V.length} voices → ${P.name || 'instrument'}`) : null];
  }
  function field(label, obj, key, opts = {}) {
    const v = obj[key];
    let inp;
    if (opts.type === 'area') inp = h('textarea', { rows: opts.rows || 2, placeholder: opts.ph || '' }, v == null ? '' : opts.lines ? (v || []).join('\n') : String(v));
    else if (opts.type === 'bool') inp = h('input', { type: 'checkbox', checked: !!v });
    else if (opts.options) { inp = h('select', {}, ...opts.options.map((o) => h('option', { value: o }, o))); inp.value = v ?? opts.options[0]; }
    else inp = h('input', { value: fmtVal(v), placeholder: opts.ph || '', class: opts.small ? 'ds-num' : '' });
    const set = () => {
      let nv;
      try {
        if (opts.type === 'bool') nv = inp.checked;
        else if (opts.lines) nv = inp.value.split('\n').map((x) => x.trim()).filter(Boolean);
        else if (opts.type === 'area' || opts.type === 'text' || opts.options) nv = inp.value;
        else nv = parseVal(inp.value);
        inp.classList.remove('bad');
      } catch { inp.classList.add('bad'); return; }
      if (nv === undefined || nv === '') delete obj[key]; else obj[key] = nv;
      if (opts.after) opts.after(nv);
      changed();
    };
    inp.addEventListener(opts.type === 'bool' || opts.options ? 'change' : 'input', set);
    inp.addEventListener('keydown', (e) => e.stopPropagation());
    return h('label', { class: `ds-f${opts.wide ? ' wide' : ''}`, title: opts.title || '' }, h('span', {}, label), inp);
  }
  const card = (title, ...kids) => h('div', { class: 'ds-card' }, h('div', { class: 'ds-ct' }, ...[].concat(title)), ...kids);
  // a voice or layer card: its header folds the body away, and the map jumps to it
  function foldCard(key, title, ...kids) {
    const c = h('div', { class: 'ds-card fold-able' });
    const tog = h('button', { class: 'ds-x ds-fold', title: 'Fold / unfold', onclick: () => c.classList.toggle('folded') }, '▾');
    c.append(h('div', { class: 'ds-ct' }, tog, ...[].concat(title)), h('div', { class: 'ds-body' }, ...kids));
    jump.set(key, c);
    return c;
  }
  const small = (txt, title, fn) => h('button', { class: 'ds-x', title, onclick: fn }, txt);
  // a preview button: ▶ while idle, … while its render is on its way, ■ while it plays; a click on … or ■ stops it
  function pvBtn(key, title, fn, cls = 'ds-x') { const b = h('button', { class: cls, 'data-pv': key, 'data-title': title, title, onclick: fn }); setPv(b); return b; }
  function setPv(b) {
    const k = b.dataset.pv, wait = pendingKey === k, on = wait || playingKey === k, main = k === 'main';
    if (k === 'arr') {                               // the arrangement: Rendering n% → Mixing → Stop while it plays → Play again
      b.textContent = wait ? (tbProg.hidden || tbProg.value >= 1 ? '… Mixing (click to stop)' : `… Rendering ${Math.round(tbProg.value * 100)}% (click to stop)`) : on ? '■ Stop' : '▶ Play arrangement';
      b.title = wait ? 'Rendering the parts and mixing them: click to cancel' : on ? 'Stop the arrangement' : b.dataset.title;
      b.classList.toggle('playing', on); b.classList.toggle('busy', wait);
      return;
    }
    b.textContent = wait ? (main ? '… rendering' : '…') : on ? (main ? '■ Stop' : '■') : (main ? '▶ Hear' : '▶');
    b.title = wait ? 'Rendering through the engine… click to cancel' : on ? 'Stop' : b.dataset.title;
    b.classList.toggle('playing', on);
  }
  const syncPv = () => el.querySelectorAll('button[data-pv]').forEach(setPv);

  // ---------------------------------------------------------------- the design
  // A rack, the way a commercial instrument is laid out: macros on top, the key/velocity mapping of every voice or layer,
  // then one module per voice (model) or layer (hybrid), each with tabs, then the insert effects and the paperwork.
  const tabs = new Map();                                   // card key -> the tab it shows
  const SH = () => cat.schema.shaping;
  function rebuild() { const y = mid.scrollTop; drawMid(); mid.scrollTop = y; changed(); }
  const commit = (re) => (re ? rebuild() : changed());
  function tabbed(key, list) {
    const cur = tabs.get(key) && list.some(([id]) => id === tabs.get(key)) ? tabs.get(key) : list[0][0];
    const body = h('div', { class: 'sk-tabbody' });
    const strip = h('div', { class: 'sk-tabs' });
    const show = (id) => {
      tabs.set(key, id);
      strip.querySelectorAll('button').forEach((b) => b.classList.toggle('on', b.dataset.id === id));
      const t = list.find((x) => x[0] === id); body.replaceChildren(...[].concat(t[2]()).filter(Boolean));
    };
    list.forEach(([id, label, , badge]) => strip.append(h('button', { 'data-id': id, onclick: () => show(id), title: label }, label, badge ? h('i', { class: 'sk-dot' }) : null)));
    show(cur);
    return [strip, body];
  }
  // where a knob lives in the preset, for a macro, and how to say it
  function describe(path) {
    const ps = path.split('.');
    const coll = P[ps[0]], it = Array.isArray(coll) ? coll[+ps[1]] || coll.find((x) => x && x.name === ps[1]) : null;
    const who = it ? (it.name || `${ps[0]} ${ps[1]}`) : ps[0];
    const leaf = ps[ps.length - 1], S = SH();
    const lab = (S.labels[leaf] || S.filter[leaf] || S.env[leaf] || S.lfo[leaf] || S.voice[leaf] || (cat.schema.hybrid_help || {})[leaf] || { label: leaf }).label;
    const mid2 = ps.slice(it ? 2 : 1, -1).filter((x) => !/^\d+$/.test(x)).join(' ');
    return `${who}${mid2 ? ` · ${mid2}` : ''} · ${lab}`;
  }
  const getPath = (path) => path.split('.').reduce((o, k) => (o == null ? o : Array.isArray(o) && !/^\d+$/.test(k) ? o.find((x) => x && x.name === k) : o[k]), P);
  function setPath(path, v) {
    const ps = path.split('.'); let o = P;
    for (const k of ps.slice(0, -1)) { const nx = Array.isArray(o) && !/^\d+$/.test(k) ? o.find((x) => x && x.name === k) : o[k]; if (nx == null) { o[k] = {}; o = o[k]; } else o = nx; }
    o[ps[ps.length - 1]] = v;
  }
  function mapMacros() {
    learn.mapped.clear();
    (P.macros || []).forEach((m, i) => (m.targets || []).forEach((t) => learn.mapped.set(t.path, i)));
  }
  function macrosCard() {
    const M = P.macros || [];
    const take = (path, k) => {
      const m = (P.macros || [])[learn.macro]; if (!m) return;
      m.targets = (m.targets || []).filter((t) => t.path !== path);
      const v = +k.value, lo = +k.min, hi = +k.max, log = lo > 0 && hi / lo >= 50;
      const top = log ? Math.min(hi, v * 4) : Math.min(hi, v + (hi - lo) * 0.5), bot = log ? Math.max(lo, v / 4) : Math.max(lo, v - (hi - lo) * 0.5);
      if (m.targets.length >= SH().limits.macro_targets) { cb.toast(`A macro drives at most ${SH().limits.macro_targets} parameters`, true); return; }
      m.targets.push({ path, min: +bot.toPrecision(4), max: +top.toPrecision(4) });
      setPath(path, +(bot + (top - bot) * m.value).toPrecision(5));
      cb.toast(`${m.name} → ${describe(path)}: ${+bot.toPrecision(4)} … ${+top.toPrecision(4)} ${k.unit || ''}`);
      rebuild();
    };
    const arm = (i) => { setLearn(i, take); rebuild(); };
    return card([h('b', {}, 'Macros'), h('span', { class: 'sub' }, ' one knob, several parameters: Assign, then click the knobs it should drive')],
      macroBar({ macros: P.macros || (P.macros = []), max: SH().limits.macros, describe, set: setPath, arm,
        onCommit: (re) => { if (!(P.macros || []).length) delete P.macros; commit(re); } }));
  }
  function mappingCard() {
    const r = P.range || [36, 84];
    const items = kind === 'hybrid'
      ? (P.layers || []).map((ly) => ({ label: ly.name || ly.source, keys: ly.pitch_range ? [...ly.pitch_range] : [...r], vels: ly.vel_range ? [...ly.vel_range] : null, muted: !!ly.mute }))
      : (P.voices || []).map((v) => ({ label: v.name || 'voice', keys: v.keys ? [...v.keys] : [...r], vels: v.vels ? [...v.vels] : null }));
    const km = keymap({ items, range: r,
      onPick: (i) => goTo(`${kind === 'hybrid' ? 'layer' : 'voice'}${i}`),
      onChange: (i, keys, vels, final) => {
        const o = kind === 'hybrid' ? P.layers[i] : P.voices[i];
        const full = keys[0] <= r[0] && keys[1] >= r[1];
        const kk = kind === 'hybrid' ? 'pitch_range' : 'keys', vk = kind === 'hybrid' ? 'vel_range' : 'vels';
        if (full) delete o[kk]; else o[kk] = keys;
        if (vels && !(vels[0] === 0 && vels[1] === 127)) o[vk] = vels; else delete o[vk];
        if (final) { tabs.set(`${kind === 'hybrid' ? 'layer' : 'voice'}${i}`, 'zone'); rebuild(); }
      } });
    return card([h('b', {}, 'Mapping'), h('span', { class: 'sub' }, kind === 'hybrid' ? ' the notes and velocities each layer plays' : ' the notes and velocities each voice plays (zones)')], km);
  }
  function exprMapCard() {
    // a sibling of the key×velocity map: one bar per voice or layer over expression 0..127, the fades drawn as ramps
    const list = kind === 'hybrid' ? (P.layers || []) : (P.voices || []);
    const zk = kind === 'hybrid' ? 'expr_range' : 'exprs';
    if (!list.some((o) => o && o[zk])) return null;
    const W = 320, rowH = 18, H = list.length * rowH + 16, X = (x) => 4 + (W - 8) * x / 127;
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', `0 0 ${W} ${H}`); svg.setAttribute('class', 'ds-exmap');
    const el = (t, a) => { const e = document.createElementNS('http://www.w3.org/2000/svg', t); for (const k in a) e.setAttribute(k, a[k]); svg.appendChild(e); return e; };
    list.forEach((o, i) => {
      const z = o[zk] || [0, 127], f = +o.expr_fade || 0, y0 = 4 + i * rowH, y1 = y0 + rowH - 4;
      const pts = [[Math.max(0, z[0] - f), y1], [z[0], y0], [z[1], y0], [Math.min(127, z[1] + f), y1]];
      el('polygon', { points: pts.map(([x, y]) => `${X(x)},${y}`).join(' '), class: o[zk] ? 'on' : 'full' });
      el('text', { x: X(z[0]) + 3, y: y1 - 3, class: 'lbl' }).textContent = o.name || (kind === 'hybrid' ? o.source : 'voice');
    });
    el('text', { x: 4, y: H - 2, class: 'ax' }).textContent = 'soft (0)';
    el('text', { x: W - 60, y: H - 2, class: 'ax' }).textContent = 'full (127)';
    return card([h('b', {}, 'Expression map'), h('span', { class: 'sub' }, ` how each ${kind === 'hybrid' ? 'layer' : 'voice'} fades in and out as expression rises while a note is held`)], svg);
  }

  function drawMid() {
    if (!P) {
      mid.replaceChildren(rawJson(true), h('div', { class: 'ds-empty' }, h('b', {}, 'Design an instrument'),
        h('p', {}, 'Choose a starting point on the left. Shape its layers or its physics with the rack (envelopes, filter, LFOs, a mod matrix, macros, key and velocity zones), hear it through the engine, then save it to this project and play a part on it.'),
        h('p', { class: 'sub' }, 'A design is a preset: hybrids go to presets/hybrids/, models to presets/instruments/. Nothing is written until you save.'),
        h('p', { class: 'sub' }, 'Or paste JSON above: one instrument opens here; an arrangement (several instruments and parts) opens with its timeline on top and its first instrument below.')),
        tbBar);
      return;
    }
    mapMacros();
    const top = h('div', { class: 'ds-grid' },
      field('Name', P, 'name', { ph: 'lowercase_name', title: 'The preset name: the part plays it as ' + (kind === 'hybrid' ? 'hybrid:<name>' : 'synth:<name>') }),
      field('Range low', P.range || (P.range = [36, 84]), 0, { small: true, title: 'Lowest MIDI note' }),
      field('Range high', P.range, 1, { small: true, title: 'Highest MIDI note' }),
      field('Sustains', P, 'sustain', { type: 'bool', title: 'A held note keeps sounding (bowed, blown) rather than decaying (struck, plucked)' }),
      kind === 'hybrid' ? field('Phase align', P, 'phase_align', { type: 'bool', title: 'Phase-align periodic cycles across hybrid/SFZ dynamic layers during swells' })
        : field('Expr bloom', P, 'expression_bloom', { type: 'bool', title: 'Drive harmonic tilt continuously from the expression curve (zero phasing)' }),
      kind === 'model' ? field('Bloom dB', P, 'expression_bloom_db', { small: true, title: 'Peak high-shelf brightness span (0..24 dB) across expression' }) : '',
      kind === 'hybrid' ? field('Invented', P, 'invention', { type: 'bool', title: 'This instrument does not exist (AGENTS.md: an invented instrument is declared)' })
        : inventedBox(),
      field('Character', P, 'character', { type: 'area', wide: true, ph: 'One sentence: what it is and how it sounds (the project gate requires it)' }));
    jump.clear();
    const parts = kind === 'hybrid' ? hybridForm() : modelForm();
    drawMap(); drawTools();
    mid.replaceChildren(rawJson(), tbTop, tbBar, tools, h('div', { class: 'ds-note' }, note), top, macrosCard(), mappingCard(), exprMapCard(), map, ...parts, fxCard(),
      card('Sources', field('', P, 'sources', { type: 'area', lines: true, wide: true, rows: 3, ph: 'One per line: the paper, book, knowledge-base id or measurement each layer’s physics rests on' })),
      card('Notes', field('', P, 'notes', { type: 'area', wide: true, rows: 3, ph: 'Why these choices; for an invented instrument, that its numbers are starting values' })),
      );
  }

  function inventedBox() {
    const has = () => /INVENTED/i.test(P.summary || '');
    const b = h('input', { type: 'checkbox', checked: has() });
    b.addEventListener('change', () => {
      if (b.checked) {
        if (!has()) P.summary = `INVENTED: ${P.summary || ''}`;
        if (!/INVENTED/i.test(P.notes || '')) P.notes = `INVENTED: an instrument that does not exist; its numbers are starting values. ${P.notes || ''}`.trim();
      } else { P.summary = (P.summary || '').replace(/^INVENTED:\s*/i, ''); P.notes = (P.notes || '').replace(/^INVENTED:[^.]*\.\s*/i, ''); }
      drawMid(); changed();
    });
    return h('label', { class: 'ds-f', title: 'This instrument does not exist: marked INVENTED in its summary and notes (AGENTS.md)' }, h('span', {}, 'Invented'), b);
  }

  // ---------------------------------------------------------------- hybrid: one module per layer
  function hyKnob(ly, k, i, extra = {}) {
    const rg = cat.schema.hybrid_ranges[k] || [0, 1], hp = (cat.schema.hybrid_help || {})[k] || { label: k };
    const def = { gain_db: 0, pan: 0, transpose: 0, delay_ms: 0, velocity_scale: 1, attack_ms: 120, sustain_delay_ms: 60 }[k];
    return bound(ly, k, { min: rg[0], max: rg[1], default: def, label: hp.label, unit: hp.unit, help: hp.help },
      { size: 36, path: `layers.${i}.${k}`, step: k === 'transpose' ? 1 : undefined, onChange: () => changed(), ...extra });
  }
  function pairKnobs(obj, key, labels, i, base, def = [0, 127], unit = '') {
    const cur = () => obj[key] || def;
    const mk = (j) => knob({ label: labels[j], value: cur()[j], def: def[j], min: 0, max: 127, unit, step: 1, size: 36,
      help: `${labels[j]} (0..127)${unit === 'MIDI' ? ` · ${pitchName(cur()[j])}` : ''}`,
      onChange: (v) => { const p = [...cur()]; p[j] = v; if (p[0] > p[1]) p[1 - j] = v; if (p[0] === def[0] && p[1] === def[1]) delete obj[key]; else obj[key] = p; rebuild(); } });
    return [mk(0), mk(1)];
  }
  function hybridForm() {
    const L = P.layers || (P.layers = []);
    const cards = L.map((ly, i) => {
      const src = h('select', { title: 'What plays this layer' }, ...cat.schema.hybrid_sources.map((s) => h('option', { value: s }, { model: 'Model', sf2: 'GM (SoundFont)', sfz: 'SFZ library' }[s] || s)));
      src.value = ly.source;
      src.addEventListener('change', () => {
        ly.source = src.value;
        if (ly.source === 'model') { ly.instrument = cat.models[0] && cat.models[0].name; delete ly.library; }
        if (ly.source === 'sf2') { ly.instrument = 'cello'; delete ly.library; }
        if (ly.source === 'sfz') { ly.library = Object.keys(cat.sfz)[0] || ''; ly.instrument = (cat.sfz[ly.library] || [])[0] || ''; }
        rebuild();
      });
      let inst;
      if (ly.source === 'model') {
        const own = inlineModels();                // the test setup's own models first, when the design came from one
        inst = field('Model', ly, 'instrument', { options: [...new Set([...own, ...cat.models.map((m) => m.name), ...(ly.instrument ? [ly.instrument] : [])])],
          title: own.length ? `A saved model, or one of this test setup's own: ${own.join(', ')}` : 'A saved modelled instrument' });
      }
      else if (ly.source === 'sf2') inst = field('GM program', ly, 'instrument', { options: cat.gm });
      else {
        const libs = Object.keys(cat.sfz);
        inst = h('div', { class: 'ds-row' }, field('Library', ly, 'library', { options: libs, after: () => { ly.instrument = (cat.sfz[ly.library] || [])[0]; drawMid(); } }),
          field('Instrument', ly, 'instrument', { options: cat.sfz[ly.library] || [] }),
          h('button', { title: 'Add an SFZ library from a folder on this computer: it is copied, scanned and listed here', onclick: () => addLibrary({}, (name, insts) => { ly.library = name; ly.instrument = insts[0] || ''; rebuild(); }) }, '＋ Add SFZ library'));
      }
      const mute = h('button', { class: `ds-x${ly.mute ? ' on' : ''}`, title: ly.mute ? 'Muted: this layer plays nothing. Click to unmute' : 'Mute this layer (it stays in the preset)', onclick: () => { if (ly.mute) delete ly.mute; else ly.mute = true; rebuild(); } }, 'M');
      const key = `layer${i}`;
      const [strip, body] = tabbed(key, [
        ['src', 'Source', () => [h('div', { class: 'ds-grid' }, inst), field('Why this layer', ly, 'why', { type: 'text', wide: true, ph: 'What this layer contributes (the attack, the body, the air…)' })]],
        ['mix', 'Mix', () => h('div', { class: 'sk-knobs' }, hyKnob(ly, 'gain_db', i), hyKnob(ly, 'pan', i), hyKnob(ly, 'transpose', i), hyKnob(ly, 'delay_ms', i),
          hyKnob(ly, 'velocity_scale', i), hyKnob(ly, 'hpf_hz', i, { log: true }), hyKnob(ly, 'lpf_hz', i, { log: true }))],
        ['zone', 'Zone', () => [h('div', { class: 'sk-knobs' }, ...pairKnobs(ly, 'pitch_range', ['Key low', 'Key high'], i, 'pitch_range', P.range || [36, 84], 'MIDI'),
          ...pairKnobs(ly, 'vel_range', ['Vel low', 'Vel high'], i, 'vel_range'), ...pairKnobs(ly, 'vel_xfade', ['Fade from', 'Fade to'], i, 'vel_xfade'),
          ...pairKnobs(ly, 'expr_range', ['Expr low', 'Expr high'], i, 'expr_range'), hyKnob(ly, 'expr_fade', i, { step: 1 })),
        h('div', { class: 'sub' }, 'Vel fade: the layer fades in between these two velocities (a soft layer under a hard one). Expr zone: the layer fades in and out as the expression curve moves while a note is held (a swell brings in a brighter layer). The maps above show the zones.')], !!(ly.pitch_range || ly.vel_range || ly.vel_xfade || ly.expr_range)],
        ['env', 'Envelope', () => [h('div', { class: 'sk-row' }, h('span', { class: 'lbl' }, 'Role in the note'), seg((cat.schema.hybrid_env_modes || ['full', 'attack', 'sustain']).map((m) => [m, { full: 'Whole note', attack: 'Attack only', sustain: 'Sustain only' }[m] || m]), ly.env_mode || 'full', (m) => { if (m === 'full') delete ly.env_mode; else ly.env_mode = m; rebuild(); })),
          h('div', { class: 'sk-knobs' }, ly.env_mode === 'attack' ? hyKnob(ly, 'attack_ms', i) : null, ly.env_mode === 'sustain' ? hyKnob(ly, 'sustain_delay_ms', i) : null),
          h('div', { class: 'sub' }, 'Attack only: this layer is heard for the onset and fades out (a modelled strike on a sampled body). Sustain only: it fades in after the onset (a pad under a pluck).')], !!ly.env_mode],
      ]);
      const c = foldCard(key, [field('', ly, 'name', { title: 'Layer name' }), src, mute,
        h('span', { class: 'grow' }),
        i > 0 ? small('↑', 'Move up', () => { [L[i - 1], L[i]] = [L[i], L[i - 1]]; rebuild(); }) : null,
        small('⧉', 'Duplicate this layer', () => { if (L.length < cat.schema.hybrid_max_layers) { L.splice(i + 1, 0, JSON.parse(JSON.stringify(ly))); L[i + 1].name = `${ly.name || 'layer'}_2`; rebuild(); } }),
        pvBtn(`layer${i}`, 'Hear this layer alone (the others muted)', () => soloLayer(i)),
        small('×', 'Remove this layer', () => { L.splice(i, 1); rebuild(); })], strip, body);
      c.classList.add(`src-${ly.source}`, 'sk-module'); if (ly.mute) c.classList.add('muted');
      return c;
    });
    const add = L.length < cat.schema.hybrid_max_layers
      ? h('button', { onclick: () => { L.push({ name: `layer${L.length + 1}`, source: 'sf2', instrument: 'strings', gain_db: -6, why: '' }); rebuild(); } }, '+ Add a layer') : null;
    return [h('div', { class: 'ds-h' }, `Layers (${L.length}/${cat.schema.hybrid_max_layers}) — at least two of different kinds`), ...cards, add];
  }

  // ---------------------------------------------------------------- model: one module per voice
  // the physics of a stage (an exciter or a resonator) as knobs where the engine bounds a number, a field otherwise
  function physics(obj, keys, kindName, path) {
    const tbl = (SH().physics || {})[kindName] || {};
    const knobs = [], fields = [];
    for (const k of keys) {
      const sp = tbl[k] || {}, lab = SH().labels[k] || { label: k, unit: '', help: '' };
      const spec = { min: sp.min, max: sp.max, default: sp.default, label: lab.label, unit: lab.unit, help: lab.help };
      const noteable = ['f0', 'f1', 'slip_hz', 'am_hz'].includes(k);
      if (noteable && (obj[k] === 'note' || (obj[k] == null && sp.default == null))) {
        knobs.push(h('div', { class: 'sk-knob sk-note', title: `${lab.label}: on the written pitch. Click for a fixed frequency` },
          h('button', { class: 'ds-x on', onclick: () => { obj[k] = typeof sp.default === 'number' ? sp.default : 440; rebuild(); } }, 'note'), h('span', { class: 'sk-klab' }, lab.label)));
        continue;
      }
      if (sp.min != null && sp.max != null && (obj[k] == null || typeof obj[k] === 'number')) {
        const kn = bound(obj, k, spec, { size: 36, path: `${path}.${k}`, onChange: () => changed() });
        if (noteable) kn.append(h('button', { class: 'ds-x sk-tonote', title: 'Put it on the written pitch ("note")', onclick: () => { obj[k] = 'note'; rebuild(); } }, '♪'));
        knobs.push(kn);
      } else if (k === 'law') fields.push(field(lab.label, obj, k, { options: ['', ...cat.schema.laws], title: lab.help }));
      else fields.push(field(lab.label, obj, k, { small: !['ratios', 'formants', 'speed_curve', 'glide', 'band'].includes(k), ph: sp.default == null ? '—' : String(sp.default), title: `${k}: ${lab.help}` }));
    }
    return [knobs.length ? h('div', { class: 'sk-knobs' }, ...knobs) : null, fields.length ? h('div', { class: 'ds-grid' }, ...fields) : null];
  }
  function specKnobs(obj, table, path, keys) {
    return h('div', { class: 'sk-knobs' }, ...(keys || Object.keys(table)).map((k) => bound(obj, k, table[k], { size: 36, path: `${path}.${k}`, onChange: () => changed() })));
  }
  function voiceSource(v, i) {
    const S = cat.schema;
    const ex = v.excite || (v.excite = { kind: 'impact' });
    const exKind = h('select', {}, ...S.exciters.map((k) => h('option', { value: k }, k))); exKind.value = ex.kind;
    exKind.addEventListener('change', () => {
      const keep = new Set(S.excite_params[exKind.value] || []);
      for (const k of Object.keys(ex)) if (k !== 'kind' && !keep.has(k)) delete ex[k];
      ex.kind = exKind.value; rebuild();
    });
    const R = v.resonators || (v.resonators = v.resonator ? [v.resonator] : []); delete v.resonator;
    const rcards = R.map((r, j) => {
      const rk = h('select', {}, ...S.resonators.map((k) => h('option', { value: k }, k))); rk.value = r.kind;
      rk.addEventListener('change', () => {
        const keep = new Set(S.resonator_params[rk.value] || []);
        for (const k of Object.keys(r)) if (k !== 'kind' && !keep.has(k)) delete r[k];
        r.kind = rk.value; rebuild();
      });
      return h('div', { class: 'ds-sub sk-stage res' }, h('div', { class: 'ds-ct' }, h('span', { class: 'lbl' }, `resonator ${j + 1}`), rk, h('span', { class: 'grow' }),
        j > 0 ? small('↑', 'Earlier in the chain', () => { [R[j - 1], R[j]] = [R[j], R[j - 1]]; rebuild(); }) : null,
        small('×', 'Remove', () => { R.splice(j, 1); rebuild(); })),
      ...physics(r, S.resonator_params[r.kind] || [], r.kind, `voices.${i}.resonators.${j}`));
    });
    const ev = v.events || (v.events = { kind: S.events[0] });
    const vib = v.vibrato;
    return [h('div', { class: 'ds-sub sk-stage ex' }, h('div', { class: 'ds-ct' }, h('span', { class: 'lbl' }, 'exciter'), exKind, h('span', { class: 'sub' }, 'what sets it in motion')),
      ...physics(ex, S.excite_params[ex.kind] || [], ex.kind, `voices.${i}.excite`)),
    ...rcards,
    h('div', { class: 'ds-row' }, h('button', { onclick: () => { R.push({ kind: 'modal', f1: 'note', law: 'string', n: 8, t60: 1.0 }); rebuild(); } }, '+ resonator'),
      field('events', ev, 'kind', { options: S.events, title: 'continuous: the exciter runs for the held note (bow, breath). single: one event (strike, pluck)' }),
      h('label', { class: 'sk-chk' }, (() => { const c = h('input', { type: 'checkbox', checked: !!vib }); c.onchange = () => { if (c.checked) v.vibrato = { hz: 5.5, cents: 8, delay_s: 0.3, ease_s: 0.2 }; else delete v.vibrato; rebuild(); }; return c; })(), 'vibrato')),
    vib ? h('div', { class: 'ds-sub' }, h('div', { class: 'ds-ct' }, h('span', { class: 'lbl' }, 'vibrato')), specKnobs(vib, SH().vibrato, `voices.${i}.vibrato`)) : null,
    h('div', { class: 'ds-sub' }, h('div', { class: 'ds-ct' }, h('span', { class: 'lbl' }, 'velocity (this voice)')), specKnobs(v.velocity || (v.velocity = {}), SH().velocity, `voices.${i}.velocity`))];
  }
  function voiceFilter(v, i) {
    if (!v.filter) return [h('div', { class: 'sk-empty' }, h('p', {}, 'No filter: the voice is heard as its physics makes it.'),
      h('button', { onclick: () => { v.filter = { type: 'lp', slope: 12, cutoff_hz: 4000, resonance: 0.15 }; rebuild(); } }, '+ Add a filter'))];
    return [filterEditor({ filter: v.filter, spec: SH().filter, types: SH().filter_types, envSpec: SH().env, pathBase: `voices.${i}.filter`, onCommit: commit }),
      h('button', { class: 'sk-remove', onclick: () => { delete v.filter; v.mods = (v.mods || []).filter((m) => !['cutoff', 'resonance'].includes(m.target) && m.source !== 'filter_env'); if (!v.mods.length) delete v.mods; rebuild(); } }, 'Remove the filter')];
  }
  function voiceAmp(v, i) {
    if (!v.amp) return [h('div', { class: 'sk-empty' }, h('p', {}, 'No amp envelope: the level is the physics alone (a struck note rings out, a held note is gated at release).'),
      h('button', { onclick: () => { v.amp = P.sustain ? { attack: 0.02, decay: 0.3, sustain: 1, release: 0.3 } : { attack: 0.001, decay: 1.5, sustain: 0, release: 0.4 }; rebuild(); } }, '+ Add an amp envelope'))];
    return [envEditor({ env: v.amp, spec: SH().env, title: 'Amp envelope (the release rings past key-up)', pathBase: `voices.${i}.amp`, onCommit: () => changed() }),
      h('button', { class: 'sk-remove', onclick: () => { delete v.amp; v.mods = (v.mods || []).filter((m) => m.source !== 'amp_env'); if (!v.mods.length) delete v.mods; rebuild(); } }, 'Remove the envelope')];
  }
  function voiceMod(v, i) {
    const L = v.lfos || [];
    const lf = L.map((x, j) => lfoEditor({ lfo: x, spec: SH().lfo, shapes: SH().lfo_shapes, title: `LFO ${j + 1}`, pathBase: `voices.${i}.lfos.${j}`, onCommit: commit,
      remove: () => { L.splice(j, 1); v.mods = (v.mods || []).filter((m) => m.source !== `lfo${j + 1}`).map((m) => (m.source === 'lfo2' && j === 0 ? { ...m, source: 'lfo1' } : m)); if (!L.length) delete v.lfos; if (!v.mods.length) delete v.mods; rebuild(); } }));
    const avail = (s) => (s === 'lfo1' ? L.length >= 1 : s === 'lfo2' ? L.length >= 2 : s === 'amp_env' ? !!v.amp : s === 'filter_env' ? !!(v.filter && v.filter.env) : true);
    return [...lf, L.length < SH().limits.lfos ? h('button', { onclick: () => { (v.lfos || (v.lfos = [])).push({ shape: 'sine', hz: 5, fade_s: 0.2 }); rebuild(); } }, '+ Add an LFO') : null,
      h('div', { class: 'ds-h' }, 'Mod matrix'),
      modMatrix({ mods: v.mods || (v.mods = []), sources: SH().mod_sources, targets: SH().mod_targets, available: avail, max: SH().limits.mods,
        enabled: (t) => !['cutoff', 'resonance'].includes(t) || !!v.filter, onCommit: (re) => { if (!v.mods.length) delete v.mods; commit(re); } })];
  }
  function voiceZone(v, i) {
    const VS = SH().voice;
    const kn = (k) => bound(v, k, VS[k], { size: 36, path: `voices.${i}.${k}`, step: ['key_fade', 'vel_fade', 'expr_fade'].includes(k) ? 1 : undefined, onChange: () => changed() });
    return [h('div', { class: 'sk-knobs' }, ...pairKnobs(v, 'keys', ['Key low', 'Key high'], i, 'keys', [0, 127], 'MIDI'), kn('key_fade'),
      ...pairKnobs(v, 'vels', ['Vel low', 'Vel high'], i, 'vels'), kn('vel_fade'),
      ...pairKnobs(v, 'exprs', ['Expr low', 'Expr high'], i, 'exprs'), kn('expr_fade'), kn('tune_cents')),
    h('div', { class: 'sub' }, 'Outside its zone a voice is silent, or fades out over the fade width (an equal-power crossfade, so two voices can hand a note to each other). The expression zone works while a note is held: as the expression curve rises or falls, the voice fades in or out. Drag the key and velocity zones in the mapping above.')];
  }
  const dot = (b) => !!b;
  function modelForm() {
    const S = cat.schema, V = P.voices || (P.voices = []);
    const vel = P.velocity || (P.velocity = {});
    const cards = V.map((v, i) => {
      const key = `voice${i}`;
      const [strip, body] = tabbed(key, [
        ['src', 'Source', () => voiceSource(v, i)],
        ['filter', 'Filter', () => voiceFilter(v, i), dot(v.filter)],
        ['amp', 'Amp', () => voiceAmp(v, i), dot(v.amp)],
        ['mod', 'Mod', () => voiceMod(v, i), dot((v.lfos || []).length || (v.mods || []).length)],
        ['zone', 'Zone', () => voiceZone(v, i), dot(v.keys || v.vels || v.tune_cents)],
      ]);
      const gain = bound(v, 'gain_db', { min: -40, max: 12, default: 0, label: 'Level', unit: 'dB', help: 'Level of this voice in the instrument' }, { size: 30, path: `voices.${i}.gain_db`, onChange: () => changed() });
      const pan = bound(v, 'pan', SH().voice.pan, { size: 30, path: `voices.${i}.pan`, onChange: () => changed() });
      const c = foldCard(key, [field('', v, 'name', { title: 'Voice name' }), gain, pan, h('span', { class: 'grow' }),
        pvBtn(`voice${i}`, 'Hear this voice alone (the others removed for the audition)', () => soloVoice(i)),
        small('⧉', 'Duplicate this voice', () => { if (V.length < S.max_voices) { V.splice(i + 1, 0, JSON.parse(JSON.stringify(v))); V[i + 1].name = `${v.name || `voice${i + 1}`}_2`; rebuild(); } }),
        small('×', 'Remove this voice', () => { V.splice(i, 1); rebuild(); })], strip, body);
      c.classList.add('sk-module');
      return c;
    });
    return [card('Velocity (the whole instrument)', specKnobs(vel, SH().velocity, 'velocity', ['level_exp'])),
      card('Summary', field('', P, 'summary', { type: 'area', wide: true, ph: 'What the model is, in one line' }), field('Family', P, 'family', { type: 'text' })),
      h('div', { class: 'ds-h' }, `Voices (${V.length}/${S.max_voices}) — each an exciter into resonators, then filter, amp and modulation`), ...cards,
      V.length < S.max_voices ? h('button', { onclick: () => { V.push({ name: `voice${V.length + 1}`, excite: { kind: 'impact', tau: 0.002 }, resonators: [{ kind: 'modal', f1: 'note', law: 'string', n: 8, t60: 1.0 }], events: { kind: 'single' } }); rebuild(); } }, '+ Add a voice') : null];
  }

  // ---------------------------------------------------------------- insert effects: the preset's own fx chain (fx_engine), heard in the audition
  function fxCard() {
    const lib = cat.schema.fx || { effects: {}, common: {} };
    const C = P.fx || [];
    const rows = C.map((e, j) => {
      const L = lib.effects[e.type] || { params: {}, character: '' };
      const knobs = [], fields = [];
      for (const [k, m] of Object.entries({ ...L.params, ...lib.common })) {
        if (m.choices) { const s = h('select', { title: m.text || '' }, ...m.choices.map((c) => h('option', { value: c }, c))); s.value = e[k] ?? m.default; s.onchange = () => { e[k] = s.value; changed(); }; fields.push(h('label', { class: 'ds-f' }, h('span', {}, k.replace(/_/g, ' ')), s)); }
        else if (m.min != null && m.max != null && (m.default == null || typeof m.default === 'number')) knobs.push(bound(e, k, { min: m.min, max: m.max, default: m.default, label: k.replace(/_/g, ' '), unit: m.unit, help: m.text }, { size: 34, path: `fx.${j}.${k}`, onChange: () => changed() }));
      }
      return h('div', { class: 'ds-sub sk-fx' }, h('div', { class: 'ds-ct' }, h('b', {}, e.type), h('span', { class: 'sub', title: L.character }, ` ${L.character.slice(0, 90)}${L.character.length > 90 ? '…' : ''}`), h('span', { class: 'grow' }),
        j > 0 ? small('↑', 'Earlier in the chain', () => { [C[j - 1], C[j]] = [C[j], C[j - 1]]; rebuild(); }) : null,
        small('×', 'Remove', () => { C.splice(j, 1); if (!C.length) delete P.fx; rebuild(); })), h('div', { class: 'sk-knobs' }, ...knobs), fields.length ? h('div', { class: 'ds-grid' }, ...fields) : null);
    });
    const pick = h('select', {}, h('option', { value: '' }, '+ Add an effect…'), ...Object.entries(lib.effects).map(([k, e]) => h('option', { value: k, title: e.character }, k.replace(/_/g, ' '))));
    pick.onchange = () => { if (!pick.value) return; (P.fx || (P.fx = [])).push({ type: pick.value }); rebuild(); };
    return card([h('b', {}, 'Insert effects'), h('span', { class: 'sub' }, ' run on the instrument\'s stem by the mixer, in this order, and heard in the audition')], ...rows, pick);
  }

  let jsonOpen = true;                               // the paste box sits first; it stays as open or folded as you left it
  function rawJson(open = false) {
    return h('details', { class: 'ds-card ds-jsonbox', open: open || jsonOpen || undefined, ontoggle: (e) => { if (!open) jsonOpen = e.target.open; } },
      h('summary', {}, 'Paste JSON and Apply: one instrument, or an arrangement with several instruments and parts'),
      jsonBox({ get: () => P || {}, set: (d) => { if (isTestbed(d)) return toSetup(d); adopt(d); drawMid(); changed(); }, toast: cb.toast, example: () => api.design.example(cb.pid(), kind),
        kind: kind === 'model' || kind === 'hybrid' ? kind : null, pid: cb.pid, templates: null,
        setupExample: async () => { const r = await api.design.testbed.example(cb.pid()); tbSchema = r.schema; return r.testbed; }, extra: tbLoad }));
  }


  // a pasted or co-pilot design: switch Hybrid/Model to the schema it is written in, so it is checked and edited as what it is
  // a setup (testbed/1: several instruments and parts) pasted where an instrument goes: checked by its own schema, shown in the setup bar
  const isTestbed = (d) => !!d && typeof d === 'object' && !Array.isArray(d)
    && (d.format === 'testbed/1' || ((d.parts || d.for_an_ai) && !d.layers && !d.voices && !d.engine));
  async function toSetup(d) {                       // several instruments and an arrangement: the setup bar shows them, the first opens
    await tbSet(d);
    const names = Object.keys(tb.instruments || {});
    if (names.length) openInst(names[0]); else { drawMid(); }
    return `A setup: ${names.length} instrument${names.length === 1 ? '' : 's'} and ${tb.parts.length} part${tb.parts.length === 1 ? '' : 's'}. The bar at the top switches instruments and plays the arrangement.`;
  }

  function adopt(d) {
    if (d && (d.for_an_ai != null || d.type != null)) {   // the instructions ride with a template; "type" says hybrid or model
      const { for_an_ai: _ai, type: t, ...rest } = d; d = rest;
      if ((t === 'hybrid' || t === 'model') && t !== kind) { kind = t; drawLeft(); }
    }
    if (!String(d.name || '').trim()) {              // JSON with no name (an AI often leaves it out): keep the open one's, or take its title
      const nm = String(d.title || d.id || d.label || (P && P.name) || `my_${kind === 'model' ? 'model' : 'hybrid'}`);
      d = { name: nm.toLowerCase().replace(/[^a-z0-9_]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 36) || 'my_instrument', ...d };
      delete d.title; delete d.label;
    }
    P = d;
    const k = guessKind(P, kind);
    if (k !== kind) { kind = k; drawLeft(); cb.toast(`This JSON is ${k === 'model' ? 'a modelled (instrument/2)' : 'a hybrid'} instrument: switched to ${k === 'model' ? 'Model' : 'Hybrid'}`); }
  }

  // ---------------------------------------------------------------- check, hear, save
  function recheck(now) {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      if (!P) return;
      try { status = await api.design.check(cb.pid(), { kind, preset: P, ...inlineCtx() }); } catch (e) { status = { problems: [e.message], rules: [] }; }
      if ((status.kind === 'hybrid' || status.kind === 'model') && status.kind !== kind) { kind = status.kind; drawLeft(); drawMid(); }
      drawStatus();
    }, now ? 0 : 400);
  }
  const stat = h('div', { class: 'ds-status' });
  // what the server read from the preset's own words for a missing name, character or invention: filled on a press
  function fillRow() {
    const F = status.fill || {}, keys = Object.keys(F);
    if (!P || !keys.length) return [];
    const show = keys.map((k) => `${k}: ${typeof F[k] === 'string' && F[k].length > 60 ? F[k].slice(0, 60) + '…' : F[k]}`).join(' · ');
    return [h('div', { class: 'ds-r' }, h('button', { title: 'Read from the summary and notes; edit them after', onclick: () => { Object.assign(P, F); drawMid(); changed(); } }, `Fill in ${keys.join(', ')}`), ` ${show}`)];
  }
  function drawStatus() {
    const n = status.problems.length + status.rules.length;
    stat.replaceChildren(n ? h('div', { class: 'ds-bad' }, `${n} to fix before saving`) : h('div', { class: 'ds-ok' }, '✓ The engine accepts this design'),
      ...status.problems.map((p) => h('div', { class: 'ds-p' }, p, fixRow(p, () => P, (c) => { P = c; drawMid(); changed(); }, status))), ...status.rules.map((p) => h('div', { class: 'ds-r' }, p, fixRow(p, () => P, (c) => { P = c; drawMid(); changed(); }, status))),
      ...fillRow());
    saveBtn.disabled = libBtn.disabled = !!n || !P;
    cb.update();
  }

  const phrase = h('select', {}, ...[['arp', 'Arpeggio from the pitch'], ['one', 'One long note'], ['short', 'Short repeated notes, soft → loud'],
    ['sweep', 'Across the range'], ['dyn', 'One note at pp, p, mf, f, ff'], ['chord', 'Held chord'], ['part', 'The selected part, from the playhead']].map(([v, t]) => h('option', { value: v }, t)));
  // where it is heard: dry (as it leaves the instrument) or in a space, through the engine's own impulse response
  const roomSel = h('select', { title: 'Dry: the instrument alone. A room: the render convolved with the engine\'s impulse response of that space (the IR the mix bus uses); the mix\'s staging and placement are not applied' },
    h('option', { value: '' }, 'Dry'));
  let roomsLoaded = null;
  async function loadRooms() {
    if (roomsLoaded === cb.pid()) return;
    try {
      const r = await api.design.rooms(cb.pid()); roomsLoaded = cb.pid();
      roomSel.replaceChildren(h('option', { value: '' }, 'Dry'),
        r.project ? h('option', { value: 'project' }, `This project's room (${r.project.replace(/_/g, ' ')})`) : '',
        h('optgroup', { label: 'Engine rooms' }, ...r.rooms.filter((x) => x !== 'dry').map((x) => h('option', { value: x }, x.replace(/_/g, ' ')))));
      if (r.project) roomSel.value = 'project';
    } catch { /* dry only */ }
  }
  const send = h('input', { type: 'range', min: 0, max: 1, step: 0.05, value: 0.25, title: 'How much of the room (0..1)' });
  // the expression curve under an audition (0..1 over the take): what expression zones and the bloom react to
  const exprSel = h('select', { title: 'The expression curve the audition plays with: a swell makes voices or layers with an expression zone fade in and out while a note is held' },
    ...[['', 'Expression: full'], ['soft', 'Expression: soft'], ['up', 'Swell up'], ['down', 'Swell down'], ['updown', 'Swell up and down']].map(([v, t]) => h('option', { value: v }, t)));
  function exprCurve(notes) {
    const end = Math.max(1, ...notes.map((n) => (Array.isArray(n) ? n[0] + n[1] : 0)));
    return { soft: [[0, 0.3], [end, 0.3]], up: [[0, 0.1], [end, 1]], down: [[0, 1], [end, 0.1]], updown: [[0, 0.1], [end / 2, 1], [end, 0.1]] }[exprSel.value] || null;
  }
  const hasExprZones = (p) => (p.voices || []).some((v) => v && v.exprs) || (p.layers || []).some((l) => l && l.expr_range);
  const sendLbl = h('span', { class: 'sub' }, '0.25');
  send.addEventListener('input', () => { sendLbl.textContent = (+send.value).toFixed(2); });
  const view = h('canvas', { class: 'ds-aud', title: 'The last audition: waveform, and its spectrogram (log frequency, 40 Hz-20 kHz)' });
  const readout = h('div', { class: 'ds-read' });
  let lastBuf = null;
  const exprOf = new WeakMap();                     // a take -> GigaMIDI's detectors of it (expressive.js)
  function showAudition(buf) {
    lastBuf = buf;
    drawAudition(view, buf, '#4f8cff');
    const a = audStats(buf), f = (v, d = 1) => (v == null ? '—' : v.toFixed(d));
    const R = refTake && refTake.buf !== buf ? refTake.stats : null;
    const d = (k, unit, dd = 1) => {
      if (!R || a[k] == null || R[k] == null) return null;
      const x = +(a[k] - R[k]).toFixed(dd) || 0;        // no "-0.0"
      return h('em', { class: 'ds-delta' }, ` ${x >= 0 ? '+' : ''}${x.toFixed(dd)}${unit}`);
    };
    readout.replaceChildren(
      R ? h('span', { class: 'ds-vs', title: 'Differences are this take minus the reference (A)' }, `vs A: ${refTake.label}`) : null,
      h('span', { title: 'Sample peak of the render' }, `peak ${f(a.peakDb)} dB`, d('peakDb', ' dB')),
      h('span', { title: 'Mean level over the whole render' }, `rms ${f(a.rmsDb)} dB`, d('rmsDb', ' dB')),
      h('span', { title: 'First onset, 10 % to 90 % of its peak' }, `attack ${f(a.attackMs, 0)} ms`, d('attackMs', ' ms', 0)),
      h('span', { title: 'Spectral centre of mass: higher is brighter' }, `bright ${a.centroidHz >= 1000 ? `${f(a.centroidHz / 1000, 2)} kHz` : `${f(a.centroidHz, 0)} Hz`}`, d('centroidHz', ' Hz', 0)),
      h('span', { title: 'From the loudest point to 40 dB below it' }, a.decayS == null ? 'rings past the end' : `decay ${f(a.decayS, 2)} s`, d('decayS', ' s', 2)),
      expressiveView(exprOf.get(buf)));
    return a;
  }

  // ---------------------------------------------------------------- takes: every audition heard, replayable, one of them the A of an A/B
  const rack = testRack();                          // EQ, effects and a room on every take, live, for listening only
  const takesBox = h('div', { class: 'ds-takes' });

  // ---------------------------------------------------------------- test setup (testbed.py, "testbed/1"): the rack, the placement and
  // an arrangement of parts as JSON, so the co-pilot or any AI can write it. Never part of the instrument.
  let tb = { bpm: 96, parts: [], instruments: {} }, tbSchema = null;
  const tbJson = () => ({ format: 'testbed/1', ...(tb.name ? { name: tb.name } : {}), ...(tb.about ? { about: tb.about } : {}), bpm: tb.bpm || 96,
    ...(tb.instruments && Object.keys(tb.instruments).length ? { instruments: Object.fromEntries(Object.entries(tb.instruments).map(([n, p]) => [n, { type: instKind(p), ...p }])) } : {}), ...rack.json(),
    ...(tb.research ? { research: tb.research } : {}), ...(tb.room ? { room: tb.room } : {}), ...(tb.groups && Object.keys(tb.groups).length ? { groups: tb.groups } : {}),
    ...(tb.loudness_lufs != null ? { loudness_lufs: tb.loudness_lufs } : {}),
    ...(tb.parts && tb.parts.length ? { parts: tb.parts } : {}) });
  const tbLoad = h('select', { title: 'A template, or a setup saved in this project (presets/testbeds/)' }, h('option', { value: '' }, 'Load a setup or template…'));
  async function tbList() {
    try { const r = await api.design.testbed.list(cb.pid()); tbSchema = r.schema; const tpl = (r.templates || []).map((t) => h('option', { value: t.name }, t.label));
      tbLoad.replaceChildren(h('option', { value: '' }, 'Load a setup or template…'),
        ...(tpl.length ? [h('optgroup', { label: 'Templates' }, ...tpl)] : []),
        ...(r.testbeds.length ? [h('optgroup', { label: 'Saved in this project' }, ...r.testbeds.map((n) => h('option', { value: n }, n)))] : [])); } catch { /* the list is optional */ }
  }
  const instKind = (p) => (p && (p.type === 'model' || p.type === 'hybrid') ? p.type : p && (String(p.engine || '').startsWith('instrument/') || p.voices) ? 'model' : 'hybrid');
  function openInst(n) {                             // the inline instrument becomes the design: Save / Save to my library / Export samples then work on it
    const k = instKind(tb.instruments[n]), p = { ...tb.instruments[n], name: n };
    delete p.type;                                   // "type" is the arrangement's word for it, not a preset key
    if (k !== kind) { kind = k; drawLeft(); }
    tbEditing = n; tbSel = null;
    adopt(p); cache.clear(); drawMid(); drawRight(); changed();
    drawInsts();
    return p;
  }
  function syncInline() {                           // the edited design written back into the setup's instruments
    const { name: _n, ...rest } = JSON.parse(JSON.stringify(P));
    tb.instruments = { ...tb.instruments, [tbEditing]: { type: kind === 'model' ? 'model' : 'hybrid', ...rest } };
    drawArr();
  }
  let solo = new Set();                              // parts (by index) heard alone; not saved, mute is
  const editingNow = (n) => tbEditing === n && P && P.name === n;
  const groupOf = (pt) => pt.group || '';
  const glueOf = (g) => {                            // a group's glue: its preset with its own send, or null
    const e = (tb.groups || {})[g], lib = (tbSchema && tbSchema.glue) || {};
    if (!e || !e.glue || !lib[e.glue]) return null;
    return { ...lib[e.glue], ...(e.send != null ? { send: +e.send } : {}) };
  };
  const audible = () => (tb.parts || []).filter((pt, i) => (solo.size ? solo.has(i) : !pt.mute));
  // a setup with several instruments (testbed/1, pasted in the JSON box or written by the co-pilot): one bar on top of the
  // designer. Its instruments open here one at a time (the normal view, layers or voices), the arrangement plays and exports.
  const tbBar = h('div', { class: 'ds-setup', hidden: true });
  const tbActive = () => !!((tb.parts || []).length || Object.keys(tb.instruments || {}).length);
  const tbExport = h('select', { title: 'Export the arrangement', onchange: (e) => {
    const v = e.target.value; e.target.value = '';
    if (v === 'wet') exportMix(true); else if (v === 'dry') exportMix(false); else if (v === 'stems') exportStems();
    else if (v === 'midi') { if (!(tb.parts || []).length) cb.toast('This setup has no parts yet.'); else download(midiBytes(), `${tbName()}.mid`, 'audio/midi'); }
    else if (v === 'json') download(JSON.stringify(tbJson(), null, 2), `${tbName()}.json`, 'application/json');
  } }, h('option', { value: '' }, '⇩ Export…'), h('option', { value: 'wet' }, 'Mix with racks (WAV)'), h('option', { value: 'dry' }, 'Mix dry (WAV)'),
  h('option', { value: 'stems' }, 'Stems (zip)'), h('option', { value: 'midi' }, 'MIDI'), h('option', { value: 'json' }, 'Setup JSON'));
  let tbSel = null;                                  // the part (index) open in the part editor under the timeline
  const tbTop = h('div', { class: 'ds-tport', hidden: true });
  const tbTime = h('span', { class: 'ds-ttime' }), tbLoud = h('span', { class: 'ds-tloud', title: 'Integrated loudness of the last mix (BS.1770)' });
  let arrDur = 0;
  const mmss = (t) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, '0')}`;
  // every inline instrument saved as its own preset (models to presets/instruments, hybrids to presets/hybrids), the
  // models first so a hybrid whose layer plays one of them is checked against the saved copy. One question replaces all
  // that already exist; each refusal is named, and the rest still save.
  async function saveAll(to) {
    if (tbEditing && P && P.name === tbEditing) syncInline();
    const own = tb.instruments || {}, names = Object.keys(own);
    if (!names.length) { cb.toast('This arrangement has no instruments of its own to save.'); return; }
    const order = [...names.filter((n) => instKind(own[n]) === 'model'), ...names.filter((n) => instKind(own[n]) !== 'model')];
    const one = async (n, overwrite) => {
      const { type: _t, ...rest } = own[n], k = instKind(own[n]) === 'model' ? 'model' : 'hybrid';
      return api.design.save(cb.pid(), { kind: k, preset: { ...rest, name: n }, overwrite, ...(to ? { to } : {}) });
    };
    const saved = [], failed = [], existing = [];
    say(`saving ${order.length} instruments…`, 'busy', 0);
    for (const [i, n] of order.entries()) {
      say(`saving ${n} (${i + 1} of ${order.length})…`, 'busy', i / order.length);
      try { await one(n, false); saved.push(n); } catch (e) {
        if ((e.data && e.data.exists) || /exists in (this project|your library)/.test(e.message)) existing.push(n); else failed.push(`${n}: ${e.message}`);
      }
    }
    if (existing.length && await cb.confirm('Replace the saved instruments?',
      `${existing.join(', ')} already exist in ${to ? 'your library' : 'this project'}. Replace them? The old files are backed up to .ui_backups/.`)) {
      for (const n of [...existing]) {
        try { await one(n, true); saved.push(n); } catch (e) { failed.push(`${n}: ${e.message}`); }
        existing.splice(existing.indexOf(n), 1);
      }
    }
    cat = null; await ensure();
    const where = to ? 'your library' : 'this project';
    const msg = [saved.length ? `Saved to ${where}: ${saved.join(', ')}` : '', existing.length ? `Kept as they were: ${existing.join(', ')}` : '',
      failed.length ? `Not saved: ${failed.join('; ')}` : ''].filter(Boolean).join(' · ');
    say(msg || 'Nothing saved', failed.length ? 'err' : 'done');
    cb.toast(msg || 'Nothing saved', !!failed.length);
  }
  const tbMenu = h('select', { class: 'ds-tmenu', title: 'More', onchange: async (e) => {
    const v = e.target.value; e.target.value = '';
    if (v === 'copy') { try { await navigator.clipboard.writeText(JSON.stringify(tbJson(), null, 2)); cb.toast('Arrangement JSON copied'); } catch { cb.toast('The browser blocked copying: use Export, Setup JSON', true); } }
    else if (v === 'saveall' || v === 'saveall_lib') await saveAll(v === 'saveall_lib' ? 'library' : null);
    else if (v === 'save') { try { const r = await api.design.testbed.save(cb.pid(), tbJson()); cb.toast(`Arrangement saved: ${r.path}`); tbList(); } catch (e2) { cb.toast(e2.message, true); } }
    else if (v === 'close') { stopAll(); tb = { bpm: 96, parts: [], instruments: {}, room: null, groups: {} }; tbEditing = null; tbSel = null; solo = new Set(); rack.setJson({}, {}); drawInsts(); }
  } }, h('option', { value: '' }, '⋯'), h('option', { value: 'copy' }, 'Copy JSON'), h('option', { value: 'save' }, 'Save setup (needs a name)'),
    h('option', { value: 'saveall' }, 'Save every instrument to this project'), h('option', { value: 'saveall_lib' }, 'Save every instrument to my library'), h('option', { value: 'close' }, 'Close the arrangement'));
  function drawInsts() {
    tbBar.hidden = tbTop.hidden = !tbActive();
    if (tbBar.hidden) return;
    if (!tbBar.isConnected) drawMid();                // the arrangement sits on top of the designer's middle
    const names = Object.keys(tb.instruments || {}), parts = tb.parts || [];
    tbTime.textContent = arrDur ? `0:00 / ${mmss(arrDur)}` : '';
    tbTop.replaceChildren(pvBtn('arr', 'Every part, each through its own rack and placement, mixed and heard through the test rack', () => (pendingKey === 'arr' || playingKey === 'arr' ? stopAll() : playArrangement()), 'primary'),
      tbProg, tbTime, tbLoud,
      h('span', { class: 'grow' }),
      h('b', { class: 'ds-tname', title: tb.about || '' }, tb.name || 'Arrangement'),
      h('span', { class: 'sub' }, `${names.length} instrument${names.length === 1 ? '' : 's'} · ${parts.length} part${parts.length === 1 ? '' : 's'} · ${tb.bpm || 96} bpm`),
      tbExport, tbMenu);
    tbBar.replaceChildren(tbStat, tbArr, partEditor(), edHead());
    drawArr();
  }
  function edHead() {                                // what the cards below are editing
    if (tbSel != null || !tbEditing || !P || P.name !== tbEditing) return h('div', { class: 'ds-edhead sub' }, tbSel != null ? '' : 'Click an instrument name in the timeline to edit it here, or a part to change its instrument, group, volume, rack and placement.');
    return h('div', { class: 'ds-edhead' }, h('b', {}, `Editing ${tbEditing}`), h('span', { class: 'sub' }, ` · ${kind === 'model' ? 'modelled' : 'hybrid'} · its ${kind === 'model' ? 'voices' : 'layers'} are below; changes go back into the arrangement`));
  }
  function partEditor() {                            // the part picked in the timeline: its own small form
    const pt = tbSel != null ? (tb.parts || [])[tbSel] : null;
    if (!pt) { tbSel = null; return h('div', { hidden: true }); }
    const insts = Object.keys(tb.instruments || {}), cur = String(pt.instrument || '');
    const opts = [...insts.map((n) => `inst:${n}`), ...(cur && !insts.map((n) => `inst:${n}`).includes(cur) ? [cur] : [])];
    const set = (k, v) => { if (v === '' || v == null) delete pt[k]; else pt[k] = v; drawArr(); };
    const inst = h('select', { onchange: (e) => { set('instrument', e.target.value); drawInsts(); } }, ...opts.map((o) => h('option', { value: o, selected: o === cur }, o.startsWith('inst:') ? `${o.slice(5)} (${instKind(tb.instruments[o.slice(5)])})` : o)));
    const ROLE_OPTS = ['melody', 'chord', 'pad', 'bass', 'arp', 'counter', 'texture'], HZ_OPTS = ['tight', 'natural', 'loose', 'rubato', 'punchy', 'bouncy'];
    const roleSel = h('select', { title: 'What this part is: a chord, pad, arp, counter or texture part rolls its chords; a pad keeps its slow pitch life', onchange: (e) => set('role', e.target.value === 'melody' ? null : e.target.value) },
      ...ROLE_OPTS.map((o) => h('option', { value: o, selected: (pt.role || 'melody') === o }, o)));
    const hzSel = h('select', { title: 'How much timing, velocity and strum variation the player brings', onchange: (e) => set('humanize', e.target.value === 'natural' ? null : e.target.value) },
      ...HZ_OPTS.map((o) => h('option', { value: o, selected: (pt.humanize || 'natural') === o }, o)));
    const rp = h('textarea', { rows: 4, spellcheck: false, placeholder: '{"rack": {...}, "place": {...}}' }, JSON.stringify({ ...(pt.rack ? { rack: pt.rack } : {}), ...(pt.place ? { place: pt.place } : {}) }, null, 1));
    const msg = h('span', { class: 'sub' });
    return h('div', { class: 'ds-card ds-part' },
      h('div', { class: 'ds-row' }, h('b', {}, `Part ${pt.name || tbSel + 1}`), h('span', { class: 'grow' }),
        h('button', { title: 'Hear this part alone, through its rack (the Play button on top shows the progress and stops it)', onclick: () => playSet([tbSel], pt.name || 'part') }, '▶ Hear alone'),
        h('button', { class: 'ds-x', title: 'Close the part editor', onclick: () => { tbSel = null; drawInsts(); } }, '✕')),
      h('div', { class: 'ds-row' },
        h('label', {}, 'name ', h('input', { value: pt.name || '', size: 12, onchange: (e) => set('name', e.target.value.trim().toLowerCase().replace(/[^a-z0-9_]+/g, '_')) })),
        h('label', {}, 'instrument ', inst),
        insts.includes(cur.slice(5)) && cur.startsWith('inst:') ? h('button', { onclick: () => openInst(cur.slice(5)) }, 'Edit this instrument') : null,
        h('label', {}, 'group ', h('input', { value: pt.group || '', size: 10, placeholder: 'none', onchange: (e) => set('group', e.target.value.trim().toLowerCase().replace(/[^a-z0-9_]+/g, '_')) })),
        h('label', {}, 'role ', roleSel),
        h('label', {}, 'humanize ', hzSel),
        h('label', {}, 'volume ', h('input', { type: 'number', step: 0.5, min: -40, max: 12, value: +pt.gain_db || 0, style: 'width:4.5em', onchange: (e) => set('gain_db', Math.max(-40, Math.min(12, +e.target.value || 0)) || null) }), ' dB'),
        h('label', {}, h('input', { type: 'checkbox', checked: !!pt.mute, onchange: (e) => set('mute', e.target.checked || null) }), ' mute')),
      h('div', { class: 'sub' }, 'Rack (EQ, effects, room) and placement of this part, as JSON:'), rp,
      h('div', { class: 'ds-row' }, h('button', { onclick: () => {
        try { const d = JSON.parse(rp.value || '{}'); if (typeof d !== 'object' || Array.isArray(d)) throw new Error('one object {"rack": ..., "place": ...}');
          const bad = Object.keys(d).filter((k) => k !== 'rack' && k !== 'place'); if (bad.length) throw new Error(`only "rack" and "place" here (not ${bad.join(', ')})`);
          set('rack', d.rack || null); set('place', d.place || null); msg.textContent = 'Applied. Play to hear it.'; } catch (e) { msg.textContent = `Not applied: ${e.message}`; } } }, 'Apply'), msg));
  }
  // ---------------------------------------------------------------- the arrangement: every part on a timeline, grouped by
  // instrument; under each part the instrument's layers (hybrid) or voices (model) with the notes each one plays
  const tbArr = h('div', { class: 'ds-arr' });
  const tbStat = h('span', { class: 'ds-tbstat' }), tbProg = h('progress', { max: 1, value: 0, hidden: true });
  const arrFold = new Set();                        // instruments whose layers / voices are folded away
  let arrBeats = 16, arrT0 = null, arrRaf = 0;
  const arrPh = h('div', { class: 'ph', hidden: true });
  function say(text, state = 'busy', frac = null) { // what the arrangement is doing: rendering (with progress), done or an error
    tbStat.textContent = text; tbStat.className = `ds-tbstat ${state}`;
    tbProg.hidden = frac == null; if (frac != null) tbProg.value = frac;
    info.textContent = state === 'err' ? '' : text;
    if (pendingKey === 'arr') syncPv();              // the Play button shows the progress too
  }
  const dynAt = (dyn, b) => {                       // a part's dynamics curve at a beat (1 when it has none)
    const d = [...(dyn || [])].sort((x, y) => x[0] - y[0]);
    if (!d.length) return 1;
    if (b <= d[0][0]) return +d[0][1];
    for (let i = 1; i < d.length; i++) if (b <= d[i][0]) { const [b0, l0] = d[i - 1], [b1, l1] = d[i]; return +l0 + (l1 - l0) * (b - b0) / ((b1 - b0) || 1); }
    return +d[d.length - 1][1];
  };
  function zoneWeight(o, p, v, e) {                 // 0..1: how much a layer or voice sounds on a note (keys, velocity, expression zones)
    if (!o || o.mute) return 0;
    const k = o.pitch_range || o.keys, vr = o.vel_range || o.vels, er = o.expr_range || o.exprs, f = +o.expr_fade || 0;
    if (Array.isArray(k) && (p < k[0] || p > k[1])) return 0;
    if (Array.isArray(vr) && (v * 127 < vr[0] || v * 127 > vr[1])) return 0;
    if (!Array.isArray(er) || (e >= er[0] && e <= er[1])) return 1;
    return f > 0 ? Math.max(0, 1 - (e < er[0] ? er[0] - e : e - er[1]) / f) : 0;
  }
  function drawArr() {
    const parts = tb.parts || [], insts = tb.instruments || {};
    if (!parts.length) { tbArr.replaceChildren(); return; }
    const notesOf = parts.map((pt) => tbNotes(pt.notes));
    arrBeats = Math.max(4, Math.ceil(Math.max(0, ...notesOf.flat().map(([t, d]) => t + d)) / 4) * 4);
    const groups = new Map();
    parts.forEach((pt, i) => { const r = String(pt.instrument), n = r.startsWith('inst:') && insts[r.slice(5)] ? r.slice(5) : ''; if (!groups.has(n)) groups.set(n, []); groups.get(n).push(i); });
    const lane = (notes, lo, hi, cls) => {
      const el = h('div', { class: 'an', style: `background-size:${100 / arrBeats}% 100%` });
      for (const [t, d, p, w] of notes) {
        const y = hi > lo ? (hi - p) / (hi - lo) : 0.5;
        el.append(h('div', { class: `nt ${cls}`, style: `left:${100 * t / arrBeats}%;width:${Math.max(0.4, 100 * d / arrBeats)}%;top:calc(${(y * 70 + 10).toFixed(1)}% - 2px);opacity:${(0.25 + 0.75 * w).toFixed(2)}` }));
      }
      return el;
    };
    const ruler = h('div', { class: 'ar ruler' }, h('div', { class: 'al' }, `${tb.bpm || 96} bpm · 4/4`),
      h('div', { class: 'an' }, ...Array.from({ length: arrBeats / 4 }, (_, b) => h('span', { style: `left:${100 * b * 4 / arrBeats}%` }, String(b + 1)))));
    const rows = [ruler];
    let mixRow = null;
    const mini = (txt, on, title, fn) => h('button', { class: `am${on ? ' on' : ''}`, title, onclick: (e) => { e.stopPropagation(); fn(); } }, txt);
    const gnames = [...new Set(parts.map(groupOf).filter(Boolean))], lib = (tbSchema && tbSchema.glue) || {};
    if (Object.keys(lib).length) {                    // the mix row: group volume + glue, shared room, loudness target
      const tidy = (gs, g) => { const e = gs[g] || {}; if ((!e.glue || e.glue === 'none') && !+e.gain_db && !+e.send) delete gs[g]; };
      const setGlue = (g, v) => { const gs = { ...(tb.groups || {}) }; gs[g] = { ...(gs[g] || {}) }; if (v && v !== 'none') gs[g].glue = v; else delete gs[g].glue; tidy(gs, g); tb.groups = gs; drawArr(); };
      const setGdb = (g, v) => { const gs = { ...(tb.groups || {}) }; gs[g] = { ...(gs[g] || {}) }; const x = Math.max(-40, Math.min(12, +v || 0)); if (x) gs[g].gain_db = x; else delete gs[g].gain_db; tidy(gs, g); tb.groups = gs; };
      const lufsIn = h('input', { type: 'number', step: 1, min: -36, max: -6, placeholder: '-18', value: tb.loudness_lufs ?? '', style: 'width:4.5em',
        title: 'Loudness target for the whole arrangement in LUFS (empty = the default, -18). Plays and exports are turned to this, with peaks kept under -1 dBFS. Streaming is about -14, film and ambient about -23 to -16.',
        onchange: (e) => { const v = e.target.value.trim(); tb.loudness_lufs = v === '' ? null : Math.max(-36, Math.min(-6, +v)); e.target.value = tb.loudness_lufs ?? ''; } });
      const roomSel = h('select', { title: 'The one room every group sends to (each group\'s send sets how much)', onchange: (e) => { tb.room = e.target.value; } },
        ...((tbSchema && tbSchema.rooms) || ['hall']).map((r) => h('option', { value: r, selected: (tb.room || 'hall') === r }, r.replace('_', ' '))));
      mixRow = (h('div', { class: 'ar glue' }, h('div', { class: 'al' }, 'Mix', h('small', {}, gnames.length ? ' groups, room, loudness' : ' loudness')),
        h('div', { class: 'ag' }, ...gnames.map((g) => h('label', { title: `The bus the ${g} group plays through: ${Object.entries(lib).map(([k, v]) => `${k}: ${v.about}`).join('; ')}` }, `${g} `,
          h('select', { onchange: (e) => setGlue(g, e.target.value) }, ...Object.keys(lib).map((k) => h('option', { value: k, selected: (((tb.groups || {})[g] || {}).glue || 'none') === k }, k.replace('_', ' ')))),
          h('input', { type: 'number', step: 0.5, min: -40, max: 12, value: +(((tb.groups || {})[g] || {}).gain_db || 0), style: 'width:4em', title: `Volume of the ${g} group in dB (before its glue)`, onchange: (e) => setGdb(g, e.target.value) }), ' dB')),
        gnames.length ? h('label', {}, 'shared room ', roomSel) : null, h('label', {}, 'loudness ', lufsIn, ' LUFS'))));
    }
    for (const [n, idx] of groups) {
      const p = n ? insts[n] : null, mk = p ? instKind(p) : '', list = p ? ((mk === 'model' ? p.voices : p.layers) || []) : [];
      const word = mk === 'model' ? 'voice' : 'layer', open = n && !arrFold.has(n);
      const mutedAll = idx.every((k) => parts[k].mute), soloAll = idx.every((k) => solo.has(k));
      rows.push(h('div', { class: `ar head${n && editingNow(n) && tbSel == null ? ' sel' : ''}`, title: n ? `${n}: click to edit it below (every option of the designer)` : '',
        onclick: () => { if (n) openInst(n); } },
        h('div', { class: 'al' }, n ? h('span', { class: 'fold', title: open ? 'Fold its rows' : 'Show its rows', onclick: (e) => { e.stopPropagation(); if (arrFold.has(n)) arrFold.delete(n); else arrFold.add(n); drawArr(); } }, open ? '▾ ' : '▸ ') : null,
          n || 'Other parts', h('small', {}, n ? ` ${mk === 'model' ? 'modelled' : 'hybrid'} · ${list.length} ${word}s` : ' GM, SFZ or saved presets'),
          mini('M', mutedAll, 'Mute all its parts', () => { idx.forEach((k) => { if (mutedAll) delete parts[k].mute; else parts[k].mute = true; }); drawArr(); }),
          mini('S', soloAll, 'Solo all its parts', () => { idx.forEach((k) => (soloAll ? solo.delete(k) : solo.add(k))); drawArr(); }),
          mini('▶', false, 'Hear all its parts', () => playSet(idx, n || 'other parts'))),
        h('div', { class: 'an' })));
      for (const i of idx) {
        const pt = parts[i], ns = notesOf[i], ps = ns.map((x) => x[2]), lo = Math.min(...ps, 127), hi = Math.max(...ps, 0);
        const off = pt.mute || (solo.size && !solo.has(i));
        rows.push(h('div', { class: `ar part${off ? ' off' : ''}${tbSel === i ? ' sel' : ''}`, title: `${pt.name || `part ${i + 1}`}: ${pt.instrument}${pt.group ? `, group ${pt.group}` : ''}. Click to edit the part (instrument, group, volume, rack, placement)`,
          onclick: () => { tbSel = i; drawInsts(); } },
          h('div', { class: 'al' }, `♪ ${pt.name || `part ${i + 1}`}`,
            mini('M', !!pt.mute, 'Mute this part', () => { if (pt.mute) delete pt.mute; else pt.mute = true; drawArr(); }),
            mini('S', solo.has(i), 'Solo this part', () => { if (solo.has(i)) solo.delete(i); else solo.add(i); drawArr(); }),
            mini('▶', false, 'Hear this part alone (with its rack)', () => playSet([i], pt.name || `part ${i + 1}`)), h('small', {}, `${pt.group ? ` · ${pt.group}` : ''}${n ? '' : ` · ${pt.instrument}`}${pt.rack && pt.rack.on !== false && ((pt.rack.fx || []).length || pt.rack.room || pt.rack.eq) ? ' · fx' : ''}`),
            h('input', { class: 'adb', type: 'number', step: 0.5, min: -40, max: 12, value: +pt.gain_db || 0, title: 'Volume of this part in dB',
              onclick: (e) => e.stopPropagation(), onkeydown: (e) => e.stopPropagation(),
              onchange: (e) => { const x = Math.max(-40, Math.min(12, +e.target.value || 0)); e.target.value = x; if (x) pt.gain_db = x; else delete pt.gain_db; } }), h('small', {}, 'dB')),
          lane(ns.map(([t, d, pp]) => [t, d, pp, 1]), lo, hi, 'p')));
        if (open) list.forEach((o, zi) => {
          const zn = ns.map(([t, d, pp, v]) => [t, d, pp, zoneWeight(o, pp, v, Math.min(1, Math.max(0, dynAt(pt.dynamics, t))) * 127)]).filter((x) => x[3] > 0);
          rows.push(h('div', { class: `ar zone${o.mute ? ' off' : ''}`, title: `${o.name || `${word} ${zi + 1}`}: the notes of ${pt.name || 'this part'} it plays (its key, velocity and expression zones; fainter = fading out). Click to edit it`,
            onclick: () => { openInst(n); setTimeout(() => goTo(`${word}${zi}`), 0); } },
          h('div', { class: 'al' }, `↳ ${o.name || `${word} ${zi + 1}`}`,
            mini('M', !!o.mute, `Mute this ${word} in the instrument`, () => { if (o.mute) delete o.mute; else o.mute = true; if (editingNow(n)) openInst(n); else drawArr(); }),
            mini('▶', false, `Hear this ${word} alone`, () => { if (!editingNow(n)) openInst(n); (mk === 'model' ? soloVoice : soloLayer)(zi); }),
            h('small', {}, ` ${mk === 'model' ? 'voice' : o.source || ''}${zn.length ? '' : ' · plays none'}`)),
          lane(zn, lo, hi, 'z')));
        });
      }
    }
    tbArr.replaceChildren(...rows, ...(mixRow ? [mixRow] : []), arrPh);
  }
  function arrTick() {                              // the playhead while the arrangement plays
    cancelAnimationFrame(arrRaf);
    if (playingKey !== 'arr' || arrT0 == null || !tbArr.isConnected) { arrPh.hidden = true; return; }
    const b = (cb.ctx().currentTime - arrT0) * (tb.bpm || 96) / 60;
    if (b > arrBeats) { arrPh.hidden = true; return; }
    tbTime.textContent = `${mmss(cb.ctx().currentTime - arrT0)} / ${mmss(arrDur)}`;
    arrPh.hidden = false; arrPh.style.left = `calc(var(--al) + (100% - var(--al)) * ${(b / arrBeats).toFixed(4)})`;
    arrRaf = requestAnimationFrame(arrTick);
  }
  function partIdx(ref) {                          // a part by its index (from 0) or its name
    const parts = tb.parts || [];
    let i = typeof ref === 'number' ? ref : parts.findIndex((pt) => pt.name === ref);
    if (i < 0 && /^\d+$/.test(String(ref))) i = +ref;
    if (!(i >= 0 && i < parts.length)) throw new Error(`no part ${JSON.stringify(ref)} (parts: ${parts.map((pt, j) => pt.name || j).join(', ') || 'none'})`);
    return i;
  }
  function targets(part, group) {
    if (part != null) return [partIdx(part)];
    if (group != null) { const idx = (tb.parts || []).map((pt, i) => (groupOf(pt) === group ? i : -1)).filter((i) => i >= 0); if (!idx.length) throw new Error(`no part in group "${group}"`); return idx; }
    throw new Error('name a part or a group');
  }
  const tbList_ = () => ({
    editing: tbEditing && P && P.name === tbEditing ? tbEditing : null,
    instruments: Object.entries(tb.instruments || {}).map(([n, p]) => ({ name: n, kind: instKind(p), parts: (tb.parts || []).filter((pt) => pt.instrument === `inst:${n}`).map((pt) => pt.name) })),
    parts: (tb.parts || []).map((pt, i) => ({ index: i, name: pt.name || null, instrument: pt.instrument, group: pt.group || null, mute: !!pt.mute, solo: solo.has(i), notes: (pt.notes || []).length })),
    groups: [...new Set((tb.parts || []).map(groupOf).filter(Boolean))],
  });
  async function playSet(idx, label) {               // these parts only, whatever solo and mute say
    const parts = idx.map((i) => tb.parts[i]).filter(Boolean);
    if (!parts.length) { cb.toast(`No part plays ${label}.`); return; }
    return playArrangement(parts, label);
  }
  async function tbSet(d) {
    const r = await api.design.testbed.check(cb.pid(), d);
    if (r.problems.length) throw new Error(`The setup check found ${r.problems.length} problem${r.problems.length > 1 ? 's' : ''}: ${r.problems.join(' · ')}`);
    rack.setJson(d.rack || {}, d.place || {});
    tb = { name: d.name, about: d.about, bpm: d.bpm || 96, parts: d.parts || [], instruments: d.instruments || {}, room: d.room || null, groups: d.groups || {}, loudness_lufs: d.loudness_lufs ?? null, research: d.research || null };
    solo = new Set(); if (tbEditing && !tb.instruments[tbEditing]) tbEditing = null;
    drawInsts();
    return tbJson();
  }
  const tbNotes = (ns) => (ns || []).map((n) => (Array.isArray(n) ? n : [n.t, n.d, n.p, n.v])).map(([t, d, p, v]) => [+t, +d, Math.round(+p), +v > 1 ? +v / 127 : +v]);
  // the same JSON written in another key order, or with the arrangement's own "type"/"name" labels, is the same sound
  const canon = (v) => (Array.isArray(v) ? v.map(canon) : v && typeof v === 'object'
    ? Object.fromEntries(Object.keys(v).sort().filter((k) => v[k] !== undefined).map((k) => [k, canon(v[k])])) : v);
  const instSound = (q) => { if (!q || typeof q !== 'object') return q ?? null; const { type: _t, name: _n, ...rest } = q; return canon(rest); };
  function partKey(pt) {                             // what a part's dry render depends on, and nothing else
    let deps = null;
    if (pt.instrument === '@design') deps = instSound(P);
    else if (pt.instrument.startsWith('inst:')) {    // its own instrument, plus the setup's models its hybrid layers play
      const own = tb.instruments || {}, n = pt.instrument.slice(5), q = own[n];
      const used = new Set([n]);
      ((q && q.layers) || []).forEach((ly) => { if (ly && ly.source === 'model' && own[ly.instrument]) used.add(ly.instrument); });
      deps = [...used].sort().map((m) => [m, instSound(own[m])]);
    }
    return JSON.stringify(canon([pt.instrument, pt.sfz ?? null, pt.notes, pt.dynamics ?? null, pt.role ?? null, pt.humanize ?? null, +tb.bpm || 96, deps]));
  }
  const partBufs = new Map();                        // a rendered part is kept until its notes, its own instrument or the tempo change
  async function renderParts(parts, my) {            // each part rendered dry: "@design" by the designer, the rest by the engine
    const bufs = [];
    for (const [i, pt] of parts.entries()) {
      const key = partKey(pt);
      if (partBufs.has(key)) { bufs.push(partBufs.get(key)); continue; }
      say(`rendering ${pt.name || pt.instrument} (${i + 1} of ${parts.length})…`, 'busy', i / parts.length);
      try {
        if (pt.instrument === '@design') bufs.push((await renderTake(tbNotes(pt.notes), { expression: pt.dynamics || null }, tb.bpm || 96)).buf);
        else bufs.push(await cb.ctx().decodeAudioData(await api.design.testbed.part(cb.pid(), pt, tb.bpm || 96, tb.instruments || {})));
      } catch (e) { throw new Error(`part ${pt.name || i + 1} (${pt.instrument}): ${e.message}`); }
      if (partBufs.size > 40) partBufs.delete(partBufs.keys().next().value);
      partBufs.set(key, bufs[bufs.length - 1]);
      if (my !== audSeq) return null;
    }
    return bufs;
  }
  // wet: every part through its own rack and placement (and, with master, then the setup's test rack); dry: gains only
  // every part's dry render is brought to one loudness before its gain_db: an SFZ library, an SF2 patch and a modelled
  // instrument come out of the engine 20-30 dB apart (a sparse modelled tick near -32 dBFS RMS, a layered piano far
  // hotter), so in the full mix the hottest part hid the rest while each part on its own (turned to the loudness target)
  // sounded fine. gain_db, the group and the dynamics then set the balance, as the guide says.
  const PART_LUFS = -23, STAGE_MAX_DB = 30;
  const partLufs = new WeakMap();                    // a dry render's loudness, measured once
  const lufsOnce = (buf) => { if (!partLufs.has(buf)) partLufs.set(buf, lufsOf(buf)); return partLufs.get(buf); };
  function stageDb(buf) {                            // dB that brings this dry render to PART_LUFS (0 for silence)
    const m = buf ? lufsOnce(buf) : -Infinity;
    return isFinite(m) ? Math.max(-STAGE_MAX_DB, Math.min(STAGE_MAX_DB, PART_LUFS - m)) : 0;
  }
  const silentOf = (parts, bufs) => parts.filter((pt, i) => !(lufsOnce(bufs[i]) > -70)).map((pt) => pt.name || pt.instrument);
  const mixes = new Map();                           // the last finished mixes: a Play with nothing changed starts at once
  async function mixParts(parts, bufs, wet, master, loud = true) {
    const mkey = JSON.stringify(canon([parts.map((pt) => [partKey(pt), pt.gain_db ?? 0, wet ? pt.rack ?? null : null, wet ? pt.place ?? null : null, groupOf(pt)]),
      tb.groups || {}, wet ? tb.room ?? null : null, tb.loudness_lufs ?? null, wet, wet && master ? rack.json() : null, loud]));
    const hit = mixes.get(mkey);
    if (hit && hit.bufs.length === bufs.length && hit.bufs.every((b, i) => b === bufs[i])) {
      mixes.delete(mkey); mixes.set(mkey, hit);   // most recently used last
      if (wet && loud) { lastLoud = hit.loud; lastLoudShort = hit.short; }
      return hit.buf;
    }
    const out = await mixNow(parts, bufs, wet, master, loud);
    mixes.set(mkey, { buf: out, bufs: [...bufs], loud: lastLoud, short: lastLoudShort });
    if (mixes.size > 6) mixes.delete(mixes.keys().next().value);
    return out;
  }
  async function mixNow(parts, bufs, wet, master, loud) {
    const sr = 48000, tail = wet ? (parts.some((x) => (x.rack && x.rack.room) || (groupOf(x) && (glueOf(groupOf(x)) || {}).send)) || master ? 5 * sr : sr / 2) : sr / 4;
    const oc = new OfflineAudioContext(2, Math.max(1, ...bufs.map((b) => Math.ceil(b.duration * sr))) + tail, sr);
    const stops = [], bus = oc.createGain();
    if (master) { const m = rack.json(); stops.push(...buildChain(oc, bus, oc.destination, stateOf(m.rack || {}, m.place || {}), rack.lib()).stops); } else bus.connect(oc.destination);
    const glued = new Map();                         // group -> its bus: a light compressor and a send to the one shared room
    let shared = null;
    const busOf = (pt) => {
      const gname = groupOf(pt), gdb = gname ? +(((tb.groups || {})[gname] || {}).gain_db || 0) : 0;
      const gl = (wet && gname ? glueOf(gname) : null) || { threshold: 0, ratio: 1, attack: 10, release: 100, makeup: 0, send: 0 };
      if (!gname || (gl.ratio <= 1 && !gl.send && !gdb)) return bus;
      if (glued.has(gname)) return glued.get(gname);
      const inp = oc.createGain(), comp = oc.createDynamicsCompressor(), mk = oc.createGain();
      inp.gain.value = Math.pow(10, gdb / 20);       // the group's volume, before its glue
      comp.threshold.value = gl.threshold; comp.ratio.value = Math.max(1, gl.ratio); comp.knee.value = 6;
      comp.attack.value = gl.attack / 1000; comp.release.value = gl.release / 1000; mk.gain.value = Math.pow(10, (gl.makeup || 0) / 20);
      inp.connect(comp); comp.connect(mk); mk.connect(bus);
      if (gl.send > 0) {
        if (!shared) { shared = roomConvolver(oc, tb.room || 'hall'); if (shared) shared.connect(bus); }
        if (shared) { const sg = oc.createGain(); sg.gain.value = gl.send; mk.connect(sg); sg.connect(shared); }
      }
      glued.set(gname, inp);
      return inp;
    };
    parts.forEach((pt, i) => {
      const src = oc.createBufferSource(); src.buffer = bufs[i];
      const g = oc.createGain(); g.gain.value = Math.pow(10, ((+pt.gain_db || 0) + stageDb(bufs[i])) / 20);
      src.connect(g);
      if (wet) stops.push(...buildChain(oc, g, busOf(pt), stateOf(pt.rack || {}, pt.place || {}), rack.lib()).stops); else g.connect(bus);
      src.start(0);
    });
    const buf = await oc.startRendering();
    stops.forEach((f) => { try { f(); } catch { /* */ } });
    return wet && loud ? toLoudness(buf) : buf;
  }
  // integrated loudness (ITU-R BS.1770: K-weighting, 400 ms blocks, -70 LUFS and -10 LU gates), LUFS; -Infinity when silent
  function lufsOf(buf) {
    const sr = buf.sampleRate;                     // the K-weighting coefficients are the 48 kHz ones (mixes here are 48 kHz)
    const b1 = [1.53512485958697, -2.69169618940638, 1.19839281085285], a1 = [-1.69065929318241, 0.73248077421585];
    const a2 = [-1.99004745483398, 0.99007225036621];
    const n = buf.length, blk = Math.round(0.4 * sr), hop = Math.round(0.1 * sr), sq = new Float64Array(n);
    for (let c = 0; c < buf.numberOfChannels; c++) {
      const x = buf.getChannelData(c);
      let x1 = 0, x2 = 0, y1 = 0, y2 = 0, z1 = 0, z2 = 0;
      for (let i = 0; i < n; i++) {
        const y = b1[0] * x[i] + b1[1] * x1 + b1[2] * x2 - a1[0] * y1 - a1[1] * y2;   // shelf
        const z = y - 2 * y1 + y2 - a2[0] * z1 - a2[1] * z2;                          // high-pass
        x2 = x1; x1 = x[i]; y2 = y1; y1 = y; z2 = z1; z1 = z;
        sq[i] += z * z;
      }
    }
    const pw = [];
    for (let s0 = 0; s0 + blk <= n; s0 += hop) { let e = 0; for (let i = s0; i < s0 + blk; i++) e += sq[i]; pw.push(e / blk); }
    const L = (p) => -0.691 + 10 * Math.log10(p);
    let g = pw.filter((p) => L(p) > -70);
    if (!g.length) return -Infinity;
    const rel = L(g.reduce((a, b) => a + b, 0) / g.length) - 10;
    g = g.filter((p) => L(p) > rel);
    return g.length ? L(g.reduce((a, b) => a + b, 0) / g.length) : -Infinity;
  }
  let lastLoud = '', lastLoudShort = '';
  const DEFAULT_LUFS = -18;                          // the loudness an arrangement plays and exports at when its JSON sets none (testbed.py)
  function toLoudness(buf) {                         // the mix to the setup's loudness target (peaks under -1 dBFS); says what it measured
    const m = lufsOf(buf);
    let peak = 0; for (let c = 0; c < buf.numberOfChannels; c++) { const x = buf.getChannelData(c); for (let i = 0; i < x.length; i++) { const a = Math.abs(x[i]); if (a > peak) peak = a; } }
    const t = tb.loudness_lufs ?? DEFAULT_LUFS;     // no target in the JSON: the default, so a quiet mix is never left quiet
    lastLoudShort = isFinite(m) ? `${m.toFixed(1)} LUFS` : '';
    if (t == null || !isFinite(m)) { lastLoud = isFinite(m) ? `${m.toFixed(1)} LUFS, peak ${(20 * Math.log10(peak || 1e-9)).toFixed(1)} dBFS` : 'silent'; return buf; }
    const want = Math.pow(10, (t - m) / 20), ceil = 0.891 / (peak || 1), gain = Math.min(want, ceil);
    for (let c = 0; c < buf.numberOfChannels; c++) { const x = buf.getChannelData(c); for (let i = 0; i < x.length; i++) x[i] *= gain; }
    const got = m + 20 * Math.log10(gain); lastLoudShort = `${got.toFixed(1)} LUFS`;
    lastLoud = `${got.toFixed(1)} LUFS (target ${t}${tb.loudness_lufs == null ? ' default' : ''}${gain < want ? ', held by the -1 dBFS peak ceiling' : ''}), was ${m.toFixed(1)}`;
    return buf;
  }
  async function arrangement(parts = audible(), key = null) {   // the parts that play, rendered, or null (a toast says why)
    if (!P && parts.some((x) => x.instrument === '@design')) { cb.toast('An "@design" part needs an instrument open in the designer.', true); return null; }
    if (!parts.length) { cb.toast('This setup has no parts yet. Show an example for one with an arrangement; the rack and placement already apply to every take.'); return null; }
    stopAll(); busy = true; const my = ++audSeq;
    if (key) { pendingKey = key; syncPv(); }           // the button flips to Rendering at once
    try {
      await rack.ready;
      const bufs = await renderParts(parts, my);
      if (!bufs || my !== audSeq) return null;
      const quiet = silentOf(parts, bufs), all = (tb.parts || []).length;
      const aud = audible(), fromMix = aud.length === parts.length && aud.every((x, i) => x === parts[i]);   // not a part heard alone
      const left = fromMix && parts.length < all ? `${all - parts.length} of ${all} parts are muted or soloed out` : '';
      const warn = [quiet.length ? `${quiet.join(', ')} rendered silent: check ${quiet.length > 1 ? 'their' : 'its'} instrument and notes` : '', left].filter(Boolean).join(' · ');
      if (warn) cb.toast(warn, !!quiet.length);
      return { parts, bufs, my, warn };
    } catch (e) { if (my === audSeq) { say(`Could not render: ${e.message}`, 'err'); cb.toast(e.message, true); } return null; }
    finally { busy = false; if (key && my === audSeq && pendingKey === key) { pendingKey = null; syncPv(); } }
  }
  async function playArrangement(only = null, what = null) {
    const a = await arrangement(only || audible(), 'arr'); if (!a) return;
    try {
      pendingKey = 'arr';                            // still busy: mixing
      say('mixing: each part through its rack (EQ, effects, room) and placement…', 'busy', 1);
      const buf = await mixParts(a.parts, a.bufs, true, false);
      if (a.my !== audSeq) return;
      pendingKey = null; arrDur = buf.duration; tbLoud.textContent = lastLoudShort;
      await play(buf, 'arr'); showAudition(buf);
      const label = what ? `${what} (${a.parts.length} part${a.parts.length > 1 ? 's' : ''})` : `arrangement${tb.name ? ` ${tb.name}` : ''} (${a.parts.length} parts)`;
      addTake(buf, label);
      say(`Playing ${label} · ${buf.duration.toFixed(1)} s · each part through its own rack and placement, then the test rack · ${lastLoud}${a.warn ? ` · ${a.warn}` : ''}`, a.warn && /silent/.test(a.warn) ? 'err' : 'done');
    } catch (e) { if (pendingKey === 'arr') { pendingKey = null; syncPv(); } say(`Could not play: ${e.message}`, 'err'); cb.toast(e.message, true); }
  }
  const tbName = () => tb.name || 'test_setup';
  const slug = (x) => String(x || 'part').toLowerCase().replace(/[^a-z0-9_]+/g, '_');
  function download(bytes, name, type) {
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([bytes], { type })); a.download = name; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  }
  async function exportMix(wet) {
    const a = await arrangement(); if (!a) return;
    try {
      say(`mixing the ${wet ? 'arrangement with its racks' : 'dry arrangement'}…`, 'busy', 1);
      downloadWav(await mixParts(a.parts, a.bufs, wet, wet), `${tbName()}_${wet ? 'with_racks' : 'dry'}.wav`);
      say(`Exported ${tbName()}_${wet ? 'with_racks' : 'dry'}.wav: the ${wet ? 'mix with every rack, placement and the test rack' : 'dry mix (part gains only)'}${wet ? ` · ${lastLoud}` : ''}.${a.warn ? ` ${a.warn}.` : ''}`, a.warn && /silent/.test(a.warn) ? 'err' : 'done');
    } catch (e) { say(`Export failed: ${e.message}`, 'err'); cb.toast(e.message, true); }
  }
  async function exportStems() {
    const a = await arrangement(); if (!a) return;
    try {
      const files = [];
      for (const [i, pt] of a.parts.entries()) {
        say(`mixing stem ${i + 1} of ${a.parts.length}…`, 'busy', i / a.parts.length);
        files.push({ name: `${String(i + 1).padStart(2, '0')}_${slug(pt.name || pt.instrument)}.wav`, data: wavBytes(await mixParts([pt], [a.bufs[i]], true, false, false)) });
      }
      downloadZip(files, `${tbName()}_stems.zip`);
      say(`Exported ${tbName()}_stems.zip: ${files.length} stems, each part through its own rack and placement, all the same length so they line up.`, 'done');
    } catch (e) { say(`Export failed: ${e.message}`, 'err'); cb.toast(e.message, true); }
  }
  function midiBytes() {                            // a type-1 MIDI file: a tempo track, then one track per part (GM program when the part is a GM name)
    const ppq = 480, bpm = tb.bpm || 96, gm = (tbSchema && tbSchema.gm) || {};
    const vlq = (n) => { const b = [n & 0x7f]; while ((n >>= 7)) b.unshift((n & 0x7f) | 0x80); return b; };
    const text = (type, t) => { const b = [...new TextEncoder().encode(t)]; return [0, 0xff, type, ...vlq(b.length), ...b]; };
    const chunk = (id, body) => [...id].map((c) => c.charCodeAt(0)).concat([(body.length >>> 24) & 255, (body.length >>> 16) & 255, (body.length >>> 8) & 255, body.length & 255], body);
    const us = Math.round(60e6 / bpm);
    const tracks = [[...text(3, tbName()), 0, 0xff, 0x51, 3, (us >> 16) & 255, (us >> 8) & 255, us & 255, 0, 0xff, 0x58, 4, 4, 2, 24, 8, 0, 0xff, 0x2f, 0]];
    (tb.parts || []).filter((x) => !x.mute).forEach((pt, i) => {
      const ch = (i >= 9 ? i + 1 : i) & 15, ev = [];
      tbNotes(pt.notes).forEach(([t, d, p, v]) => {
        const on = Math.round(t * ppq), off = Math.round((t + d) * ppq), vel = Math.max(1, Math.min(127, Math.round(v * 127)));
        ev.push([on, 1, [0x90 | ch, p, vel]], [off, 0, [0x80 | ch, p, 0]]);
      });
      ev.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
      const tr = [...text(3, pt.name || pt.instrument), ...text(4, pt.instrument)];
      if (pt.instrument in gm) tr.push(0, 0xc0 | ch, gm[pt.instrument]);
      let last = 0;
      ev.forEach(([at, , m]) => { tr.push(...vlq(at - last), ...m); last = at; });
      tr.push(0, 0xff, 0x2f, 0); tracks.push(tr);
    });
    return new Uint8Array([...chunk('MThd', [0, 1, 0, tracks.length, (ppq >> 8) & 255, ppq & 255]), ...tracks.flatMap((t) => chunk('MTrk', t))]);
  }
  tbLoad.addEventListener('change', async () => {
    if (!tbLoad.value) return;
    try {
      const r = await api.design.testbed.load(cb.pid(), tbLoad.value);
      if (r.instrument) {                            // a single-instrument template: opens as one instrument, the old view
        tb = { bpm: 96, parts: [], instruments: {}, room: null, groups: {} }; tbEditing = null; tbSel = null;
        adopt(r.instrument); cache.clear(); drawMid(); drawRight(); changed();
        cb.toast(`Opened the ${r.label || 'instrument template'}. Its instructions for an AI are in "Show an example".`);
      } else cb.toast(await toSetup(r.testbed));
    } catch (e) { cb.toast(e.message, true); }
    tbLoad.value = '';
  });
  tbList();
  async function play(buf, key = null) {
    if (playing) { const p = playing; playing = null; try { p.stop(); } catch { /* ended */ } }
    cb.stopMain();
    const my = audSeq;
    const ctx = cb.ctx(); if (ctx.state === 'suspended') await ctx.resume();
    if (my !== audSeq) return;                       // stopped (or replaced) while the audio context woke up
    const s = ctx.createBufferSource(); s.buffer = buf; s.connect(rack.input(ctx));
    s.onended = () => { if (playing === s) { playing = null; playingKey = null; syncPv(); } };
    startPreview(s); playing = s; playingKey = key; syncPv();
    if (key === 'arr') { arrT0 = ctx.currentTime; arrTick(); }
  }
  // the global stop: the sound, and any audition still rendering (its result is kept in the cache, not played)
  function stopAll() {
    ++audSeq; busy = false;
    if (pendingKey != null || /^rendering/.test(info.textContent)) info.textContent = '';
    pendingKey = null; playingKey = null;
    if (playing) { const p = playing; playing = null; try { p.stop(); } catch { /* ended */ } }
    if (tbStat.classList.contains('busy')) say('Stopped.', 'done');
    syncPv();
  }
  function addTake(buf, label) {
    const same = takes.findIndex((t) => t.buf === buf);
    if (same >= 0) takes.splice(same, 1);
    takes.unshift({ id: ++takeSeq, buf, label, stats: audStats(buf), at: new Date() });
    while (takes.length > 8) { const t = takes.pop(); if (t === refTake) refTake = null; }
    drawTakes();
  }
  function drawTakes() {
    if (!takes.length) { takesBox.replaceChildren(h('div', { class: 'sub' }, 'Each audition is kept here: replay it, mark one as A and compare the next ones to it.')); return; }
    takesBox.replaceChildren(...takes.map((t) => h('div', { class: `ds-take${t === refTake ? ' ref' : ''}${lastBuf === t.buf ? ' cur' : ''}` },
      pvBtn(`take${t.id}`, 'Play this take', () => { if (playingKey === `take${t.id}`) { stopAll(); return; } stopAll(); play(t.buf, `take${t.id}`); showAudition(t.buf); drawTakes(); }),
      h('span', { class: 'ds-tl', title: `${t.label}\n${t.at.toLocaleTimeString()}` }, `#${t.id} ${t.label}`),
      h('span', { class: 'sub', title: 'peak level · what GigaMIDI\'s NOMML calls the performed notes' }, `${t.stats.peakDb == null ? '' : t.stats.peakDb.toFixed(1)} dB${expressiveShort(exprOf.get(t.buf)) ? ` · ${expressiveShort(exprOf.get(t.buf))}` : ''}`),
      h('button', { class: `ds-x${t === refTake ? ' on' : ''}`, title: t === refTake ? 'The reference: other takes show their difference to it. Click to clear' : 'Make this the reference (A) for the readout', onclick: () => { refTake = t === refTake ? null : t; if (lastBuf) showAudition(lastBuf); drawTakes(); } }, 'A'),
      h('button', { class: 'ds-x', title: 'Download this take as a WAV', onclick: () => download(t) }, '⇩'))));
  }
  function download(t) {
    const a = h('a', { href: URL.createObjectURL(new Blob([wavBytes(t.buf)], { type: 'audio/wav' })), download: `${(P && P.name) || 'instrument'}_take${t.id}.wav` });
    document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  }
  new ResizeObserver(() => { if (lastBuf && view.isConnected) drawAudition(view, lastBuf, '#4f8cff'); }).observe(view);
  const pitch = h('input', { type: 'number', value: 60, min: 0, max: 127, class: 'ds-num' });
  pitch.addEventListener('keydown', (e) => e.stopPropagation());
  const info = h('span', { class: 'sub' });
  // Add an SFZ library: pick its folder, name it, say its licence (and that you read it), and where it goes (this
  // project or your own library, read by every project). The server copies it, scans it (library_ingest.py) and
  // registers it; the catalog is read again so it shows in the Library list at once, with no page reload.
  function addLibrary(st, then) {
    const d = $('modal');
    const inp = (k, ph, w) => { const e = h('input', { value: st[k] || '', placeholder: ph, spellcheck: 'false', style: w ? `width:${w}` : '' }); e.addEventListener('input', () => { st[k] = e.value; }); e.addEventListener('keydown', (ev) => ev.stopPropagation()); return e; };
    const read = h('input', { type: 'checkbox' }); read.checked = !!st.licence_read; read.addEventListener('change', () => { st.licence_read = read.checked; });
    const whereSel = h('select', {}, h('option', { value: 'project' }, 'This project only'), h('option', { value: 'library' }, 'My library (every project)'));
    whereSel.value = st.where || 'project'; whereSel.addEventListener('change', () => { st.where = whereSel.value; });
    const out = h('div', { class: 'note' });
    const go = h('button', { class: 'primary' }, 'Add library');
    go.onclick = async () => {
      go.disabled = true; out.className = 'note'; out.textContent = 'Copying and scanning the library… a big one takes a while.';
      try {
        const r = await api.design.addSfzLibrary(cb.pid(), { folder: st.folder, name: st.name, licence: st.licence, attribution: st.attribution, licence_read: !!st.licence_read, where: st.where || 'project' });
        cat = await api.design.catalog(cb.pid()); cat.pid = cb.pid();
        d.close();
        cb.toast(`${r.name}: ${r.instruments.length} instrument${r.instruments.length === 1 ? '' : 's'} added${r.problems.length ? ` (${r.problems.length} patch${r.problems.length === 1 ? '' : 'es'} could not be read)` : ''}`);
        then && then(r.name, r.instruments);
      } catch (e) {
        go.disabled = false; out.className = 'note bad';
        out.replaceChildren(...String(e.message || e).split('; ').map((t) => h('div', {}, t)));
      }
    };
    const browse = h('button', { onclick: async () => { d.close(); const f = await browseFolders(st.folder, { pick: true, title: 'Pick the SFZ library folder', note: 'Open the folder that holds the library\'s .sfz files (subfolders are scanned too), then press Use this folder.' }); if (f) st.folder = f; addLibrary(st, then); } }, 'Browse…');
    d.replaceChildren(h('h3', {}, 'Add an SFZ library'),
      h('p', { class: 'sub' }, 'The folder is copied (your original stays where it is), every .sfz patch in it is scanned, and each one becomes an instrument in the Library list.'),
      h('div', { class: 'row' }, h('span', { class: 'lbl' }, 'Folder'), inp('folder', 'C:\\Samples\\MyStrings', '28em'), browse),
      h('div', { class: 'row' }, h('span', { class: 'lbl' }, 'Name'), inp('name', 'my_strings')),
      h('div', { class: 'row' }, h('span', { class: 'lbl' }, 'Licence'), inp('licence', 'CC0 1.0, CC BY 4.0…'), h('span', { class: 'lbl' }, 'Credit line'), inp('attribution', 'only if the licence asks for one')),
      h('label', { class: 'row' }, read, ' I have read the library\'s licence, and it lets me use it in my music'),
      h('div', { class: 'row' }, h('span', { class: 'lbl' }, 'Add to'), whereSel),
      out,
      h('div', { class: 'row end' }, h('span', { class: 'grow' }), h('button', { onclick: () => d.close() }, 'Cancel'), go));
    d.showModal();
  }
  function notesFor(kindOf, p) {
    const r = P.range || [36, 84];
    if (kindOf === 'part') return cb.partNotes ? cb.partNotes() : null;
    if (kindOf === 'one') return [[0, 3, p, 0.75]];
    if (kindOf === 'short') return [0, 1, 2, 3, 4, 5, 6, 7].map((i) => [i * 0.5, 0.4, p, 0.25 + i * 0.1]);
    if (kindOf === 'sweep') return [0, 1, 2, 3, 4].map((i) => [i, 0.9, Math.round(r[0] + (r[1] - r[0]) * i / 4), 0.7]);
    if (kindOf === 'dyn') return [0.2, 0.35, 0.55, 0.75, 1].map((v, i) => [i * 1.5, 1.2, p, v]);
    if (kindOf === 'chord') return [0, 4, 7, 12].map((d) => [0, 3, p + d, 0.6]);
    return [0, 4, 7, 12].map((d, i) => [i * 0.5, 0.5, p + d, 0.7]).concat([[2, 2, p, 0.8]]);
  }
  let audSeq = 0;
  async function hear(notes, label, opt = {}) {
    const key = opt.key || null;
    if (!P) return;
    if (key && (key === pendingKey || key === playingKey)) { stopAll(); return; }   // the same button again: stop
    if (busy && !key) return;                                                        // a key of the piano waits; a button takes over
    if (busy) stopAll();
    let bpm;
    if (notes && !Array.isArray(notes)) { bpm = notes.bpm; notes = notes.notes; }
    if (!notes || !notes.length) { cb.toast('Select a part that plays notes after the playhead', true); return; }
    busy = true; info.textContent = 'rendering through the engine…';
    const mySeq = ++audSeq;
    pendingKey = key; syncPv();
    try {
      await loadRooms();
      if (mySeq !== audSeq) return;
      const room = roomSel.value || null;
      const t0 = performance.now();
      const { buf, live } = await renderTake(notes, opt, bpm);
      if (mySeq !== audSeq) return;
      pendingKey = null;
      await play(buf, key);
      showAudition(buf); addTake(buf, label);
      const pl = (exprOf.get(buf) || {}).played;     // what the engine actually rendered: this design's own voices or layers
      info.textContent = `${label}${room ? ` · in ${roomSel.selectedOptions[0].textContent}` : ' · dry'} · ${buf.duration.toFixed(1)} s${live ? ' · played in the browser' : ''}${performance.now() - t0 > 50 ? ` · rendered in ${((performance.now() - t0) / 1000).toFixed(1)} s` : ''}`
        + (exprSel.value ? ` · ${exprSel.selectedOptions[0].textContent.toLowerCase()}` : '') + (pl ? ` · played ${pl.parts.length ? pl.parts.join(', ') : pl.kind} · design #${pl.design} · brightness ${pl.brightness_hz} Hz` : '');
    } catch (e) { if (mySeq === audSeq) { info.textContent = `Not played: the engine refused this design. ${e.message}`; cb.toast(e.message, true); } }
    if (mySeq === audSeq) { busy = false; pendingKey = null; syncPv(); }
  }
  // one take: a key of a modelled instrument in the browser (modelvoice.js) where it can, else the engine's audition
  async function renderTake(notes, opt = {}, bpm = undefined) {
    const room = roomSel.value || null, sendV = +send.value;
    const preset = opt.preset || P;
    const expression = opt.expression !== undefined ? opt.expression : exprCurve(notes);
    const ctx = preset === P ? inlineCtx() : {};
    const ck = JSON.stringify([cb.pid(), preset, notes, bpm, room, room ? sendV : 0, opt.solo ?? null, expression, ctx.instruments || null]);
    let buf = cache.get(ck), live = false;
    if (buf) return { buf, live: !exprOf.has(buf) };
    if (kind === 'model' && notes.length === 1 && Array.isArray(notes[0]) && !room && opt.solo == null && !hasFx(preset)
      && !expression && !hasExprZones(preset)) {                // expression zones and swells: the engine plays those
      // one key of a modelled instrument: the engine's note rendered in the browser, dry like the engine's audition
      // without a room; null when the preset asks for what the browser port lacks
      const [, nd, np, nv] = notes[0];
      buf = await modelNote(cb.ctx(), preset, np, nd * 60 / (bpm || 96), nv * 127);
      if (buf) { cache.set(ck, buf); live = true; }
    }
    if (!buf) {
      const wav = await api.design.audition(cb.pid(), { kind, preset, notes, bpm, room, send: sendV, ...ctx, ...(expression ? { expression } : {}), ...(opt.solo != null ? { solo: opt.solo } : {}) });
      const meta = wav.expressive;                       // read before decoding: decodeAudioData detaches the buffer
      buf = await cb.ctx().decodeAudioData(wav); cache.set(ck, buf); exprOf.set(buf, meta);   // kept even when stopped: the next click is instant
    }
    return { buf, live };
  }

  // ---------------------------------------------------------------- export: the last take, dry or through the rack, or a sample set
  const fileBase = () => `${(P && P.name) || 'instrument'}_${new Date().toISOString().slice(11, 19).replace(/:/g, '')}`;
  async function exportTake(wet) {
    if (!lastBuf) { info.textContent = 'Press Hear first, then Export saves what you heard.'; return; }
    downloadWav(wet ? await rack.render(lastBuf) : lastBuf, `${fileBase()}${wet ? '_rack' : ''}`);
  }
  const setStep = h('select', { title: 'Which keys of the instrument\'s range get a sample' },
    h('option', { value: 12 }, 'every octave'), h('option', { value: 3 }, 'every 3rd key'), h('option', { value: 1 }, 'every key'));
  const setVel = h('select', { title: 'Velocity layers: one sample per key and velocity' },
    h('option', { value: '0.75' }, '1 velocity'), h('option', { value: '0.35,0.75,1' }, '3 velocities'));
  const setWet = h('input', { type: 'checkbox', title: 'Each sample through the test rack (EQ, effects, room), as you hear it' });
  let setBusy = false;
  async function exportSet() {
    if (!P || setBusy) return;
    const r = P.range || [36, 84], step = +setStep.value, vels = setVel.value.split(',').map(Number);
    const keys = []; for (let p = r[0]; p <= r[1]; p += step) keys.push(p);
    const n = keys.length * vels.length;
    if (n > 200) { info.textContent = `That is ${n} samples: pick a larger step.`; return; }
    setBusy = true;
    const files = [], name = (P && P.name) || 'instrument';
    try {
      let i = 0;
      for (const p of keys) for (const v of vels) {
        info.textContent = `rendering sample ${++i} of ${n} (${pitchName(p)})`;
        let { buf } = await renderTake([[0, 4, p, v]]);
        if (setWet.checked) buf = await rack.render(buf);
        files.push({ name: `${name}_${String(p).padStart(3, '0')}_${pitchName(p).replace('#', 's')}${vels.length > 1 ? `_v${Math.round(v * 127)}` : ''}.wav`, data: wavBytes(buf) });
      }
      downloadZip(files, `${name}_samples${setWet.checked ? '_rack' : ''}`);
      info.textContent = `${n} samples saved in one zip, named by key${setWet.checked ? ', through the test rack' : ', dry'}.`;
    } catch (e) { info.textContent = ''; cb.toast(`Sample set: ${e.message}`, true); }
    setBusy = false;
  }

  const hasFx = (p) => { const fx = p && p.fx; return !!fx && (Array.isArray(fx) ? fx.length > 0 : typeof fx !== 'object' || Object.keys(fx).length > 0); };
  // the keys A..K rendered ahead in the browser, so the first press of each is instant (a new pitch or a new preset)
  let warmTimer = null;
  function warmKeys() {
    clearTimeout(warmTimer);
    if (kind !== 'model' || !P || hasFx(P)) return;
    warmTimer = setTimeout(() => {
      const base = +pitch.value, r = P.range || [0, 127];
      const keys = [...QW].map((_, i) => base + i).filter((p) => p >= r[0] && p <= r[1]);
      warmModel(cb.ctx(), P, keys, 1.5 * 60 / 96, 0.75 * 127);
    }, 400);
  }
  const current = () => notesFor(phrase.value, +pitch.value);
  function soloLayer(i) {
    const ly = (P.layers || [])[i];
    if (ly) hear(current(), `${ly.name || `layer ${i + 1}`} alone`, { solo: i, key: `layer${i}` });
  }
  function soloVoice(i) {
    const v = (P.voices || [])[i];
    if (v) hear(current(), `${v.name || `voice ${i + 1}`} alone`, { preset: { ...JSON.parse(JSON.stringify(P)), voices: [JSON.parse(JSON.stringify(v))] }, key: `voice${i}` });
  }
  // the computer keyboard as a piano: A W S E D F T G Y H U J K = one octave up from the pitch field, Z / X = octave down / up
  const QW = 'awsedftgyhujk';
  function onKey(e) {
    if (e.key === 'Escape' && learn.macro != null) { e.preventDefault(); setLearn(null); const y = mid.scrollTop; drawMid(); mid.scrollTop = y; return; }
    if (!P || e.ctrlKey || e.metaKey || e.altKey) {
      if (P && (e.ctrlKey || e.metaKey) && !e.altKey) {
        const k = e.key.toLowerCase();
        if (k === 'z' && !e.shiftKey) { e.preventDefault(); step(undo, redo); }
        else if ((k === 'z' && e.shiftKey) || k === 'y') { e.preventDefault(); step(redo, undo); }
      }
      return;
    }
    if (e.repeat) return;
    const k = e.key.toLowerCase(), i = QW.indexOf(k);
    if (i >= 0) { e.preventDefault(); const p = Math.max(0, Math.min(127, +pitch.value + i)); hear([[0, 1.5, p, 0.75]], `${pitchName(p)} (key ${k.toUpperCase()})`); }
    else if (k === 'z' || k === 'x') { e.preventDefault(); pitch.value = Math.max(0, Math.min(115, +pitch.value + (k === 'z' ? -12 : 12))); kbWrap.replaceChildren(keyboard()); }
    else if (k === ' ') { e.preventDefault(); if (playing || busy) stopAll(); else hear(current(), phrase.selectedOptions[0].textContent, { key: 'main' }); }
  }
  function keyboard() {
    warmKeys();
    const kb = h('div', { class: 'ds-kb', title: 'Click a key: one note through the engine' });
    const base = Math.max(0, Math.min(103, +pitch.value - 12));
    for (let p = base; p < base + 25; p++) {
      const black = [1, 3, 6, 8, 10].includes(p % 12), r = P && P.range;
      const out = r && (p < r[0] || p > r[1]);
      const q = p - +pitch.value, letter = q >= 0 && q < QW.length ? QW[q].toUpperCase() : '';
      kb.append(h('div', { class: `k${black ? ' b' : ''}${out ? ' out' : ''}${letter ? ' qw' : ''}`, title: `${pitchName(p)} (${p})${out ? ' · outside the range' : ''}${letter ? ` · key ${letter}` : ''}`,
        onclick: () => hear([[0, 1.5, p, 0.75]], pitchName(p)) }, h('i', {}, letter), p % 12 === 0 ? pitchName(p) : ''));
    }
    return kb;
  }
  const kbWrap = h('div', {});
  pitch.addEventListener('change', () => kbWrap.replaceChildren(keyboard()));

  const then = h('select', {}, h('option', { value: 'none' }, 'Only save the preset'), h('option', { value: 'assign' }, 'Play an existing part on it'), h('option', { value: 'add' }, 'Add a new part on it'));
  const partSel = h('select', {}), newName = h('input', { placeholder: 'new_part' }), newRole = h('select', {}, ...ROLES.map((r) => h('option', { value: r }, r)));
  newName.addEventListener('keydown', (e) => e.stopPropagation());
  const thenBox = h('div', {});
  then.addEventListener('change', drawThen);
  function drawThen() {
    const tracks = (cat && cat.tracks || []).filter((t) => !/^(audio|sfx|env):/.test(t.instrument || '') && !['drum', 'environment'].includes(t.role));
    partSel.replaceChildren(...tracks.map((t) => h('option', { value: t.name }, `${t.name} · ${t.instrument}`)));
    if (cb.selected() && tracks.some((t) => t.name === cb.selected())) partSel.value = cb.selected();
    thenBox.replaceChildren(...(then.value === 'assign' ? [partSel, h('div', { class: 'note' }, 'The part keeps its notes; its instrument in the score changes. Heard after a render.')]
      : then.value === 'add' ? [h('div', { class: 'ds-row' }, newName, newRole), h('div', { class: 'note' }, 'An empty part: write its notes in the Editor, then render.')] : []));
  }
  const saveBtn = h('button', { class: 'primary', disabled: true, onclick: () => doSave(false) }, 'Save to this project');
  const libBtn = h('button', { disabled: true, title: 'Save this instrument to your own library (~/.config/music-generator/presets/), read by every project. The score is not changed.', onclick: () => doSave(false, 'library') }, 'Save to my library');
  async function doSave(overwrite, to) {
    const nm = await ensureName(P && P.name, P, kind, [...cat.models, ...cat.hybrids].map((x) => x.name));
    if (!nm) return;
    if (nm !== P.name) { P.name = nm; drawMid(); }
    const body = { kind, preset: P, overwrite: overwrite || (!to && openedAs != null && openedAs === P.name), to };
    if (!to && then.value === 'assign') body.assign = partSel.value;
    if (!to && then.value === 'add') body.add_track = { name: newName.value.trim(), role: newRole.value };
    try {
      const r = await api.design.save(cb.pid(), body);
      cb.toast(`Saved ${r.instrument}: ${r.written.join(', ')}${r.note ? ` — ${r.note}` : ''}`);
      clean = JSON.stringify(P); fresh = false; if (!to) openedAs = P.name; cb.update();
      cat = null; await cb.onSaved(r, body); await ensure(); drawLeft();
      return true;
    } catch (e) {
      if (/exists in (this project|your library)/.test(e.message) && await cb.confirm('Replace the instrument?', `${e.message}. Replace it? The old file is backed up to .ui_backups/.`)) return doSave(true, to);
      cb.toast(e.message, true);
      return false;
    }
  }

  function drawRight() {
    if (!P) { right.replaceChildren(h('div', { class: 'sub' }, 'Nothing to hear yet.')); return; }
    kbWrap.replaceChildren(keyboard()); drawThen(); drawTakes();
    right.replaceChildren(h('div', { class: 'ds-h' }, 'Check'), stat,
      h('div', { class: 'ds-h' }, 'Hear it (the engine renders it)'), h('div', { class: 'ds-row' }, phrase, h('span', { class: 'lbl' }, 'from'), pitch),
      h('div', { class: 'ds-row' }, pvBtn('main', 'Hear the phrase through the engine', () => hear(notesFor(phrase.value, +pitch.value), phrase.selectedOptions[0].textContent, { key: 'main' }), 'primary'),
        h('button', { title: 'Stop everything: the phrase, a layer or voice heard alone, a take, and any render still on its way (Space)', onclick: stopAll }, '■ Stop all'),
        h('button', { title: 'Save the last take as a 24-bit WAV without the test rack, for another DAW, a sampler or a game', onclick: () => exportTake(false) }, '⇩ Export dry'),
        h('button', { title: 'Save the last take through the test rack (EQ, effects, room), as you hear it', onclick: () => exportTake(true) }, '⇩ Export with rack'), info),
      h('div', { class: 'ds-row' }, h('span', { class: 'lbl' }, 'heard'), roomSel, send, sendLbl, exprSel),
      kbWrap, h('div', { class: 'note' }, 'Keys A W S E D F T G Y H U J K play from the pitch above; Z / X shift an octave; Space plays the phrase or stops everything.'),
      view, readout, rack.el,
      h('div', { class: 'ds-h' }, 'Sample set'),
      h('div', { class: 'ds-row' }, setStep, setVel, h('label', {}, setWet, ' through the rack'),
        h('button', { title: 'Render one WAV per key across the instrument\'s range and save them in one zip, named by key, for a sampler', onclick: exportSet }, '⇩ Export samples')),
      h('div', { class: 'ds-h' }, 'Takes'), takesBox,
      h('div', { class: 'ds-h' }, 'Save'), then, thenBox, h('div', { class: 'ds-row' }, saveBtn, libBtn),
      h('div', { class: 'note' }, kind === 'hybrid' ? 'Written to presets/hybrids/<name>.json, played as hybrid:<name>.' : 'Written to presets/instruments/<name>.json, played as synth:<name>.'));
    drawStatus();
  }

  return {
    el, label: 'Instrument', noun: 'Instrument', hint: 'Design an instrument: a hybrid of layers or a physical model; hear it through the engine and play a part on it',
    title: () => (P ? P.name || 'new instrument' : ''),
    dirty: () => !!P && clean != null && JSON.stringify(P) !== clean,
    isNew: () => !!P && fresh,
    status: () => ({ problems: P ? status.problems.length + status.rules.length : 0 }),
    // what the co-pilot and the control API read and write (wiring/studiocmds.js): the design open now, as JSON
    design: { get: () => P, set(d) { if (isTestbed(d)) return toSetup(d); adopt(d); cache.clear(); drawMid(); drawRight(); changed(); }, problems: () => [...status.problems, ...status.rules] },
    // the test setup (testbed/1): the rack, placement and arrangement, for the co-pilot (studio.testbed.*)
    testbed: {
      get: () => tbJson(), set: (d) => tbSet(d), guide: async () => (await api.design.testbed.guide(cb.pid())).guide,
      list: () => tbList_(),
      edit: (name) => { if (!(tb.instruments || {})[name]) throw new Error(`no instrument "${name}" in this setup (${Object.keys(tb.instruments || {}).join(', ') || 'none'})`); openInst(name); return tbList_(); },
      play: async ({ part = null, group = null, instrument = null } = {}) => {
        if (part != null) return playSet([partIdx(part)], tb.parts[partIdx(part)].name || 'part');
        if (group != null) return playSet(tb.parts.map((pt, i) => (groupOf(pt) === group ? i : -1)).filter((i) => i >= 0), group);
        if (instrument != null) return playSet(tb.parts.map((pt, i) => (pt.instrument === `inst:${instrument}` ? i : -1)).filter((i) => i >= 0), instrument);
        return playArrangement();
      },
      solo: ({ part = null, group = null, on = true, clear = false } = {}) => {
        if (clear) solo = new Set();
        targets(part, group).forEach((i) => (on ? solo.add(i) : solo.delete(i))); drawInsts(); return tbList_();
      },
      mute: ({ part = null, group = null, on = true } = {}) => {
        targets(part, group).forEach((i) => { if (on) tb.parts[i].mute = true; else delete tb.parts[i].mute; }); drawInsts(); return tbList_();
      },
      group: ({ part, group }) => {
        const i = partIdx(part), g = String(group || '').toLowerCase();
        if (g && !/^[a-z0-9_]{1,48}$/.test(g)) throw new Error('a group is a name: lowercase letters, digits and _');
        if (g) tb.parts[i].group = g; else delete tb.parts[i].group; drawInsts(); return tbList_();
      },
      glue: ({ group, glue = 'light', send = null }) => {
        const g = String(group || ''), lib = (tbSchema && tbSchema.glue) || {};
        if (!(tb.parts || []).some((pt) => groupOf(pt) === g)) throw new Error(`no part in group "${g}"`);
        if (!lib[glue]) throw new Error(`glue is one of ${Object.keys(lib).join(', ')}`);
        if (send != null && !(+send >= 0 && +send <= 1)) throw new Error('send is 0..1');
        const gs = { ...(tb.groups || {}) };
        if (glue === 'none') delete gs[g]; else gs[g] = { glue, ...(send != null ? { send: +send } : {}) };
        tb.groups = gs; drawInsts(); return { groups: tb.groups, room: tb.room || 'hall' };
      },
      room: ({ room }) => {
        const rooms = (tbSchema && tbSchema.rooms) || [];
        if (!rooms.includes(room)) throw new Error(`room is one of ${rooms.join(', ')}`);
        tb.room = room; drawInsts(); return { groups: tb.groups || {}, room };
      },
      setInstrument: async ({ name, preset }) => {
        const r = await tbSet({ ...tbJson(), instruments: { ...(tb.instruments || {}), [name]: preset } });
        if (tbEditing === name) openInst(name);     // the one open here follows the new preset
        return r;
      },
      removeInstrument: ({ name }) => {
        const users = (tb.parts || []).filter((pt) => pt.instrument === `inst:${name}`).map((pt) => pt.name || pt.instrument);
        if (users.length) throw new Error(`"${name}" is played by ${users.join(', ')}: change or remove those parts first`);
        const { [name]: _gone, ...rest } = tb.instruments || {};
        if (tbEditing === name) tbEditing = null;
        return tbSet({ ...tbJson(), instruments: rest });
      },
      export: (what) => {
        const run = { mix: () => exportMix(true), dry: () => exportMix(false), stems: exportStems,
          midi: () => download(midiBytes(), `${tbName()}.mid`, 'audio/midi'), json: () => download(JSON.stringify(tbJson(), null, 2), `${tbName()}.json`, 'application/json') }[what];
        if (!run) throw new Error('export one of: mix, dry, stems, midi, json');
        return run();
      },
    },
    save: () => doSave(false),
    revert() { if (clean) { P = JSON.parse(clean); cache.clear(); drawMid(); drawRight(); recheck(true); resetHistory(); } },
    onKey,
    hide() { stopAll(); if (learn.macro != null) setLearn(null); },
    async show(arg) {
      try {
        await ensure(); loadRooms();
        if (arg && arg.from) {
          const isHy = cat.hybrids.some((x) => x.name === arg.from);
          const isMo = cat.models.some((x) => x.name === arg.from);
          if (isHy || isMo) {
            kind = isHy ? 'hybrid' : 'model'; drawLeft(); await begin(`from:${arg.from}`);
            if (arg.keep && P) { P.name = arg.from; openedAs = arg.from; fresh = false; drawMid(); clean = JSON.stringify(P); resetHistory(); }   // edit that preset itself: Save writes it back
            if (arg.goto) setTimeout(() => goTo(arg.goto), 0);
          }
        }
      } catch (e) { cb.toast(e.message, true); }
    },
    reset() { stopAll(); cat = null; P = null; clean = null; fresh = false; cache.clear(); takes.length = 0; refTake = null; undo = []; redo = []; if (!el.hidden) this.show(); },
  };
}
