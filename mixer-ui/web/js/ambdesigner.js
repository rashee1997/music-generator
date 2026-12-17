// ambdesigner.js - the Ambience designer (a full-screen studio view): an environment preset - a `layers` ambience or a
// `biome/1` world - edited as parts on a map around the listener, each part rendered by the engine (ambience.py:
// environment.render_environment_parts, the same parts stage 4 writes to stems/components/) and played here with
// solo, mute and live level, so a part can be tuned against the others before anything is written.
//
//   map        where each part sits: azimuth around the listener, distance on a log scale (1 m to 100 m); drag a part
//              to move it. A bed with no place is a ring; a biome `field` source a band.
//   parts      one row per layer / biome source: mute, solo, level (heard at once), its rendered level and waveform
//   inspector  the selected part: its primitive and every parameter the primitive reads (defaults shown), its place,
//              and any other key in a form; a biome source's numbers carry the engine's own range and unit
//   the place  character, sources, blending (or the biome's world, medium, controls, fauna, ecology)
//   recordings a recorded_bed / recorded_events / granular_texture layer or a biome `recorded` source plays files kept in
//              the project at sounds/ambience/<environment>/: dropped here with their source and licence (ambience.upload)
//   space      a layer's own space, or one for the whole bed (blending.space): an FDN reverb with an optional shimmer
//              (texture.space), the long, climbing tail an ethereal place needs
// The engine checks every change (environment.preset_problems); a save writes presets/environments/<name>.json.
import { api } from './api.js';
import { h } from './strip.js';
import { jsonBox } from './jsonbox.js';
import { fixRow } from './fixkit.js';
import { card, check, db, num, sel, text, undb } from './formkit.js';
import { treeForm } from './treeform.js';
import { eventsEditor, motionEditor } from './mechform.js';
import { choose, startPreview } from './ui.js';
import { stemColor } from './colors.js';
import { downloadWav } from './wavfile.js';
import { askName, ensureName, suggestName } from './naming.js';
import { createTimeline } from './tlkit.js';

const RINGS = [1, 3, 10, 30, 100];
const RMAX = 120;
const clone = (x) => JSON.parse(JSON.stringify(x));

export function createAmbienceDesigner(cb) {
  const el = h('div', { class: 'ad' });
  const left = h('div', { class: 'rd-left' }), mid = h('div', { class: 'ad-mid' }), right = h('div', { class: 'rd-right' });
  el.append(left, mid, right);
  let isNew = false, cat = null, P = null, saved = null, openedAs = null, note = '', chk = null, sel_ = 0, chkTimer = null, rTimer = null;
  let R = null, rendering = false, stale = false, autoRender = true, dur = 12, seed = 42, loop = true;
  let bufs = new Map(), renderedGain = new Map(), mutes = new Set(), solo = null, nodes = null, t0 = 0, monitorDb = null, autoMon = true;
  let then = 'none', assignTo = '', newPart = { name: '', start: 0, length: 32 };
  let layerPending = null, layerSeq = 0, mixPending = false, filePending = null;   // mixPending: ▶ Play waiting on its first render; filePending: a recording still loading      // the part whose single-layer preview is still rendering; a stop or a newer preview bumps layerSeq

  const view = {
    el, label: 'Ambience', noun: 'Ambience', hint: 'Design an environment or a biome: its parts placed around the listener, rendered by the engine, heard part by part',
    title: () => (P ? P.name || 'new ambience' : ''),
    dirty: () => !!P && JSON.stringify(P) !== saved,
    isNew: () => !!P && isNew,
    status: () => ({ problems: chk ? chk.problems.length + chk.rules.length : 0, warnings: chk ? chk.hints.length : 0 }),
    // what the co-pilot and the control API read and write (wiring/studiocmds.js): the design open now, as JSON
    design: { get: () => P, set(d) { P = d; sel_ = 0; changed({ redraw: true }); }, problems: () => chk },
    async show(arg) { await ensure(); if (arg && arg.from && arg.from !== openedAs) await begin({ from: arg.from }, true); drawAll(); },
    hide() { stopAudio(); },
    revert() { if (saved) { P = JSON.parse(saved); sel_ = Math.min(sel_, items().length - 1); changed({ redraw: true }); } },
    reset() { cat = null; P = null; saved = null; chk = null; R = null; openedAs = null; stopAudio(); bufs = new Map(); },
    save,
    onKey(e) { if (e.code === 'Space') { e.preventDefault(); sounding() ? stopAudio() : play(); } },
  };

  async function ensure() {
    if (cat && cat.pid === cb.pid()) return;
    cat = await api.ambience.catalog(cb.pid()); cat.pid = cb.pid();
  }
  const isBiome = () => !!(P && P.schema);
  const items = () => (!P ? [] : P.schema ? (P.generators || (P.generators = [])) : P.scene_layers ? P.scene_layers : P.scene && !P.layers ? [] : (P.layers || (P.layers = [])));
  function namesList() {
    const seen = new Map();
    return items().map((it, i) => {
      const base = String(it.name || it.primitive || it.type || `part_${i + 1}`);
      const c = (seen.get(base) || 0) + 1;
      seen.set(base, c);
      return c === 1 ? base : `${base}_${c}`;
    });
  }
  const nameOf = (it, i) => namesList()[i] || String(it.name || it.primitive || it.type || `part_${i + 1}`);
  const colorOf = (i) => stemColor(`${P && P.name || 'ambience'}__${nameOf(items()[i] || {}, i)}`);   // generated from the part's id: any number of parts, never a list that wraps
  const partIdx = (name) => (R ? R.parts.findIndex((p) => p.name === name) : -1);
  const canon = (it) => { const p = it.primitive || it.type || 'noise_bed'; return cat.primitives[p] ? p : cat.aliases[p] || p; };

  // ------------------------------------------------------------------ open
  async function begin(body, quiet) {
    if (!quiet && !(await cb.guard('Open another ambience anyway?'))) return;
    const r = await api.ambience.start(cb.pid(), body);
    stopAudio(); P = r.preset; note = r.note || ''; R = null; bufs = new Map(); mutes = new Set(); solo = null; sel_ = 0; chk = null;
    const e = cat.environments.find((x) => x.name === body.from);
    if (e && e.origin === 'shipped') {
      P.name = suggestName(P, 'ambience', cat.environments.map((x) => x.name)); openedAs = body.from; isNew = true;
    } else { openedAs = body.from || null; isNew = !!body.blank; }
    saved = JSON.stringify(P);
    const t = cat.tracks.find((x) => x.instrument === `env:${body.from}`);
    then = t ? 'assign' : 'none'; assignTo = t ? t.name : (cat.tracks[0] || {}).name || '';
    drawAll(); recheck().then(() => { if (autoRender && (!chk || !chk.problems.length)) scheduleRender(10); });
  }

  // what a change needs: {live} a level heard at once, {redraw} the whole view, else the map and the rows
  function changed(o = {}) {
    if (o.redraw) drawAll(); else { drawMap(); drawParts(); syncTimeline(); }
    cb.update();
    clearTimeout(chkTimer); chkTimer = setTimeout(recheck, 250);
    if (o.live) { applyGains(); return; }
    stale = !!R; drawTransport();
    if (autoRender) scheduleRender(900);
  }
  async function recheck() {
    if (!P) return;
    try { chk = await api.ambience.check(cb.pid(), { preset: P }); } catch (e) { chk = { problems: [e.message], rules: [], hints: [] }; }
    drawStatus(); cb.update();
  }
  function scheduleRender(ms) { clearTimeout(rTimer); rTimer = setTimeout(() => { if (!chk || !chk.problems.length) render(); }, ms); }

  let renderAbort = null;
  async function render() {
    if (!P) return;
    if (renderAbort) renderAbort.abort();
    const ac = renderAbort = new AbortController();
    rendering = true; drawTransport();
    try {
      const r = await api.ambience.render(cb.pid(), { preset: P, duration_s: dur, seed, start_s: fromS() });
      if (ac.signal.aborted) return;
      const ctx = await cb.ctx(), nb = new Map();
      await Promise.all(r.parts.map(async (p, i) => { nb.set(p.name, await ctx.decodeAudioData(await api.ambience.part(cb.pid(), r.id, i))); }));
      if (ac.signal.aborted) return;
      const wasPlaying = !!nodes, wasLayer = nodes && nodes.layer;   // what is heard now: kept as it is (the mix, or one part alone)
      if (wasPlaying) stopAudio(); R = r; bufs = nb; stale = false;
      const nms = namesList();
      renderedGain = new Map(items().map((it, i) => [nms[i], +(it.gain_db ?? 0)]));
      if (autoMon) monitorDb = Math.max(-12, Math.min(48, -6 - (r.bed.peak_db ?? -60)));
      if (wasLayer != null) { const li = namesList().indexOf(wasLayer); if (li >= 0) playLayer(li, wasLayer); } else if (wasPlaying) play();
    } catch (e) { if (!ac.signal.aborted) cb.toast(e.message, true); }
    if (ac === renderAbort) { rendering = false; drawTransport(); drawMap(); drawParts(); }
  }

  // one part heard alone; its row button toggles: a second click (or any stop) ends it, also while it is still rendering
  async function playLayer(i, n) {
    if (!P) return;
    if (layerPending === n || (nodes && nodes.layer === n)) { stopAudio(); return; }
    stopAudio(); cb.stopMain();
    const my = ++layerSeq;
    layerPending = n; drawTransport();
    try {
      let b = !stale && bufs.get(n);
      if (!b) {
        const r = await api.ambience.render(cb.pid(), { preset: P, layer: i, duration_s: dur, seed, start_s: fromS() });
        if (my !== layerSeq) return;
        if (!r.parts.length) return cb.toast(`"${n}" produced no audio`, true);
        const ctx = await cb.ctx();
        b = await ctx.decodeAudioData(await api.ambience.part(cb.pid(), r.id, 0));
      }
      const ctx = await cb.ctx();
      if (ctx.state === 'suspended') await ctx.resume();
      if (my !== layerSeq) return;
      if (namesList()[i] !== n) { cb.toast(`"${n}" changed while it rendered: click ▶ again`, true); return; }
      const mon = ctx.createGain(), s = ctx.createBufferSource();
      mon.gain.value = undb(monitorDb ?? 0); mon.connect(ctx.monitor || ctx.destination);
      s.buffer = b; s.loop = loop; s.connect(mon);
      const at = ctx.currentTime + 0.03;
      s.onended = () => { if (nodes && nodes.src[0] === s) stopAudio(); };
      startPreview(s, at);
      layerPending = null;
      nodes = { src: [s], gains: new Map([[n, mon]]), mon, layer: n }; t0 = at; drawTransport(); tickHead();
    } catch (e) { if (my === layerSeq) cb.toast(e.message, true); } finally {
      if (my === layerSeq && layerPending === n) { layerPending = null; drawTransport(); }
    }
  }

  // ------------------------------------------------------------------ sound: every part through its own gain
  // the one stop for everything this view sounds: the mix, a single-layer preview (playing or still rendering), a recording
  const sounding = () => !!(nodes || layerPending != null || filePlaying || filePending != null || mixPending);
  function stopAudio() {
    ++layerSeq; layerPending = null; mixPending = false; filePending = null;
    if (filePlaying) { const f = filePlaying; filePlaying = null; try { f.stop(); } catch { /* */ } }
    if (nodes) { const src = nodes.src; nodes = null; for (const n of src) { try { n.stop(); } catch { /* */ } } }
    drawTransport(); syncFileBtns();
  }
  // each row's ▶ shows ■ while that part is heard alone (… while it renders), without rebuilding the rows
  function syncLayerBtns() {
    for (const b of partsBox.querySelectorAll('button[data-layer]')) {
      const n = b.dataset.layer, wait = layerPending === n, on = wait || !!(nodes && nodes.layer === n);
      b.textContent = wait ? '…' : on ? '■' : '▶';
      b.title = wait ? 'Rendering this layer alone… click to cancel' : on ? 'Stop this layer' : 'Play this single layer alone';
      b.classList.toggle('playing', on);
    }
  }
  async function play() {
    stopAudio(); cb.stopMain();
    const my = layerSeq;
    if (!R || !bufs.size) {
      mixPending = true; drawTransport();
      await render();
      if (my !== layerSeq) return;                 // stopped while the first render ran
      mixPending = false; drawTransport();
      if (!R || !bufs.size) return;
    }
    const ctx = await cb.ctx();
    if (ctx.state === 'suspended') await ctx.resume();
    if (my !== layerSeq) return;                   // stopped while the audio context woke up
    const mon = ctx.createGain(), src = [], gains = new Map();
    mon.connect(ctx.monitor || ctx.destination);
    const at = ctx.currentTime + 0.05;
    for (const [name, b] of bufs) {
      const s = ctx.createBufferSource(), g = ctx.createGain();
      s.buffer = b; s.loop = loop; s.connect(g); g.connect(mon); s.start(at); src.push(s); gains.set(name, g);
    }
    if (src.length) src[0].onended = () => { if (nodes && nodes.src === src) stopAudio(); };
    nodes = { src, gains, mon }; t0 = at; applyGains(); drawTransport(); tickHead();
  }
  function applyGains() {
    if (!nodes) return;
    nodes.mon.gain.value = undb(monitorDb ?? 0);
    items().forEach((it, i) => {
      const n = nameOf(it, i), g = nodes.gains.get(n);
      if (!g) return;
      const on = solo ? solo === n : !mutes.has(n);
      g.gain.setTargetAtTime(on ? undb((+(it.gain_db ?? 0)) - (renderedGain.get(n) ?? 0)) : 0, 0, 0.02);
    });
  }
  // The rendered bed as you hear it (each part at its gain, mutes and solo applied; the listening gain is left out) as one WAV.
  function exportBed() {
    if (!R || !bufs.size) { cb.toast('Render first, then Export WAV saves the bed.', true); return; }
    const all = [...bufs.values()], sr = all[0].sampleRate, len = Math.max(...all.map((b) => b.length));
    const out = new AudioBuffer({ length: len, numberOfChannels: 2, sampleRate: sr }), L = out.getChannelData(0), Rt = out.getChannelData(1);
    items().forEach((it, i) => {
      const n = nameOf(it, i), b = bufs.get(n);
      if (!b || (solo ? solo !== n : mutes.has(n))) return;
      const g = undb((+(it.gain_db ?? 0)) - (renderedGain.get(n) ?? 0)), a = b.getChannelData(0), c = b.getChannelData(Math.min(1, b.numberOfChannels - 1));
      for (let k = 0; k < b.length; k++) { L[k] += a[k] * g; Rt[k] += c[k] * g; }
    });
    downloadWav(out, `${(P && P.name) || 'ambience'}_seed${seed}`);
  }
  function tickHead() {
    if (!nodes) return;
    const ctx = nodes.mon.context, p = Math.max(0, ctx.currentTime - t0), d = R ? R.duration_s : 1;
    headPos.style.left = `${((loop ? p % d : Math.min(p, d)) / d) * 100}%`;
    if (tl) tl.setPlayhead(fromS() + (loop ? p % d : Math.min(p, d)));
    requestAnimationFrame(tickHead);
  }

  // ------------------------------------------------------------------ left
  function drawLeft() {
    if (!cat) { left.replaceChildren(h('div', { class: 'sub' }, 'Loading…')); return; }
    const item = (e) => h('button', { class: `rd-item${openedAs === e.name ? ' on' : ''}`, title: e.character, onclick: () => begin({ from: e.name }) },
      h('b', {}, e.name, cat.tracks.some((t) => t.instrument === `env:${e.name}`) ? h('span', { class: 'rd-star', title: 'A part of this score plays it' }, ' ★') : ''),
      h('span', { class: 'sub' }, `${e.form === 'biome' ? 'biome' : e.form === 'scene' ? 'scene' : 'layers'} · ${e.parts} part${e.parts > 1 ? 's' : ''}`));
    const mine = cat.environments.filter((x) => x.origin === 'project'), shipped = cat.environments.filter((x) => x.origin !== 'project');
    left.replaceChildren(
      h('button', { class: 'primary', onclick: () => begin({ blank: 'layers' }) }, '＋ New ambience (layers)'),
      h('button', { onclick: () => begin({ blank: 'biome' }), title: 'A biome/1 world: medium, materials, physical generators, controls over time' }, '＋ New biome (physical world)'),
      h('button', { onclick: () => begin({ blank: 'scene' }), title: 'Physical scenes: rain, bubbling water, wind in wires, fire, engines, thunder, each with parameters that move over time' }, '＋ New scene ambience (mechanisms)'),
      h('div', { class: 'ds-h' }, "This project's ambiences"), ...(mine.length ? mine.map(item) : [h('div', { class: 'sub' }, 'None yet.')]),
      h('div', { class: 'ds-h' }, 'Shipped (opened as a copy)'), ...shipped.map(item),
      h('div', { class: 'note' }, 'Ambience is added only when the brief asks for it (AGENTS.md). Saved to presets/environments/<name>.json; a part plays it as env:<name>.'));
  }

  // ------------------------------------------------------------------ middle
  const mapCv = h('canvas', { class: 'ad-map' });
  const partsBox = h('div', { class: 'ad-parts' });
  const transport = h('div', { class: 'ad-transport' });
  const overview = h('div', { class: 'ad-over' }), headPos = h('div', { class: 'ad-head' });
  const statusBox = h('div', { class: 'rd-status' });
  const timeBox = h('div', { class: 'ad-time' });
  function drawAll() { drawLeft(); drawMid(); drawRight(); }

  function drawMid() {
    if (!P) {
      mid.replaceChildren(h('div', { class: 'ds-empty' }, h('b', {}, 'Design an ambience'),
        h('p', {}, 'Start from an environment on the left, or a blank one: a layers ambience (beds and spots made of the engine\'s primitives) or a biome (a physical world: rain on leaves, wind through obstacles, animals with their own ecology).'),
        h('p', {}, 'Place every part on the map, set its level while it plays, and tune its parameters. The engine renders each part the way stage 4 does.'),
        h('p', { class: 'sub' }, 'Nothing is written until you Save.')));
      return;
    }
    mid.replaceChildren(note ? h('div', { class: 'ds-note' }, note) : '', statusBox, transport, h('div', { class: 'ad-overwrap' }, overview, headPos),
      h('div', { class: 'ad-split' },
        h('div', { class: 'ad-mapw' }, h('div', { class: 'rd-vt' }, 'Around the listener', h('span', { class: 'sub' }, ' drag a part · rings at 1, 3, 10, 30, 100 m')), mapCv),
        h('div', { class: 'ad-partsw' }, h('div', { class: 'rd-vt' }, isBiome() ? 'Sources' : P.scene_layers ? 'Scenes' : 'Layers', h('span', { class: 'grow' }), addPartBtn()), partsBox)),
      timeBox);
    bindMap(); drawTimeline();
    drawTransport(); drawStatus(); requestAnimationFrame(() => { drawMap(); drawParts(); });
  }

  function addPartBtn() {
    if (P.scene_layers) {
      const s = h('select', { title: 'Add a scene made of this mechanism' }, h('option', { value: '' }, '＋ add…'),
        ...Object.keys(cat.scene.mechanisms).map((k) => h('option', { value: k, title: cat.scene.mechanisms[k].doc }, k)));
      s.addEventListener('change', () => {
        const k = s.value; s.value = ''; if (!k) return;
        const m = cat.scene.mechanisms[k];
        P.scene_layers.push({ name: k, gain_db: 0, scene: { calibration: { normalize: 'rms', level_db: -30 },
          timeline: [{ interaction: k, ...JSON.parse(JSON.stringify(m.defaults || {})) }] } });
        sel_ = P.scene_layers.length - 1; chR();
      });
      return s;
    }
    const s = h('select', { title: isBiome() ? 'Add a source of this kind' : 'Add a layer made of this primitive' },
      h('option', { value: '' }, '＋ add…'),
      ...(isBiome() ? cat.biome.generator_kinds : Object.keys(cat.primitives)).map((k) => h('option', { value: k }, k)));
    s.addEventListener('change', async () => {
      const k = s.value; s.value = ''; if (!k) return;
      const list = items(), taken = new Set(list.map(nameOf));
      const asked = await askName(`Name the new ${k} ${isBiome() ? 'source' : 'layer'}`, 'Name it after the real thing it is (species, surface, place, machine): "scarlet_macaw_calls", "tin_roof_rain", "far_ridge_cicadas". It becomes the stem\'s name.', k, [...taken]);
      if (!asked) return;
      const nm = asked;
      if (isBiome()) list.push(k === 'recorded' ? { name: nm, kind: k, salience: 'bed', files: [], source: '', licence: '', level_db_spl: 50, spatial: { azimuth: 0, distance: 6 } }
        : { name: nm, kind: k, salience: 'bed', gain_db: -20, spatial: { distance: 6 } });
      else {
        const ev = cat.primitives[k].event;
        list.push(Object.assign({ name: nm, primitive: k, kind: ev ? 'spot' : 'bed', gain_db: -24 }, ev ? { spatial: { azimuth: 0, elevation: 0, distance: 8 } } : {},
          k === 'sfx_hits' ? { gain_db: -6, sfx: (cat.sfx || ['thunder'])[0], hits: [{ at_s: Math.round(fromS() + 2), seconds: 3 }] } : {}));
      }
      sel_ = list.length - 1; changed({ redraw: true });
    });
    return s;
  }

  function drawStatus() {
    if (!statusBox.isConnected && !P) return;
    if (!chk) { statusBox.replaceChildren(h('span', { class: 'sub' }, 'checking…')); return; }
    statusBox.replaceChildren(...chk.problems.map((p) => h('div', { class: 'ds-p' }, '✗ ', p, fixRow(p, () => P, (c) => { P = c; chR(); }))), ...chk.rules.map((p) => h('div', { class: 'ds-r' }, '✗ ', p, fixRow(p, () => P, (c) => { P = c; chR(); }))),
      ...chk.hints.map((p) => h('div', { class: 'ds-r' }, '⚠ ', p)),
      !chk.problems.length && !chk.rules.length ? h('div', { class: 'ds-ok' }, `✓ The engine accepts it${chk.is_bed ? ' · it keeps sounding (a bed)' : ' · it is a spot (nothing keeps sounding)'}`) : '');
  }

  function drawTransport() {
    syncLayerBtns();
    if (!P) return;
    const durSel = h('select', { title: 'How long a preview the engine renders' }, ...[6, 12, 20, 30].map((d) => h('option', { value: d }, `${d} s`)));
    durSel.value = dur; durSel.addEventListener('change', () => { dur = +durSel.value; scheduleRender(10); });
    const seedIn = h('input', { type: 'number', value: seed, class: 'fk-num', title: 'The seed: the same seed renders the same events' });
    seedIn.addEventListener('change', () => { seed = Math.round(+seedIn.value) || 1; scheduleRender(10); });
    seedIn.addEventListener('keydown', (e) => e.stopPropagation());
    const monIn = h('input', { type: 'range', min: -12, max: 48, step: 1, value: monitorDb ?? 0, title: 'Listening gain: how loud the preview is played (never saved). Auto brings the bed\'s peak to -6 dBFS' });
    const monLbl = h('span', { class: 'sub mono' }, `${monitorDb == null ? '—' : (monitorDb >= 0 ? '+' : '') + monitorDb.toFixed(0)} dB${autoMon ? ' auto' : ''}`);
    monIn.addEventListener('input', () => { autoMon = false; monitorDb = +monIn.value; monLbl.textContent = `${monitorDb >= 0 ? '+' : ''}${monitorDb} dB`; applyGains(); });
    transport.replaceChildren(
      sounding() ? h('button', { class: 'primary playing', title: 'Stop everything this view is playing', onclick: stopAudio }, nodes && nodes.layer != null ? `■ Stop (${nodes.layer})` : layerPending != null ? `■ Stop (${layerPending}…)` : mixPending || filePending != null ? '■ Stop (rendering…)' : '■ Stop')
        : h('button', { class: 'primary', disabled: !R && rendering || undefined, onclick: play }, '▶ Play'),
      h('button', { disabled: rendering || undefined, onclick: render, title: 'Render every part with the engine' }, rendering ? 'Rendering…' : stale ? '⟳ Render (changed)' : '⟳ Render'),
      h('button', { disabled: !R || rendering || undefined, onclick: exportBed, title: 'Save the rendered bed as a 24-bit WAV: every part at its gain, with mutes and solo as set' }, '⇩ Export WAV'),
      check('auto', () => autoRender, (v) => { autoRender = v; if (v && stale) scheduleRender(10); }, { title: 'Render again shortly after each change (levels are heard at once either way)' }),
      check('loop', () => loop, (v) => { loop = v; if (nodes) for (const n of nodes.src) n.loop = v; }),
      durSel, h('span', { class: 'sub' }, 'seed'), seedIn, h('button', { class: 'ds-x', title: 'Another seed: the same parts, other events', onclick: () => { seed = 1 + Math.floor(Math.random() * 9999); seedIn.value = seed; scheduleRender(10); } }, '🎲'),
      h('span', { class: 'grow' }), h('span', { class: 'sub' }, 'listening'), monIn, monLbl,
      R ? h('span', { class: 'sub mono', title: 'The bed as rendered (all parts summed), before the listening gain' }, `bed ${R.bed.rms_db} dB rms / ${R.bed.peak_db} dB peak`) : '');
    drawOverview();
  }

  function drawOverview() {
    if (!R || !bufs.size) { overview.replaceChildren(h('div', { class: 'sub ad-ovnote' }, rendering ? 'rendering…' : 'Render to hear it')); return; }
    const c = h('canvas', { class: 'ad-ovc' }); overview.replaceChildren(c);
    requestAnimationFrame(() => {
      const r = c.getBoundingClientRect(), dpr = window.devicePixelRatio || 1; c.width = r.width * dpr; c.height = r.height * dpr;
      const g = c.getContext('2d'); g.setTransform(dpr, 0, 0, dpr, 0, 0);
      const W = r.width, H = r.height, n = Math.floor(W);
      items().forEach((it, i) => {
        const b = bufs.get(nameOf(it, i)); if (!b) return;
        const d = b.getChannelData(0), step = Math.max(1, Math.floor(d.length / n)), k = undb((+(it.gain_db ?? 0)) - (renderedGain.get(nameOf(it, i)) ?? 0)) * undb(monitorDb ?? 0);
        g.fillStyle = colorOf(i) + '99';
        for (let x = 0; x < n; x++) { let m = 0; for (let j = x * step; j < (x + 1) * step && j < d.length; j += 4) m = Math.max(m, Math.abs(d[j])); const y = Math.min(1, m * k) * H / 2; g.fillRect(x, H / 2 - y, 1, 2 * y); }
      });
    });
  }


  // ------------------------------------------------------------------ the timeline
  // The ambience on its own clock (the clock the score's part starts at 0): each layer's window (start_s, end_s, fade_s)
  // as a block to drag and pull, a hits layer's hits as blocks (double-click a free spot adds one), the chosen layer's
  // gain_curve drawn under it, and a biome's controls as curves. A click on the ruler is where the preview starts: the
  // engine renders from there, so the window, the curves and the hits are heard where they fall.
  let tl = null, tlLen = 60, from = null;
  const fromS = () => (from != null ? from : cb.now());
  const isHits = (it) => (it.primitive || it.type) === 'sfx_hits';
  function tlSpan() {
    let m = dur + fromS();
    for (const it of P ? items() : []) {
      for (const k of ['start_s', 'end_s']) if (typeof it[k] === 'number') m = Math.max(m, it[k]);
      for (const p of it.gain_curve || []) m = Math.max(m, p[0]);
      for (const hh of isHits(it) ? it.hits || [] : []) m = Math.max(m, (hh.at_s || 0) + (hh.seconds || 3));
    }
    for (const c of Object.values((P && P.controls) || {})) for (const p of (c && c.curve) || []) m = Math.max(m, p[0]);
    return Math.max(tlLen, Math.ceil((m + 5) / 10) * 10);
  }
  function tlLanes() {
    if (!P || P.scene_layers || (P.scene && !P.layers)) return [];
    const len = tlSpan(), lanes = [];
    items().forEach((it, i) => {
      const n = nameOf(it, i), col = colorOf(i);
      const muted = solo ? solo !== n : mutes.has(n);
      if (isBiome()) { lanes.push({ id: `p${i}`, label: n, sub: it.kind, color: col, muted, readOnly: true, blocks: [{ id: 'w', start: 0, len, locked: true }] }); return; }
      if (isHits(it)) {
        lanes.push({ id: `p${i}`, label: n, sub: `hits · ${it.sfx || 'per hit'}`, color: col, muted, fixedLen: false, minLen: 0.05,
          blocks: (it.hits || []).map((hh, j) => ({ id: j, start: +(hh.at_s || 0), len: +(hh.seconds || 3), label: hh.sfx || it.sfx || '?', sub: hh.gain_db ? `${hh.gain_db} dB` : '' })) });
      } else {
        const s0 = typeof it.start_s === 'number' ? it.start_s : 0, s1 = typeof it.end_s === 'number' ? it.end_s : len, f = +(it.fade_s ?? 2);
        lanes.push({ id: `p${i}`, label: n, sub: `${it.kind || ''} ${it.primitive || it.type || ''}`.trim(), color: col, muted, minLen: 0.5,
          blocks: [{ id: 'w', start: s0, len: s1 - s0, fadeIn: typeof it.start_s === 'number' ? f : 0, fadeOut: typeof it.end_s === 'number' ? f : 0,
            label: typeof it.start_s === 'number' || typeof it.end_s === 'number' ? '' : 'the whole time' }] });
      }
      if (i === sel_ && !isBiome()) {
        lanes.push({ id: `g${i}`, label: `${n} level`, sub: 'gain_curve dB · dbl-click removes', height: 52, color: col,
          curve: { min: -48, max: 12, unit: ' dB', zero: 0, empty: 0, minPoints: 0, points: (it.gain_curve || []).map((p) => [p[0], p[1]]) } });
      }
    });
    for (const [k, c] of Object.entries((P && P.controls) || {})) {
      if (!c || !Array.isArray(c.curve)) continue;
      const vs = c.curve.map((p) => p[1]), lo = Math.min(0, ...vs), hi = Math.max(1, ...vs);
      lanes.push({ id: `c:${k}`, label: k, sub: 'control curve', height: 46, color: '#9aa4b8', curve: { min: lo, max: hi, minPoints: 2, points: c.curve } });
    }
    return lanes;
  }
  function drawTimeline() {
    if (!P || P.scene_layers || (P.scene && !P.layers)) { timeBox.replaceChildren(); tl = null; return; }
    const len = tlSpan();
    tl = createTimeline({
      seconds: len, lanes: tlLanes(), selected: { lane: `p${sel_}`, block: null }, snap: 0.1,
      onSelect(lane, block) {
        const i = Number(String(lane).slice(1));
        if (/^p\d+$/.test(lane) && i !== sel_) { sel_ = i; drawParts(); drawMap(); drawRight(); syncTimeline(); }
        if (block != null && isHits(items()[i] || {})) hitSel = block;
      },
      onBlock(lane, b, v, moving) {
        const it = items()[Number(lane.slice(1))]; if (!it) return;
        if (isHits(it)) { const hh = it.hits[b]; hh.at_s = v.start; hh.seconds = v.len; }
        else {
          const L = tlSpan();
          if (v.start > 0.05) it.start_s = v.start; else delete it.start_s;
          if (v.start + v.len < L - 0.05) it.end_s = Math.round((v.start + v.len) * 1000) / 1000; else delete it.end_s;
          if ((it.start_s != null || it.end_s != null) && it.fade_s == null) it.fade_s = 2;
          if (it.start_s == null && it.end_s == null) delete it.fade_s;
        }
        if (!moving) changed({});
      },
      onCurve(lane, pts, moving) {
        if (lane.startsWith('c:')) { P.controls[lane.slice(2)].curve = pts.map((p) => [p[0], p[1]]); if (!moving) changed({}); return; }
        const it = items()[Number(lane.slice(1))]; if (!it) return;
        if (pts.length >= 2) it.gain_curve = pts.map((p) => [p[0], p[1]]); else delete it.gain_curve;
        if (!moving) changed({});
      },
      onDouble(lane, block, t) {
        const it = items()[Number(String(lane).slice(1))]; if (!it || !isHits(it)) return;
        if (block == null) { (it.hits = it.hits || []).push({ at_s: Math.round(t * 10) / 10, seconds: 3 }); changed({}); }
      },
      onDelete(lane, block) {
        const it = items()[Number(String(lane).slice(1))]; if (!it) return;
        if (isHits(it)) { if ((it.hits || []).length > 1) { it.hits.splice(block, 1); changed({}); } else cb.toast('A hits layer keeps at least one hit: remove the layer instead.', true); }
        else { delete it.start_s; delete it.end_s; delete it.fade_s; changed({}); }
      },
      onSeek(t) { from = Math.max(0, Math.round(t * 10) / 10); fromLbl.textContent = fmtT(from); stale = !!R; if (autoRender) scheduleRender(250); },
    });
    const lenSel = h('select', { title: 'How much of the ambience\'s clock the timeline shows' }, ...[30, 60, 120, 180, 300, 600].map((d) => h('option', { value: d, selected: d === tlLen || undefined }, fmtT(d))));
    lenSel.addEventListener('change', () => { tlLen = +lenSel.value; drawTimeline(); });
    const fromLbl = h('b', { class: 'mono' }, fmtT(fromS()));
    const it = items()[sel_];
    const win = it && !isBiome() && !isHits(it) ? h('span', { class: 'sub' }, ' · fade ',
      nIn(() => it.fade_s ?? 2, (v) => { if (it.start_s == null && it.end_s == null) return; it.fade_s = Math.max(0, +v || 0); changed({}); }, { min: 0, max: 60, step: 0.5, title: 'how long the layer rises at start_s and falls at end_s' }), ' s') : '';
    const hitsSfx = it && isHits(it) ? hitEditor(it) : '';
    timeBox.replaceChildren(h('div', { class: 'rd-vt' }, 'Timeline ', h('span', { class: 'sub' }, '(the ambience\'s own clock · drag a layer\'s block to say when it sounds, pull its edges, draw its level under it)')),
      h('div', { class: 'tlk-bar' }, h('span', { class: 'sub' }, 'preview from'), fromLbl,
        h('button', { class: 'ds-x', title: 'Preview from where the song\'s playhead is', onclick: () => { from = null; fromLbl.textContent = fmtT(fromS()); scheduleRender(10); } }, '⟲ song playhead'),
        h('span', { class: 'sub' }, 'show'), lenSel, win,
        h('span', { class: 'sub' }, '· click the ruler to preview from there · Ctrl+wheel zooms · Del clears a window')),
      tl.el, hitsSfx);
  }
  let hitSel = 0;
  function hitEditor(it) {
    const names = cat.sfx || [];
    const hits = it.hits = it.hits || [];
    if (hitSel >= hits.length) hitSel = 0;
    const hh = hits[hitSel] || {};
    const pick = (v, on) => { const s = h('select', {}, h('option', { value: '' }, '(the layer\'s)'), ...names.map((n) => h('option', { value: n, selected: n === v || undefined }, n))); s.addEventListener('change', () => on(s.value)); return s; };
    return h('div', { class: 'tlk-insp' },
      h('div', { class: 'sx-row' }, h('b', {}, 'Hits'), h('span', { class: 'sub' }, ' every hit is a one-shot from the SFX designer, placed on the clock · double-click the lane adds one'),
        h('span', { class: 'sub' }, ' layer effect '), pick(it.sfx, (v) => { if (v) it.sfx = v; else delete it.sfx; changed({}); })),
      hits.length ? h('div', { class: 'sx-row' }, h('span', { class: 'sub' }, `hit ${hitSel + 1}/${hits.length}`),
        ' at ', nIn(() => hh.at_s ?? 0, (v) => { hh.at_s = Math.max(0, +v || 0); changed({}); }, { min: 0, step: 0.1 }), ' s · length ',
        nIn(() => hh.seconds ?? 3, (v) => { hh.seconds = Math.max(0.05, +v || 3); changed({}); }, { min: 0.05, max: 60, step: 0.1 }), ' s · ',
        nIn(() => hh.gain_db ?? 0, (v) => { if (+v) hh.gain_db = +v; else delete hh.gain_db; changed({}); }, { min: -48, max: 12, step: 0.5 }), ' dB · effect ',
        pick(hh.sfx, (v) => { if (v) hh.sfx = v; else delete hh.sfx; changed({}); }),
        h('button', { class: 'ds-x', title: 'Open this effect in the SFX designer', onclick: () => cb.openDesigner && cb.openDesigner('sfx', hh.sfx || it.sfx) }, '↗ SFX designer')) : '');
  }
  function syncTimeline() {
    if (!tl) return;
    tl.set(tlLanes(), tlSpan()); tl.select(`p${sel_}`, null);
  }
  function nIn(get, set, o = {}) {
    const i = h('input', { type: 'number', class: 'fk-num', value: get(), min: o.min, max: o.max, step: o.step ?? 'any', title: o.title || '' });
    i.addEventListener('keydown', (e) => e.stopPropagation());
    i.addEventListener('change', () => set(i.value));
    return i;
  }
  const fmtT = (t) => { const m = Math.floor(t / 60), s = Math.round((t - m * 60) * 10) / 10; return `${m}:${s < 10 ? '0' : ''}${s}`; };

  // ---- the map
  const rad = (d, Rpx) => Rpx * Math.log10(1 + Math.max(0, d)) / Math.log10(1 + RMAX);
  const unrad = (r, Rpx) => Math.pow(10, (r / Rpx) * Math.log10(1 + RMAX)) - 1;
  let mapT = null;
  function placeOf(it, i) {
    const sp = it.spatial || {}, rp = R && R.parts[partIdx(nameOf(it, i))], rs = (rp && rp.spatial) || {};
    const az = sp.azimuth ?? rs.azimuth, d = sp.distance ?? rs.distance_m;
    if (az == null && d == null) return { bed: true, pan: it.pan };
    return { az: az ?? 0, d: d ?? 6, el: sp.elevation ?? 0, field: !!sp.field };
  }
  function drawMap() {
    if (!P || !mapCv.isConnected) return;
    const r = mapCv.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    mapCv.width = r.width * dpr; mapCv.height = r.height * dpr;
    const g = mapCv.getContext('2d'); g.setTransform(dpr, 0, 0, dpr, 0, 0);
    const cx = r.width / 2, cy = r.height / 2, Rpx = Math.min(cx, cy) - 18;
    if (Rpx < 10) return;
    mapT = { cx, cy, Rpx };
    g.clearRect(0, 0, r.width, r.height);
    g.strokeStyle = '#2e3035'; g.fillStyle = '#5c6580'; g.font = '10px system-ui';
    for (const d of RINGS) { const rr = rad(d, Rpx); g.beginPath(); g.arc(cx, cy, rr, 0, 7); g.stroke(); g.fillText(`${d} m`, cx + 3, cy - rr - 2); }
    g.beginPath(); g.moveTo(cx, cy - Rpx); g.lineTo(cx, cy + Rpx); g.moveTo(cx - Rpx, cy); g.lineTo(cx + Rpx, cy); g.stroke();
    g.fillText('front', cx - 12, cy - Rpx - 5); g.fillText('L', cx - Rpx - 10, cy + 3); g.fillText('R', cx + Rpx + 4, cy + 3);
    items().forEach((it, i) => {
      const pl = placeOf(it, i), col = colorOf(i), on = i === sel_, n = nameOf(it, i), heard = solo ? solo === n : !mutes.has(n);
      g.globalAlpha = heard ? 1 : 0.3;
      if (pl.bed) {                                                  // a bed with no place: all around, wide
        g.strokeStyle = col; g.lineWidth = on ? 6 : 3; g.setLineDash([2, 5]);
        const rr = rad(3 + i * 0.7, Rpx); g.beginPath(); g.arc(cx, cy, rr, 0, 7); g.stroke(); g.setLineDash([]);
        if (pl.pan != null) { const a = pl.pan * Math.PI / 2; dotAt(g, cx + Math.sin(a) * rr, cy - Math.cos(a) * rr, 5, col, false); }
        g.fillStyle = col; g.fillText(`${n} (bed)`, cx + rr * 0.72 + 4, cy - rr * 0.72);
      } else {
        const a = pl.az * Math.PI / 180, rr = rad(pl.d, Rpx), x = cx + Math.sin(a) * rr, y = cy - Math.cos(a) * rr;
        if (pl.field) { g.strokeStyle = col + '55'; g.lineWidth = 14; g.beginPath(); g.arc(cx, cy, rr, 0, 7); g.stroke(); }
        dotAt(g, x, y, on ? 9 : 7, col, on);
        g.fillStyle = '#e4e6ea'; g.fillText(`${n}${pl.el ? ` ↑${pl.el}°` : ''}`, x + 10, y + 3);
      }
      g.globalAlpha = 1;
    });
    g.fillStyle = '#e4e6ea'; g.beginPath(); g.arc(cx, cy, 6, 0, 7); g.fill();
  }
  const dotAt = (g, x, y, r, c, ring) => { g.fillStyle = c; g.beginPath(); g.arc(x, y, r, 0, 7); g.fill(); g.strokeStyle = ring ? '#fff' : '#141518'; g.lineWidth = 2; g.stroke(); };
  function bindMap() {
    mapCv.onpointerdown = (e) => {
      if (!mapT) return;
      const r = mapCv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
      let hit = -1, best = 14;
      items().forEach((it, i) => {
        const pl = placeOf(it, i); if (pl.bed) return;
        const a = pl.az * Math.PI / 180, rr = rad(pl.d, mapT.Rpx), px = mapT.cx + Math.sin(a) * rr, py = mapT.cy - Math.cos(a) * rr;
        const dd = Math.hypot(px - x, py - y); if (dd < best) { best = dd; hit = i; }
      });
      if (hit < 0) return;
      sel_ = hit; drawRight(); drawParts();
      e.preventDefault(); mapCv.setPointerCapture(e.pointerId);
      const it = items()[hit];
      const move = (ev) => {
        const dx = ev.clientX - r.left - mapT.cx, dy = mapT.cy - (ev.clientY - r.top);
        const sp = it.spatial || (it.spatial = {});
        sp.azimuth = Math.round(Math.atan2(dx, dy) * 180 / Math.PI);
        sp.distance = Math.max(0.5, Math.round(unrad(Math.min(mapT.Rpx, Math.hypot(dx, dy)), mapT.Rpx) * 10) / 10);
        drawMap();
      };
      const up = () => { mapCv.removeEventListener('pointermove', move); mapCv.removeEventListener('pointerup', up); changed(); drawRight(); };
      mapCv.addEventListener('pointermove', move); mapCv.addEventListener('pointerup', up);
    };
  }

  // ---- the parts
  function drawParts() {
    if (!P || !partsBox.isConnected) return;
    const list = items();
    partsBox.replaceChildren(...list.map((it, i) => {
      const n = nameOf(it, i), rp = R && R.parts[partIdx(n)], b = bufs.get(n);
      const g = h('input', { type: 'range', min: -70, max: 6, step: 0.5, value: it.gain_db ?? 0, title: 'Level of this part (gain_db): heard at once' });
      const gl = h('span', { class: 'mono ad-gl' }, `${(+(it.gain_db ?? 0)).toFixed(1)} dB`);
      g.addEventListener('input', () => { it.gain_db = +g.value; gl.textContent = `${(+g.value).toFixed(1)} dB`; changed({ live: true }); drawOverview(); if (sel_ === i) syncRight(); });
      const wave = h('canvas', { class: 'ad-wave' });
      if (b) requestAnimationFrame(() => drawWave(wave, b, colorOf(i)));
      const kindTxt = isBiome() ? `${it.kind || '?'} · ${it.salience || 'bed'}` : P.scene_layers ? 'scene' : `${canon(it)} · ${it.kind || (cat.primitives[canon(it)] && cat.primitives[canon(it)].event ? 'spot' : 'bed')}`;
      return h('div', { class: `ad-row${i === sel_ ? ' on' : ''}`, onclick: (e) => { if (e.target.closest('button,input')) return; sel_ = i; drawParts(); drawMap(); drawRight(); syncTimeline(); } },
        h('i', { class: 'ad-sw', style: `background:${colorOf(i)}` }),
        h('div', { class: 'ad-nm' }, h('b', {}, n), h('span', { class: 'sub' }, kindTxt)),
        h('button', { class: 'ad-ms', 'data-layer': n, title: 'Play this single layer alone', onclick: () => playLayer(i, n) }, '▶'),
        h('button', { class: `ad-ms${mutes.has(n) ? ' on' : ''}`, title: 'Mute', onclick: () => { mutes.has(n) ? mutes.delete(n) : mutes.add(n); applyGains(); drawParts(); drawMap(); } }, 'M'),
        h('button', { class: `ad-ms${solo === n ? ' on solo' : ''}`, title: 'Solo', onclick: () => { solo = solo === n ? null : n; applyGains(); drawParts(); drawMap(); } }, 'S'),
        g, gl, wave,
        h('span', { class: 'sub mono ad-lv', title: 'As rendered: rms / peak (before the listening gain)' }, rp ? `${rp.rms_db} / ${rp.peak_db}` : stale ? 'changed' : '—'),
        P.scene_layers ? '' : h('span', { class: 'ad-tools' },
          h('button', { class: 'ds-x', title: 'Move up', disabled: !i || undefined, onclick: () => { list.splice(i - 1, 0, list.splice(i, 1)[0]); sel_ = i - 1; changed({ redraw: true }); } }, '↑'),
          h('button', { class: 'ds-x', title: 'Duplicate', onclick: () => { const c = clone(it); c.name = `${n}_double`; list.splice(i + 1, 0, c); sel_ = i + 1; changed({ redraw: true }); } }, '⧉'),
          h('button', { class: 'ds-x', title: 'Remove this part', onclick: async () => { const ok = await choose('Remove part', `Remove "${n}" from this ambience?`, [{ label: 'Cancel', value: false }, { label: 'Remove', value: true, danger: true }]); if (ok) { list.splice(i, 1); sel_ = Math.max(0, Math.min(sel_, list.length - 1)); changed({ redraw: true }); } } }, '×')));
    }), list.length ? '' : h('div', { class: 'sub' }, 'No parts yet: add one above.'));
    syncLayerBtns();
  }
  function drawWave(c, b, col) {
    const r = c.getBoundingClientRect(); if (!r.width) return;
    c.width = r.width; c.height = r.height;
    const g = c.getContext('2d'), d = b.getChannelData(0), n = Math.floor(r.width), step = Math.max(1, Math.floor(d.length / n));
    let pk = 1e-9; for (let j = 0; j < d.length; j += 8) pk = Math.max(pk, Math.abs(d[j]));
    g.fillStyle = col;
    for (let x = 0; x < n; x++) { let m = 0; for (let j = x * step; j < (x + 1) * step && j < d.length; j += 4) m = Math.max(m, Math.abs(d[j])); const y = (m / pk) * r.height / 2; g.fillRect(x, r.height / 2 - y, 1, Math.max(1, 2 * y)); }
  }

  // ------------------------------------------------------------------ right: the selected part and the place
  function syncRight() { clearTimeout(syncRight.t); syncRight.t = setTimeout(drawRight, 150); }
  function drawRight() {
    if (!P) { right.replaceChildren(); return; }
    const it = items()[sel_];
    right.replaceChildren(...[card('Raw JSON', [rawJson()], { closed: true }), it ? partCard(it) : '', placeCard(), ...worldCards(), saveCard()].filter(Boolean));
  }
  const ch = () => changed(), chR = () => changed({ redraw: true });

  function placeFields(it) {
    const sp = it.spatial;
    if (!sp) return [h('div', { class: 'note' }, it.pan != null ? `A bed panned ${it.pan}.` : 'All around (a bed with no place).'),
      isBiome() ? '' : num('Pan', () => it.pan, (v) => { it.pan = v; ch(); }, { min: -1, max: 1, step: 0.05, optional: true, placeholder: 'centre' }),
      h('button', { class: 'ds-x', onclick: () => { it.spatial = { azimuth: 0, elevation: 0, distance: 6 }; chR(); } }, 'Give it a place')];
    return [num('Azimuth', () => sp.azimuth, (v) => { sp.azimuth = v; ch(); }, { min: -180, max: 180, step: 1, unit: '°', slider: true, optional: true, placeholder: 'from the engine' }),
      num('Elevation', () => sp.elevation, (v) => { sp.elevation = v; ch(); }, { min: -60, max: 90, step: 1, unit: '°', optional: true }),
      num('Distance', () => sp.distance, (v) => { sp.distance = v; ch(); }, { min: 0.3, max: 500, step: 0.1, unit: 'm', optional: true }),
      isBiome() ? check('field (spread all around at that distance)', () => !!sp.field, (v) => { sp.field = v; ch(); }) : '',
      h('button', { class: 'ds-x', onclick: () => { delete it.spatial; chR(); } }, 'Remove its place')];
  }

  function partCard(it) {
    const i = sel_, n = nameOf(it, i);
    if (P.scene_layers) {
      it.scene = it.scene || { timeline: [] };
      const len = Number((cat && cat.duration_s) || 30);
      const onCh = (structural) => (structural ? chR() : ch());
      return card(`Scene: ${n}`, [
        h('div', { class: 'rd-vt' }, 'What happens'),
        eventsEditor(it.scene, cat.scene, onCh, { seconds: len }),
        h('div', { class: 'rd-vt' }, 'Where it is'),
        motionEditor(it.scene, onCh, len),
        h('details', { class: 'sx-more' }, h('summary', {}, 'the whole scene'), treeForm(it, { onChange: ch, openDepth: 1 }))]);
    }
    if (isBiome()) {
      const doc = (p) => cat.biome.numbers[p] || null;
      const rec = it.kind === 'recorded';
      const skip = new Set(['name', 'kind', 'salience', 'gain_db', 'spatial', 'stationary', ...(rec ? ['files', 'source', 'licence', 'url'] : [])]);
      return card(`Source: ${n}`, [
        text('Name', () => it.name, (v) => { it.name = v.trim(); ch(); }),
        sel('Kind', () => it.kind, (v) => { it.kind = v; chR(); }, cat.biome.generator_kinds, { title: 'The physics: turbulence (wind past obstacles), particulate impacts (rain, hail, grains), a modal field (singing dunes, ice)' }),
        sel('Salience', () => it.salience || 'bed', (v) => { it.salience = v; ch(); }, cat.biome.salience),
        num('Level', () => it.gain_db ?? 0, (v) => { it.gain_db = v; changed({ live: true }); drawParts(); }, { min: -70, max: 6, step: 0.5, unit: 'dB', slider: true }),
        check('stationary', () => it.stationary !== false, (v) => { it.stationary = v; ch(); }),
        rec ? recordingsBox(it, 'Each file is cut into random segments, crossfaded, summed to mono and played at level_db_spl (dB SPL at 1 m), then placed by the biome like any source.') : '',
        h('div', { class: 'ds-h' }, 'Place'), ...placeFields(it),
        h('div', { class: 'ds-h' }, rec ? 'Level and segments' : 'Physics'),
        treeForm(it, { onChange: ch, skip, doc, openDepth: 1 }),
        h('div', { class: 'note' }, `Keys a ${it.kind} reads: ${(cat.biome.keys[it.kind] || []).join(', ')}. Hover a number for its unit, range and what it does.`)], { badge: it.kind });
    }
    const c = canon(it), prim = cat.primitives[c] || { params: {}, doc: '' };
    const rec = (cat.recorded || []).includes(c), stereo = (cat.stereo || []).includes(c);
    const FILE_KEYS = ['files', 'source', 'licence', 'url'];
    const params = Object.keys(prim.params);
    const skip = new Set(['name', 'primitive', 'type', 'kind', 'gain_db', 'spatial', 'pan', 'space', 'width', ...params]);
    const pf = params.filter((k) => !(rec && FILE_KEYS.includes(k))).map((k) => paramField(it, k, prim.params[k]));
    return card(`Layer: ${n}`, [
      text('Name', () => it.name, (v) => { it.name = v.trim(); ch(); }),
      sel('Primitive', () => (cat.primitives[it.primitive] ? it.primitive : c), (v) => { it.primitive = v; delete it.type; chR(); }, Object.keys(cat.primitives), { title: prim.doc }),
      h('div', { class: 'note' }, prim.doc),
      rec ? recordingsBox(it, c === 'granular_texture' ? 'Optional: without a file the cloud is made of band noise (band_hz). With files, grains are read from all of them.'
        : c === 'recorded_events' ? 'Each file is one event: scattered in time, level, varispeed, side and distance.' : 'The files become one endless bed: random segments, crossfaded, never the same twice in a row. Their stereo is kept.') : '',
      sel('Kind', () => it.kind || '', (v) => { if (v) it.kind = v; else delete it.kind; ch(); }, [['', `(default: ${prim.event ? 'spot' : 'bed'})`], ...cat.kinds.map((k) => [k, k])], { title: 'bed: steady, wide, nothing recognisable in it. spot: an event with a place of its own' }),
      num('Level', () => it.gain_db ?? 0, (v) => { it.gain_db = v; changed({ live: true }); drawParts(); }, { min: -70, max: 6, step: 0.5, unit: 'dB', slider: true }),
      h('div', { class: 'ds-h' }, 'Place'), ...placeFields(it),
      stereo ? num('Width', () => it.width, (v) => { if (v === undefined) delete it.width; else it.width = v; ch(); }, { min: 0, max: 2, step: 0.05, optional: true, placeholder: '1 (as made)', title: '0 mono · 1 the layer\'s own stereo · 2 wider' }) : '',
      h('div', { class: 'ds-h' }, `${c} parameters`, h('span', { class: 'sub' }, ' (empty = the default)')), ...pf,
      spaceBox(it, 'Space of this layer', 'A recording already holds its room: give it a space only when the place needs more than the recording has.'),
      h('div', { class: 'ds-h' }, 'Other layer keys'),
      treeForm(it, { onChange: ch, skip, openDepth: 0 }),
      h('div', { class: 'note' }, `Also read: ${cat.layer_keys.filter((k) => !skip.has(k) && !(k in it)).join(', ')}. gain_curve: [[seconds, dB], …].`)], { badge: c });
  }

  // a space (texture.space): off, or an FDN with its decay, size and mix, and a shimmer that climbs as it fades
  const SPACE = [['mix', 'Mix', '', 0, 1, 0.01, '0 dry · 1 all wash'], ['rt60_s', 'Decay (T60)', 's', 0.1, 60, 0.1, 'time to fall 60 dB'],
    ['hf_ratio', 'Top decay', '×', 0.05, 1, 0.05, 'the high end decays in this share of the T60 (air and soft walls make it short)'],
    ['predelay_ms', 'Pre-delay', 'ms', 0, 500, 1, ''], ['size', 'Size', '×', 0.25, 4, 0.05, 'scales the delay lines (1 = a room, 3 = a hall)'],
    ['diffusion', 'Diffusion', '', 0, 0.85, 0.05, ''], ['low_cut_hz', 'Low cut', 'Hz', 0, 2000, 10, 'keeps the wash off the bass'],
    ['shimmer_semitones', 'Shimmer', 'st', -24, 24, 1, '12 = the classic octave halo; 0 = off'], ['shimmer_feedback', 'Shimmer feedback', '', 0, 0.9, 0.05, '0.5 and up: the halo blooms'],
    ['shimmer_passes', 'Shimmer passes', '', 0, 4, 1, 'how many times the tail climbs']];
  function spaceBox(obj, title, hint, attach) {
    const on = !!obj.space, sp = obj.space || {};
    const set = (k, v) => { if (v === undefined) delete sp[k]; else sp[k] = v; obj.space = sp; if (attach) attach(); ch(); };
    const kids = [check(`${title}${on ? '' : ' (off)'}`, () => on, (v) => { if (v) obj.space = { rt60_s: 4, mix: 0.35 }; else delete obj.space; if (attach) attach(); chR(); }),
      h('div', { class: 'note' }, hint)];
    if (on) {
      kids.push(...SPACE.map(([k, l, u, lo, hi, st, t]) => num(l, () => sp[k], (v) => set(k, v), { min: lo, max: hi, step: st, unit: u, optional: true, placeholder: 'default', title: t })),
        h('div', { class: 'row' }, h('button', { class: 'ds-x', title: 'An octave shimmer in a long hall: the ethereal starting point', onclick: () => { Object.assign(sp, { rt60_s: 7, size: 1.6, predelay_ms: 40, mix: 0.5, shimmer_semitones: 12, shimmer_feedback: 0.5, shimmer_passes: 2, low_cut_hz: 150 }); obj.space = sp; if (attach) attach(); chR(); } }, '✦ ethereal shimmer'),
          h('button', { class: 'ds-x', onclick: () => { Object.assign(sp, { rt60_s: 1.2, size: 0.8, predelay_ms: 10, mix: 0.25, shimmer_semitones: 0, shimmer_feedback: 0 }); obj.space = sp; if (attach) attach(); chR(); } }, 'room')));
    }
    return h('div', { class: 'sx-box ad-space' }, ...kids);
  }

  // the recordings a layer or a source plays: where they come from (required), the files, a drop zone
  let filePlaying = null;
  function syncFileBtns() {
    for (const b of el.querySelectorAll('button[data-file]')) {
      const wait = filePending === b.dataset.file, on = wait || !!(filePlaying && filePlaying.file === b.dataset.file);
      b.textContent = wait ? '…' : on ? '■' : '▶'; b.title = wait ? 'Loading this file… click to cancel' : on ? 'Stop this file' : 'Hear this file as it is'; b.classList.toggle('playing', on);
    }
  }
  async function hearFile(f) {
    if (filePending === f || (filePlaying && filePlaying.file === f)) { stopAudio(); return; }
    stopAudio(); cb.stopMain();
    const my = layerSeq;
    filePending = f; drawTransport(); syncFileBtns();
    try {
      const ctx = await cb.ctx(), buf = await ctx.decodeAudioData(await api.ambience.sound(cb.pid(), f));
      if (ctx.state === 'suspended') await ctx.resume();
      if (my !== layerSeq) return;
      filePending = null;
      const s = ctx.createBufferSource(); s.buffer = buf; s.connect(ctx.monitor || ctx.destination); s.file = f; filePlaying = s;
      s.onended = () => { if (filePlaying === s) { filePlaying = null; drawTransport(); syncFileBtns(); } };
      startPreview(s);
      drawTransport(); syncFileBtns();
    } catch (e) { if (my === layerSeq) cb.toast(e.message, true); } finally {
      if (my === layerSeq && filePending === f) { filePending = null; drawTransport(); syncFileBtns(); }
    }
  }
  function recordingsBox(it, hint) {
    it.files = Array.isArray(it.files) ? it.files : [];
    const field = (k, ph) => {
      const i = h('input', { value: it[k] || '', placeholder: ph, spellcheck: 'false', class: 'sx-wide' });
      i.addEventListener('keydown', (e) => e.stopPropagation());
      i.addEventListener('input', () => { if (i.value) it[k] = i.value; else delete it[k]; cb.update(); });
      i.addEventListener('change', () => changed());          // no redraw: the next field keeps its focus
      return i;
    };
    const rows = it.files.map((f, i) => h('div', { class: 'sx-row sx-file' },
      h('button', { class: `ds-x${filePlaying && filePlaying.file === f ? ' playing' : ''}`, 'data-file': f, title: filePlaying && filePlaying.file === f ? 'Stop this file' : 'Hear this file as it is', onclick: () => hearFile(f) }, filePlaying && filePlaying.file === f ? '■' : '▶'),
      h('span', { class: 'sub', title: f }, f.split('/').pop()), h('span', { class: 'grow' }),
      h('button', { class: 'ds-x', title: 'Take this file out (it stays in the project)', onclick: () => { it.files.splice(i, 1); chR(); } }, '✕')));
    const pick = h('input', { type: 'file', accept: '.wav,.wave,.flac,.aif,.aiff,.ogg,audio/*', multiple: true, hidden: true });
    pick.addEventListener('change', () => { addRecordings(it, [...pick.files]); pick.value = ''; });
    const drop = h('div', { class: 'sx-drop', title: 'Drop recordings here, or click to choose' },
      h('b', {}, 'Drop recordings here'), h('span', { class: 'sub' }, ' or '), h('button', { class: 'ds-x', onclick: () => pick.click() }, 'choose files…'),
      h('div', { class: 'sub' }, `Kept at ${cat.sounds_dir}/${P.name || '<name>'}/ · WAV, FLAC, AIFF or OGG · up to ${cat.max_upload_mb} MB, ${Math.round(cat.max_file_s / 60)} min each`), pick);
    drop.addEventListener('dragover', (e) => { e.preventDefault(); drop.classList.add('on'); });
    drop.addEventListener('dragleave', () => drop.classList.remove('on'));
    drop.addEventListener('drop', (e) => { e.preventDefault(); drop.classList.remove('on'); addRecordings(it, [...e.dataTransfer.files]); });
    const others = Object.values(cat.sounds || {}).flat().filter((f) => !it.files.includes(f));
    const reuse = others.length ? h('select', { title: 'A recording already in the project' }, h('option', { value: '' }, `＋ a recording already in ${cat.sounds_dir}/…`),
      ...others.map((f) => h('option', { value: f }, f.slice(cat.sounds_dir.length + 1)))) : '';
    if (reuse) reuse.addEventListener('change', () => { if (reuse.value) { it.files.push(reuse.value); chR(); } });
    return h('div', { class: 'sx-box' },
      h('div', { class: 'rd-vt' }, 'Recordings'), h('div', { class: 'sub' }, 'Source and licence are required: the engine refuses a recording without them.'),
      h('label', { class: 'sx-row' }, h('span', { class: 'sx-lab' }, 'Source'), field('source', 'who recorded it, or the library and its page')),
      h('label', { class: 'sx-row' }, h('span', { class: 'sx-lab' }, 'Licence'), field('licence', 'the terms it may be used under (e.g. CC0, CC BY 4.0, own)')),
      h('label', { class: 'sx-row' }, h('span', { class: 'sx-lab' }, 'Link'), field('url', 'where the licence can be read (optional)')),
      h('div', { class: 'note' }, hint), ...rows, it.files.length ? '' : h('div', { class: 'note' }, 'No recording yet: bring one in below.'), drop, reuse);
  }
  async function addRecordings(it, files) {
    if (!files.length) return;
    if (!P.name || !/^[a-z][a-z0-9_]{1,39}$/.test(P.name)) { cb.toast('Name the ambience first (The place → Name): its recordings are kept under that name', true); return; }
    if (!String(it.source || '').trim() || !String(it.licence || '').trim()) { cb.toast('Fill in Source and Licence first: a recording is only brought in with its terms', true); return; }
    let added = 0;
    for (const f of files) {
      try {
        const r = await api.ambience.upload(cb.pid(), f, { environment: P.name, source: it.source, licence: it.licence });
        it.files.push(r.file); added++;
        cb.toast(`${f.name} → ${r.file} (${r.seconds} s, ${r.rate} Hz, ${r.channels === 1 ? 'mono' : `${r.channels} ch`}, peak ${r.peak_db} dBFS)`);
      } catch (e) { cb.toast(`${f.name}: ${e.message}`, true); }
    }
    if (added) {
      try { const pid = cat.pid; cat = await api.ambience.catalog(cb.pid()); cat.pid = pid; } catch { /* refreshed on the next open */ }
      chR();
    }
  }

  function paramField(it, k, dflt) {
    const has = k in it, reset = has ? h('button', { class: 'ds-x', title: 'Back to the default', onclick: () => { delete it[k]; chR(); } }, '×') : '';
    if (k === 'call') {
      return h('div', { class: 'ad-pf' }, sel(k, () => it[k] || '', (v) => { if (v) it[k] = v; else delete it[k]; chR(); }, [['', '(elements below)'], ...cat.calls.map((x) => [x, x])], { title: 'A call preset (presets/calls/): one animal\'s call as data' }), reset);
    }
    if (typeof dflt === 'number') return h('div', { class: 'ad-pf' }, num(k, () => it[k], (v) => { if (v === undefined) delete it[k]; else it[k] = v; ch(); }, { optional: true, placeholder: String(dflt), step: 'any' }), reset);
    if (typeof dflt === 'boolean') return h('div', { class: 'ad-pf' }, check(`${k} (default ${dflt})`, () => (has ? it[k] : dflt), (v) => { it[k] = v; ch(); }), reset);
    const show = (v) => (v == null ? '' : Array.isArray(v) && v.every((x) => typeof x === 'number') ? v.join(', ') : typeof v === 'object' ? JSON.stringify(v) : String(v));
    const inp = h('input', { value: has ? show(it[k]) : '', placeholder: dflt == null ? '(none)' : show(dflt) });
    inp.addEventListener('keydown', (e) => e.stopPropagation());
    inp.addEventListener('change', () => {
      const s = inp.value.trim();
      if (!s) { delete it[k]; ch(); return; }
      try {
        it[k] = /^[[{]/.test(s) ? JSON.parse(s) : /^-?[\d.]+(\s*,\s*-?[\d.]+)+$/.test(s) ? s.split(',').map(Number) : isFinite(+s) ? +s : s;
        inp.classList.remove('bad'); ch();
      } catch { inp.classList.add('bad'); }
    });
    return h('div', { class: 'ad-pf' }, h('label', { class: 'fk' }, h('span', { class: 'fk-l' }, k), h('span', { class: 'fk-c' }, inp)), reset);
  }

  function placeCard() {
    const kids = [
      text('Name', () => P.name, (v) => { P.name = v.trim(); cb.update(); clearTimeout(chkTimer); chkTimer = setTimeout(recheck, 300); }, { placeholder: 'lowercase_name', title: 'presets/environments/<name>.json; a part plays it as env:<name>' }),
      text('Character', () => P.character, (v) => { P.character = v; cb.update(); clearTimeout(chkTimer); chkTimer = setTimeout(recheck, 400); }, { rows: 3, placeholder: 'One sentence: the place and why these parts' }),
      !isBiome() ? text('Description', () => P.description, (v) => { P.description = v; cb.update(); }, { rows: 2 }) : '',
      text('Sources', () => P.sources, (v) => { P.sources = v; cb.update(); }, { rows: 3, lines: true, placeholder: 'One per line: the recording, paper or research note the numbers rest on' })];
    if (!isBiome() && !P.scene_layers) {
      const bl = P.blending || {};                      // attached to the preset only when something is set
      const own = () => { if (!P.blending) P.blending = bl; if (!Object.keys(bl).length) delete P.blending; };
      const lab = { high_pass_hz: ['High-pass', 'Hz', 20, 400], vocal_pocket_notch_hz: ['Vocal pocket at', 'Hz', 500, 5000], vocal_pocket_notch_db: ['Vocal pocket depth', 'dB', -12, 0], target_lufs: ['Target loudness', 'LUFS', -60, -10], overall_gain_db: ['Overall gain', 'dB', -48, 12] };
      kids.push(h('div', { class: 'ds-h' }, 'Blending (the whole bed)'),
        ...cat.blending_keys.filter((k) => k !== 'space').map((k) => { const [l, u, lo, hi] = lab[k] || [k, '', -100, 100]; return num(l, () => bl[k], (v) => { if (v === undefined) delete bl[k]; else bl[k] = v; own(); ch(); }, { min: lo, max: hi, unit: u, optional: true, placeholder: '—', step: 'any' }); }));
      kids.push(spaceBox(bl, 'Space of the whole place', 'One space every layer sits in (each part gets it too, so the stems still sum to the bed).', own));
      const atm = P.atmosphere || {};
      kids.push(h('div', { class: 'ds-h' }, 'Atmosphere', h('span', { class: 'sub' }, ' (temp_c, rh: what the calls and the air read)')),
        treeForm(atm, { onChange: () => { if (Object.keys(atm).length) P.atmosphere = atm; else delete P.atmosphere; ch(); } }));
    }
    return card('The place', kids);
  }
  function worldCards() {
    if (!isBiome()) return [];
    const keys = ['world', 'medium', 'media', 'interfaces', 'materials', 'controls', 'fauna', 'ecology', 'spatial_coupling', 'reference'];
    return keys.filter((k) => k in P).map((k) => card(k === 'controls' ? 'Controls (slow curves a number can follow)' : k[0].toUpperCase() + k.slice(1).replace('_', ' '),
      [treeForm(P[k], { onChange: ch, openDepth: 1, path: k })], { closed: k !== 'controls' }))
      .concat([h('div', { class: 'row' }, ...keys.filter((k) => !(k in P) && k !== (('media' in P) ? 'medium' : 'media')).map((k) => h('button', { class: 'ds-x', onclick: () => { P[k] = k === 'fauna' ? [] : {}; chR(); } }, `+ ${k}`)))]);
  }

  function saveCard() {
    const opts = [['none', 'Only save the preset'], ...(cat.tracks.length ? [['assign', 'Play it on a part of the score']] : []), ['add', 'Add a new environment part']];
    const kids = [sel('Then', () => then, (v) => { then = v; drawRight(); }, opts)];
    if (then === 'assign') kids.push(sel('Part', () => assignTo, (v) => { assignTo = v; }, cat.tracks.map((t) => [t.name, `${t.name} (${t.instrument})`])));
    if (then === 'add') kids.push(text('Part name', () => newPart.name, (v) => { newPart.name = v.trim(); }, { placeholder: 'e.g. rain_bed' }),
      num('From beat', () => newPart.start, (v) => { newPart.start = v; }, { min: 0, step: 1 }), num('Length', () => newPart.length, (v) => { newPart.length = v; }, { min: 1, step: 1, unit: 'beats' }));
    kids.push(h('div', { class: 'note' }, `presets/environments/${P.name || '<name>'}.json in this project; any file it replaces is backed up to .ui_backups/.`), h('div', { class: 'row' }, h('button', { title: 'Save this ambience to your own library (~/.config/music-generator/presets/), read by every project. The score is not changed.', onclick: () => save(false, 'library') }, 'Save to my library')));
    return card('Save', kids);
  }

  function rawJson() {
    return jsonBox({ get: () => P, set: (d) => { P = d; sel_ = 0; chR(); }, toast: cb.toast, example: () => api.design.example(cb.pid(), 'environment'), kind: 'environment', pid: cb.pid });
  }


  // ------------------------------------------------------------------ save
  async function save(overwrite, to) {
    if (!P) return false;
    const nm = await ensureName(P.name, P, 'ambience', cat.environments.map((x) => x.name).filter((x) => x !== openedAs));
    if (!nm) return false;
    if (nm !== P.name) { P.name = nm; drawAll(); }
    const own = !to && openedAs && openedAs === P.name && cat.environments.some((e) => e.name === P.name && e.origin === 'project');
    const body = { preset: P, overwrite: overwrite || own, to };
    if (to) { /* a library save writes the preset alone */ } else if (then === 'assign' && assignTo) body.assign = assignTo;
    if (!to && then === 'add') body.add_track = { name: newPart.name, start_beats: newPart.start, length_beats: newPart.length };
    try {
      const r = await api.ambience.save(cb.pid(), body);
      saved = JSON.stringify(P); openedAs = P.name; isNew = false;
      cb.toast(`Saved ${r.written.join(', ')}${r.note ? ` — ${r.note}` : ''}`);
      cat = null; await ensure(); drawLeft(); drawRight(); cb.update();
      await cb.onSaved({ environment: P.name, score: !!(body.assign || body.add_track) });
      return true;
    } catch (e) {
      if (/exists in (this project|your library)/.test(e.message)) {
        const ok = await choose('Replace the ambience?', `${e.message}. Replace it? The old file is backed up to .ui_backups/.`, [{ label: 'Cancel', value: false }, { label: 'Replace', value: true, primary: true }]);
        return ok ? save(true, to) : false;
      }
      cb.toast(e.message, true); return false;
    }
  }

  window.addEventListener('resize', () => { if (!el.hidden && P) { drawMap(); drawParts(); drawOverview(); } });
  return view;
}
