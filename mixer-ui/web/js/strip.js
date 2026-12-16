// strip.js - the panel for the selected part (or the master): plain-word controls, the tone curve, the effect chain.
// Every control is built from data: the effect cards come from the engine's own library (effects.json: min, max, default,
// unit, text), so a new effect in the library appears here without a line of UI code.

import { bandNode } from './audio.js';
import { SUPPORT, withDefaults } from './fx.js';
import { editedKeys } from './motion.js';
import { exportSection } from './wiring/exporter.js';
import { engineSection } from './wiring/engine.js';

const mmss = (t) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, '0')}`;

export function h(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === 'class') e.className = v;
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'style') e.style.cssText = v;
    else if (k === 'value' && tag === 'textarea') e.value = v ?? '';
    else if (v === true) e.setAttribute(k, '');
    else if (v !== false && v != null) e.setAttribute(k, v);
  }
  for (const kid of kids.flat()) if (kid != null && kid !== false) e.append(kid.nodeType ? kid : document.createTextNode(String(kid)));
  return e;
}

export const BADGE = { live: ['live', 'Heard as the render will do it'], approx: ['≈', 'Close, not identical: render to hear the real thing'],
  offline: ['render', 'Not playable in the browser: passes dry here, the render applies it'] };

export function slider(label, value, min, max, step, unit, onInput, onCommit, hint) {
  const num = h('input', { type: 'number', value: fmtNum(value), min, max, step, class: 'num' });
  const rng = h('input', { type: 'range', value, min, max, step });
  const set = (v, commit) => { v = Math.max(min, Math.min(max, +v)); rng.value = v; num.value = fmtNum(v); onInput(v); if (commit) onCommit && onCommit(); };
  rng.addEventListener('input', () => set(rng.value, false));
  rng.addEventListener('change', () => onCommit && onCommit());
  num.addEventListener('change', () => set(num.value, true));
  return h('label', { class: 'ctl', title: hint || '' }, h('span', { class: 'lbl' }, label), rng, num, h('span', { class: 'unit' }, unit || ''));
}

const fmtNum = (v) => (v == null || v === '' ? '' : Math.abs(v) >= 100 ? Math.round(v) : +(+v).toFixed(2));

// The part's spatial.object block (spatial_engine/objects.py): how big, how diffuse and how important it is. Only the
// settings touched are saved; Clear drops the block. The ambisonic, speaker and plain stereo renders act on it (stereo
// with the mix's stereo cues on); the browser preview keeps a point source, so this is heard after a render.
const OBJECT_FIELDS = [
  ['importance', 'Importance', 0, 10, 1, '', 'which parts a renderer keeps apart when it has to merge some (10 most important)'],
  ['width_deg', 'Width', 0, 360, 1, '°', 'horizontal size of the sound'],
  ['height_deg', 'Height size', 0, 360, 1, '°', 'vertical size of the sound'],
  ['depth', 'Depth', 0, 1, 0.01, '', 'size along the distance (written to the ADM file; an ambisonic field has no depth)'],
  ['diffuse', 'Diffuse', 0, 1, 0.01, '', '0 a point, 1 no direction at all'],
  ['divergence', 'Split', 0, 1, 0.01, '', '0 one source, 1 two copies at the split angle either side'],
  ['divergence_range_deg', 'Split angle', 0, 180, 1, '°', 'how far either side the split copies sit'],
];

function objectSection(o, sp) {
  const obj = Object.assign({}, sp.object || {});
  // the preview does not play the block, so an edit only marks the part changed (light), never rebuilds the audio
  const write = (extra) => { sp.object = Object.assign({}, obj); o.onChange({ spatial: Object.assign({}, sp) }, Object.assign({ light: true }, extra)); };
  const set = (k) => (x) => {
    obj[k] = k === 'importance' ? Math.round(x) : x;
    if (k === 'divergence_range_deg' && obj.divergence == null) obj.divergence = 0;
    write();
  };
  const n = Object.keys(obj).length;
  const clear = h('button', { title: 'Remove the 3-D object settings (saved as no block)', onclick: () => {
    for (const k of Object.keys(obj)) delete obj[k];
    write({ rerender: true }); o.onCommit && o.onCommit();
  } }, 'Clear');
  return h('details', { open: n > 0 }, h('summary', {}, n ? `3-D object (${n} set)` : '3-D object'),
    h('div', { class: 'note' }, 'Size, spread and importance for the immersive renders. The preview plays a point source; render to hear these.'),
    ...OBJECT_FIELDS.map(([k, label, min, max, step, unit, hint]) =>
      slider(label, obj[k] ?? (k === 'divergence_range_deg' ? 30 : 0), min, max, step, unit, set(k), o.onCommit, `spatial.object.${k}: ${hint}`)),
    n ? clear : '');
}

// ------------------------------------------------------------------------------------------------ part panel
export function renderTrack(el, o) {
  const { track: t, values: v, session, library } = o;
  el.replaceChildren();
  const p = t.preset || {};
  const where = p.path ? (p.owned ? `saved to ${p.path}` : `saved as a project override of ${p.path}`) : 'no preset: level and place are not saved';
  el.append(
    h('div', { class: 'head' },
      h('div', { class: 'swatch', style: `background:${o.color}` }),
      h('div', {}, h('b', {}, t.name), h('div', { class: 'sub' }, `${t.role || '?'} · ${t.instrument}${t.library_profile === 'recorded_wet' ? ' · recorded with its room' : ''}`)),
      h('div', { class: 'grow' }),
      h('button', { class: t._mute ? 'on' : '', title: 'Mute (preview only)', onclick: () => o.onMute() }, 'M'),
      h('button', { class: t._solo ? 'on' : '', title: 'Solo (preview only)', onclick: () => o.onSolo() }, 'S')),
    h('div', { class: 'note' }, p.character || '', h('br'), h('i', {}, where)));

  const sp = Object.assign({}, v.spatial || {});
  const setSp = (k) => (x) => { sp[k] = x; o.onChange({ spatial: Object.assign({}, sp) }, { rebuild: true }); };
  const moving = !!t.motion;
  el.append(h('details', { open: true }, h('summary', {}, 'Level and place'),
    moving ? h('div', { class: 'note' }, (t.preset || {}).kind === 'hybrids'
      ? 'This part moves (see Movement). Left/Right, Height and Distance below are its rest place. Loudness, Echo and Spread are not saved for a hybrid: its preset holds placement only.'
      : 'This part moves (see Movement): Left/Right, Height and Distance below are its rest place.') : '',
    slider('Loudness', v.gain_db ?? 0, -30, 12, 0.5, 'dB', (x) => o.onChange({ gain_db: x }), o.onCommit, 'gain_db: the part\'s level after its gain stage'),
    slider('Echo', v.send ?? 0, 0, 1, 0.01, '', (x) => o.onChange({ send: x }), o.onCommit, 'reverb: how much of the part goes to the shared room'),
    slider('Spread', v.widen ?? 0, 0, 1, 0.01, '', (x) => o.onChange({ widen: x }, { light: true }), o.onCommit, 'widen: stereo spread of the part (render only; the preview keeps its width)'),
    slider('Left ↔ Right', sp.azimuth ?? 0, -180, 180, 1, '°', setSp('azimuth'), o.onCommit, 'spatial.azimuth: 0 front, +90 right, -90 left'),
    slider('Height', sp.elevation ?? 0, -30, 90, 1, '°', setSp('elevation'), o.onCommit, 'spatial.elevation'),
    slider('Distance', sp.distance ?? 1.5, 0.5, 12, 0.1, 'm', setSp('distance'), o.onCommit, 'spatial.distance: further is quieter, darker and wetter (the engine\'s distance law)'),
    h('label', { class: 'ctl', title: 'Override sf2_dry (100% room send) vs recorded_wet (scaled by 1 - input_dryness)' },
      h('span', { class: 'lbl' }, 'Room profile'),
      h('select', { onchange: (e) => { const val = e.target.value; o.onChange({ library_profile: val, ...(val === 'sf2_dry' ? { input_dryness: 0 } : val === 'recorded_wet' ? { input_dryness: 0.75 } : {}) }, { light: true, rerender: true }); o.onCommit && o.onCommit(); } },
        ...[['auto', `auto (${t.library_profile || 'sf2_dry'})`], ['sf2_dry', 'sf2_dry (dry sample, 100% room)'], ['recorded_wet', 'recorded_wet (carries own room)']].map(([val, lbl]) => h('option', { value: val, selected: (v.library_profile || 'auto') === val }, lbl)))),
    slider('Input dryness', v.input_dryness ?? 0, 0, 1, 0.05, '', (x) => o.onChange({ input_dryness: x }, { light: true }), o.onCommit, '0 = dry sample (full room send), 0.75 = recorded wet (25% room send)')));

  el.append(objectSection(o, sp));
  el.append(movementSection(o));
  el.append(humanizeSection(o));
  el.append(toneSection(o));
  el.append(fxSection('Effects', o, {
    readOnly: [
      ...(t.fx_preset || []).map((fx, i) => ({ fx, from: 'instrument preset', key: ['fx_preset', i] })),
      ...(t.fx_shared || []).flatMap((s) => s.chain.map((fx, i) => ({ fx, from: `mix fx "${s.key}"`, key: ['fx_shared', s.key, i] }))),
    ],
    chain: v.fx_mix || [],
    setChain: (c) => o.onChange({ fx_mix: c }, { rebuild: true }),
    session, library,
  }));
  if (t.stem && t.fx_print && (t.fx_print.needed || t.fx_print.printed) && o.onPrint) el.append(printRow(t, o));
  if (o.issues && o.issues.length) {
    el.append(h('details', { open: true }, h('summary', {}, `Problems involving this part (${o.issues.length})`),
      ...o.issues.slice(0, 8).map((m) => h('div', { class: `issue k-${m.kind}`, onclick: () => o.onIssue(m) }, h('div', {}, m.text), h('div', { class: 'fix' }, m.fix)))));
  }
}

// ------------------------------------------------------------------------------------------------ movement (keyframes, sway, line, static)
function movementSection(o) {
  const { track: t, values: v } = o, m = t.motion;
  const traj = Object.assign({}, t.trajectory || {}, v.trajectory || {});
  const mode = traj.mode || (m && m.mode) || 'static';
  const keys = m ? editedKeys(m, v.keys) : [];
  const route = (o.session.space || {}).route || {};
  const setTraj = (patch, extra = {}) => {
    Object.assign(traj, patch);
    o.onChange({ trajectory: Object.assign({ mode }, traj) }, Object.assign({ rebuild: true }, extra));
  };
  const modeSel = h('select', {
    onchange: (e) => { setTraj({ mode: e.target.value }, { rerender: true }); o.onCommit && o.onCommit(); },
  }, ...['static', 'line', 'sway', 'keyframes'].map((x) => h('option', { value: x, selected: mode === x }, x)));

  const box = h('details', { open: !!m || !!v.trajectory },
    h('summary', {}, `Movement · ${keys.length ? `${keys.length} keys` : mode}`),
    h('label', { class: 'ctl' }, h('span', { class: 'lbl' }, 'Mode'), modeSel),
    h('div', { class: 'note' },
      route.hoa ? '' : h('b', {}, 'This mix does not use the ambisonic bus, so the render keeps this part still. '),
      mode === 'keyframes'
        ? `PCHIP path through keyframes.${m ? ` Fastest move ${m.max_deg_per_s ?? '?'}°/s.` : ''}`
        : mode === 'sway'
          ? 'Periodic sway around the rest place (saved to spatial.trajectory on Save).'
          : mode === 'line'
            ? 'Linear move from start to end over the whole stem.'
            : 'Static placement at the rest place.'));

  if (mode === 'sway') {
    const syncSel = h('select', { onchange: (e) => setTraj({ sync: e.target.value }) },
      ...['bars', 'hz'].map((x) => h('option', { value: x, selected: (traj.sync || 'bars') === x }, x)));
    box.append(
      h('label', { class: 'ctl' }, h('span', { class: 'lbl' }, 'Rate unit'), syncSel),
      slider('Rate', traj.rate ?? 0.25, 0.02, 8, 0.02, traj.sync === 'hz' ? 'Hz' : '/bar', (x) => setTraj({ rate: x }), o.onCommit),
      slider('Azimuth ±', traj.depth_az ?? 25, 0, 180, 1, '°', (x) => setTraj({ depth_az: x }), o.onCommit),
      slider('Elevation ±', traj.depth_el ?? 0, 0, 45, 1, '°', (x) => setTraj({ depth_el: x }), o.onCommit),
      slider('Distance ±', traj.depth_dist ?? 0, 0, 5, 0.1, 'm', (x) => setTraj({ depth_dist: x }), o.onCommit),
    );
  } else if (mode === 'line') {
    const sp = v.spatial || {};
    box.append(
      slider('Start Az', traj.start_azimuth ?? sp.azimuth ?? 0, -180, 180, 1, '°', (x) => setTraj({ start_azimuth: x }), o.onCommit),
      slider('End Az', traj.end_azimuth ?? sp.azimuth ?? 0, -180, 180, 1, '°', (x) => setTraj({ end_azimuth: x }), o.onCommit),
      slider('Start El', traj.start_elevation ?? sp.elevation ?? 0, -30, 90, 1, '°', (x) => setTraj({ start_elevation: x }), o.onCommit),
      slider('End El', traj.end_elevation ?? sp.elevation ?? 0, -30, 90, 1, '°', (x) => setTraj({ end_elevation: x }), o.onCommit),
      slider('Start Dist', traj.start_distance ?? sp.distance ?? 1.5, 0.5, 12, 0.1, 'm', (x) => setTraj({ start_distance: x }), o.onCommit),
      slider('End Dist', traj.end_distance ?? sp.distance ?? 1.5, 0.5, 12, 0.1, 'm', (x) => setTraj({ end_distance: x }), o.onCommit),
    );
  }

  for (const k of keys) {
    const at = k.anchor.section ? `${k.anchor.section}${k.anchor.bar ? ` bar ${k.anchor.bar}` : ''}` : k.anchor.bar ? `bar ${k.anchor.bar}` : `${k.t}s`;
    const set = (ax) => (x) => o.onKey(k.index, { [ax]: x });
    const near = o.now && Math.abs(o.now() - k.t) < 0.05;
    box.append(h('div', { class: `keyrow ${near ? 'here' : ''}` },
      h('div', { class: 'keyhead' }, h('b', {}, `Key ${k.index + 1}`), ` · ${at} · ${mmss(k.t)}`, h('div', { class: 'grow' }),
        h('button', { title: 'Move the playhead to this key', onclick: () => o.onGo(k.t) }, 'Go')),
      slider('Left ↔ Right', k.azimuth, -180, 180, 1, '°', set('azimuth'), o.onCommit, `keyframes[${k.index}].azimuth`),
      slider('Height', k.elevation, -30, 90, 1, '°', set('elevation'), o.onCommit, `keyframes[${k.index}].elevation`),
      slider('Distance', k.distance, 0.5, 12, 0.1, 'm', set('distance'), o.onCommit, `keyframes[${k.index}].distance`)));
  }
  return box;
}

// ------------------------------------------------------------------------------------------------ humanize & ensemble
function humanizeSection(o) {
  const { track: t, values: v, session } = o;
  const opts = (session && session.humanize_options) || { presets: ['tight', 'natural', 'loose', 'rubato', 'punchy', 'bouncy'], pockets: [] };
  const hc = Object.assign({}, t.humanize_cfg || {}, v.humanize_cfg || {});
  const setHC = (patch, commitNow = true, extra = {}) => {
    Object.assign(hc, patch);
    o.onChange({ humanize_cfg: Object.assign({}, hc) }, Object.assign({ light: true }, extra));
    if (commitNow && o.onCommit) o.onCommit();
  };

  const presetSel = h('select', { onchange: (e) => setHC({ humanize: e.target.value || null }) },
    h('option', { value: '' }, '(score default)'),
    ...(opts.presets || []).map((p) => h('option', { value: p, selected: hc.humanize === p }, p)));
  const pocketSel = h('select', { onchange: (e) => setHC({ pocket: e.target.value || null }) },
    h('option', { value: '' }, '(none)'),
    ...(opts.pockets || []).map((p) => h('option', { value: p, selected: hc.pocket === p }, p)));
  const coupChk = h('input', { type: 'checkbox', checked: !!hc.coupling, onchange: (e) => setHC({ coupling: e.target.checked }) });

  const ens = (typeof hc.ensemble === 'object' && hc.ensemble) ? hc.ensemble : null;
  const ensChk = h('input', {
    type: 'checkbox',
    checked: !!ens,
    onchange: (e) => setHC({ ensemble: e.target.checked ? { players: 4, spread_cents: 8, spread_ms: 12, vel_spread: 8 } : null }, true, { rerender: true }),
  });

  const box = h('details', {},
    h('summary', {}, `Humanize & Ensemble${hc.humanize ? ` · ${hc.humanize}` : ''}`),
    h('div', { class: 'note' }, 'Saved to the score track on Save; heard after Render.'),
    h('label', { class: 'ctl' }, h('span', { class: 'lbl' }, 'Preset'), presetSel),
    slider('Swing', hc.swing ?? 0.5, 0.5, 0.75, 0.01, '', (x) => setHC({ swing: x }, false), o.onCommit, 'track.swing (0.5 = straight, 0.67 = triplet)'),
    h('label', { class: 'ctl' }, h('span', { class: 'lbl' }, 'Pocket'), pocketSel),
    h('label', { class: 'row' }, coupChk, ' Ensemble phase coupling'),
    h('label', { class: 'row' }, ensChk, ' Section ensemble (multi-player)'),
  );

  if (ens) {
    const setEns = (patch) => setHC({ ensemble: Object.assign({}, ens, patch) }, false);
    box.append(
      slider('Players', ens.players ?? 4, 2, 24, 1, '', (x) => setEns({ players: Math.round(x) }), o.onCommit),
      slider('Detune', ens.spread_cents ?? 8, 0, 40, 0.5, 'ct', (x) => setEns({ spread_cents: x }), o.onCommit),
      slider('Timing', ens.spread_ms ?? 12, 0, 50, 1, 'ms', (x) => setEns({ spread_ms: x }), o.onCommit),
      slider('Velocity', ens.vel_spread ?? 8, 0, 30, 1, '', (x) => setEns({ vel_spread: x }), o.onCommit),
    );
  }
  return box;
}

// ------------------------------------------------------------------------------------------------ the room over time
function roomSection(o) {
  const s = o.session, sp = s.space || {}, scenes = o.scenes || [];
  const route = sp.route || {};
  const box = h('details', { open: true }, h('summary', {}, `Room over time · ${scenes.length} rooms`),
    h('div', { class: 'note' },
      route.hoa ? '' : h('b', {}, 'This mix does not use the ambisonic bus: the render keeps one room. '),
      `The space "${sp.name}" changes as the piece goes: each room fades in over its time and replaces the one before. `,
      'Decay marked "auto" is worked out by the engine from the box and its materials (Eyring), so a new size changes it at the next render. ',
      sp.path ? h('i', {}, `Saved to ${sp.path}.`) : ''));
  scenes.forEach((sc, i) => {
    const key = sc.index == null ? 'base' : sc.index, g = sc.geometry, set = (k) => (x) => o.onScene(key, { [k]: x });
    const mats = sc.materials ? Object.entries(sc.materials).map(([a, b]) => `${a} ${b}`).join(', ') : '';
    const here = o.current === i;
    box.append(h('div', { class: `keyrow ${here ? 'here' : ''}` },
      h('div', { class: 'keyhead' }, h('b', {}, i === 0 ? `Start: ${sc.label}` : sc.label), ` · ${mmss(sc.start_s)}`, h('div', { class: 'grow' }),
        h('button', { title: 'Move the playhead here', onclick: () => o.onGo(sc.start_s + (sc.fade_s || 0)) }, 'Go')),
      h('div', { class: 'sub' }, `Decay ${sc.rt60 ?? '?'} s${sc.auto ? ' (auto)' : ''}${sc.resized ? ' → worked out again on save' : ''} · pre-delay ${sc.pre_delay_ms ?? '?'} ms`,
        g ? ` · ${g.width_m}×${g.depth_m}×${g.height_m} m` : '', mats ? ` · ${mats}` : ''),
      i > 0 ? slider('Fade in', sc.fade_s, 0.05, 8, 0.05, 's', set('transition_s'), o.onCommit, `scenes[${sc.index}].transition_s`) : '',
      sc.level_db != null ? slider('Tail level', sc.level_db, -40, 0, 0.5, 'dB', set('level_db'), o.onCommit, 'late.level_db: how loud the room\'s tail is') : '',
      sc.hf_decay != null ? slider('Tail darkness', sc.hf_decay, 0.05, 1.5, 0.01, '', set('hf_decay'), o.onCommit, 'late.hf_decay: lower = the highs die sooner') : '',
      g ? slider('Width', g.width_m, 1, 400, 0.5, 'm', set('width_m'), o.onCommit, 'geometry.width_m') : '',
      g ? slider('Length', g.depth_m, 1, 1000, 1, 'm', set('depth_m'), o.onCommit, 'geometry.depth_m') : '',
      g ? slider('Height', g.height_m, 1, 200, 0.5, 'm', set('height_m'), o.onCommit, 'geometry.height_m') : ''));
  });
  return box;
}

// ------------------------------------------------------------------------------------------------ master panel
export function renderMaster(el, o) {
  const { session: s } = o;
  el.replaceChildren();
  const ms = (s.mix || {}).mastering || {};
  el.append(
    h('div', { class: 'head' }, h('div', { class: 'swatch', style: 'background:#fff' }), h('div', {}, h('b', {}, 'Master'),
      h('div', { class: 'sub' }, `target ${(s.master || {}).lufs ?? '?'} LUFS, peak ${(s.master || {}).true_peak ?? '?'} dBTP, tone ${(s.master || {}).tone || 'neutral'}`))),
    h('div', { class: 'note' }, (s.mix || {}).character || '', h('br'),
      h('i', {}, `Room: ${(s.space || {}).name || '—'} (${(s.space || {}).rt60 ?? '?'} s on the stereo route${((s.space || {}).scenes || []).length > 1 ? '; it changes over time, below' : ''}). Like the render, the preview raises the mix to the LUFS target and limits at the peak ceiling; it learns the mix's loudness over the first seconds of play.`)),
    h('details', { open: true }, h('summary', {}, 'Listening'),
      slider('Preview volume', o.volume, 0, 1.5, 0.01, '', o.onVolume, null, 'preview only; never saved'),
      o.onMatchLoudness ? h('label', { class: 'chk', title: 'On: the preview plays at the loudness the render delivers (the gain to the LUFS target, then the limiter). Off: the raw mix, limited only. Preview only; never saved.' },
        h('input', { type: 'checkbox', checked: o.matchLoudness, onchange: (e) => o.onMatchLoudness(e.target.checked) }), 'Match the render\'s loudness') : '',
      o.onStagePreview ? h('div', { class: 'row' },
        h('button', { title: 'Audition 4 s of stems through spaudiopy StereoStageBus virtual mics + shared room', onclick: o.onStagePreview }, '▶ Stage Preview (spaudiopy)')) : ''));
  if ((o.scenes || []).length > 1) el.append(roomSection(o));
  el.append(fxSection('Master effects', o, { readOnly: [], chain: o.masterChain, setChain: o.onMasterChain, session: s, library: o.library }));
  el.append(exportSection(o), engineSection(o));
  el.append(h('div', { class: 'note' }, `High-pass ${ms.highpass_hz ?? 24} Hz · glue ${ms.glue ? `${ms.glue.ratio}:1 at ${ms.glue.threshold_db} dB` : 'off'} · mix preset ${(s.mix || {}).path || '—'}`));
}

// ------------------------------------------------------------------------------------------------ tone (EQ)
const FMIN = 20, FMAX = 20000, GMAX = 18;
function toneSection(o) {
  const { track: t, values: v } = o;
  const bands = (v.eq_mix || []).map((b) => Object.assign({}, b));
  const cv = h('canvas', { class: 'eq' });
  const list = h('div', { class: 'bands' });
  const fixed = [...((t.role_chain || {}).eq || []), ...(t.eq_preset || [])];
  const commit = (rebuild = true) => o.onChange({ eq_mix: bands.map((b) => Object.assign({}, b)) }, { rebuild });
  const fx = (f) => Math.log(f / FMIN) / Math.log(FMAX / FMIN);
  const freqs = new Float32Array(200).map((_, i) => FMIN * Math.pow(FMAX / FMIN, i / 199));
  function response(bs) {
    const out = new Float32Array(200), mag = new Float32Array(200), ph = new Float32Array(200);
    for (const b of bs) { if (b._bypass) continue; bandNode(o.ctx, b).getFrequencyResponse(freqs, mag, ph); for (let i = 0; i < 200; i++) out[i] += 20 * Math.log10(mag[i] + 1e-9); }
    return out;
  }
  function draw() {
    const k = window.devicePixelRatio || 1, W = cv.width = cv.clientWidth * k, H = cv.height = 140 * k, g = cv.getContext('2d');
    const Y = (db) => H / 2 - db / GMAX * (H / 2 - 6 * k);
    g.fillStyle = '#141518'; g.fillRect(0, 0, W, H);
    g.strokeStyle = '#2e3035'; g.fillStyle = '#5d6683'; g.font = `${9 * k}px system-ui`;
    for (const f of [50, 100, 200, 500, 1000, 2000, 5000, 10000]) { const x = fx(f) * W; g.beginPath(); g.moveTo(x, 0); g.lineTo(x, H); g.stroke(); g.fillText(f >= 1000 ? `${f / 1000}k` : f, x + 2, H - 3); }
    for (const [name, lo, hi] of [['body', 80, 250], ['mud', 250, 500], ['voice', 1000, 2000], ['presence', 2000, 4000], ['air', 8000, 16000]]) g.fillText(name, fx(Math.sqrt(lo * hi)) * W - 10 * k, 10 * k);
    g.beginPath(); g.moveTo(0, Y(0)); g.lineTo(W, Y(0)); g.stroke();
    if (!o.ctx) return;
    const line = (arr, col, w) => { g.strokeStyle = col; g.lineWidth = w * k; g.beginPath(); arr.forEach((d, i) => { const x = i / 199 * W; i ? g.lineTo(x, Y(d)) : g.moveTo(x, Y(d)); }); g.stroke(); g.lineWidth = 1; };
    const a = response(fixed), b = response(bands);
    line(a, '#5d6683', 1); line(b, o.color, 1.5); line(a.map((x, i) => x + b[i]), '#ffffff', 1.2);
    bands.forEach((bd) => { const x = fx(bd.f) * W, y = Y(['hp', 'lp'].includes(bd.type) ? 0 : (bd.gain || 0)); g.fillStyle = bd._bypass ? '#555' : o.color; g.beginPath(); g.arc(x, y, 5 * k, 0, 7); g.fill(); });
  }
  let drag = null;
  cv.addEventListener('pointerdown', (e) => {
    const r = cv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    drag = bands.find((b) => Math.hypot(fx(b.f) * r.width - x, (['hp', 'lp'].includes(b.type) ? r.height / 2 : r.height / 2 - (b.gain || 0) / GMAX * (r.height / 2 - 6)) - y) < 10);
    if (drag) cv.setPointerCapture(e.pointerId);
  });
  cv.addEventListener('pointermove', (e) => {
    if (!drag) return;
    const r = cv.getBoundingClientRect();
    drag.f = Math.round(FMIN * Math.pow(FMAX / FMIN, Math.max(0, Math.min(1, (e.clientX - r.left) / r.width))));
    if (!['hp', 'lp'].includes(drag.type)) drag.gain = +Math.max(-GMAX, Math.min(GMAX, ((r.height / 2 - (e.clientY - r.top)) / (r.height / 2 - 6)) * GMAX)).toFixed(1);
    draw(); rows();
  });
  cv.addEventListener('pointerup', () => { if (drag) commit(); drag = null; });
  cv.addEventListener('wheel', (e) => {
    const r = cv.getBoundingClientRect(), x = e.clientX - r.left;
    const b = bands.find((bb) => Math.abs(fx(bb.f) * r.width - x) < 12);
    if (!b) return;
    e.preventDefault(); b.q = +Math.max(0.2, Math.min(12, (b.q || 1) * (e.deltaY > 0 ? 0.9 : 1.1))).toFixed(2); draw(); rows(); commit();
  }, { passive: false });
  function rows() {
    list.replaceChildren(...bands.map((b, i) => h('div', { class: 'band' },
      h('select', { onchange: (e) => { b.type = e.target.value; draw(); commit(); } },
        ...['hp', 'lowshelf', 'peak', 'notch', 'highshelf', 'lp'].map((ty) => h('option', { value: ty, selected: ty === b.type }, { hp: 'low cut', lp: 'high cut', peak: 'bell', notch: 'notch', lowshelf: 'low shelf', highshelf: 'high shelf' }[ty]))),
      h('input', { type: 'number', class: 'num', value: b.f, min: 20, max: 20000, title: 'Hz', onchange: (e) => { b.f = +e.target.value; draw(); commit(); } }), 'Hz',
      ['hp', 'lp'].includes(b.type) ? '' : [h('input', { type: 'number', class: 'num', value: b.gain || 0, step: 0.5, title: 'dB', onchange: (e) => { b.gain = +e.target.value; draw(); commit(); } }), 'dB'],
      h('input', { type: 'number', class: 'num', value: b.q ?? '', step: 0.1, placeholder: 'Q', title: 'Q (width)', onchange: (e) => { b.q = e.target.value === '' ? undefined : +e.target.value; draw(); commit(); } }),
      h('button', { title: 'remove', onclick: () => { bands.splice(i, 1); draw(); rows(); commit(); } }, '×'))));
  }
  const add = (b) => () => { bands.push(b); draw(); rows(); commit(); };
  const wrap = h('details', { open: true }, h('summary', {}, 'Tone'),
    h('div', { class: 'note' }, 'Grey: the role chain and the preset (fixed). Colour: this part\'s own tone (saved to the mix preset\'s inst_eq). White: both. Drag a dot; wheel over it to narrow or widen.'),
    cv, h('div', { class: 'row' },
      h('button', { onclick: add({ type: 'hp', f: 80 }) }, '+ Low cut'), h('button', { onclick: add({ type: 'peak', f: 350, gain: -3, q: 1 }) }, '+ Dip'),
      h('button', { onclick: add({ type: 'peak', f: 3000, gain: 2, q: 1 }) }, '+ Lift'), h('button', { onclick: add({ type: 'lp', f: 12000 }) }, '+ High cut')),
    list);
  requestAnimationFrame(() => { draw(); rows(); });
  new ResizeObserver(draw).observe(cv);
  return wrap;
}

// ------------------------------------------------------------------------------------------------ effects
function fxSection(title, o, { readOnly, chain, setChain, session, library }) {
  const work = (chain || []).map((x) => Object.assign({}, x));
  const body = h('div', {});
  const save = () => setChain(work.map((x) => Object.assign({}, x)));
  const groups = { live: [], approx: [], offline: [] };
  for (const name of Object.keys(library.effects).sort()) groups[SUPPORT[name] || 'offline'].push(name);
  const addSel = h('select', { onchange: (e) => {
    if (!e.target.value) return;
    const [kind, name] = e.target.value.split(':');
    if (kind === 'fx') work.push({ type: name });
    else for (const step of library.chains[name].chain) work.push(chainStep(step, session, o.now ? o.now() : 0));
    e.target.value = ''; save(); draw();
  } },
  h('option', { value: '' }, '+ Add an effect…'),
  ...Object.entries(groups).map(([k, names]) => h('optgroup', { label: { live: 'Heard live', approx: 'Close in preview', offline: 'Render only' }[k] },
    ...names.map((n) => h('option', { value: `fx:${n}`, title: library.effects[n].character || '' }, n.replace(/_/g, ' '))))),
  h('optgroup', { label: 'Ready-made chains (placed at the current section)' },
    ...Object.entries(library.chains).map(([n, c]) => h('option', { value: `chain:${n}`, title: c.character }, n.replace(/_/g, ' ')))));
  function draw() {
    body.replaceChildren(
      ...readOnly.map(({ fx, from }) => card(fx, { from, readOnly: true, onBypass: () => { fx._bypass = !fx._bypass; o.onPreviewBypass && o.onPreviewBypass(); draw(); } })),
      ...work.map((fx, i) => card(fx, {
        onChange: () => save(),
        onBypass: () => { fx._bypass = !fx._bypass; save(); draw(); },
        onRemove: () => { work.splice(i, 1); save(); draw(); },
        onUp: i > 0 ? () => { [work[i - 1], work[i]] = [work[i], work[i - 1]]; save(); draw(); } : null,
      })),
      work.length || readOnly.length ? '' : h('div', { class: 'note' }, 'Dry: no effects on this part. That is a choice too — AGENTS.md asks for a written reason in the fx plan.'),
      addSel);
  }
  function card(fx, a) {
    const meta = library.effects[fx.type] || { params: {} };
    const sup = SUPPORT[fx.type] || 'offline', [btxt, btitle] = BADGE[sup];
    const full = withDefaults(fx, library);
    const params = h('div', { class: 'params' });
    if (!a.readOnly) {
      for (const [k, m] of Object.entries(meta.params || {})) params.append(paramCtl(k, m, full[k], (val) => { if (val === undefined) delete fx[k]; else fx[k] = val; a.onChange(); }));
      const secs = session.sections || [];
      params.append(h('div', { class: 'when' }, h('span', { class: 'lbl' }, 'When'),
        h('input', { type: 'number', class: 'num', step: 0.1, min: 0, placeholder: 'start', value: fx.start_s ?? '', title: 'start_s', onchange: (e) => { setOrDel(fx, 'start_s', e.target.value); a.onChange(); } }), '→',
        h('input', { type: 'number', class: 'num', step: 0.1, min: 0, placeholder: 'end', value: fx.end_s ?? '', title: 'end_s (empty: to the end)', onchange: (e) => { setOrDel(fx, 'end_s', e.target.value); a.onChange(); } }), 's',
        secs.length ? h('select', { title: 'take the times from a section', onchange: (e) => { const s = secs[+e.target.value]; if (s) { fx.start_s = +s.start_s.toFixed(2); if (s.end_s != null) fx.end_s = +(+s.end_s).toFixed(2); a.onChange(); draw(); } } },
          h('option', { value: '' }, 'section…'), ...secs.map((s, i) => h('option', { value: i }, s.name))) : ''));
      params.append(paramCtl('mix', library.common.mix, full.mix, (val) => { if (val === undefined) delete fx.mix; else fx.mix = val; a.onChange(); }));
    }
    return h('div', { class: `fx ${fx._bypass ? 'off' : ''}` },
      h('div', { class: 'fxhead' },
        h('b', { title: meta.character || '' }, fx.type.replace(/_/g, ' ')),
        h('span', { class: `badge ${sup}`, title: btitle }, btxt),
        a.from ? h('span', { class: 'from' }, a.from) : '',
        h('div', { class: 'grow' }),
        h('button', { title: a.readOnly ? 'Bypass in the preview only' : 'Bypass (preview only; a bypassed effect is not saved)', class: fx._bypass ? 'on' : '', onclick: a.onBypass }, '⏻'),
        a.onUp ? h('button', { title: 'Move up', onclick: a.onUp }, '↑') : '',
        a.onRemove ? h('button', { title: 'Remove', onclick: a.onRemove }, '×') : ''),
      a.readOnly ? h('div', { class: 'note' }, summary(fx, meta)) : params);
  }
  draw();
  return h('details', { open: true }, h('summary', {}, title), body);
}

// "Print for preview" (docs/LIVE-PLUGINS.md): the engine runs the whole chain once, VST3s and Python-only plugins too,
// and the page plays that file with its own effects off. The render never uses the print.
function printRow(t, o) {
  const p = t.fx_print;
  const what = p.offline.length ? `The page passes ${p.offline.map((x) => x.replace(/^plugin:/, '')).join(', ')} dry.` : '';
  const said = !p.printed ? `${what} Print it to hear the whole chain while you mix.`
    : p.current ? (p.off ? 'Printed, but the page is playing its own effects.' : 'Playing the print: the engine\'s sound of this chain.')
      : 'The print is out of date (the stem, chain or a plugin changed). The page plays its own effects until you print again.';
  return h('details', { open: true }, h('summary', {}, 'Print for preview'),
    h('div', { class: 'note' }, said.trim()),
    h('div', { class: 'row' },
      h('button', { title: 'Run this part\'s stem through its effects in the engine, once', onclick: () => o.onPrint(t, 'print') }, p.printed ? 'Print again' : 'Print the chain'),
      p.printed && p.current ? h('button', { class: p.off ? '' : 'on', title: 'Switch between the print and the page\'s own effects', onclick: () => o.onPrint(t, 'toggle') }, p.off ? 'Play the print' : 'Play page effects') : '',
      p.printed ? h('button', { title: 'Delete the print', onclick: () => o.onPrint(t, 'clear') }, 'Clear') : ''));
}

function setOrDel(o, k, v) { if (v === '' || v == null) delete o[k]; else o[k] = +v; }

function summary(fx, meta) {
  return Object.keys(meta.params || {}).filter((k) => fx[k] != null).map((k) => `${k} ${Array.isArray(fx[k]) ? fx[k].join(',') : fx[k]}${meta.params[k].unit || ''}`).join(' · ')
    + (fx.start_s != null || fx.end_s != null ? ` · ${fx.start_s ?? 0}–${fx.end_s ?? 'end'} s` : '');
}

export function paramCtl(k, m, val, set) {
  const title = `${k}: ${m.text || ''}`;
  if (m.choices) return h('label', { class: 'ctl', title }, h('span', { class: 'lbl' }, k.replace(/_/g, ' ')),
    h('select', { onchange: (e) => set(e.target.value) }, ...m.choices.map((c) => h('option', { value: c, selected: c === val }, c))));
  if (m.type === 'list' || Array.isArray(val)) return h('label', { class: 'ctl', title }, h('span', { class: 'lbl' }, k.replace(/_/g, ' ')),
    h('input', { type: 'text', value: (val || []).join(', '), onchange: (e) => set(e.target.value.split(',').map((x) => +x.trim()).filter((x) => !isNaN(x))) }));
  if (m.type === 'object' || m.type === 'string' || m.min == null) {
    const txt = val == null ? '' : (typeof val === 'object' ? JSON.stringify(val) : String(val));
    return h('label', { class: 'ctl', title }, h('span', { class: 'lbl' }, k.replace(/_/g, ' ')),
      h('input', { type: 'text', value: txt, placeholder: m.default == null ? 'none' : '', onchange: (e) => {
        const s = e.target.value.trim();
        if (!s) return set(undefined);
        try { set(m.type === 'string' ? s : JSON.parse(s)); e.target.classList.remove('bad'); } catch { e.target.classList.add('bad'); }
      } }));
  }
  const step = Number.isInteger(m.min) && Number.isInteger(m.max) && Number.isInteger(m.default) ? 1 : (m.max - m.min) / 200;
  return slider(k.replace(/_/g, ' '), val ?? m.default ?? m.min, m.min, m.max, step, m.unit, (v) => set(v), null, title);
}

// a library chain step -> one of our chain entries, timed to the section under the playhead (`relative` chains use
// 'from'/'to' as fractions of their span)
export function chainStep(step, session, now) {
  const s = (session.sections || []).find((x) => now >= x.start_s && (x.end_s == null || now < x.end_s)) || { start_s: 0, end_s: session.duration_s };
  const span = (s.end_s ?? session.duration_s) - s.start_s;
  const out = Object.assign({}, step);
  if ('from' in out || 'to' in out) {
    out.start_s = +(s.start_s + (out.from ?? 0) * span).toFixed(2);
    out.end_s = +(s.start_s + (out.to ?? 1) * span).toFixed(2);
    delete out.from; delete out.to;
  }
  return out;
}
