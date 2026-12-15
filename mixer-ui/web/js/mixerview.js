// mixerview.js - the Mixer tab (the console): one strip per part and the master, with live meters.
//
// A strip edits what the part panel edits (Level = gain_db, Left/Right = spatial.azimuth, Echo = send, Spread = widen),
// through the same undoable edit, so the mixer, the stage and the panel never disagree. Meters are post-chain: RMS as the
// bar, the sample peak as a line that holds for PEAK_HOLD_S and then falls at PEAK_FALL_DB_S, and the held peak as a
// number. The console's own view (narrow or wide strips, which kind of part to show, strips hidden) is kept in the
// browser, not in the project.
//   strip   colour, name and kind; the part's tone and effects (opens the FX tab); L·R, Echo, Spread; the fader with
//           its dB scale and meter; the level as a number (click to type one); M, S, and × to hide the strip
//   keys    the fader takes arrows (0.5 dB) and double-click (back to 0 dB)
//   buses   + Aux, + Group and + VCA add a bus strip after the parts (routing.js): its level, mute, where it goes, its
//           room (an aux) and × to remove it. A part's Route button opens the routing panel under the console: its
//           group, VCA, a send per aux or group and its ducking. Groups, VCAs, sends, aux rooms and the bus effects the
//           fast preview has play here (routing.previewGraph); ducking and the other effects are heard in a render.
//   bus fx  an aux or a group's FX button opens its effect rack under the console (busfx.js): add, reorder, remove and
//           set each effect from the fx library, its key (a part or a bus), and the bus's own sends; one undo step each

import { h } from './strip.js';
import * as R from './routing.js';
import { busFxPanel } from './busfx.js';
import { palette } from './theme.js';

export const METER = { floor_db: -60, peak_hold_s: 1.5, peak_fall_db_s: 20, hot_db: -1 };
const FADER = { min: -30, max: 12 }, SCALE = [12, 6, 0, -6, -12, -18, -24, -30], PREFS_KEY = 'mixer.console';

export function meterState() { return { peak: -100, held: -100, heldAt: 0, rms: -100, max: -100, last: 0 }; }

// advance a meter by one frame: m = meterState(), v = {rms, peak} in dBFS
export function stepMeter(m, v, now) {
  const dt = m.last ? Math.min(0.2, (now - m.last) / 1000) : 1 / 60;
  m.last = now;
  m.rms = v.rms > m.rms ? v.rms : m.rms + (v.rms - m.rms) * 0.25;
  if (v.peak >= m.held) { m.held = v.peak; m.heldAt = now; }
  else if (now - m.heldAt > METER.peak_hold_s * 1000) m.held = Math.max(v.peak, m.held - METER.peak_fall_db_s * dt);
  m.max = Math.max(m.max, v.peak);
  return m;
}

export function drawMeter(cv, m, vertical = true) {
  const k = window.devicePixelRatio || 1, w = cv.clientWidth, hh = cv.clientHeight;
  if (!w || !hh) return;
  if (cv.width !== Math.round(w * k) || cv.height !== Math.round(hh * k)) { cv.width = Math.round(w * k); cv.height = Math.round(hh * k); }
  const g = cv.getContext('2d'); g.setTransform(k, 0, 0, k, 0, 0);
  const P = palette(), L = vertical ? hh : w, f = (db) => Math.max(0, Math.min(1, (db - METER.floor_db) / -METER.floor_db));
  g.fillStyle = P.well; g.fillRect(0, 0, w, hh);
  const r = f(m.rms) * L, pk = f(m.held) * L;
  const grad = vertical ? g.createLinearGradient(0, hh, 0, 0) : g.createLinearGradient(0, 0, w, 0);
  grad.addColorStop(0, P.ok); grad.addColorStop(0.8, P.ok); grad.addColorStop(0.9, P.warn); grad.addColorStop(1, P.bad);
  g.fillStyle = grad;
  if (vertical) g.fillRect(0, hh - r, w, r); else g.fillRect(0, 0, r, hh);
  g.fillStyle = m.held > METER.hot_db ? P.bad : P.text;
  if (vertical) g.fillRect(0, hh - pk - 1, w, 2); else g.fillRect(pk - 1, 0, 2, hh);
  if (vertical) {                                     // a tick every 6 dB
    g.fillStyle = 'rgba(255,255,255,0.14)';
    for (let db = 0; db >= METER.floor_db; db -= 6) g.fillRect(0, hh - f(db) * hh, w, 1);
  }
}

// the fader's dB marks, lined up with the range input beside it (the thumb's travel is the input's height less a thumb)
function drawScale(cv, labels) {
  const k = window.devicePixelRatio || 1, w = cv.clientWidth, hh = cv.clientHeight;
  if (!w || !hh) return;
  if (cv.width !== Math.round(w * k) || cv.height !== Math.round(hh * k)) { cv.width = Math.round(w * k); cv.height = Math.round(hh * k); }
  const g = cv.getContext('2d'); g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, w, hh);
  const P = palette(), pad = 7, y = (db) => pad + (FADER.max - db) / (FADER.max - FADER.min) * (hh - 2 * pad);
  g.font = `9px ${P.font}`; g.textBaseline = 'middle'; g.textAlign = 'right';
  for (const db of SCALE) {
    g.fillStyle = db === 0 ? P.text2 : P.muted; g.fillRect(w - 4, Math.round(y(db)), 4, 1);
    if (labels) g.fillText(db > 0 ? `+${db}` : String(db), w - 6, y(db));
  }
}

export function createMixerView(el, cb) {
  let strips = [], routeOpen = null, fxOpen = null;         // the part whose routing panel, the bus whose effects are open
  const hasRouting = () => typeof cb.buses === 'function';
  const buses = () => (hasRouting() ? cb.buses() : []), routing = () => (hasRouting() ? cb.routing() : {});
  const ofKind = (k) => buses().filter((b) => b.kind === k);
  function apply(next, label) {                       // one undo step; a refused change says why and changes nothing
    try { cb.setRouting(next, label); return true; } catch (e) { (cb.toast || console.warn)(e.message, true); build(); return false; }
  }
  const setRoute = (name, r, label) => apply({ buses: buses(), routing: Object.assign({}, routing(), { [name]: r }) }, `${name}: ${label}`);
  const pick = (title, value, options, onPick) => h('select', { title, onchange: (e) => onPick(e.target.value) },
    ...options.map(([v, label]) => h('option', { value: v, selected: v === value }, label)));
  const prefs = Object.assign({ wide: false, hidden: [], role: 'all' }, (() => { try { return JSON.parse(localStorage.getItem(PREFS_KEY) || '{}'); } catch { return {}; } })());
  const savePrefs = () => { try { localStorage.setItem(PREFS_KEY, JSON.stringify(prefs)); } catch { /* private mode */ } };
  const fmtDb = (x) => (x <= -99 ? '−∞' : x.toFixed(1));
  const kindOf = (t) => (t.audio ? 'recording' : t.role || 'part');

  function typeLevel(t, val) {                        // click the level: type a number of dB
    const inp = h('input', { type: 'number', class: 'num mx-type', min: FADER.min, max: FADER.max, step: 0.1, value: (cb.valuesOf(t).gain_db ?? 0).toFixed(1) });
    let over = false;
    const done = (keep) => {
      if (over) return; over = true;
      if (keep && Number.isFinite(+inp.value)) { cb.edit(t, { gain_db: Math.max(FADER.min, Math.min(FADER.max, +inp.value)) }); cb.commit(); }
      build();
    };
    inp.addEventListener('keydown', (e) => { if (e.key === 'Enter') done(true); else if (e.key === 'Escape') done(false); e.stopPropagation(); });
    inp.addEventListener('blur', () => done(true));
    val.replaceWith(inp); inp.focus(); inp.select();
  }

  function strip(t) {
    const v = cb.valuesOf(t), m = meterState(), wide = prefs.wide;
    const cv = h('canvas', { class: 'mx-meter' }), sc = h('canvas', { class: 'mx-scale' });
    const num = h('div', { class: 'mx-peak mono', title: 'Held peak (click to reset)', onclick: () => { m.max = -100; m.held = -100; } }, '−∞');
    const val = h('button', { class: 'mx-val mono', title: 'Level in dB (click to type)', onclick: () => typeLevel(t, val) }, `${(v.gain_db ?? 0).toFixed(1)} dB`);
    const fader = h('input', { type: 'range', class: 'mx-fader', min: FADER.min, max: FADER.max, step: 0.5, value: v.gain_db ?? 0,
      title: `${t.name} level (gain_db)`, 'aria-label': `${t.name} level`,
      oninput: (e) => { cb.edit(t, { gain_db: +e.target.value }); val.textContent = `${(+e.target.value).toFixed(1)} dB`; },
      onchange: () => cb.commit(), ondblclick: () => { fader.value = 0; val.textContent = '0.0 dB'; cb.edit(t, { gain_db: 0 }); cb.commit(); } });
    const az = (v.spatial || {}).azimuth ?? 0;
    const knob = (label, title, attrs, on) => h('label', { class: 'mx-small', title }, h('span', {}, label), h('input', Object.assign({ type: 'range', class: 'mx-pan' }, attrs, on)));
    const pan = knob('L·R', t.motion ? 'This part moves: edit its path in Movement' : 'Left / right (spatial.azimuth, degrees)',
      { min: -180, max: 180, step: 1, value: az, disabled: !!t.motion }, {
        oninput: (e) => cb.edit(t, { spatial: Object.assign({}, cb.valuesOf(t).spatial, { azimuth: +e.target.value }) }),
        onchange: (e) => { cb.edit(t, { spatial: Object.assign({}, cb.valuesOf(t).spatial, { azimuth: +e.target.value }) }, { rebuild: true }); cb.commit(); } });
    const echo = knob('Echo', 'Room send (send)', { min: 0, max: 1, step: 0.01, value: v.send ?? 0 }, { oninput: (e) => cb.edit(t, { send: +e.target.value }), onchange: () => cb.commit() });
    const spread = wide ? knob('Spread', 'Stereo spread (widen; heard in the render)', { min: 0, max: 1, step: 0.01, value: v.widen ?? 0 }, { oninput: (e) => cb.edit(t, { widen: +e.target.value }), onchange: () => cb.commit() }) : '';
    const eqN = (v.eq_mix || []).length, fxN = (v.fx_mix || []).length;
    const inserts = h('button', { class: `mx-ins ${eqN || fxN ? 'on' : ''}`, title: 'Tone and effects of this part (opens the FX tab)', onclick: () => cb.openFx && cb.openFx(t) },
      wide ? `EQ ${eqN} · FX ${fxN}` : (eqN || fxN ? `FX ${eqN + fxN}` : 'FX'));
    const sum = hasRouting() ? R.summary(routing()[t.name]) : '';
    const route = hasRouting() ? h('button', { class: `mx-route-btn ${sum ? 'on' : ''} ${routeOpen === t.name ? 'open' : ''}`,
      title: sum ? `Routing: ${sum} (open the routing panel)` : 'Group, VCA, sends and sidechain of this part',
      onclick: () => { routeOpen = routeOpen === t.name ? null : t.name; fxOpen = null; build(); } }, wide && sum ? sum : 'Route') : '';
    const sel = cb.selected() === t.name;
    const root = h('div', { class: `mx-strip ${wide ? 'wide' : ''} ${sel ? 'sel' : ''} ${t._mute ? 'muted' : ''}`, 'data-part': t.name,
      onclick: (e) => { if (e.target === root || e.target.closest('.mx-head')) cb.select(t); } },
      h('div', { class: 'mx-color', style: `background:${cb.colorOf(t)}` }),
      h('div', { class: 'mx-head' }, h('div', { class: 'mx-name', title: `${t.name} · ${t.instrument || ''}` }, t.name), h('div', { class: 'sub mx-role' }, kindOf(t))),
      inserts, route, pan, echo, spread,
      h('div', { class: 'mx-body' }, sc, fader, cv),
      val, num,
      h('div', { class: 'mx-ms' },
        h('button', { class: t._mute ? 'on mute' : '', title: 'Mute', onclick: () => { cb.mute(t); build(); } }, 'M'),
        h('button', { class: t._solo ? 'on solo' : '', title: 'Solo', onclick: () => { cb.solo(t); build(); } }, 'S'),
        h('button', { class: 'mx-hide', title: 'Hide this strip (Show hidden brings it back)', onclick: () => hide(t.name, true) }, '×')));
    return { t, m, cv, sc, num, root };
  }

  function busStrip(b, S) {
    const all = buses(), r = routing();
    const members = b.kind === 'submix' ? S.tracks.filter((t) => (r[t.name] || {}).out === b.name).length
      : b.kind === 'vca' ? S.tracks.filter((t) => (r[t.name] || {}).vca === b.name).length
        : S.tracks.filter((t) => ((r[t.name] || {}).sends || []).some((x) => x.bus === b.name)).length;
    const change = (patch, label) => apply({ buses: all.map((x) => (x.name === b.name ? Object.assign({}, x, patch) : x)), routing: r }, `${b.name}: ${label}`);
    const val = h('div', { class: 'mx-val mono' }, `${(+b.gain_db || 0).toFixed(1)} dB`);
    const fader = h('input', { type: 'range', class: 'mx-fader', min: FADER.min, max: FADER.max, step: 0.5, value: b.gain_db || 0,
      title: `${b.name} level`, 'aria-label': `${b.name} level`,
      oninput: (e) => { val.textContent = `${(+e.target.value).toFixed(1)} dB`; },
      onchange: (e) => change({ gain_db: +e.target.value }, 'level'), ondblclick: () => change({ gain_db: 0 }, 'level') });
    const groups = all.filter((x) => x.kind === 'submix' && x.name !== b.name);
    const outSel = b.kind === 'vca' ? pick('Parent VCA: this VCA follows it', b.vca || '', [['', 'No parent'], ...all.filter((x) => x.kind === 'vca' && x.name !== b.name).map((x) => [x.name, x.name])],
      (v) => change({ vca: v || undefined }, 'parent VCA'))
      : pick('Where this bus goes', b.out || 'master', [['master', 'Master'], ...groups.map((x) => [x.name, x.name])], (v) => change({ out: v }, 'output'));
    const roomSel = b.kind === 'aux' ? pick('The room this aux runs', b.room || '', [['', 'No room'], ...(cb.rooms ? cb.rooms() : []).map((x) => [x, x.replace(/_/g, ' ')])],
      (v) => change({ room: v || undefined }, 'room')) : '';
    const fxN = (b.fx || []).length;
    const rename = () => {
      const inp = h('input', { class: 'mx-type', value: b.name, 'aria-label': 'Bus name' });
      let over = false;
      const done = (keep) => {
        if (over) return; over = true;
        const to = inp.value.trim();
        if (keep && to && to !== b.name) { const was = fxOpen; if (fxOpen === b.name) fxOpen = to; if (!apply(R.renameBus(all, r, b.name, to), `${b.name} renamed ${to}`)) fxOpen = was; } else build();
      };
      inp.addEventListener('keydown', (e) => { if (e.key === 'Enter') done(true); else if (e.key === 'Escape') done(false); e.stopPropagation(); });
      inp.addEventListener('blur', () => done(true));
      nameEl.replaceWith(inp); inp.focus(); inp.select();
    };
    const nameEl = h('button', { class: 'mx-name mx-bus-name', title: 'Rename this bus', onclick: rename }, b.name);
    const noun = b.kind === 'submix' ? 'part' : b.kind === 'vca' ? 'member' : 'send';
    return h('div', { class: `mx-strip bus ${b.kind} ${prefs.wide ? 'wide' : ''} ${b.mute ? 'muted' : ''}`, 'data-bus': b.name },
      h('div', { class: `mx-color bus-${b.kind}` }),
      h('div', { class: 'mx-head' }, nameEl, h('div', { class: 'sub mx-role' }, `${R.KIND_LABEL[b.kind]} · ${members} ${noun}${members === 1 ? '' : 's'}`)),
      outSel, roomSel,
      R.FX_KINDS.includes(b.kind) ? h('button', { class: `mx-ins mx-busfx ${fxN ? 'on' : ''} ${fxOpen === b.name ? 'open' : ''}`,
        title: fxN ? `${fxN} effect${fxN === 1 ? '' : 's'} on this bus (open the rack: effects, keys and sends)` : 'Effects, keys and sends of this bus',
        'aria-label': `Effects of ${b.name}`, onclick: () => openFx(fxOpen === b.name ? null : b.name) }, fxN ? `FX ${fxN}` : 'FX') : '',
      h('div', { class: 'mx-body bus' }, fader),
      val,
      h('div', { class: 'mx-ms' },
        h('button', { class: b.mute ? 'on mute' : '', title: b.kind === 'vca' ? 'Mute every member' : 'Mute this bus', onclick: () => change({ mute: !b.mute }, b.mute ? 'unmuted' : 'muted') }, 'M'),
        h('button', { class: 'mx-hide', title: 'Remove this bus (its parts go back to the master)', onclick: () => apply(R.removeBus(all, r, b.name), `${b.name} removed`) }, '×')));
  }

  function routePanel(S) {
    const t = S.tracks.find((x) => x.name === routeOpen);
    if (!t) { routeOpen = null; return ''; }
    const r = routing()[t.name] || {}, name = t.name;
    const groups = ofKind('submix'), vcas = ofKind('vca'), auxes = ofKind('aux');
    const rows = [
      h('label', { class: 'mx-rrow' }, h('span', {}, 'Out'), pick('Where this part goes', r.out || 'master', [['master', 'Master'], ...groups.map((b) => [b.name, b.name])],
        (v) => setRoute(name, R.withRoute(r, { out: v }), 'output'))),
      h('label', { class: 'mx-rrow' }, h('span', {}, 'VCA'), pick('The VCA that scales this part', r.vca || '', [['', 'None'], ...vcas.map((b) => [b.name, b.name])],
        (v) => setRoute(name, R.withRoute(r, { vca: v || null }), 'VCA'))),
    ];
    for (const b of [...auxes, ...groups.filter((g) => g.name !== (r.out || 'master'))]) {
      const s = (r.sends || []).find((x) => x.bus === b.name);
      const out = h('span', { class: 'mono mx-rval' }, s ? `${s.level_db.toFixed(1)} dB` : 'off');
      rows.push(h('div', { class: 'mx-rrow' }, h('span', { title: `Send to ${b.name}` }, b.name),
        h('input', { type: 'range', min: R.GAIN[0], max: R.GAIN[1], step: 0.5, value: s ? s.level_db : R.GAIN[0], 'aria-label': `Send to ${b.name}`,
          oninput: (e) => { out.textContent = +e.target.value <= R.GAIN[0] ? 'off' : `${(+e.target.value).toFixed(1)} dB`; },
          onchange: (e) => setRoute(name, R.withSend(r, b.name, +e.target.value <= R.GAIN[0] ? null : +e.target.value), `send to ${b.name}`) }),
        out,
        h('label', { class: 'mx-pre', title: 'Before the fader: the send ignores this part\'s level' },
          h('input', { type: 'checkbox', checked: !!(s && s.pre), disabled: !s, onchange: (e) => setRoute(name, R.withSend(r, b.name, s.level_db, e.target.checked), `send to ${b.name}`) }), 'Pre')));
    }
    const duck = r.duck;
    const duckVal = duck === false ? 'never' : duck ? duck.by : '';
    rows.push(h('label', { class: 'mx-rrow' }, h('span', {}, 'Ducked by'),
      pick('Which part turns this one down when it plays (sidechain)', duckVal,
        [['', 'Automatic'], ['never', 'Never'], ...S.tracks.filter((x) => x.name !== name).map((x) => [x.name, x.name])],
        (v) => setRoute(name, R.withRoute(r, { duck: v === '' ? null : v === 'never' ? false : { by: v, db: (duck && duck.db) ?? -6 } }), 'sidechain'))));
    if (duck && duck !== false) {
      const out = h('span', { class: 'mono mx-rval' }, `${(+duck.db).toFixed(1)} dB`);
      rows.push(h('div', { class: 'mx-rrow' }, h('span', {}, 'Depth'),
        h('input', { type: 'range', min: R.DUCK[0], max: R.DUCK[1], step: 0.5, value: duck.db ?? -6, 'aria-label': 'Duck depth',
          oninput: (e) => { out.textContent = `${(+e.target.value).toFixed(1)} dB`; },
          onchange: (e) => setRoute(name, R.withRoute(r, { duck: { by: duck.by, db: +e.target.value } }), 'duck depth') }), out));
    }
    return h('div', { class: 'mx-routebox', role: 'region', 'aria-label': `Routing of ${name}` },
      h('div', { class: 'mx-rhead' }, h('strong', {}, `Routing · ${name}`), h('span', { class: 'grow' }),
        h('button', { class: 'icon', title: 'Close', 'aria-label': 'Close the routing panel', onclick: () => { routeOpen = null; build(); } }, '×')),
      h('div', { class: 'mx-rgrid' }, ...rows),
      !auxes.length && !groups.length ? h('div', { class: 'sub' }, 'Add an Aux or a Group bus to send this part to it.') : '',
      h('div', { class: 'sub' }, 'Groups, VCAs, sends and aux rooms play here. Ducking is heard in a render.'));
  }

  function fxPanel() {
    const b = buses().find((x) => x.name === fxOpen);
    if (!b || !R.FX_KINDS.includes(b.kind)) { fxOpen = null; return ''; }
    const S = cb.session();
    return busFxPanel({ bus: b, lib: cb.library ? cb.library() : null, sections: (S && S.sections) || [],
      parts: ((S && S.tracks) || []).map((t) => t.name), buses: buses(),
      onChange: (chain, label) => apply({ buses: R.withBusFx(buses(), b.name, chain), routing: routing() }, label),
      onSends: (sends, label) => apply({ buses: buses().map((x) => (x.name === b.name ? Object.assign({}, x, { sends }) : x)), routing: routing() }, label),
      onClose: () => openFx(null) });
  }
  function openFx(name) {
    if (name && !buses().some((x) => x.name === name && R.FX_KINDS.includes(x.kind))) throw new Error(`no aux or group bus "${name}"`);
    fxOpen = name || null; if (fxOpen) routeOpen = null; build(); return fxOpen;
  }

  function addBus(kind) {
    const S = cb.session(), all = buses();
    const name = R.freshName(kind, all, S.tracks.map((t) => t.name));
    const b = { name, kind, gain_db: 0 };
    if (kind === 'aux') b.room = (cb.rooms && cb.rooms().includes('plate')) ? 'plate' : undefined;
    if (apply({ buses: [...all, b], routing: routing() }, `${name} added`)) return name;
    return null;
  }

  function toolbar(S) {
    const kinds = [...new Set(S.tracks.map(kindOf))].sort();
    const hiddenHere = prefs.hidden.filter((n) => S.tracks.some((t) => t.name === n));
    const roleSel = h('select', { title: 'Which parts to show', onchange: (e) => setFilter(e.target.value) },
      h('option', { value: 'all' }, 'All parts'), ...kinds.map((k) => h('option', { value: k, selected: prefs.role === k }, k)));
    return h('div', { class: 'mx-bar' },
      h('span', { class: 'seg' },
        h('button', { class: prefs.wide ? '' : 'on', title: 'Narrow strips', onclick: () => setWide(false) }, 'Narrow'),
        h('button', { class: prefs.wide ? 'on' : '', title: 'Wide strips with the dB scale, effects and spread', onclick: () => setWide(true) }, 'Wide')),
      roleSel,
      hiddenHere.length ? h('button', { title: hiddenHere.join(', '), onclick: () => showAll() }, `Show ${hiddenHere.length} hidden`) : '',
      hasRouting() ? h('span', { class: 'seg mx-add' }, ...['aux', 'submix', 'vca'].map((k) => h('button', {
        title: { aux: 'An effect return that parts send to', submix: 'A group that parts play through', vca: 'A level that moves its members together' }[k],
        disabled: buses().length >= (cb.maxBuses ? cb.maxBuses() : 128), onclick: () => addBus(k) }, `+ ${R.KIND_LABEL[k]}`))) : '',
      h('span', { class: 'grow' }),
      h('button', { title: 'Reset every held peak', onclick: () => resetPeaks() }, 'Reset peaks'));
  }

  function build() {
    const S = cb.session();
    if (!S) { el.replaceChildren(h('div', { class: 'note' }, 'Choose a project.')); strips = []; return; }
    if (prefs.role !== 'all' && !S.tracks.some((t) => kindOf(t) === prefs.role)) prefs.role = 'all';
    const shown = S.tracks.filter((t) => !prefs.hidden.includes(t.name) && (prefs.role === 'all' || kindOf(t) === prefs.role));
    strips = shown.map(strip);
    const mm = meterState(), mcv = h('canvas', { class: 'mx-meter wide' }), msc = h('canvas', { class: 'mx-scale' });
    const mnum = h('div', { class: 'mx-peak mono', title: 'Held peak (click to reset)', onclick: () => { mm.max = -100; mm.held = -100; } }, '−∞');
    const mval = h('div', { class: 'mx-val mono' }, `${Math.round(cb.volume() * 100)}%`);
    const vol = h('input', { type: 'range', class: 'mx-fader', min: 0, max: 1.5, step: 0.01, value: cb.volume(), title: 'Preview volume (not saved)', 'aria-label': 'Preview volume',
      oninput: (e) => { cb.setVolume(+e.target.value); mval.textContent = `${Math.round(+e.target.value * 100)}%`; } });
    const master = h('div', { class: `mx-strip master ${prefs.wide ? 'wide' : ''}` }, h('div', { class: 'mx-color master' }),
      h('div', { class: 'mx-head' }, h('div', { class: 'mx-name' }, 'Master'), h('div', { class: 'sub mx-role' }, 'preview')),
      h('div', { class: 'mx-body' }, msc, vol, mcv), mval, mnum);
    strips.push({ t: null, m: mm, cv: mcv, sc: null, num: mnum, root: master });
    const busEls = buses().map((b) => busStrip(b, S));
    el.replaceChildren(h('div', { class: 'mx-wrap' }, toolbar(S),
      h('div', { class: 'mx' }, ...strips.slice(0, -1).map((s) => s.root),
        shown.length ? '' : h('div', { class: 'note mx-none' }, 'No strips to show here. Pick All parts or Show hidden.'),
        busEls.length ? h('div', { class: 'mx-gap' }) : '', ...busEls,
        h('div', { class: 'mx-gap' }), master),
      routeOpen ? routePanel(S) : fxOpen ? fxPanel() : ''));
    requestAnimationFrame(() => { strips.forEach((s) => s.sc && drawScale(s.sc, prefs.wide)); drawScale(msc, false); });
  }

  function update() {
    if (!strips.length || el.offsetParent === null) return;
    const now = performance.now();
    for (const s of strips) {
      const v = s.t ? cb.meter(s.t.name) : cb.masterMeter();
      stepMeter(s.m, v, now); drawMeter(s.cv, s.m);
      const txt = fmtDb(s.m.max);
      if (s.num.textContent !== txt) { s.num.textContent = txt; s.num.classList.toggle('hot', s.m.max > METER.hot_db); }
    }
  }
  function setWide(on) { prefs.wide = !!on; savePrefs(); build(); return prefs.wide; }
  function setFilter(role) { prefs.role = role || 'all'; savePrefs(); build(); return prefs.role; }
  function hide(name, on) {
    prefs.hidden = prefs.hidden.filter((n) => n !== name); if (on) prefs.hidden.push(name);
    savePrefs(); build(); return prefs.hidden.slice();
  }
  function showAll() { prefs.hidden = []; savePrefs(); build(); }
  function resetPeaks() { for (const s of strips) { s.m.max = -100; s.m.held = -100; } }

  return {
    build, update, setWide, setFilter, hide, showAll, resetPeaks, addBus,
    openRoute: (name) => { routeOpen = name || null; if (routeOpen) fxOpen = null; build(); return routeOpen; },
    openFx,
    state: () => ({ wide: prefs.wide, filter: prefs.role, hidden: prefs.hidden.slice(), route_panel: routeOpen, fx_panel: fxOpen, buses: buses().map((b) => b.name),
      strips: strips.filter((s) => s.t).map((s) => ({ track: s.t.name, peak_db: s.m.max <= -99 ? null : +s.m.max.toFixed(1) })) }),
  };
}
