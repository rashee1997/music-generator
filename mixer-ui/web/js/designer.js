// designer.js - the Instrument designer (a full-screen studio view, studio.js): build an instrument from what the engine already has, hear it, save it, play a part on it.
//   Hybrid: two to four layers of different kinds (a modelled voice, a General MIDI program, an SFZ library instrument) heard
//           as one stem (scripts/hybrid.py). Saved as presets/hybrids/<name>.json, played as hybrid:<name>.
//   Model:  an instrument/2 preset - voices, each an exciter into a chain of resonators (scripts/instrument_engine/).
//           Start from a shipped model or a world instrument's blueprint. Saved as presets/instruments/<name>.json (synth:<name>).
// Every number the form shows comes from the preset; the fields a model may declare come from the engine's schema
// (designer.catalog), so nothing here is a second list. The engine checks each change and renders each audition.
import { api } from './api.js';
import { h } from './strip.js';
import { pitchName } from './beats.js';
import { stats as audStats, drawAudition } from './analysis.js';

const HY_NUMS = [['gain_db', 'dB'], ['transpose', 'st'], ['delay_ms', 'ms'], ['hpf_hz', 'HPF Hz'], ['lpf_hz', 'LPF Hz'], ['velocity_scale', 'vel ×']];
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

export function createDesigner(el, cb) {
  let clean = null, fresh = false, cat = null, kind = 'hybrid', P = null, note = '', status = { problems: [], rules: [] }, timer = null, playing = null, busy = false;
  const cache = new Map();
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
    const grp = (label, items) => items.length && sel.append(h('optgroup', { label }, ...items.map(([v, t, title]) => h('option', { value: v, title: title || '' }, t))));
    if (kind === 'hybrid') {
      grp('New', [['blank:', 'Blank hybrid (a model + a GM layer)']]);
      for (const o of ['project', 'shipped']) grp(o === 'project' ? "This project's hybrids" : 'Shipped hybrids', cat.hybrids.filter((x) => x.origin === o).map((x) => [`from:${x.name}`, x.name, `${x.character}\n${x.layers.join(' + ')}`]));
    } else {
      for (const o of ['project', 'shipped']) grp(o === 'project' ? "This project's models" : 'Shipped models', cat.models.filter((x) => x.origin === o).map((x) => [`from:${x.name}`, x.name, x.summary]));
      grp(`World instruments (${cat.world.filter((w) => w.usable).length} modelled, others approximated)`, cat.world.map((w) => [`world:${w.id}`, `${w.usable ? '' : '≈ '}${w.name}`, `${w.region} · ${w.feasibility}`]));
    }
    sel.selectedIndex = 0;
    const desc = h('div', { class: 'note' }, kind === 'hybrid'
      ? 'One written part played through 2–4 layers of different kinds — a physical model, a General MIDI program, a sampled library — summed into one stem. The way to build an instrument that does not exist.'
      : 'A physical model: each voice is an exciter (strike, bow, breath, reed) into resonators (string, bar, tube, membrane, formants). Start from a model or from the world-instrument database’s blueprint.');
    left.replaceChildren(h('div', { class: 'ds-h' }, 'New instrument'), seg, h('div', { class: 'lbl' }, 'Start from'), sel,
      h('button', { class: 'primary', onclick: () => begin(sel.value) }, 'Start designing'), desc);
    sel.addEventListener('dblclick', () => begin(sel.value));
  }

  async function begin(v) {
    if (!v) return;
    if (P && !(await cb.guard('Start another instrument anyway?'))) return;
    const [how, what] = v.split(/:(.*)/s);
    const body = { kind, ...(how === 'blank' ? { blank: true } : how === 'world' ? { world: what } : { from: what }) };
    try {
      const r = await api.design.start(cb.pid(), body);
      P = r.preset; note = r.note || '';
      const taken = new Set([...cat.models, ...cat.hybrids].map((x) => x.name));   // a design is saved under a name of its own
      let base = (how === 'world' ? what : P.name || 'instrument').toLowerCase().replace(/[^a-z0-9_]/g, '_').slice(0, 36), nm = base, i = 2;
      while (taken.has(nm)) nm = `${base}_${i++}`;
      P.name = nm;
      cache.clear(); drawMid(); drawRight(); recheck(true);
      clean = JSON.stringify(P); fresh = true; cb.update();      // after the first draw: the form fills its defaults
    } catch (e) { cb.toast(e.message, true); }
  }

  // ---------------------------------------------------------------- form helpers
  function changed() { cache.clear(); recheck(); cb.update(); }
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
  const small = (txt, title, fn) => h('button', { class: 'ds-x', title, onclick: fn }, txt);

  // ---------------------------------------------------------------- the design
  function drawMid() {
    if (!P) {
      mid.replaceChildren(h('div', { class: 'ds-empty' }, h('b', {}, 'Design an instrument'),
        h('p', {}, 'Choose a starting point on the left. Change its layers or its physics, hear it through the engine, then save it to this project and play a part on it.'),
        h('p', { class: 'sub' }, 'A design is a preset: hybrids go to presets/hybrids/, models to presets/instruments/. Nothing is written until you save.')));
      return;
    }
    const top = h('div', { class: 'ds-grid' },
      field('Name', P, 'name', { ph: 'lowercase_name', title: 'The preset name: the part plays it as ' + (kind === 'hybrid' ? 'hybrid:<name>' : 'synth:<name>') }),
      field('Range low', P.range || (P.range = [36, 84]), 0, { small: true, title: 'Lowest MIDI note' }),
      field('Range high', P.range, 1, { small: true, title: 'Highest MIDI note' }),
      field('Sustains', P, 'sustain', { type: 'bool', title: 'A held note keeps sounding (bowed, blown) rather than decaying (struck, plucked)' }),
      kind === 'hybrid' ? field('Invented', P, 'invention', { type: 'bool', title: 'This instrument does not exist (AGENTS.md: an invented instrument is declared)' })
        : inventedBox(),
      field('Character', P, 'character', { type: 'area', wide: true, ph: 'One sentence: what it is and how it sounds (the project gate requires it)' }));
    const parts = kind === 'hybrid' ? hybridForm() : modelForm();
    mid.replaceChildren(h('div', { class: 'ds-note' }, note), top, ...parts,
      card('Sources', field('', P, 'sources', { type: 'area', lines: true, wide: true, rows: 3, ph: 'One per line: the paper, book, knowledge-base id or measurement each layer’s physics rests on' })),
      card('Notes', field('', P, 'notes', { type: 'area', wide: true, rows: 3, ph: 'Why these choices; for an invented instrument, that its numbers are starting values' })),
      rawJson());
  }

  function inventedBox() {
    const has = () => /INVENTED/i.test(P.summary || '');
    const b = h('input', { type: 'checkbox', checked: has() });
    b.addEventListener('change', () => {
      if (b.checked) {
        if (!has()) P.summary = `INVENTED: ${P.summary || ''}`;
        if (!/INVENTED/i.test(P.notes || '')) P.notes = `INVENTED: an instrument that does not exist; its numbers are starting values. ${P.notes || ''}`.trim();
      } else { P.summary = (P.summary || '').replace(/^INVENTED:\s*/i, ''); P.notes = (P.notes || '').replace(/^INVENTED:[^.]*\.[^.]*\.\s*/i, ''); }
      drawMid(); changed();
    });
    return h('label', { class: 'ds-f', title: 'This instrument does not exist: marked INVENTED in its summary and notes (AGENTS.md)' }, h('span', {}, 'Invented'), b);
  }

  function hybridForm() {
    const L = P.layers || (P.layers = []);
    const cards = L.map((ly, i) => {
      const src = h('select', {}, ...cat.schema.hybrid_sources.map((s) => h('option', { value: s }, { model: 'Model', sf2: 'GM (SoundFont)', sfz: 'SFZ library' }[s] || s)));
      src.value = ly.source;
      src.addEventListener('change', () => {
        ly.source = src.value;
        if (ly.source === 'model') { ly.instrument = cat.models[0] && cat.models[0].name; delete ly.library; }
        if (ly.source === 'sf2') { ly.instrument = 'cello'; delete ly.library; }
        if (ly.source === 'sfz') { ly.library = Object.keys(cat.sfz)[0]; ly.instrument = (cat.sfz[ly.library] || [])[0]; }
        drawMid(); changed();
      });
      let inst;
      if (ly.source === 'model') inst = field('Model', ly, 'instrument', { options: cat.models.map((m) => m.name) });
      else if (ly.source === 'sf2') inst = field('GM program', ly, 'instrument', { options: cat.gm });
      else {
        const libs = Object.keys(cat.sfz);
        inst = h('div', { class: 'ds-row' }, field('Library', ly, 'library', { options: libs, after: () => { ly.instrument = (cat.sfz[ly.library] || [])[0]; drawMid(); } }),
          field('Instrument', ly, 'instrument', { options: cat.sfz[ly.library] || [] }));
      }
      return card([field('', ly, 'name', { title: 'Layer name' }), src,
        h('span', { class: 'grow' }), small('×', 'Remove this layer', () => { L.splice(i, 1); drawMid(); changed(); })],
      h('div', { class: 'ds-grid' }, inst, ...HY_NUMS.map(([k, lab]) => field(lab, ly, k, { small: true, ph: '—', title: `${k} ${(cat.schema.hybrid_ranges[k] || []).join(' … ')}` })),
        field('Notes it plays', ly, 'pitch_range', { small: true, ph: 'all', title: 'low, high MIDI notes this layer plays (empty = all)' }),
        field('Why this layer', ly, 'why', { type: 'text', wide: true, ph: 'What this layer contributes (the attack, the body, the air…)' })));
    });
    const add = L.length < cat.schema.hybrid_max_layers
      ? h('button', { onclick: () => { L.push({ name: `layer${L.length + 1}`, source: 'sf2', instrument: 'strings', gain_db: -6, why: '' }); drawMid(); changed(); } }, '+ Add a layer') : null;
    return [h('div', { class: 'ds-h' }, `Layers (${L.length}/${cat.schema.hybrid_max_layers}) — at least two of different kinds`), ...cards, add];
  }

  function paramGrid(obj, keys, skip = []) {
    return h('div', { class: 'ds-grid' }, ...keys.filter((k) => !skip.includes(k)).map((k) =>
      k === 'law' ? field('law', obj, k, { options: ['', ...cat.schema.laws] }) : field(k, obj, k, { small: true, ph: '—' })));
  }

  function modelForm() {
    const S = cat.schema, V = P.voices || (P.voices = []);
    const vel = P.velocity || (P.velocity = {});
    const cards = V.map((v, i) => {
      const ex = v.excite || (v.excite = { kind: 'impact' });
      const exKind = h('select', {}, ...S.exciters.map((k) => h('option', { value: k }, k))); exKind.value = ex.kind;
      exKind.addEventListener('change', () => {
        const keep = new Set(S.excite_params[exKind.value] || []);
        for (const k of Object.keys(ex)) if (k !== 'kind' && !keep.has(k)) delete ex[k];
        ex.kind = exKind.value; drawMid(); changed();
      });
      const R = v.resonators || (v.resonators = v.resonator ? [v.resonator] : []); delete v.resonator;
      const rcards = R.map((r, j) => {
        const rk = h('select', {}, ...S.resonators.map((k) => h('option', { value: k }, k))); rk.value = r.kind;
        rk.addEventListener('change', () => {
          const keep = new Set(S.resonator_params[rk.value] || []);
          for (const k of Object.keys(r)) if (k !== 'kind' && !keep.has(k)) delete r[k];
          r.kind = rk.value; drawMid(); changed();
        });
        return h('div', { class: 'ds-sub' }, h('div', { class: 'ds-ct' }, h('span', { class: 'lbl' }, `resonator ${j + 1}`), rk, h('span', { class: 'grow' }),
          j > 0 ? small('↑', 'Earlier in the chain', () => { [R[j - 1], R[j]] = [R[j], R[j - 1]]; drawMid(); changed(); }) : null,
          small('×', 'Remove', () => { R.splice(j, 1); drawMid(); changed(); })),
        paramGrid(r, S.resonator_params[r.kind] || []));
      });
      const ev = v.events || (v.events = { kind: S.events[0] });
      const vib = v.vibrato;
      return card([field('', v, 'name', { title: 'Voice name' }), field('dB', v, 'gain_db', { small: true, ph: '0' }), h('span', { class: 'grow' }),
        small('⧉', 'Duplicate this voice', () => { if (V.length < S.max_voices) { V.splice(i + 1, 0, JSON.parse(JSON.stringify(v))); V[i + 1].name += '_2'; drawMid(); changed(); } }),
        small('×', 'Remove this voice', () => { V.splice(i, 1); drawMid(); changed(); })],
      h('div', { class: 'ds-sub' }, h('div', { class: 'ds-ct' }, h('span', { class: 'lbl' }, 'exciter'), exKind), paramGrid(ex, S.excite_params[ex.kind] || [])),
      ...rcards,
      h('div', { class: 'ds-row' }, h('button', { onclick: () => { R.push({ kind: 'modal', f1: 'note', law: 'string', n: 8, t60: 1.0 }); drawMid(); changed(); } }, '+ resonator'),
        field('events', ev, 'kind', { options: S.events }),
        h('label', { class: 'ds-f' }, h('span', {}, 'vibrato'), (() => { const c = h('input', { type: 'checkbox', checked: !!vib }); c.onchange = () => { if (c.checked) v.vibrato = { hz: 5.5, cents: 8, delay_s: 0.3, ease_s: 0.2 }; else delete v.vibrato; drawMid(); changed(); }; return c; })())),
      vib ? h('div', { class: 'ds-sub' }, h('div', { class: 'ds-ct' }, h('span', { class: 'lbl' }, 'vibrato')), paramGrid(vib, S.vibrato)) : null,
      h('div', { class: 'ds-sub' }, h('div', { class: 'ds-ct' }, h('span', { class: 'lbl' }, 'velocity (this voice)')), paramGrid(v.velocity || (v.velocity = {}), S.velocity)));
    });
    return [card('Velocity (the whole instrument)', paramGrid(vel, S.velocity)),
      card('Summary', field('', P, 'summary', { type: 'area', wide: true, ph: 'What the model is, in one line' }), field('Family', P, 'family', { type: 'text' })),
      h('div', { class: 'ds-h' }, `Voices (${V.length}/${S.max_voices}) — each an exciter into a chain of resonators`), ...cards,
      V.length < S.max_voices ? h('button', { onclick: () => { V.push({ name: `voice${V.length + 1}`, excite: { kind: 'impact', tau: 0.002 }, resonators: [{ kind: 'modal', f1: 'note', law: 'string', n: 8, t60: 1.0 }], events: { kind: 'single' } }); drawMid(); changed(); } }, '+ Add a voice') : null];
  }

  function rawJson() {
    const ta = h('textarea', { rows: 14, class: 'mono' }, JSON.stringify(P, null, 2));
    ta.addEventListener('keydown', (e) => e.stopPropagation());
    return h('details', { class: 'ds-card' }, h('summary', {}, 'The preset as JSON (every key the engine reads)'), ta,
      h('button', { onclick: () => { try { P = JSON.parse(ta.value); drawMid(); changed(); } catch (e) { cb.toast(`Not JSON: ${e.message}`, true); } } }, 'Apply the JSON'));
  }

  // ---------------------------------------------------------------- check, hear, save
  function recheck(now) {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      if (!P) return;
      try { status = await api.design.check(cb.pid(), { kind, preset: P }); } catch (e) { status = { problems: [e.message], rules: [] }; }
      drawStatus();
    }, now ? 0 : 400);
  }
  const stat = h('div', { class: 'ds-status' });
  function drawStatus() {
    const n = status.problems.length + status.rules.length;
    stat.replaceChildren(n ? h('div', { class: 'ds-bad' }, `${n} to fix before saving`) : h('div', { class: 'ds-ok' }, '✓ The engine accepts this design'),
      ...status.problems.map((p) => h('div', { class: 'ds-p' }, p)), ...status.rules.map((p) => h('div', { class: 'ds-r' }, p)));
    saveBtn.disabled = !!n || !P;
    cb.update();
  }

  const phrase = h('select', {}, ...[['arp', 'Arpeggio from the pitch'], ['one', 'One long note'], ['short', 'Short repeated notes, soft → loud'],
    ['sweep', 'Across the range'], ['chord', 'Held chord'], ['part', 'The selected part, from the playhead']].map(([v, t]) => h('option', { value: v }, t)));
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
  const sendLbl = h('span', { class: 'sub' }, '0.25');
  send.addEventListener('input', () => { sendLbl.textContent = (+send.value).toFixed(2); });
  const view = h('canvas', { class: 'ds-aud', title: 'The last audition: waveform, and its spectrogram (log frequency, 40 Hz-20 kHz)' });
  const readout = h('div', { class: 'ds-read' });
  let lastBuf = null;
  function showAudition(buf) {
    lastBuf = buf;
    drawAudition(view, buf, '#8f9bff');
    const a = audStats(buf), f = (v, d = 1) => (v == null ? '—' : v.toFixed(d));
    readout.replaceChildren(
      h('span', { title: 'Sample peak of the render' }, `peak ${f(a.peakDb)} dB`),
      h('span', { title: 'Mean level over the whole render' }, `rms ${f(a.rmsDb)} dB`),
      h('span', { title: 'First onset, 10 % to 90 % of its peak' }, `attack ${f(a.attackMs, 0)} ms`),
      h('span', { title: 'Spectral centre of mass: higher is brighter' }, `bright ${a.centroidHz >= 1000 ? `${f(a.centroidHz / 1000, 2)} kHz` : `${f(a.centroidHz, 0)} Hz`}`),
      h('span', { title: 'From the loudest point to 40 dB below it' }, a.decayS == null ? 'rings past the end' : `decay ${f(a.decayS, 2)} s`));
  }
  new ResizeObserver(() => { if (lastBuf && view.isConnected) drawAudition(view, lastBuf, '#8f9bff'); }).observe(view);
  const pitch = h('input', { type: 'number', value: 60, min: 0, max: 127, class: 'ds-num' });
  pitch.addEventListener('keydown', (e) => e.stopPropagation());
  const info = h('span', { class: 'sub' });
  function notesFor(kindOf, p) {
    const r = P.range || [36, 84];
    if (kindOf === 'part') return cb.partNotes ? cb.partNotes() : null;
    if (kindOf === 'one') return [[0, 3, p, 0.75]];
    if (kindOf === 'short') return [0, 1, 2, 3, 4, 5, 6, 7].map((i) => [i * 0.5, 0.4, p, 0.25 + i * 0.1]);
    if (kindOf === 'sweep') return [0, 1, 2, 3, 4].map((i) => [i, 0.9, Math.round(r[0] + (r[1] - r[0]) * i / 4), 0.7]);
    if (kindOf === 'chord') return [0, 4, 7, 12].map((d) => [0, 3, p + d, 0.6]);
    return [0, 4, 7, 12].map((d, i) => [i * 0.5, 0.5, p + d, 0.7]).concat([[2, 2, p, 0.8]]);
  }
  async function hear(notes, label) {
    if (!P || busy) return;
    let bpm;
    if (notes && !Array.isArray(notes)) { bpm = notes.bpm; notes = notes.notes; }
    if (!notes || !notes.length) { cb.toast('Select a part that plays notes after the playhead', true); return; }
    await loadRooms();
    const room = roomSel.value || null, sendV = +send.value;
    const key = JSON.stringify([P, notes, bpm, room, room ? sendV : 0]);
    busy = true; info.textContent = 'rendering through the engine…';
    try {
      let buf = cache.get(key);
      const t0 = performance.now();
      if (!buf) {
        const wav = await api.design.audition(cb.pid(), { kind, preset: P, notes, bpm, room, send: sendV });
        buf = await cb.ctx().decodeAudioData(wav); cache.set(key, buf);
      }
      if (playing) try { playing.stop(); } catch { /* ended */ }
      const ctx = cb.ctx(); if (ctx.state === 'suspended') await ctx.resume();
      const s = ctx.createBufferSource(); s.buffer = buf; s.connect(ctx.destination); s.start(); playing = s;
      showAudition(buf);
      info.textContent = `${label}${room ? ` · in ${roomSel.selectedOptions[0].textContent}` : ' · dry'} · ${buf.duration.toFixed(1)} s${performance.now() - t0 > 50 ? ` · rendered in ${((performance.now() - t0) / 1000).toFixed(1)} s` : ''}`;
    } catch (e) { info.textContent = ''; cb.toast(e.message, true); }
    busy = false;
  }
  function keyboard() {
    const kb = h('div', { class: 'ds-kb', title: 'Click a key: one note through the engine' });
    const base = Math.max(0, Math.min(103, +pitch.value - 12));
    for (let p = base; p < base + 25; p++) {
      const black = [1, 3, 6, 8, 10].includes(p % 12), r = P && P.range;
      const out = r && (p < r[0] || p > r[1]);
      kb.append(h('div', { class: `k${black ? ' b' : ''}${out ? ' out' : ''}`, title: `${pitchName(p)} (${p})${out ? ' · outside the range' : ''}`,
        onclick: () => hear([[0, 1.5, p, 0.75]], pitchName(p)) }, p % 12 === 0 ? pitchName(p) : ''));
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
  async function doSave(overwrite) {
    const body = { kind, preset: P, overwrite };
    if (then.value === 'assign') body.assign = partSel.value;
    if (then.value === 'add') body.add_track = { name: newName.value.trim(), role: newRole.value };
    try {
      const r = await api.design.save(cb.pid(), body);
      cb.toast(`Saved ${r.instrument}: ${r.written.join(', ')}${r.note ? ` — ${r.note}` : ''}`);
      clean = JSON.stringify(P); fresh = false; cb.update();
      cat = null; await cb.onSaved(r, body); await ensure();
      return true;
    } catch (e) {
      if (/exists in this project/.test(e.message) && await cb.confirm('Replace the instrument?', `${e.message}. Replace it? The old file is backed up to .ui_backups/.`)) return doSave(true);
      cb.toast(e.message, true);
      return false;
    }
  }

  function drawRight() {
    if (!P) { right.replaceChildren(h('div', { class: 'sub' }, 'Nothing to hear yet.')); return; }
    kbWrap.replaceChildren(keyboard()); drawThen();
    right.replaceChildren(h('div', { class: 'ds-h' }, 'Check'), stat,
      h('div', { class: 'ds-h' }, 'Hear it (the engine renders it)'), h('div', { class: 'ds-row' }, phrase, h('span', { class: 'lbl' }, 'from'), pitch),
      h('div', { class: 'ds-row' }, h('button', { class: 'primary', onclick: () => hear(notesFor(phrase.value, +pitch.value), phrase.selectedOptions[0].textContent) }, '▶ Hear'),
        h('button', { onclick: () => { if (playing) try { playing.stop(); } catch { /* */ } } }, '■'), info),
      h('div', { class: 'ds-row' }, h('span', { class: 'lbl' }, 'heard'), roomSel, send, sendLbl),
      kbWrap, view, readout,
      h('div', { class: 'ds-h' }, 'Save'), then, thenBox, saveBtn,
      h('div', { class: 'note' }, kind === 'hybrid' ? 'Written to presets/hybrids/<name>.json, played as hybrid:<name>.' : 'Written to presets/instruments/<name>.json, played as synth:<name>.'));
    drawStatus();
  }

  return {
    el, label: 'Instrument', noun: 'Instrument', hint: 'Design an instrument: a hybrid of layers or a physical model; hear it through the engine and play a part on it',
    title: () => (P ? P.name || 'new instrument' : ''),
    dirty: () => !!P && clean != null && JSON.stringify(P) !== clean,
    isNew: () => !!P && fresh,
    status: () => ({ problems: P ? status.problems.length + status.rules.length : 0 }),
    save: () => doSave(false),
    revert() { if (clean) { P = JSON.parse(clean); cache.clear(); drawMid(); drawRight(); recheck(true); } },
    hide() { if (playing) try { playing.stop(); } catch { /* */ } },
    async show() { try { await ensure(); loadRooms(); } catch (e) { cb.toast(e.message, true); } },
    reset() { cat = null; P = null; clean = null; fresh = false; cache.clear(); if (!el.hidden) this.show(); },
  };
}
