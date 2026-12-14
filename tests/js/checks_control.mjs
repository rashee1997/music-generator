// checks_control.mjs - the control API under the DOM shim: every safe command runs, its answers make sense, and the
// server's UI bridge reaches the page and brings the answer back.
export default async function ({ window, wait, until }) {
  const m = window.mixer, out = { commands: 0, ran: {}, failed: {}, bridge: null };
  const cmds = m.list(); out.commands = cmds.length;
  const tracks = await m.run('track.list');
  const t0 = tracks[0].name;
  const steps = [
    ['ui.state', {}], ['ui.commands', {}], ['ui.elements', {}],
    ['transport.where', {}], ['transport.seek', { bar: 2 }], ['transport.seek', { time_s: 1.5 }],
    ['loop.set', { from_bar: 1, to_bar: 3 }], ['loop.clear', {}],
    ['project.list', {}], ['panel.list', {}],
    ['panel.open', { panel: 'mixer' }], ['panel.close', { panel: 'stage' }], ['panel.toggle', { panel: 'stage' }],
    ['layout.apply', { name: 'arrange' }], ['layout.size', { top: 0.5, inspector_px: 300 }], ['layout.apply', { name: 'mix' }],
    ['track.get', { track: t0 }], ['track.select', { track: t0 }],
    ['track.mute', { track: t0, on: true }], ['track.mute', { track: t0, on: false }], ['track.solo', { track: t0 }], ['track.solo', { track: t0 }],
    ['track.set', { track: t0, gain_db: -3, pan: 0.2 }], ['edit.undo', {}], ['edit.redo', {}], ['edit.undo', {}],
    ['automation.get', { track: t0 }], ['automation.set', { track: t0, param: 'gain_db', points: [[0, 0], [8, -6, 's']] }],
    ['automation.set', { track: t0, param: 'gain_db', points: [] }],
    ['marker.add', { name: 'probe', bar: 2 }], ['marker.list', {}], ['marker.go', { name: 'probe' }], ['marker.remove', { name: 'probe' }],
    ['timeline.zoom', { factor: 2 }], ['timeline.fit', {}], ['timeline.show', { from_s: 2, to_s: 6 }],
    ['mix.ab', { hear: 'B' }], ['mix.ab', { hear: 'A' }], ['transport.metronome', { on: true }], ['transport.metronome', { on: false }],
    ['track.edit_notes', { track: t0 }],
    ['monitor.rotate', { yaw: 30, pitch: -10 }], ['monitor.flip', { yaw: true }], ['monitor.flip', { yaw: false }], ['monitor.rotate', { yaw: 0, pitch: 0 }],
    ['monitor.route', { route: 'headphones' }], ['monitor.route', { route: 'speakers' }],
    ['ui.click', { key: '#master' }], ['ui.read', { key: '#project' }],
  ];
  const noteTrack = tracks.find((t) => !t.audio);
  if (noteTrack) {
    steps.push(['notes.get', { track: noteTrack.name }]);
  }
  for (const [n, a] of steps) {
    try { const r = await m.run(n, a); out.ran[n] = (out.ran[n] || 0) + 1; if (n === 'transport.seek' && a.bar === 2 && !(r.bar === 2)) out.failed[n] = `bar answer ${JSON.stringify(r)}`; }
    catch (e) { out.failed[`${n} ${JSON.stringify(a)}`] = String(e.message || e); }
  }
  if (noteTrack) {
    const notes = await m.run('notes.get', { track: noteTrack.name });
    await m.run('notes.set', { track: noteTrack.name, notes: notes.slice(0, Math.max(1, notes.length - 1)) });
    const after = await m.run('notes.get', { track: noteTrack.name });
    out.notes = { before: notes.length, after: after.length };
    await m.run('edit.undo');
    out.notes.undone = (await m.run('notes.get', { track: noteTrack.name })).length;
  }
  // errors are refused cleanly
  for (const [n, a] of [['track.set', { track: 'nope', gain_db: 1 }], ['track.set', { track: t0 }], ['nope.cmd', {}], ['loop.set', { from_s: 5, to_s: 2 }], ['track.set', { track: t0, gain: 1 }]]) {
    try { await m.run(n, a); out.failed[`${n} should refuse`] = 'it ran'; } catch { out.ran[`refused ${n}`] = 1; }
  }
  // the installed plugins: listed by name, and a processor's effect reaches the chain library
  try {
    const plugs = await m.run('plugin.list');
    out.plugins = plugs.map((p) => `${p.id}:${p.kind}:${p.problems.length}`).sort();
  } catch (e) { out.failed['plugin.list'] = String(e.message || e); }
  const state = m.state();
  out.state_keys = Object.keys(state);
  out.unsaved_after = state.project.unsaved;
  // the bridge: the server queues a command, the page runs it and posts the answer
  const base = process.env.MIXER_SHIM_BASE;
  await until(async () => true, 100);
  const deadline = Date.now() + 8000; let clients = [];
  while (Date.now() < deadline) { clients = (await (await fetch(base + '/api/ui/clients')).json()).clients; if (clients.length) break; await wait(200); }
  if (clients.length) {
    const r = await (await fetch(base + '/api/ui/command', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: 'transport.seek', args: { beat: 4 }, wait: 10 }) })).json();
    const listed = await (await fetch(base + '/api/ui/commands')).json();
    const bad = await (await fetch(base + '/api/ui/command', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: 'track.set', args: { track: 'nope', gain_db: 1 }, wait: 10 }) })).json();
    out.bridge = { clients: clients.length, seek: r, listed: listed.commands.length, refused: bad };
  } else out.bridge = 'no client';
  return out;
}
