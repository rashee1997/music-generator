// checks_browser.mjs - the Browser tab (browser.js): it opens on its key, lists the project's sounds by group, filters
// them, and its commands answer; a file with no stated licence is refused by browser.place without asking.
export default async function ({ window, document, wait }) {
  const out = {};
  const view = () => window.mixer.state('layout').layout;
  out.toggle = !!document.querySelector('#viewbtns button[data-view="dock:browser"]');
  window.dispatchEvent(new KeyboardEvent('keydown', { key: 'B', shiftKey: true, bubbles: true }));
  for (let i = 0; i < 40 && !document.querySelector('#dock-browser .br-row'); i++) await wait(50);
  out.open = { dock: view().panels.dock, tab: view().dock_tab };
  out.rows = document.querySelectorAll('#dock-browser .br-row').length;
  out.groups = [...document.querySelectorAll('#dock-browser .br-groups button')].map((b) => b.textContent);
  const listed = await window.mixer.run('browser.list', {});
  out.listed = listed.items.filter((x) => x.kind === 'file').map((x) => x.file);
  out.filtered = (await window.mixer.run('browser.list', { search: 'zz_no_such_sound_zz' })).items.length;
  out.emptyText = (document.querySelector('#dock-browser .br-empty') || {}).textContent || '';
  out.cleared = (await window.mixer.run('browser.list', { search: '' })).items.length;
  try { await window.mixer.run('browser.place', { file: 'sounds/x.wav', sfx: 'y' }); out.both = 'ran'; } catch (e) { out.both = e.message; }
  const unlicensed = listed.items.find((x) => x.kind === 'file' && !x.states_licence);
  if (unlicensed) {
    try { await window.mixer.run('browser.place', { file: unlicensed.file, beat: 2 }); out.unlicensed = 'ran'; } catch (e) { out.unlicensed = e.message; }
  }
  out.heard = await window.mixer.run('browser.audition', { file: out.listed[0] || 'none' }).catch((e) => e.message);
  await window.mixer.run('browser.stop', {});
  window.dispatchEvent(new KeyboardEvent('keydown', { key: 'B', shiftKey: true, bubbles: true }));
  out.closed = view().panels.dock;
  return out;
}
