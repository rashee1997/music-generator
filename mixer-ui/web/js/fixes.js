// fixes.js - one small, undoable change per diagnostic card, so a card can be heard fixed before it is kept.
//
// A fix is only ever an edit the page can already make by hand (a Tone band, a Loudness or Echo change, a place, a
// key of a moving part, or a fault of the speaker room put back), proposed from the issue's own measurements. It
// decides nothing the user cannot see: the card shows the change in words, Preview plays it against the state
// before it (Before / After), and Keep or Revert ends it. Every number below is a named starting value.

import { BANDS } from './mess.js';
import { editedKeys } from './motion.js';
import { vbap, mains } from './layouts.js';

export const STEP = {
  clash_cut_db: -3,       // a bell cut on the quieter part, at the centre of the band they fight over
  clash_q: 1.4,           // about one octave wide, the width of a mess.js band
  crowd_deg: 15,          // the angle mess.js calls "the same spot": one step clears it
  bleed_db: -4,           // less send to the room for the part whose echo rings on
  bleed_decay: 0.7,       // or a shorter reverb in the part's own effects
  clutter_db: -3,         // the quietest parts of a busy passage, a little lower
  clutter_parts: 2,
};

const wrap = (a) => ((a + 540) % 360) - 180;
const db = (x) => Math.pow(10, x / 20);
const isHybrid = (t) => ((t.preset || {}).kind === 'hybrids');
const LEVEL_KEYS = new Set(['gain_db', 'send', 'widen']);     // edits.py: what a hybrid preset refuses

function meanLevel(F, name, t0, t1, hop = 0.25) {
  const s = F && F.stems.get(name);
  if (!s) return -100;
  let sum = 0, n = 0;
  for (let f = Math.max(0, Math.floor(t0 / hop)); f < Math.min(s.lvl.length, Math.ceil(t1 / hop)); f++) { sum += s.lvl[f]; n++; }
  return n ? sum / n : -100;
}

// ctx: {S, F, valuesOf, placeAt(track, t), rig: {L, I} | null}
// returns {label, why, patches: [{name, patch}], keys: [{name, index, patch}], install: fn(I) | null, previewOnly}
export function propose(issue, ctx) {
  const { S, F, valuesOf } = ctx;
  const T = (n) => S.tracks.find((t) => t.name === n);
  let fx = null;
  if (issue.kind === 'clash') {
    const [a, b] = issue.stems.map(T);
    if (!a || !b) return null;
    const q = meanLevel(F, a.name, issue.t0, issue.t1) <= meanLevel(F, b.name, issue.t0, issue.t1) ? a : b;
    const band = BANDS.find((x) => x[0] === (issue.bands || [])[0]);
    if (!band) return null;
    const f = Math.round(Math.sqrt(band[1] * band[2]));
    fx = { label: `Cut "${band[0]}" ${STEP.clash_cut_db} dB on ${q.name}`, why: `a bell at ${f} Hz on the quieter of the two, so the other keeps that sound`,
      patches: [{ name: q.name, patch: { eq_mix: [...(valuesOf(q).eq_mix || []), { type: 'bell', f, gain: STEP.clash_cut_db, q: STEP.clash_q }] } }] };
  } else if (issue.kind === 'crowd') {
    const [a, b] = issue.stems.map(T);
    if (!a || !b) return null;
    const mover = [a, b].find((t) => t.motion && ctx.placeAt && ctx.pathOf && ctx.pathOf(t));
    if (mover) {                       // the key of the moving part nearest the meeting, turned away from the other
      const other = mover === a ? b : a, keys = editedKeys(mover.motion, valuesOf(mover).keys);
      if (!keys.length) return null;
      const mid = (issue.t0 + issue.t1) / 2, k = keys.reduce((x, y) => (Math.abs(y.t - mid) < Math.abs(x.t - mid) ? y : x));
      const o = ctx.placeAt(other, k.t), d = wrap(k.azimuth - (o.azimuth ?? 0)), sign = d === 0 ? (k.azimuth >= 0 ? 1 : -1) : Math.sign(d);
      const az = Math.round(wrap(k.azimuth + sign * STEP.crowd_deg));
      fx = { label: `Turn key ${k.index + 1} of ${mover.name} ${STEP.crowd_deg}° away (${Math.round(k.azimuth)}° → ${az}°)`,
        why: `${mover.name} passes ${other.name} near ${k.t.toFixed(1)} s; its path bends away there`, keys: [{ name: mover.name, index: k.index, patch: { azimuth: az } }] };
    } else {                           // the quieter part steps outward, away from the other
      const q = meanLevel(F, a.name, 0, S.duration_s) <= meanLevel(F, b.name, 0, S.duration_s) ? a : b, other = q === a ? b : a;
      const sp = valuesOf(q).spatial || {}, osp = valuesOf(other).spatial || {};
      const d = wrap((sp.azimuth ?? 0) - (osp.azimuth ?? 0));
      const sign = d !== 0 ? Math.sign(d) : ((sp.azimuth ?? 0) !== 0 ? Math.sign(sp.azimuth) : 1);
      const az = Math.round(wrap((sp.azimuth ?? 0) + sign * STEP.crowd_deg));
      fx = { label: `Move ${q.name} ${STEP.crowd_deg}° outward (${Math.round(sp.azimuth ?? 0)}° → ${az}°)`, why: `away from ${other.name}, so the two read as two places`,
        patches: [{ name: q.name, patch: { spatial: Object.assign({}, sp, { azimuth: az }) } }] };
    }
  } else if (issue.kind === 'bleed') {
    const a = T(issue.stems[0]);
    if (!a) return null;
    const v = valuesOf(a), rev = (v.fx_mix || []).findIndex((x) => x.type === 'reverb' && !x._bypass);
    if ((v.send || 0) > 0) {
      const s = +((v.send) * db(STEP.bleed_db)).toFixed(3);
      fx = { label: `Echo on ${a.name} ${STEP.bleed_db} dB (${v.send.toFixed(2)} → ${s.toFixed(2)})`, why: 'less of it reaches the room, so its tail falls under the next entry sooner',
        patches: [{ name: a.name, patch: { send: s } }] };
    } else if (rev >= 0) {
      const chain = v.fx_mix.map((x) => Object.assign({}, x)), r = chain[rev], was = r.decay_s ?? 1.8;
      r.decay_s = +(was * STEP.bleed_decay).toFixed(2);
      fx = { label: `Shorter reverb on ${a.name} (${was.toFixed(1)} → ${r.decay_s.toFixed(1)} s)`, why: 'its own reverb rings into the next part', patches: [{ name: a.name, patch: { fx_mix: chain } }] };
    } else return null;
  } else if (issue.kind === 'clutter') {
    const who = issue.stems.slice(0, STEP.clutter_parts).map(T).filter(Boolean);
    if (!who.length) return null;
    fx = { label: `${who.map((t) => t.name).join(' and ')} ${STEP.clutter_db} dB`, why: 'the quietest parts of the busy passage step back',
      patches: who.map((t) => ({ name: t.name, patch: { gain_db: +((valuesOf(t).gain_db ?? 0) + STEP.clutter_db).toFixed(1) } })) };
  } else if (issue.kind === 'rig' && ctx.rig) {
    const { L } = ctx.rig;
    if (issue.sub === 'wide') {
      const t = T(issue.stems[0]);
      if (!t || t.motion) return null;       // a moving part is fixed on its path, not by one place
      const sp = valuesOf(t).spatial || {}, spk = mains(L);
      const g = vbap(sp.azimuth ?? 0, sp.elevation ?? 0, spk);
      const best = spk.filter((s) => g[s.name]).sort((x, y) => g[y.name] - g[x.name])[0];
      if (!best) return null;
      fx = { label: `Put ${t.name} on ${best.name} (${Math.round(sp.azimuth ?? 0)}° → ${best.azimuth}°)`, why: 'a part on one speaker is where it is from every seat',
        patches: [{ name: t.name, patch: { spatial: Object.assign({}, sp, { azimuth: best.azimuth, elevation: best.elevation }) } }] };
    } else if (['dead', 'moved', 'seat', 'polarity'].includes(issue.sub)) {
      // an image moves for any fault of the room (a dead, trimmed or moved speaker, or the seat): its fix is the room as designed
      const what = { dead: 'Bring the dead or trimmed speakers back', moved: 'Put the room back as designed (speakers and seat)', seat: 'Sit in the sweet spot', polarity: 'Rewire the reversed speaker' }[issue.sub];
      fx = { label: what, why: 'a fault of the room, not of the mix: this is what it sounds like fixed',
        install: (I) => {
          if (issue.sub === 'seat' || issue.sub === 'moved') I.listener = { x: 0, y: 0, z: 0 };
          for (const s of Object.values(I.speakers)) {
            if (issue.sub === 'dead') { s.mute = false; s.trim_db = 0; }
            if (issue.sub === 'moved') Object.assign(s, { dAz: 0, dEl: 0, dDist: 0, trim_db: 0, mute: false });
            if (issue.sub === 'polarity') s.invert = false;
          }
        } };
    } else return null;
  } else return null;
  fx.patches = fx.patches || []; fx.keys = fx.keys || []; fx.install = fx.install || null;
  // a hybrid's preset holds its placement only (hybrid.TOP_KEYS): a level fix on one is heard here but not saved
  const hyb = fx.patches.filter((p) => Object.keys(p.patch).some((k) => LEVEL_KEYS.has(k)) && isHybrid(T(p.name))).map((p) => p.name);
  fx.previewOnly = hyb.length ? `${hyb.join(' and ')} ${hyb.length > 1 ? 'are hybrids: their presets keep' : 'is a hybrid: its preset keeps'} placement only, so Save refuses this level change` : null;
  return fx;
}
