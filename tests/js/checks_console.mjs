// checks_console.mjs - the Mixer tab's console: strips per part, wide/narrow, filter by kind, hide and show, a typed level
// that is one undo step, and the console's commands.
export default async function ({ window, document }) {
  const m = window.mixer, out = { failed: {} };
  const fail = (k, v) => { out.failed[k] = v; };
  await m.run('panel.open', { panel: 'mixer' });
  const tracks = await m.run('track.list');
  const strips = () => document.querySelectorAll('#dock-mixer .mx-strip:not(.master)').length;
  out.parts = tracks.length; out.strips = strips();
  if (out.strips !== tracks.length) fail('strips', `${out.strips} for ${tracks.length}`);
  out.master = document.querySelectorAll('#dock-mixer .mx-strip.master').length;
  const w = await m.run('console.layout', { wide: true });
  if (!w.wide || !document.querySelector('#dock-mixer .mx-strip.wide')) fail('wide', JSON.stringify(w));
  out.spread = document.querySelectorAll('#dock-mixer .mx-strip.wide .mx-small').length;
  await m.run('console.layout', { wide: false });
  const t0 = tracks[0].name;
  const hid = await m.run('console.hide', { track: t0, hidden: true });
  if (!hid.hidden.includes(t0) || strips() !== tracks.length - 1) fail('hide', JSON.stringify(hid));
  out.showButton = [...document.querySelectorAll('#dock-mixer .mx-bar button')].some((b) => /hidden/.test(b.textContent));
  await m.run('console.show_all');
  if (strips() !== tracks.length) fail('show all', String(strips()));
  const kind = tracks[0].audio ? 'recording' : tracks[0].role || 'part';
  const f = await m.run('console.layout', { filter: kind });
  out.filtered = strips();
  if (!(out.filtered >= 1 && out.filtered <= tracks.length) || f.filter !== kind) fail('filter', JSON.stringify(f));
  await m.run('console.layout', { filter: 'all' });
  // the fader moves the part's level through the same edit as the panel
  const fader = document.querySelector(`#dock-mixer .mx-strip[data-part="${CSS.escape ? CSS.escape(t0) : t0}"] .mx-fader`)
    || document.querySelector('#dock-mixer .mx-strip:not(.master) .mx-fader');
  if (fader) {
    fader.value = '-4'; fader.dispatchEvent(new window.Event('input', { bubbles: true })); fader.dispatchEvent(new window.Event('change', { bubbles: true }));
    const after = await m.run('track.get', { track: t0 });
    out.level = after.gain_db;
    if (after.gain_db !== -4) fail('fader', JSON.stringify(after));
    await m.run('edit.undo');
  } else fail('fader', 'none');
  await m.run('console.reset_peaks');
  out.unsaved = (await m.run('ui.state')).project.unsaved;
  return out;
}
