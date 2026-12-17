// sfxdesigner.js - the SFX view of the studio: one-hit effects designed and heard through the engine.
//   left    the sfx presets (● the project's own, ○ shipped; the parts that play each) and New: a scene, a model, a
//           spec or a generator
//   middle  the hit: its name, how it is made (WAV files brought in from a library or a recording, a physical scene of
//           objects and interactions, a sound model's voices, a spec of layers, or a built-in generator), its length and
//           level, then the whole preset as a form. A recorded effect keeps its files in the project at
//           sounds/sfx/<effect>/ (uploaded with their source and licence, which the engine requires) and plays them as
//           takes, round robin, hit by hit.
//   right   takes (the score plays hit i with seed + i, so four takes are four hits in a row), Live, the waveform and
//           the spectrum of the take, the hit check (sfx.acceptable: length, silence, crest, clicks), the engine's
//           check of the preset, and Place at the playhead (a new effects part, its own stem and a component per hit)
// Saving writes presets/sfx/<name>.json through presetlib (a shipped preset is never written).
import { api } from './api.js';
import { h } from './strip.js';
import { jsonBox } from './jsonbox.js';
import { fixRow } from './fixkit.js';
import { choose, startPreview, toast } from './ui.js';
import { downloadWav } from './wavfile.js';
import { treeForm } from './treeform.js';
import { eventsEditor, motionEditor } from './mechform.js';
import { createTimeline, laneColor } from './tlkit.js';
import { ensureName, isGeneric, suggestName } from './naming.js';

const WAYS = [['layers', 'Layered', 'several sources on one timeline (a sub, a body, a crack, a tail), each placed, pitched, filtered, faded, drawn and varied on its own'],
  ['recorded', 'Recorded', 'WAV files from a sound library or your own recording: each file is a take'],
  ['trailer', 'Trailer Kit', '4-layer (sub, body, transient, tail) braams, risers, whooshes and hits from CC0/CC-BY recordings'],
  ['scene', 'Scene', 'objects of real materials and what happens to them (phys_core)'],
  ['model', 'Model', 'excitations into resonators, voice by voice (sound_model)'],
  ['spec', 'Spec', 'layers of noise, glides, tones and clicks'],
  ['generator', 'Generator', 'one of the built-in recipes']];
const LEVEL = [['seconds', 'Length s', 0.05, 20, 0.05], ['gain_db', 'Gain dB', -40, 12, 0.5], ['hp', 'High-pass Hz', 0, 2000, 10],
  ['lp', 'Low-pass Hz', 0, 20000, 100], ['fade_out_s', 'Fade out s', 0, 5, 0.01], ['pan', 'Pan', -1, 1, 0.05]];

export function createSfxDesigner(cb) {
  const el = h('div', { class: 'rd pz sx' });
  const left = h('div', { class: 'rd-left' }), mid = h('div', { class: 'rd-mid' }), right = h('div', { class: 'rd-right' });
  el.append(left, mid, right);
  let cat = null, pid = null, cur = null, P = null, saved = null, name = '', fresh = false, problems = [];
  let live = true, take = 1, buf = null, meta = null, busy = false, err = '', playing = null, abort = null, tLive = null, tCheck = null, seq = 0, lastWav = null;

  const view = {
    el, label: 'SFX', noun: 'Effect', hint: 'One-hit effects: a physical scene, a model, a spec or a recipe, heard as the score plays it',
    title: () => (P ? name || 'new effect' : ''),
    dirty: () => P != null && !fresh && (JSON.stringify(P) !== saved || name !== cur),
    isNew: () => fresh,
    status: () => ({ problems: problems.length }),
    // what the co-pilot and the control API read and write (wiring/studiocmds.js): the design open now, as JSON
    design: { get: () => P, set(d) { P = d; changed(true); }, problems: () => problems },
    async show(arg) {
      await ensure();
      if (arg && arg.from && arg.from !== cur) await pick(arg.from);
      else if (arg && arg.way) await startNew(arg.way);
      draw();
    },
    hide() { stop(); },
    revert() { if (saved != null) { P = JSON.parse(saved); name = cur || name; fresh = !cur; changed(true); } },
    reset() { cat = null; pid = null; cur = null; P = null; saved = null; problems = []; buf = null; meta = null; },
    save,
    onKey(e) { if (e.code === 'Space') { e.preventDefault(); playing ? stop() : play(); } },
  };

  async function ensure() {
    if (cat && pid === cb.pid()) return;
    pid = cb.pid(); cat = await api.sfx.catalog(pid);
  }
  const wayOf = (p) => ['layers', 'recorded', 'trailer', 'scene', 'model', 'spec', 'generator'].find((k) => p && p[k] != null) || null;
  const recFiles = () => (P && P.recorded && Array.isArray(P.recorded.files) ? P.recorded.files : null);
  const audible = () => !recFiles() || recFiles().length > 0;      // a recorded effect with no file yet has nothing to play
  const nTakes = () => (recFiles() ? Math.min(12, Math.max(1, recFiles().length)) : 4);

  async function leave() {
    if (!view.dirty()) return true;
    const r = await choose('Unsaved changes', h('p', {}, `Effect "${name}" has changes that are not saved.`), [
      { label: 'Stay', value: 'stay' }, { label: 'Discard changes', value: 'discard', danger: true }, { label: 'Save', value: 'save', primary: true }]);
    if (r === 'save') return save();
    return r === 'discard';
  }
  async function pick(n) {
    if (!(await leave())) return;
    stop(); buf = null; meta = null; err = '';
    try {
      const r = await api.presets.open(pid, 'sfx', n);
      P = r.preset; saved = JSON.stringify(P); cur = n; name = n; fresh = false; problems = r.problems || [];
    } catch (e) { toast(e.message, true); return; }
    draw(); cb.update();
    if (live) hear();
  }
  async function startNew(way) {
    if (!(await leave())) return;
    stop(); buf = null; meta = null; err = '';
    P = JSON.parse(JSON.stringify(cat.starters[way])); saved = JSON.stringify(P); cur = null; fresh = true; problems = [];
    name = suggestName(P, 'sfx', cat.items.map((x) => x.name)); draw(); cb.update(); if (live) hear();
  }

  async function save(opts = {}) {
    if (!P) return false;
    const nm = await ensureName(name, P, 'sfx', cat.items.map((x) => x.name).filter((x) => x !== cur));
    if (!nm) return false;
    if (nm !== name) { name = nm; drawMid(); }
    try {
      const r = await api.presets.save(pid, { kind: 'sfx', name, preset: P, from: cur || name, ...opts });
      problems = r.problems || []; toast(`Saved ${r.file}${r.backup ? ` (old file in ${r.backup})` : ''}`);
      cat = await api.sfx.catalog(pid);
      cur = name; fresh = false; saved = JSON.stringify(P); draw(); cb.update();
      if (cb.onSaved) cb.onSaved(name);
      return true;
    } catch (e) {
      if (e.data && e.data.exists && opts.to === 'library' && await choose('Replace the preset?', h('p', {}, `${e.message} The old file is backed up.`),
        [{ label: 'Cancel', value: false }, { label: 'Replace', value: true, primary: true }])) return save({ ...opts, overwrite: true });
      toast(e.message, true); return false;
    }
  }

  function changed(redraw) {
    if (fresh) fresh = false;                     // a starter that is edited is a design with changes
    cb.update(); drawLeft();
    if (redraw) drawMid();
    clearTimeout(tCheck); tCheck = setTimeout(recheck, 350);
    if (live) { clearTimeout(tLive); tLive = setTimeout(hear, 600); }
  }
  async function recheck() {
    if (!P) return;
    const my = ++seq;
    try { const r = await api.presets.check(pid, { kind: 'sfx', name: name || 'x', preset: P }); if (my === seq) { problems = r.problems; drawRight(); cb.update(); } } catch { /* said on save */ }
  }

  // ---------------------------------------------------------------------------------------------- sound
  async function hear() {
    if (!P) return;
    if (!audible()) { buf = null; meta = null; err = ''; drawRight(); return; }
    if (take > nTakes()) take = 1;
    if (abort) abort.abort();
    abort = new AbortController();
    busy = true; err = ''; drawRight();
    try {
      const wav = await api.sfx.render(pid, { preset: heardPreset(), name, seed: take }, abort.signal);
      meta = wav.meta; lastWav = wav.slice(0); buf = await cb.ctx().decodeAudioData(wav);
      busy = false; drawRight(); play();
    } catch (e) { if (e.name !== 'AbortError') { busy = false; err = e.message; drawRight(); } }
  }
  function play() {
    if (!buf) { hear(); return; }
    stop(); cb.stopMain();
    const ctx = cb.ctx(), s = ctx.createBufferSource();
    s.buffer = buf; s.connect(ctx.monitor || ctx.destination);
    s.onended = () => { if (playing === s) { playing = null; drawPlay(); } };
    startPreview(s);
    playing = s; drawPlay();
    const t0 = ctx.currentTime;
    const tick = () => { if (playing !== s) { if (layerTl) layerTl.setPlayhead(null); return; } if (layerTl) layerTl.setPlayhead(ctx.currentTime - t0); requestAnimationFrame(tick); };
    requestAnimationFrame(tick);
  }
  function stop() { if (playing) { try { playing.stop(); } catch { /* */ } playing = null; } drawPlay(); }

  // ---------------------------------------------------------------------------------------------- drawing
  function draw() { drawLeft(); drawMid(); drawRight(); }

  function drawLeft() {
    if (!cat) { left.replaceChildren(); return; }
    const news = h('div', { class: 'sx-new' }, h('span', { class: 'pz-gl' }, 'New'),
      ...WAYS.map(([w, l, t]) => h('button', { class: 'pz-k', title: t, onclick: () => startNew(w) }, l)));
    const rows = cat.items.map((it) => {
      const on = cur === it.name, parts = cat.used[it.name] || [];
      return h('button', { class: `rd-item${on ? ' on' : ''}`, title: it.summary || '', onclick: () => pick(it.name) },
        h('b', {}, h('span', { class: `pz-o ${it.origin}` }, it.origin === 'project' ? '●' : '○'), ' ', it.name,
          it.missing ? h('span', { class: 'sx-miss', title: it.missing }, ' ⚠ files') : '',
          on && view.dirty() ? h('span', { class: 'rd-star' }, ' ●') : '', h('span', { class: 'sub' }, `  ${it.way || ''}`)),
        parts.length ? h('span', { class: 'sub' }, `played by ${parts.join(', ')}`) : it.summary ? h('span', { class: 'sub' }, it.summary) : '');
    });
    left.replaceChildren(news, h('div', { class: 'pz-list' }, ...rows));
    const on = left.querySelector('.rd-item.on'); if (on) on.scrollIntoView({ block: 'nearest' });
  }

  const opts = (xs, v) => xs.map((x) => h('option', { value: x, selected: x === v || undefined }, x));
  function sel(xs, v, on, title) {
    const s = h('select', { title: title || '' }, ...opts(xs.includes(v) || v == null ? xs : [v, ...xs], v));
    s.addEventListener('change', () => on(s.value));
    return s;
  }
  function num(v, lo, hi, step, on, title) {
    const i = h('input', { type: 'number', value: v ?? '', min: lo, max: hi, step, title: title || '', class: 'sx-num' });
    i.addEventListener('keydown', (e) => e.stopPropagation());
    i.addEventListener('change', () => on(i.value === '' ? null : Number(i.value)));
    return i;
  }

  function drawMid() {
    if (!P) {
      mid.replaceChildren(h('div', { class: 'note' }, 'Choose an effect on the left, or start a new one: a scene of real materials, a model, a spec of layers, or a built-in recipe.'));
      return;
    }
    const nm = h('input', { class: 'pz-name', value: name, spellcheck: 'false', title: 'Save under this name (a new name makes a new preset)' });
    nm.addEventListener('input', () => { name = nm.value.trim(); changed(false); });
    nm.addEventListener('keydown', (e) => e.stopPropagation());
    const way = wayOf(P);
    const head = h('div', { class: 'pz-head' }, h('span', { class: 'pz-kind' }, 'sfx'), nm,
      h('span', { class: 'sx-way' }, ...WAYS.map(([w, l, t]) => h('span', { class: `sx-w${w === way ? ' on' : ''}`, title: t }, l))),
      h('button', { class: 'ds-x', title: 'Save this effect to your own library (~/.config/music-generator/presets/sfx/), read by every project', onclick: () => save({ to: 'library' }) }, 'Save to my library'));
    const level = h('div', { class: 'sx-level' }, ...LEVEL.map(([k, l, lo, hi, st]) => h('label', {}, l, ' ',
      num(P[k], lo, hi, st, (v) => { if (v == null) delete P[k]; else P[k] = v; changed(false); }))));
    mid.replaceChildren(rawJson(), head, level, wayEditor(way), spaceEditor(),
      h('details', { class: 'sx-all' }, h('summary', {}, 'The whole preset'), treeForm(P, { onChange: () => changed(false), openDepth: 1 })));
  }

  // paste a whole preset: the engine's own check (presets.py validate) runs on it, and a save is refused while it finds a problem
  function rawJson() {
    return h('details', { class: 'sx-all' }, h('summary', {}, 'The preset as JSON (whole, or one layer or part)'),
      jsonBox({ get: () => P, set: (d) => { if (typeof d.name === 'string' && !name) name = d.name; P = d; changed(true); }, toast, example: () => api.design.example(cb.pid(), 'sfx'), kind: 'sfx', pid: cb.pid }));
  }


  // the effect's own space (texture.space), baked into the hit inside its length; `reverb` stays the mix's send
  const SPACE = [['mix', 'mix', 0, 1, 0.01], ['rt60_s', 'decay s', 0.1, 60, 0.1], ['hf_ratio', 'top decay', 0.05, 1, 0.05], ['predelay_ms', 'pre-delay ms', 0, 500, 1],
    ['size', 'size', 0.25, 4, 0.05], ['shimmer_semitones', 'shimmer st', -24, 24, 1], ['shimmer_feedback', 'shimmer fb', 0, 0.9, 0.05], ['low_cut_hz', 'low cut Hz', 0, 2000, 10]];
  function spaceEditor() {
    const on = h('input', { type: 'checkbox', checked: !!P.space });
    on.addEventListener('change', () => { if (on.checked) P.space = { rt60_s: 2.5, mix: 0.3 }; else delete P.space; changed(true); });
    const sp = P.space;
    return h('div', { class: 'sx-box' },
      h('label', { class: 'sx-row', title: 'A feedback-delay-network space (and an optional shimmer) that is part of the sound: a hit in a cave, a whoosh that blooms an octave up. Baked into the hit, within its length; the part\'s reverb send to the project room is separate.' },
        on, h('b', {}, ' Space of its own'), h('span', { class: 'sub' }, ' (baked into the hit · Length must leave room for the tail)')),
      sp ? h('div', { class: 'sx-level' }, ...SPACE.map(([k, l, lo, hi, st]) => h('label', {}, l, ' ', num(sp[k], lo, hi, st, (v) => { if (v == null) delete sp[k]; else sp[k] = v; changed(false); })))) : '');
  }

  function wayEditor(way) {
    if (way === 'layers') return layeredEditor();
    if (way === 'generator') {
      return h('div', { class: 'sx-box' }, h('div', { class: 'rd-vt' }, 'Recipe'),
        sel(cat.generators, P.generator, (v) => { P.generator = v; changed(false); }, 'a built-in recipe of sfx.py'),
        h('div', { class: 'note' }, 'A recipe takes no parameters: its colour comes from Length, the filters and the fx chain. For a sound of its own, start a Scene or a Model.'));
    }
    if (way === 'recorded') return recordedEditor(P.recorded);
    if (way === 'trailer') return trailerEditor(P.trailer);
    if (way === 'scene') return sceneEditor(P.scene);
    if (way === 'spec') return layersEditor(P.spec, 'layers', cat.spec_layers);
    if (way === 'model') return layersEditor(P.model, 'voices', null);
    return h('div', { class: 'note' }, 'This preset names no way of making its sound (scene, model, spec or generator): add one in the whole preset below.');
  }


  // ---------------------------------------------------------------------------------------------- layered
  // the layers on a timeline (drag to place, pull an edge to set the length), the chosen layer's gain drawn over time
  // under it, and the chosen layer's source, level, pitch, filters, fades, variation and effects in an inspector.
  // Solo is the page's only (it renders with the other layers muted); mute is saved with the preset.
  let layerSel = 0, layerTl = null;
  const solo = new Set();
  const SRC_WAYS = ['generator', 'preset', 'spec', 'model', 'scene', 'recorded', 'trailer'];
  function heardPreset() {
    if (!P || !Array.isArray(P.layers) || !solo.size) return P;
    return { ...P, layers: P.layers.map((L) => (solo.has(L.name) ? L : { ...L, mute: true })) };
  }
  const srcOf = (L) => (L.source || (L.alternatives && L.alternatives[0]) || {});
  const srcWay = (src) => SRC_WAYS.find((k) => src[k] != null) || 'generator';
  const srcText = (L) => {
    const one = (s) => { const w = srcWay(s); return w === 'generator' ? s.generator : w === 'preset' ? `▸ ${s.preset}` : w; };
    return L.alternatives ? `one of: ${L.alternatives.map(one).join(' / ')}` : one(L.source || {});
  };
  function layerLen(L) {
    const total = Number(P.seconds || 2);
    return Math.max(0.01, Math.min(total, Number(L.seconds ?? (total - Number(L.at_s || 0)))));
  }
  function layeredEditor() {
    const Ls = P.layers = P.layers || [];
    if (layerSel >= Ls.length) layerSel = Math.max(0, Ls.length - 1);
    const total = Number(P.seconds || 2);
    const box = h('div', { class: 'sx-box' });
    const lanesNow = () => {
      const lanes = Ls.map((L, i) => ({
        id: `L${i}`, label: `${solo.has(L.name) ? '◉ ' : ''}${L.name}`, sub: srcText(L), muted: !!L.mute, color: laneColor(i),
        blocks: [{ id: 'b', start: Number(L.at_s || 0), len: layerLen(L), label: `${L.gain_db ? `${L.gain_db} dB` : ''}${L.pitch_semitones ? ` ${L.pitch_semitones > 0 ? '+' : ''}${L.pitch_semitones} st` : ''}${L.reverse ? ' ⇤' : ''}`,
          fadeIn: Number(L.fade_in_s || 0), fadeOut: Number(L.fade_out_s || 0) }],
      }));
      const L = Ls[layerSel];
      if (L) {
        const at = Number(L.at_s || 0);
        lanes.push({ id: 'curve', label: `${L.name} gain`, sub: 'dB over time · dbl-click a point removes it', height: 56, color: laneColor(layerSel),
          curve: { min: -48, max: 12, unit: ' dB', zero: 0, empty: 0, minPoints: 0, points: (L.gain_curve || []).map(([t, v]) => [t + at, v]) } });
      }
      return lanes;
    };
    layerTl = createTimeline({
      seconds: total, lanes: lanesNow(), selected: { lane: `L${layerSel}`, block: 'b' }, snap: 0.005,
      onSelect(lane) { const i = Number(String(lane).slice(1)); if (lane !== 'curve' && Number.isFinite(i) && i !== layerSel) { layerSel = i; layerTl.set(lanesNow()); drawInsp(); } },
      onBlock(lane, _b, v, moving) {
        const L = Ls[Number(lane.slice(1))]; if (!L) return;
        const oldAt = Number(L.at_s || 0);
        const moved = v.edge === 'move';                            // a move keeps the length; an edge pull sets it
        L.at_s = v.start;
        if (!moved || L.seconds != null) L.seconds = Math.min(v.len, Math.max(0.01, total - v.start));
        if (L.seconds != null && L.seconds >= total - v.start - 0.004) delete L.seconds;   // to the end of the hit
        if (!L.at_s) delete L.at_s;
        if (moving) { if (oldAt !== v.start) layerTl.set(lanesNow()); return; }
        changed(false); layerTl.set(lanesNow()); drawInsp();
      },
      onCurve(_lane, pts, moving) {
        const L = Ls[layerSel]; if (!L) return;
        const at = Number(L.at_s || 0);
        const rel = pts.map(([t, v]) => [Math.max(0, Math.round((t - at) * 1000) / 1000), v]);
        if (rel.length) rel[0][0] = 0;
        if (rel.length >= 2) L.gain_curve = rel; else delete L.gain_curve;
        if (!moving) changed(false);
      },
      onDelete(lane) { const i = Number(String(lane).slice(1)); if (Number.isFinite(i) && Ls[i]) { Ls.splice(i, 1); layerSel = Math.max(0, i - 1); changed(true); } },
      onDouble(lane) { const i = Number(String(lane).slice(1)); if (Number.isFinite(i) && Ls[i]) { layerSel = i; Ls[i].mute = !Ls[i].mute; if (!Ls[i].mute) delete Ls[i].mute; changed(true); } },
    });
    const newName = (base) => { let n = base, k = 2; while (Ls.some((x) => x.name === n)) n = `${base}${k++}`; return n; };
    const bar = h('div', { class: 'tlk-bar' },
      h('button', { class: 'ds-x', title: 'A new layer from a built-in recipe; change its source below', onclick: () => { Ls.push({ name: newName('air_whoosh'), source: { generator: 'whoosh' }, gain_db: -6 }); layerSel = Ls.length - 1; changed(true); } }, '＋ layer'),
      h('button', { class: 'ds-x', title: 'A layer that plays another effect preset by name (a whole hit inside this one)', onclick: () => { const other = (cat.items.find((it) => it.name !== name) || {}).name; Ls.push({ name: newName(other), source: { preset: other } }); layerSel = Ls.length - 1; changed(true); } }, '＋ from a preset'),
      h('button', { class: 'ds-x', disabled: Ls.length >= (cat.max_layers || 16) || undefined, title: 'Copy the chosen layer', onclick: () => { const L = Ls[layerSel]; if (!L) return; const c = JSON.parse(JSON.stringify(L)); c.name = newName(`${L.name}_double`); Ls.splice(layerSel + 1, 0, c); layerSel += 1; changed(true); } }, '⧉ copy'),
      h('span', { class: 'sub' }, `${Ls.length}/${cat.max_layers || 16} layers · drag to place · pull an edge for length · Ctrl+wheel zooms · dbl-click mutes · Del removes`));
    const insp = h('div', { class: 'tlk-insp' });
    function drawInsp() { insp.replaceChildren(layerInspector(Ls, insp)); }
    drawInsp();
    box.append(h('div', { class: 'rd-vt' }, 'Layers ', h('span', { class: 'sub' }, '(each layer is a whole source: placed, pitched, filtered, faded and varied on its own, then summed)')), bar, layerTl.el, insp);
    return box;
  }
  // an fx_engine chain built from the engine's own library (GET /api/fx-library): any effect, every parameter with its
  // range and default, in order; the whole chain also as JSON for a paste
  let fxLib = null;
  function fxChainEditor(obj, key) {
    const box = h('div', { class: 'sx-fx' });
    const draw = () => {
      const chain = Array.isArray(obj[key]) ? obj[key] : [];
      if (!fxLib) { box.replaceChildren(h('span', { class: 'sub' }, 'loading the effect library…')); api.fxLibrary().then((l) => { fxLib = l.effects || {}; draw(); }).catch((e) => box.replaceChildren(h('div', { class: 'note bad' }, e.message))); return; }
      const rows = chain.map((fx, j) => {
        const spec = (fxLib[fx.type] || {}).params || {};
        const knobs = Object.entries(spec).map(([pk, ps]) => h('label', { title: ps.text || '' }, `${pk}${ps.unit ? ` ${ps.unit}` : ''} `,
          num(fx[pk] ?? ps.default, ps.min, ps.max, ps.step || ((ps.max - ps.min) / 200 || 0.01), (v) => { if (v == null) delete fx[pk]; else fx[pk] = v; changed(false); })));
        return h('div', { class: 'sx-card' },
          h('div', { class: 'sx-row' }, h('b', { title: (fxLib[fx.type] || {}).character || '' }, `${j + 1}. ${fx.type}`),
            h('label', { title: 'dry/wet of this effect' }, 'mix ', num(fx.mix ?? 1, 0, 1, 0.01, (v) => { if (v == null || v === 1) delete fx.mix; else fx.mix = v; changed(false); })),
            h('button', { class: 'ds-x', title: 'Earlier', disabled: !j || undefined, onclick: () => { chain.splice(j - 1, 0, chain.splice(j, 1)[0]); changed(true); } }, '↑'),
            h('button', { class: 'ds-x', title: 'Remove', onclick: () => { chain.splice(j, 1); if (!chain.length) delete obj[key]; changed(true); } }, '✕')),
          h('div', { class: 'sub' }, (fxLib[fx.type] || {}).character || (fxLib[fx.type] ? '' : 'not in the engine\'s library: the check will refuse it')),
          h('div', { class: 'sx-level' }, ...knobs));
      });
      const types = Object.keys(fxLib).sort();
      const add = h('select', { title: 'Add any effect of the engine (fx_engine): its defaults are filled in' }, h('option', { value: '' }, '＋ add an effect…'),
        ...types.map((t) => h('option', { value: t, title: fxLib[t].character || '' }, t)));
      add.addEventListener('change', () => {
        const t = add.value; if (!t) return;
        const fx = { type: t };
        for (const [pk, ps] of Object.entries(fxLib[t].params || {})) if (ps.default != null) fx[pk] = ps.default;
        obj[key] = [...chain, fx]; changed(true);
      });
      const raw = h('details', {}, h('summary', {}, 'as JSON'), (() => {
        const ta = h('textarea', { class: 'sx-json', rows: 4, spellcheck: 'false' }, JSON.stringify(chain, null, 1));
        ta.addEventListener('keydown', (e) => e.stopPropagation());
        ta.addEventListener('change', () => { try { const v = JSON.parse(ta.value || '[]'); if (!Array.isArray(v)) throw new Error('a list'); if (v.length) obj[key] = v; else delete obj[key]; changed(true); } catch (e) { toast(`fx: ${e.message}`, true); } });
        return ta; })());
      box.replaceChildren(...rows, h('div', { class: 'sx-row' }, add, h('span', { class: 'sub' }, `${types.length} effects in the engine · run on this layer alone, before the layers are summed`)), raw);
    };
    draw();
    return box;
  }
  function uniqueLayer(base, self) { const Ls = P.layers || []; let n = base, k = 2; while (Ls.some((x) => x !== self && x.name === n)) n = `${base}_${k++}`; return n; }
  function layerInspector(Ls) {
    const L = Ls[layerSel];
    if (!L) return h('div', { class: 'note' }, 'No layer yet: add one above.');
    const i = layerSel;
    const set = (k, v) => { if (v == null || v === '' || v === false) delete L[k]; else L[k] = v; changed(true); };
    const nm = h('input', { class: 'sx-num', style: 'width:9em', value: L.name, spellcheck: 'false' });
    nm.addEventListener('keydown', (e) => e.stopPropagation());
    nm.addEventListener('change', () => { const v = nm.value.trim(); if (v && !Ls.some((x, j) => j !== i && x.name === v)) { if (solo.delete(L.name)) solo.add(v); L.name = v; changed(true); } else nm.value = L.name; });
    const soloBtn = h('button', { class: `pz-k${solo.has(L.name) ? ' on' : ''}`, title: 'Hear only the soloed layers (not saved)', onclick: () => { if (solo.has(L.name)) solo.delete(L.name); else solo.add(L.name); changed(true); } }, 'S');
    const muteBtn = h('button', { class: `pz-k${L.mute ? ' on' : ''}`, title: 'Mute this layer (saved with the preset)', onclick: () => set('mute', !L.mute) }, 'M');
    const move = (d) => { const j = i + d; if (j < 0 || j >= Ls.length) return; [Ls[i], Ls[j]] = [Ls[j], Ls[i]]; layerSel = j; changed(true); };
    // the source: one way, or several alternatives (one is picked per hit)
    const alts = Array.isArray(L.alternatives);
    const srcs = alts ? L.alternatives : [L.source = L.source || { generator: 'whoosh' }];
    const srcRow = (src, j) => {
      const w = srcWay(src);
      const waySel = sel(SRC_WAYS, w, (v) => {
        for (const k of SRC_WAYS) delete src[k]; delete src.params;
        if (v === 'generator') src.generator = cat.generators[0];
        else if (v === 'preset') src.preset = (cat.items.find((it) => it.name !== name) || {}).name;
        else Object.assign(src, JSON.parse(JSON.stringify((cat.starters[v] || {})[v] != null ? { [v]: cat.starters[v][v] } : { [v]: {} })));
        changed(true);
      }, 'how this layer makes its sound');
      let what = '';
      if (w === 'generator') what = sel(cat.generators, src.generator, (v) => { const was = src.generator; src.generator = v; delete src.params; if (!alts && (L.name === `air_${was}` || L.name.startsWith(`${was}`) || isGeneric(L.name))) L.name = uniqueLayer(v, L); changed(true); }, 'a built-in recipe');
      else if (w === 'preset') what = sel(cat.items.filter((it) => it.name !== name).map((it) => it.name), src.preset, (v) => { src.preset = v; changed(true); }, 'another effect preset, played whole');
      else what = h('details', {}, h('summary', {}, `${w} settings`), treeForm(src[w], { onChange: () => changed(false), openDepth: 1 }));
      return h('div', { class: 'sx-row' }, alts ? h('span', { class: 'sub' }, `${j + 1}.`) : '', waySel, what,
        alts ? h('button', { class: 'ds-x', disabled: srcs.length < 3 || undefined, title: 'Remove this alternative', onclick: () => { L.alternatives.splice(j, 1); changed(true); } }, '✕') : '');
    };
    const altBtn = h('button', { class: 'ds-x', title: alts ? 'Add another source: each hit picks one of them (no two hits are one sample)' : 'Turn this source into alternatives: each hit picks one',
      onclick: () => { if (!alts) { L.alternatives = [L.source, JSON.parse(JSON.stringify(L.source))]; delete L.source; } else L.alternatives.push(JSON.parse(JSON.stringify(L.alternatives[0]))); changed(true); } }, alts ? '＋ alternative' : '⇄ alternatives');
    const oneBtn = alts ? h('button', { class: 'ds-x', title: 'Back to one source (the first)', onclick: () => { L.source = L.alternatives[0]; delete L.alternatives; changed(true); } }, '→ one source') : '';
    const R = cat.layer_ranges || {};
    const f = (k, label, step, title) => { const [lo, hi] = R[k] || [-1e9, 1e9]; return h('label', { title: title || '' }, `${label} `, num(L[k], lo, hi, step, (v) => set(k, v))); };
    const rev = h('input', { type: 'checkbox', checked: !!L.reverse });
    rev.addEventListener('change', () => set('reverse', rev.checked));
    L.vary = L.vary || {};
    const vary = h('div', { class: 'sx-level', title: 'How far each hit wanders from the written value, at random but the same for a seed: the score plays hit i with seed + i' },
      h('span', { class: 'sub' }, 'vary ±'), ...(cat.layer_vary || ['at_s', 'gain_db', 'pitch_semitones']).map((k) => h('label', {}, `${k} `,
        num(L.vary[k], 0, k === 'gain_db' ? 24 : k === 'at_s' ? 2 : 12, k === 'at_s' ? 0.005 : 0.1, (v) => { if (v == null || v === 0) delete L.vary[k]; else L.vary[k] = v; changed(false); }))));
    if (!Object.keys(L.vary).length) delete L.vary;
    const fxBox = h('details', { open: Array.isArray(L.fx) && L.fx.length ? true : undefined }, h('summary', {}, `Effects on this layer${Array.isArray(L.fx) && L.fx.length ? ` (${L.fx.length})` : ''}`),
      fxChainEditor(L, 'fx'));
    return h('div', {},
      h('div', { class: 'sx-row' }, h('b', { style: `color:${laneColor(i)}` }, '■ '), nm, soloBtn, muteBtn,
        h('button', { class: 'ds-x', title: 'Move up', onclick: () => move(-1) }, '↑'), h('button', { class: 'ds-x', title: 'Move down', onclick: () => move(1) }, '↓'),
        h('button', { class: 'ds-x', title: 'Remove this layer', onclick: () => { Ls.splice(i, 1); layerSel = Math.max(0, i - 1); changed(true); } }, '✕')),
      h('div', { class: 'rd-vt' }, 'Source'), ...srcs.map(srcRow), h('div', { class: 'sx-row' }, altBtn, oneBtn),
      h('div', { class: 'rd-vt' }, 'Place, level and colour'),
      h('div', { class: 'sx-level' }, f('at_s', 'at s', 0.005, 'where the layer starts in the hit'), f('seconds', 'length s', 0.01, 'how long it plays (empty: to the end of the hit)'),
        f('gain_db', 'gain dB', 0.5), f('pitch_semitones', 'pitch st', 0.5, 'played faster or slower: up is shorter and brighter'),
        f('fade_in_s', 'fade in s', 0.005), f('fade_out_s', 'fade out s', 0.01), f('hp', 'high-pass Hz', 10), f('lp', 'low-pass Hz', 100),
        h('label', { title: 'played backwards: a swell into the hit' }, rev, ' reverse')),
      vary, fxBox,
      h('input', { class: 'sx-num', style: 'width:100%', placeholder: 'note: why this layer is here', value: L.note || '',
        onkeydown: (e) => e.stopPropagation(), onchange: (e) => set('note', e.target.value.trim()) }));
  }

  function trailerEditor(T) {
    const cats = cat.trailer_categories || ['braam', 'riser', 'whoosh', 'hit'];
    const roles = cat.trailer_roles || ['sub', 'body', 'transient', 'tail'];
    T.layers = T.layers || {};
    const head = h('div', { class: 'sx-level' },
      h('label', {}, 'Category ', sel(cats, T.category || 'hit', (v) => { T.category = v; changed(false); }, 'Trailer SFX archetype')),
      h('label', {}, 'Impact s ', num(T.impact_s ?? 0.05, 0, 19, 0.01, (v) => { if (v == null) delete T.impact_s; else T.impact_s = v; changed(false); }, 'Transient anchor in seconds')));
    const layerRows = roles.map((role) => {
      const ly = T.layers[role];
      const on = h('input', { type: 'checkbox', checked: !!ly });
      on.addEventListener('change', () => {
        if (on.checked) T.layers[role] = { gain_db: 0, offset_ms: 0 };
        else delete T.layers[role];
        changed(true);
      });
      if (!ly) return h('div', { class: 'sx-row' }, h('label', {}, on, ' ', h('b', {}, role)));
      const sid = h('input', { value: ly.source_id || ly.file || '', placeholder: 'source_id or file', spellcheck: 'false', class: 'sx-wide' });
      sid.addEventListener('keydown', (e) => e.stopPropagation());
      sid.addEventListener('change', () => {
        const val = sid.value.trim();
        if (!val) { delete ly.source_id; delete ly.file; }
        else if (val.includes('/') || val.endsWith('.wav')) { delete ly.source_id; ly.file = val; }
        else { delete ly.file; ly.source_id = val; }
        changed(false);
      });
      return h('div', { class: 'sx-box' },
        h('div', { class: 'sx-row' }, h('label', {}, on, ' ', h('b', {}, role)), sid),
        h('div', { class: 'sx-level' },
          h('label', {}, 'Gain dB ', num(ly.gain_db ?? 0, -48, 18, 0.5, (v) => { ly.gain_db = v ?? 0; changed(false); })),
          h('label', {}, 'Offset ms ', num(ly.offset_ms ?? 0, -5000, 5000, 5, (v) => { ly.offset_ms = v ?? 0; changed(false); })),
          h('label', {}, 'HP Hz ', num(ly.hp_hz ?? 0, 0, 16000, 10, (v) => { if (!v) delete ly.hp_hz; else ly.hp_hz = v; changed(false); })),
          h('label', {}, 'LP Hz ', num(ly.lp_hz ?? 0, 0, 22000, 50, (v) => { if (!v) delete ly.lp_hz; else ly.lp_hz = v; changed(false); })),
          h('label', {}, 'Attack ms ', num(ly.attack_ms ?? 2, 0, 10000, 1, (v) => { ly.attack_ms = v ?? 2; changed(false); })),
          h('label', {}, 'Decay s ', num(ly.decay_s ?? 2, 0.05, 20, 0.05, (v) => { ly.decay_s = v ?? 2; changed(false); }))));
    });
    return h('div', { class: 'sx-box' }, h('div', { class: 'rd-vt' }, 'Trailer Sound Kit (4-layer CC0/CC-BY)'), head, ...layerRows);
  }

  // a recorded effect: where the files come from, then the files (each one a take) and a drop zone to bring more in
  function recordedEditor(R) {
    R.files = Array.isArray(R.files) ? R.files : [];
    const field = (k, ph, title) => {
      const i = h('input', { value: R[k] || '', placeholder: ph, title, spellcheck: 'false', class: 'sx-wide' });
      i.addEventListener('keydown', (e) => e.stopPropagation());
      i.addEventListener('input', () => { if (i.value) R[k] = i.value; else delete R[k]; cb.update(); });
      i.addEventListener('change', () => changed(false));      // no redraw: the next field keeps its focus
      return i;
    };
    const keep = h('input', { type: 'checkbox', checked: !!R.keep_level });
    keep.addEventListener('change', () => { if (keep.checked) R.keep_level = true; else delete R.keep_level; changed(false); });
    const loop = h('input', { type: 'checkbox', checked: !!R.loop });
    loop.addEventListener('change', () => { if (loop.checked) R.loop = true; else delete R.loop; changed(false); });
    const rows = R.files.map((f, i) => h('div', { class: `sx-row sx-file${take === i + 1 ? ' on' : ''}` },
      h('button', { class: 'ds-x', title: 'Hear this take', onclick: () => { take = i + 1; drawRight(); drawMid(); hear(); } }, '▶'),
      h('b', {}, `take ${i + 1}`), h('span', { class: 'sub', title: f }, f.split('/').pop()),
      h('span', { class: 'grow' }),
      h('button', { class: 'ds-x', title: 'Earlier take', disabled: !i || undefined, onclick: () => { R.files.splice(i - 1, 0, R.files.splice(i, 1)[0]); changed(true); } }, '↑'),
      h('button', { class: 'ds-x', title: 'Take this file out of the effect (the file stays in the project)', onclick: () => { R.files.splice(i, 1); if (take > R.files.length) take = 1; changed(true); } }, '✕')));
    const pick = h('input', { type: 'file', accept: '.wav,.wave,.flac,.aif,.aiff,.ogg,audio/*', multiple: true, hidden: true });
    pick.addEventListener('change', () => { addFiles([...pick.files]); pick.value = ''; });
    const drop = h('div', { class: 'sx-drop', title: 'Drop WAV files here, or click to choose' },
      h('b', {}, 'Drop WAV files here'), h('span', { class: 'sub' }, ` or `), h('button', { class: 'ds-x', onclick: () => pick.click() }, 'choose files…'),
      h('div', { class: 'sub' }, `Kept in the project at ${cat.sounds_dir}/${name || '<effect>'}/ · WAV, FLAC, AIFF or OGG · up to ${cat.max_upload_mb} MB, 60 s each`), pick);
    drop.addEventListener('dragover', (e) => { e.preventDefault(); drop.classList.add('on'); });
    drop.addEventListener('dragleave', () => drop.classList.remove('on'));
    drop.addEventListener('drop', (e) => { e.preventDefault(); drop.classList.remove('on'); addFiles([...e.dataTransfer.files]); });
    const others = Object.entries(cat.sounds || {}).flatMap(([, fs]) => fs).filter((f) => !R.files.includes(f));
    const reuse = others.length ? h('select', { title: 'A file already in the project' },
      h('option', { value: '' }, `＋ a file already in ${cat.sounds_dir}/…`), ...others.map((f) => h('option', { value: f }, f.slice(cat.sounds_dir.length + 1)))) : '';
    if (reuse) reuse.addEventListener('change', () => { if (reuse.value) { R.files.push(reuse.value); changed(true); } });
    return h('div', { class: 'sx-box' },
      h('div', { class: 'rd-vt' }, 'Where the sound comes from ', h('span', { class: 'sub' }, '(required: the engine refuses a recorded file without them)')),
      h('label', { class: 'sx-row' }, h('span', { class: 'sx-lab' }, 'Source'), field('source', 'the library and pack, or who recorded it', 'e.g. "Sonniss GDC 2024 bundle - Boom Library, Cinematic Hits"')),
      h('label', { class: 'sx-row' }, h('span', { class: 'sx-lab' }, 'Licence'), field('licence', 'the terms it may be used under', 'e.g. "royalty-free, commercial use, no redistribution of the raw files"')),
      h('label', { class: 'sx-row' }, h('span', { class: 'sx-lab' }, 'Link'), field('url', 'where the licence can be read (optional)', 'a URL to the pack or its licence')),
      h('label', { class: 'sx-row', title: 'Off: every take is normalised to the same peak, as the engine does for every effect. On: the files keep their own levels (a library mastered consistently)' },
        keep, ' Keep the files\' own levels'),
      h('label', { class: 'sx-row', title: 'Off: a hit longer than its file ends in silence. On: it is filled from random segments of every file, joined by equal-power crossfades (a hum, a rumble, a crowd that holds as long as the note)' },
        loop, ' Fill a long hit seamlessly (loop)'),
      h('div', { class: 'rd-vt' }, 'Takes ', h('span', { class: 'sub' }, '(hit by hit, the score plays them in turn; each is summed to mono and placed by the part)')),
      ...rows, R.files.length ? '' : h('div', { class: 'note' }, 'No file yet: bring one in below.'), drop, reuse);
  }

  async function addFiles(files) {
    const R = P && P.recorded;
    if (!R || !files.length) return;
    if (!name || !/^[a-z][a-z0-9_]{0,39}$/.test(name)) { toast('Name the effect first (lowercase letters, digits and _): its files are kept under that name', true); return; }
    if (!String(R.source || '').trim() || !String(R.licence || '').trim()) { toast('Fill in Source and Licence first: a third-party sound is only brought in with its terms', true); return; }
    let added = 0, longest = 0;
    for (const f of files) {
      try {
        const r = await api.sfx.upload(pid, f, { effect: name, source: R.source, licence: R.licence });
        R.files.push(r.file); added++; longest = Math.max(longest, r.seconds);
        toast(`${f.name} → ${r.file} (${r.seconds} s, ${r.rate} Hz, ${r.channels === 1 ? 'mono' : `${r.channels} ch`}, peak ${r.peak_db} dBFS)`);
      } catch (e) { toast(`${f.name}: ${e.message}`, true); }
    }
    if (added) {
      take = R.files.length - added + 1;
      if (R.files.length === added || Number(P.seconds || 0) < longest) P.seconds = Math.ceil(longest * 100) / 100;   // the first files (or a longer one) set the length
      try { cat = await api.sfx.catalog(pid); } catch { /* the list refreshes on the next open */ }
      changed(true);
      toast(`${added} file${added > 1 ? 's' : ''} in the project. Save to keep ${added > 1 ? 'them' : 'it'} in the effect.`);
    }
  }

  // a scene: objects (material + shape) and a timeline of interactions on them
  function sceneEditor(S) {
    if (!S.timeline) S.timeline = [];
    const objs = S.objects || {};
    const names = Object.keys(objs);
    const objRows = names.map((on) => {
      const o = objs[on]; o.geometry = o.geometry || {};
      return h('div', { class: 'sx-row' }, h('b', {}, on),
        h('label', {}, 'material ', sel(cat.materials, o.material, (v) => { o.material = v; changed(false); })),
        h('label', {}, 'shape ', sel(cat.shapes, o.geometry.shape, (v) => { o.geometry.shape = v; changed(false); })),
        h('label', {}, 'modes ', num(o.modes, 1, 64, 1, (v) => { if (v == null) delete o.modes; else o.modes = v; changed(false); })),
        h('button', { class: 'ds-x', title: 'Remove this object', onclick: () => { delete S.objects[on]; S.timeline = S.timeline.filter((e) => e.target !== on); changed(true); } }, '✕'));
    });
    const addObj = h('button', { class: 'ds-x', onclick: () => {
      S.objects = S.objects || {};
      let n = 'object', i = 2; while (S.objects[n]) n = `object${i++}`;
      S.objects[n] = { material: cat.materials[0], geometry: { shape: 'plate', width_m: 0.3, thickness_m: 0.01 } }; changed(true);
    } }, '＋ object');
    // events: a contact on an object (impact, friction, fracture...) or a mechanism that needs none (rain, bubbles,
    // wind on a wire, fire, an engine, a blast, thunder), each parameter constant, a curve or a drift
    const evs = eventsEditor(S, cat, (structural) => changed(structural), { seconds: P.seconds });
    const tl = timelineStrip(S);
    return h('div', { class: 'sx-box' }, h('div', { class: 'rd-vt' }, 'Objects ', h('span', { class: 'sub' }, '(materials from phys_core; geometry and the rest under "The whole preset")')),
      ...objRows, addObj, h('div', { class: 'rd-vt' }, 'What happens'), tl, evs,
      h('div', { class: 'rd-vt' }, 'Where it is'), motionEditor(S, (structural) => changed(structural), Number(S.seconds || P.seconds || 4)));
  }

  // the scene's events on a strip, one row per object
  function timelineStrip(S) {
    const names = [...Object.keys(S.objects || {})];
    if (S.timeline.some((e) => !e.target)) names.push('(air, liquid, fire…)');
    const W = 560, RH = 16, H = Math.max(1, names.length) * RH + 14;
    const len = Number(S.seconds || P.seconds || 2), c = h('canvas', { class: 'sx-strip', width: W, height: H });
    const g = c.getContext('2d');
    g.fillStyle = '#141518'; g.fillRect(0, 0, W, H); g.font = '10px sans-serif';
    names.forEach((n, j) => { g.fillStyle = '#6b6f78'; g.fillText(n, 4, j * RH + 12); });
    for (const e of S.timeline) {
      const j = e.target ? names.indexOf(e.target) : names.length - 1, x = 80 + (W - 90) * Math.min(1, Number(e.at || 0) / len);
      const m = (cat.mechanisms || {})[e.interaction];
      const dur = Number(e.for || e.duration_s || e.seconds || (m && m.continuous ? len - Number(e.at || 0) : 0)), w = Math.max(3, (W - 90) * dur / len);
      g.fillStyle = `hsl(${(cat.interactions.indexOf(e.interaction) * 37) % 360} 70% 62%)`;
      g.fillRect(x, Math.max(0, j) * RH + 3, w, RH - 6);
    }
    g.fillStyle = '#969aa4'; g.fillText(`${len} s`, W - 30, H - 2);
    return c;
  }

  // a spec's layers or a model's voices: one card each (kind select where it has one), the rest as a form
  function layersEditor(S, key, kinds) {
    S[key] = S[key] || [];
    const rows = S[key].map((L, i) => h('div', { class: 'sx-card' },
      h('div', { class: 'sx-row' }, h('b', {}, L.name || `${key.slice(0, -1)} ${i + 1}`),
        kinds ? sel(kinds, L.kind, (v) => { L.kind = v; changed(false); }) : '',
        h('label', {}, 'gain ', num(L.gain, 0, 4, 0.05, (v) => { if (v == null) delete L.gain; else L.gain = v; changed(false); })),
        h('button', { class: 'ds-x', title: 'Duplicate', onclick: () => { const c = JSON.parse(JSON.stringify(L)); if (c.name) c.name += '_2'; S[key].splice(i + 1, 0, c); changed(true); } }, '⧉'),
        h('button', { class: 'ds-x', title: 'Remove', onclick: () => { S[key].splice(i, 1); changed(true); } }, '✕')),
      treeForm(L, { onChange: () => changed(false), skip: new Set(['kind', 'gain', 'name']), openDepth: 1 })));
    const add = h('button', { class: 'ds-x', onclick: () => {
      S[key].push(kinds ? { kind: kinds[0], gain: 0.5, env: { attack: 0.005, decay: 0.2 } } : JSON.parse(JSON.stringify(cat.starters.model.model.voices[0]))); changed(true);
    } }, `＋ ${key.slice(0, -1)}`);
    return h('div', { class: 'sx-box' }, h('div', { class: 'rd-vt' }, key === 'layers' ? 'Layers' : 'Voices'), ...rows, add);
  }

  const playBtn = h('button', { class: 'primary', onclick: () => (playing ? stop() : play()) }, '▶ Play');
  function drawPlay() { playBtn.textContent = playing ? '■ Stop' : busy ? '… rendering' : '▶ Play'; }

  function drawRight() {
    if (!P) { right.replaceChildren(); return; }
    const lv = h('input', { type: 'checkbox', checked: live });
    lv.addEventListener('change', () => { live = lv.checked; if (live) hear(); });
    const takes = h('span', { class: 'sx-takes', title: recFiles() ? 'Each file is a take: the score plays them in turn, hit by hit' : 'The score plays hit i with seed + i: these are four hits in a row' },
      ...Array.from({ length: nTakes() }, (_, i) => i + 1).map((s) => h('button', { class: `pz-k${s === take ? ' on' : ''}`, onclick: () => { take = s; drawRight(); hear(); } }, `take ${s}`)));
    const m = meta;
    const kids = [h('div', { class: 'panelhead' }, 'Hear it'),
      h('div', { class: 'pz-ctl' }, playBtn, h('label', { title: 'Every change renders through the engine and plays' }, lv, ' Live'),
        h('button', { class: 'ds-x', onclick: hear, title: 'Render again' }, '↻')),
      takes, audible() ? '' : h('div', { class: 'note' }, 'Bring in a WAV file to hear it.'),
      (() => { const it = cat && cat.items.find((x) => x.name === cur); return it && it.missing ? h('div', { class: 'note bad' }, `⚠ This preset cannot play yet: ${it.missing}.`) : ''; })(), wave(), spectrum(), err ? h('div', { class: 'note bad' }, err) : '',
      m ? h('div', { class: 'sx-meters' },
        h('span', {}, `${m.length_s} s`), h('span', {}, `peak ${m.peak_db} dBFS`), h('span', {}, `RMS ${m.rms_db} dBFS`),
        h('span', { title: 'peak / RMS' }, `crest ${m.crest}`), h('span', { title: 'spectral centroid' }, `centre ${m.centroid_hz} Hz`)) : '',
      m ? h('div', { class: `note ${m.ok ? 'ok' : 'bad'}` }, m.ok ? '✓ The hit check passes (length, silence, crest, clicks).' : `✕ Hit check: ${m.why}`) : '',
      h('div', { class: 'panelhead' }, 'Engine check'),
      problems.length ? h('ul', { class: 'pv-checks' }, ...problems.map((p) => h('li', { class: 'bad' }, p.replace(/^[a-z_]+\/[a-z0-9_]+: /, ''), fixRow(p.replace(/^[a-z_]+\/[a-z0-9_]+: /, ''), () => P, (c) => { P = c; changed(true); }))))
        : h('div', { class: 'note ok' }, '✓ presets.py validate finds nothing wrong with it.'),
      h('div', { class: 'panelhead' }, 'Use it'),
      h('button', { class: 'primary', disabled: !cb.placeAt || undefined, title: 'A new effects part with one hit of this effect at the playhead (save first)', onclick: place }, '＋ Place at the playhead'),
      h('button', { disabled: !(cb.placeTake && lastWav && buf) || undefined, title: 'Keep this exact take as a WAV (sounds/generated/) and put it on the timeline at the playhead as audio', onclick: placeTake }, '＋ Put this take on the timeline'),
      h('button', { disabled: !buf || undefined, title: 'Save this take (the engine\'s render) as a 24-bit WAV, for another DAW, a sampler or a game', onclick: () => downloadWav(buf, `${name || cur || 'sfx'}_take${take}`) }, '⇩ Export WAV'),
      h('div', { class: 'note' }, 'Place adds an effects part that renders the effect again with the mix. Put this take keeps the take you hear as a WAV, so it sounds the same every time, and it stays in the Browser.')];
    right.replaceChildren(...kids);
    drawPlay();
  }

  async function placeTake() {
    if (!lastWav || !cb.placeTake) return;
    const fn = `${(name || cur || 'take').replace(/[^a-z0-9_]+/gi, '_')}_take${take}.wav`;
    await cb.placeTake(new Blob([lastWav], { type: 'audio/wav' }), fn);
  }

  async function place() {
    if (fresh || view.dirty() || !cur) { if (!(await save())) return; }
    if (cb.placeAt) cb.placeAt(cur, P.seconds || 2);
  }

  function wave() {
    const W = 300, H = 70, c = h('canvas', { class: 'pz-wave', width: W, height: H }), g = c.getContext('2d');
    g.fillStyle = '#141518'; g.fillRect(0, 0, W, H);
    if (!buf) { g.fillStyle = '#6b6f78'; g.font = '11px sans-serif'; g.fillText(busy ? 'rendering…' : 'not rendered yet', 10, H / 2 + 4); return c; }
    const d = buf.getChannelData(0), step = Math.max(1, Math.floor(d.length / W)), env = new Float32Array(W);
    for (let x = 0; x < W; x++) { let mx = 0; for (let i = x * step; i < Math.min(d.length, (x + 1) * step); i++) mx = Math.max(mx, Math.abs(d[i])); env[x] = mx; }
    const peak = Math.max(1e-6, ...env);
    g.fillStyle = busy ? '#3d4670' : '#ffb86b';
    env.forEach((mx, x) => { const y = Math.max(1, mx / peak * (H - 8)); g.fillRect(x, (H - y) / 2, 1, y); });
    return c;
  }

  // the take's magnitude spectrum on a log frequency axis (one DFT of the loudest 4096 samples)
  function spectrum() {
    const W = 300, H = 70, c = h('canvas', { class: 'pz-wave', width: W, height: H }), g = c.getContext('2d');
    g.fillStyle = '#141518'; g.fillRect(0, 0, W, H);
    if (!buf) return c;
    const d = buf.getChannelData(0), N = 4096, sr = buf.sampleRate;
    let at = 0, mx = 0; for (let i = 0; i < d.length; i++) if (Math.abs(d[i]) > mx) { mx = Math.abs(d[i]); at = i; }
    const s0 = Math.max(0, Math.min(d.length - N, at - N / 4)), x = new Float32Array(N);
    for (let i = 0; i < N; i++) x[i] = (d[s0 + i] || 0) * (0.5 - 0.5 * Math.cos(2 * Math.PI * i / (N - 1)));
    const lo = Math.log(30), hi = Math.log(sr / 2), db = new Float32Array(W);
    for (let px = 0; px < W; px++) {           // one bin per pixel, read straight from a DFT at that frequency
      const f = Math.exp(lo + (hi - lo) * px / (W - 1)), w = 2 * Math.PI * f / sr;
      let re = 0, im = 0; for (let i = 0; i < N; i++) { re += x[i] * Math.cos(w * i); im -= x[i] * Math.sin(w * i); }
      db[px] = 20 * Math.log10(Math.hypot(re, im) + 1e-9);
    }
    const top = Math.max(...db);
    g.strokeStyle = '#7aa2ff'; g.beginPath();
    db.forEach((v, px) => { const y = Math.min(H - 12, (top - v) / 60 * (H - 12)); px ? g.lineTo(px, y + 2) : g.moveTo(px, y + 2); });
    g.stroke();
    g.fillStyle = '#969aa4'; g.font = '10px sans-serif';
    [100, 1000, 10000].forEach((f) => { const px = (Math.log(f) - lo) / (hi - lo) * (W - 1); g.fillText(f >= 1000 ? `${f / 1000}k` : `${f}`, px - 6, H - 2); });
    return c;
  }

  return view;
}
