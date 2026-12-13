// checks_instruments.mjs - the Instruments tab (instbrowser.js): it opens on its key, lists presets, the project's library
// patches and the free library catalog; the paid-music filter keeps only licences that allow selling the music; a
// download needs the licence read; and a row put on a part changes what the part plays.
// The assignments run only with MIXER_CHECK_WRITE=1, on a scratch copy of a project: instruments.assign writes the score
// (backed up), so the suite's run on the shipped project leaves them out.
export default async function ({ window, document }) {
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const out = {};
  const view = () => window.mixer.state('layout').layout;
  out.toggle = !!document.querySelector('#viewbtns button[data-view="dock:instruments"]');
  window.dispatchEvent(new KeyboardEvent('keydown', { key: 'N', shiftKey: true, bubbles: true }));
  for (let i = 0; i < 60 && !document.querySelector('#dock-instruments .br-row'); i++) await wait(50);
  out.open = { dock: view().panels.dock, tab: view().dock_tab };
  out.rows = document.querySelectorAll('#dock-instruments .br-row').length;
  out.tabs = [...document.querySelectorAll('#dock-instruments .br-groups button')].map((b) => b.textContent);

  const presets = (await window.mixer.run('instruments.list', { view: 'presets', search: '' })).items;
  out.presets = presets.length;
  out.hybrid = presets.some((x) => x.value.startsWith('hybrid:'));
  out.filtered = (await window.mixer.run('instruments.list', { view: 'presets', search: 'violin' })).items.map((x) => x.value);
  await window.mixer.run('instruments.list', { search: '' });

  const safe = (await window.mixer.run('instruments.list', { view: 'libraries', safe: true })).items;
  const all = (await window.mixer.run('instruments.list', { view: 'libraries', safe: false })).items;
  out.libraries = { safe: safe.length, all: all.length, safeOnlyPaid: safe.every((x) => x.commercial_ok) };
  out.safeLabelShown = !document.querySelector('#dock-instruments .ib-safe').hidden;
  await window.mixer.run('instruments.list', { safe: true });

  try { await window.mixer.run('library.get', { id: 'vsco2_ce', licence_read: false }); out.unread = 'ran'; } catch (e) { out.unread = e.message; }
  try { await window.mixer.run('library.get', { id: 'philharmonia', licence_read: true }); out.manual = 'ran'; } catch (e) { out.manual = e.message; }

  const installed = (await window.mixer.run('instruments.list', { view: 'installed' })).items;
  out.installed = installed.map((x) => x.value);
  const S = window.__mixer.st.S;
  const part = S.tracks.find((t) => !t.audio);
  out.part = part && part.name;
  const write = globalThis.process && globalThis.process.env && globalThis.process.env.MIXER_CHECK_WRITE === '1';
  if (write && part && installed.length) {
    await window.mixer.run('instruments.assign', { track: part.name, instrument: installed[0].value });
    out.afterSfz = (window.__mixer.st.S.tracks.find((t) => t.name === part.name) || {}).instrument;
  }
  if (write && part) {
    await window.mixer.run('instruments.assign', { track: part.name, instrument: 'violin' });
    out.afterModel = (window.__mixer.st.S.tracks.find((t) => t.name === part.name) || {}).instrument;
  }
  try { await window.mixer.run('instruments.assign', { track: 'zz_none', instrument: 'violin' }); out.noPart = 'ran'; } catch (e) { out.noPart = e.message; }
  for (let i = 0; i < 60 && !document.querySelector('#dock-instruments .br-row'); i++) await wait(50);
  out.paintedAfter = document.querySelectorAll('#dock-instruments .br-row').length;
  window.dispatchEvent(new KeyboardEvent('keydown', { key: 'N', shiftKey: true, bubbles: true }));
  out.closed = view().panels.dock;
  return out;
}
