// devicechain.js - Responsive horizontal Device Chain strip (Note FX -> Instrument -> Audio FX / Containers / Modulators).
// Hackable ES module: renders directly from track JSON and dispatches through control.js so AI co-pilot and user share one path.
import { h } from './strip.js';
import { command } from './control.js';

export function createDeviceChain(el, cb) {
  let track = null;
  el.className = 'dc-rack';

  function render() {
    if (!track) {
      el.replaceChildren(h('div', { class: 'dc-empty sub' }, 'Select a track to inspect its Device Chain (Note FX · Instrument · Audio FX · Containers · Modulators)'));
      return;
    }
    const chain = Array.isArray(track.fx) ? track.fx : (track.fx && Array.isArray(track.fx.chain) ? track.fx.chain : []);
    const noteFx = Array.isArray(track.note_fx) ? track.note_fx : [];
    const header = h('div', { class: 'dc-head' },
      h('b', {}, track.name || 'Track'),
      h('span', { class: 'sub' }, ` · ${track.instrument || 'piano'}`),
      h('span', { class: 'grow' }),
      h('button', { class: 'dc-btn', onclick: () => addContainer('multiband') }, '+ Multiband'),
      h('button', { class: 'dc-btn', onclick: () => addContainer('mid_side') }, '+ Mid/Side'),
      h('button', { class: 'dc-btn', onclick: () => addModulator(0, 'lfo') }, '+ LFO Mod'));

    const cards = [];
    if (noteFx.length) {
      cards.push(h('div', { class: 'dc-card dc-notefx' },
        h('div', { class: 'dc-title' }, 'Note FX'),
        ...noteFx.map((nf) => h('div', { class: 'dc-pill' }, nf.type || 'note_fx'))));
    }
    cards.push(h('div', { class: 'dc-card dc-inst' },
      h('div', { class: 'dc-title' }, 'Instrument'),
      h('div', { class: 'dc-sub' }, track.instrument || 'piano')));

    chain.forEach((step, idx) => {
      const kind = step.type || 'fx';
      const mods = Array.isArray(step.modulators) ? step.modulators : [];
      const modBadges = mods.map((m) => h('span', { class: 'dc-mod-badge', title: `${m.type} (${(m.targets || []).map((t) => t.param).join(', ')})` }, `~ ${m.type}`));
      const isContainer = kind === 'multiband' || kind === 'mid_side' || kind === 'layer';
      cards.push(h('div', { class: `dc-card${isContainer ? ' dc-container' : ''}` },
        h('div', { class: 'dc-title' }, kind, ' ', ...modBadges),
        isContainer && step.crossovers_hz ? h('div', { class: 'dc-sub' }, `xover ${step.crossovers_hz.join(' / ')} Hz`) : '',
        step.mix != null ? h('div', { class: 'dc-sub' }, `mix ${Math.round(step.mix * 100)}%`) : ''));
    });

    el.replaceChildren(header, h('div', { class: 'dc-strip' }, ...cards));
  }

  function addContainer(kind) {
    if (!track) return;
    if (!Array.isArray(track.fx)) track.fx = [];
    const entry = kind === 'multiband' ? { type: 'multiband', crossovers_hz: [250, 2500], chains: [[], [], []] }
      : kind === 'mid_side' ? { type: 'mid_side', mid: [], side: [] } : { type: 'layer', chains: [[], []] };
    track.fx.push(entry);
    render();
    if (cb && cb.onChange) cb.onChange(track);
  }

  function addModulator(idx, type = 'lfo') {
    if (!track || !Array.isArray(track.fx) || !track.fx[idx]) return;
    const step = track.fx[idx];
    step.modulators = step.modulators || [];
    step.modulators.push({ id: `${type}${step.modulators.length + 1}`, type, hz: 1.5, targets: [{ param: 'mix', depth: 0.25, min: 0, max: 1 }] });
    render();
    if (cb && cb.onChange) cb.onChange(track);
  }

  command('device.inspect', {
    help: 'Inspect the active track Device Chain (Note FX, Instrument, FX, Containers, Modulators)',
    run: () => ({ track: track ? track.name : null, note_fx: track?.note_fx || [], fx: track?.fx || [] }),
  });
  command('device.add_modulator', {
    help: 'Attach a modulator (lfo, follower, step, random_sh, curve) to device idx',
    run: ({ idx = 0, type = 'lfo' } = {}) => { addModulator(idx, type); return { ok: true }; },
  });
  command('device.wrap_container', {
    help: 'Add a signal-splitting container (multiband, mid_side, layer) to the track Device Chain',
    run: ({ type = 'multiband' } = {}) => { addContainer(type); return { ok: true }; },
  });
  command('note_fx.add', {
    help: 'Add a Note FX processor (arp, note_echo, scala_tuning, harmonize, chance) to the track',
    run: ({ type = 'arp', params = {} } = {}) => {
      if (!track) return { ok: false };
      track.note_fx = track.note_fx || [];
      track.note_fx.push({ type, ...params });
      render();
      if (cb && cb.onChange) cb.onChange(track);
      return { ok: true };
    },
  });

  return {
    setTrack(t) { track = t; render(); },
    render,
  };
}
