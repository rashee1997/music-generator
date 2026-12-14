// checks_film.mjs - the Film workspace's page side under the DOM shim: the upload button and drop target, the Fit bar
// button, and the film.* / spotting.* commands. The test project is not a film cue, so the cue sheet commands refuse
// cleanly; a bar fit runs against its real score and is undone.
export default async function ({ window, document }) {
  const m = window.mixer, out = { failed: {}, ran: {} };
  const names = m.list().map((c) => c.name);
  out.commands = names.filter((n) => n.startsWith('film.') || n.startsWith('spotting.')).sort();
  const text = (sel) => [...document.querySelectorAll(sel)].map((b) => b.textContent);
  out.buttons = { upload: text('#filmwrap button').includes('Upload video…'), fit: text('#dock-picture button').includes('Fit bar'),
    file: !!document.querySelector('#filmwrap input[type=file]') };
  for (const [n, a] of [['film.picture', {}], ['film.hits', {}]]) {
    try { out.ran[n] = await m.run(n, a); } catch (e) { out.failed[n] = String(e.message || e); }
  }
  try { await m.run('spotting.list'); out.failed['spotting.list should refuse'] = 'it ran'; } catch (e) { out.spottingRefused = String(e.message || e); }
  try { await m.run('film.fit_bar', {}); out.failed['film.fit_bar without a time should refuse'] = 'it ran'; } catch { out.ran.refusedFit = 1; }
  // a real fit: bar 3's line moved 0.25 s later than it is now, staged, then undone
  try {
    const bar3 = await m.run('transport.seek', { bar: 3 });
    const r = await m.run('film.fit_bar', { time_s: bar3.time_s + 0.25, bar: 3 });
    out.fit = { bar: r.bar, at: r.at_s, want: +(bar3.time_s + 0.25).toFixed(4), error_ms: r.error_ms, unsaved: r.unsaved,
      staged: !!(window.__mixer.st.scoreMeta.tempo_points || []).length };
    await m.run('edit.undo');
  } catch (e) { out.failed['film.fit_bar'] = String(e.message || e); }
  out.unsaved_after = m.state().project.unsaved;
  return out;
}
