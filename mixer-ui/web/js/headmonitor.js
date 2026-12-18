// headmonitor.js - the Head menu beside the Speakers / Headphones switch: how the headphone preview is decoded, and
// the listener's turn of the sound field (sliders, flips, this device's orientation, or a head tracker through the
// UI bridge: scripts/osc_head_bridge.py turns OSC into the `monitor.rotate` command).
//
// The turn is the scene's, in immersive.rotation's convention (yaw +30 moves a source at 30 deg to 60 deg). A head
// tracker reports the head's own turn, and the scene has to turn the other way to stay put; "Follow this device"
// does that for the phone or tablet the page runs on. Axes differ between devices and trackers: the flips reverse
// one axis without touching the others. Nothing here is saved into the project: delivering a rotated field is
// immersive.rotation in Project, Delivery & space.
import { h } from './strip.js';
import { command, provideState } from './control.js';

const AXES = [['yaw', 'Yaw', 180], ['pitch', 'Pitch', 90], ['roll', 'Roll', 180]];
const wrap = (d) => ((d + 540) % 360) - 180;

export function createHeadMonitor(menu, audio, { route } = {}) {
  const body = menu.querySelector('.menubody');
  const turn = { yaw: 0, pitch: 0, roll: 0 };          // the scene's turn before the flips
  const flip = { yaw: false, pitch: false, roll: false };
  let follow = null;                                   // {ref: {alpha, beta, gamma}, last} while the device leads
  let status = null;
  const sliders = {};

  const apply = () => {
    const s = (k) => (flip[k] ? -turn[k] : turn[k]);
    audio.setRotation(s('yaw'), s('pitch'), s('roll'));
    for (const [k] of AXES) if (sliders[k]) { sliders[k].input.value = turn[k]; sliders[k].out.textContent = `${Math.round(turn[k])}°`; }
  };
  const set = (patch) => {
    for (const [k, , lim] of AXES) if (patch[k] != null && Number.isFinite(+patch[k])) turn[k] = Math.max(-lim, Math.min(lim, k === 'pitch' ? +patch[k] : wrap(+patch[k])));
    apply();
    return { ...turn, flips: { ...flip } };
  };

  function onOrient(e) {
    if (!follow || e.alpha == null) return;
    if (!follow.ref) follow.ref = { alpha: e.alpha, beta: e.beta || 0, gamma: e.gamma || 0 };
    // the head (device) turned by delta; the scene turns back by the same amount (alpha grows turning left,
    // which is a negative turn in the engine's clockwise yaw, so the scene's yaw is +delta)
    set({ yaw: wrap(e.alpha - follow.ref.alpha), pitch: -((e.beta || 0) - follow.ref.beta), roll: -wrap((e.gamma || 0) - follow.ref.gamma) });
  }
  async function startFollow() {
    const DO = typeof window !== 'undefined' && window.DeviceOrientationEvent;
    if (!DO) throw new Error('this browser reports no device orientation');
    if (typeof DO.requestPermission === 'function' && (await DO.requestPermission()) !== 'granted') throw new Error('orientation was not allowed');
    follow = { ref: null };
    window.addEventListener('deviceorientation', onOrient);
  }
  function stopFollow() { follow = null; if (typeof window !== 'undefined') window.removeEventListener('deviceorientation', onOrient); }

  const describe = (s) => {
    if (s.route !== 'headphones') return 'Speakers: switch the preview to Headphones (3D) to hear the field turn.';
    if (s.decoder === 'stereo') return 'Headphones: the live preview plays plain stereo so effects run live; the 3D field and the turn are heard in the render and the export.';
    if (s.decoder === 'piece') return `Headphones: the piece's own decoder${s.head_set ? ` (head set ${s.head_set})` : ''}, order 3.`;
    if (s.decoder === 'loading') return 'Headphones: loading the piece\'s decoder; the browser HRTF plays meanwhile.';
    return `Headphones: the browser HRTF${s.reason ? ` (${s.reason})` : ''}. The turn needs the piece's decoder.`;
  };

  function draw() {
    status = h('div', { class: 'note' }, describe(audio.headphoneState()));
    const rows = AXES.map(([k, label, lim]) => {
      const input = h('input', { type: 'range', min: -lim, max: lim, step: 1, value: turn[k], title: `${label} of the scene, degrees` });
      const out = h('span', { class: 'lm-key' }, `${Math.round(turn[k])}°`);
      input.addEventListener('input', () => set({ [k]: +input.value }));
      input.addEventListener('dblclick', () => set({ [k]: 0 }));
      const fl = h('input', { type: 'checkbox', checked: flip[k], title: `Reverse the ${label.toLowerCase()} axis (a tracker that turns the wrong way)` });
      fl.addEventListener('change', () => { flip[k] = fl.checked; apply(); });
      sliders[k] = { input, out };
      return h('div', { class: 'hm-row' }, h('span', { class: 'hm-l' }, label), input, out, h('label', { class: 'hm-flip' }, fl, 'flip'));
    });
    const followBtn = h('button', { class: 'lm-item' }, follow ? 'Stop following this device' : 'Follow this device');
    followBtn.addEventListener('click', async () => {
      try { if (follow) stopFollow(); else await startFollow(); draw(); } catch (e) { status.textContent = e.message; }
    });
    const centre = h('button', { class: 'lm-item', title: 'Make where the device points now the front' }, 'Recentre');
    centre.addEventListener('click', () => { if (follow) follow.ref = null; else set({ yaw: 0, pitch: 0, roll: 0 }); });
    body.replaceChildren(h('div', { class: 'lm-head' }, 'Headphone monitor'), status, ...rows,
      h('div', { class: 'hm-row' }, followBtn, centre),
      h('div', { class: 'note' }, 'Double-click a slider to zero it. A head tracker can drive this through scripts/osc_head_bridge.py.'));
  }

  menu.addEventListener('toggle', () => { if (menu.open) draw(); });
  audio.onHeadphones = (s) => { if (status) status.textContent = describe(s); };

  command('monitor.route', { title: 'Preview on speakers or headphones (3D)', args: { route: { type: 'string', required: true, enum: ['speakers', 'headphones'] } },
    run: (a) => { if (route) route(a.route); else audio.setRoute(a.route); return audio.headphoneState(); } });
  command('monitor.rotate', { title: 'Turn the headphone field (degrees, the scene\'s turn: yaw +30 moves a source at 30° to 60°); omitted axes keep their value',
    args: { yaw: { type: 'number' }, pitch: { type: 'number' }, roll: { type: 'number' } }, run: (a) => set(a) });
  command('monitor.flip', { title: 'Reverse one axis of the headphone turn (for a tracker that turns the wrong way)',
    args: { yaw: { type: 'boolean' }, pitch: { type: 'boolean' }, roll: { type: 'boolean' } },
    run: (a) => { for (const [k] of AXES) if (a[k] != null) flip[k] = !!a[k]; apply(); return { flips: { ...flip } }; } });
  provideState('monitor', () => Object.assign(audio.headphoneState(), { turn: { ...turn }, flips: { ...flip }, following: !!follow }));

  return { set, draw };
}
