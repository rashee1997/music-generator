// checks_plugins.mjs - the plugin manager under the DOM shim: the Plugins tab lists every plugin, its switch turns a
// plugin off and on, its settings open, a folder is added (its plugin starts off) and taken off again, and the same
// actions answer as control commands. The shim's window.confirm says yes, standing in for the person at the page.
export default async function ({ window, document, wait, until }) {
  const m = window.mixer, out = { failed: {} };
  const fail = (k, v) => { out.failed[k] = String(v && v.message ? v.message : v); };
  const box = document.getElementById('dock-plugins');
  try {
    await m.run('plugin.manager');
    await until(() => box.querySelectorAll('.pm-row').length > 0, 10000);
    out.rows = box.querySelectorAll('.pm-row').length;
    out.open = !box.hidden;
  } catch (e) { fail('plugin.manager', e); }

  // the switch on a row turns the plugin off, and the listing says so
  try {
    const sw = box.querySelector('[data-key="pluginmgr.on.tilt"]');
    if (!sw) throw new Error('no switch for tilt');
    out.tiltOnBefore = sw.checked;
    sw.click();
    await until(async () => true, 50);
    let info = null;
    for (let i = 0; i < 100 && !(info && info.enabled === false); i++) { await wait(50); info = await m.run('plugin.info', { id: 'tilt' }); }
    out.tiltOffAfterClick = info && info.enabled === false;
    await until(() => { const s = box.querySelector('[data-key="pluginmgr.on.tilt"]'); return s && s.checked === false; }, 5000);
    out.switchShowsOff = box.querySelector('[data-key="pluginmgr.on.tilt"]').checked === false;
    const r = await m.run('plugin.enable', { id: 'tilt', on: true });
    out.tiltOnByCommand = r.enabled === true;
  } catch (e) { fail('switch', e); }

  // settings open under the row
  try {
    box.querySelector('[data-key="pluginmgr.settings.qc"]').click();
    await until(() => box.querySelector('.pm-detail'), 5000);
    out.settingsText = (box.querySelector('.pm-detail') || {}).textContent || '';
  } catch (e) { fail('settings', e); }

  // a folder: added by command, its plugin listed and off, then taken off
  const folder = process.env.MGP_TEST_FOLDER;
  if (folder) {
    try {
      const r = await m.run('plugin.add_folder', { path: folder });
      out.added = r.folders.map((f) => ({ path: f.path, plugins: f.plugins }));
      const info = await m.run('plugin.info', { id: 'probe_added' });
      out.addedEnabled = info.enabled;
      out.addedSource = info.source;
      try { await m.run('plugin.panel', { id: 'probe_added' }); out.offPanelOpened = true; } catch { out.offPanelOpened = false; }
      const gone = await m.run('plugin.remove_folder', { path: folder });
      out.afterRemove = gone.folders.length;
      try { await m.run('plugin.info', { id: 'probe_added' }); out.goneAfterRemove = false; } catch { out.goneAfterRemove = true; }
    } catch (e) { fail('folders', e); }
  }

  // the rescan and the files an analyzer can read
  try { out.rescan = (await m.run('plugin.rescan')).length; } catch (e) { fail('plugin.rescan', e); }
  try { const f = await m.run('plugin.files'); out.filesProject = !!f.project; out.filesIsList = Array.isArray(f.files) && Array.isArray(f.stems); } catch (e) { fail('plugin.files', e); }
  return out;
}
