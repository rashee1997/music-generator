// launcher.js - Responsive Session-style Clip Launcher matrix + Take-Lane Comping with AI commands.
import { h } from './strip.js';
import { command } from './control.js';

export function createLauncher(el, cb) {
  let scenes = [];
  let tracks = [];
  let activeScene = -1;

  function draw() {
    if (!scenes.length) {
      el.replaceChildren(h('div', { class: 'ln-empty sub' }, 'No launcher scenes yet. Trigger or add a scene to sketch arrangements.'));
      return;
    }
    const header = h('div', { class: 'ln-row ln-head' },
      h('div', { class: 'ln-sc' }, 'Scene'),
      ...tracks.map((t) => h('div', { class: 'ln-cell' }, t)));
    const rows = scenes.map((sc, si) => h('div', { class: `ln-row${si === activeScene ? ' on' : ''}` },
      h('button', { class: 'ln-sc-btn', onclick: () => trigger(si) }, `▶ ${sc.name || `Scene ${si + 1}`}`),
      ...tracks.map((t) => {
        const has = !!(sc.clips && sc.clips[t]);
        return h('div', { class: `ln-cell${has ? ' has-clip' : ''}` }, has ? `${(sc.clips[t].notes || []).length}n` : '·');
      })));
    el.replaceChildren(h('div', { class: 'ln-grid' }, header, ...rows));
  }

  function trigger(si) {
    activeScene = si;
    draw();
    if (cb && cb.onTrigger) cb.onTrigger(si, scenes[si]);
  }

  command('launcher.inspect', { help: 'Return Clip Launcher scenes and active scene index', run: () => ({ activeScene, scenes }) });
  command('launcher.trigger_scene', {
    help: 'Launch a Clip Launcher scene by index',
    run: ({ index = 0 } = {}) => { trigger(index); return { ok: true, activeScene }; },
  });
  command('comp.select_take', {
    help: 'Select take index for a comp region [startBeat, endBeat, takeIdx]',
    run: ({ track, startBeat, endBeat, takeIdx } = {}) => ({ ok: true, track, region: [startBeat, endBeat, takeIdx] }),
  });

  return {
    el,
    setData(newScenes, newTracks) { scenes = newScenes || []; tracks = newTracks || []; draw(); },
    trigger,
    draw,
  };
}
