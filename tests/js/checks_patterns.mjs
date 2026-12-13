// checks_patterns.mjs - the chord lane and pattern clips: a lane set by command and read in the key, an arpeggio that
// lands on the lane's chords, a hand edit kept when the pattern changes, a step grid, the Pattern tab drawn and clicked,
// wrong commands refused, a save plan with both blocks, and everything undone at the end so the project is left as it was.
export default async function ({ window, document }) {
  const m = window.mixer, out = { failed: {} };
  const fail = (k, v) => { out.failed[k] = v; };
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  for (const n of ['chord.list', 'chord.set', 'chord.remove', 'chord.replace', 'chord.guess', 'pattern.list', 'pattern.add', 'pattern.set', 'pattern.remove'])
    if (!m.list().some((c) => c.name === n)) fail('command', n);
  await m.run('edit.clear_history');
  const parts = (await m.run('track.list')).filter((p) => !p.audio), t0 = parts[0].name;
  const notes0 = (await m.run('notes.get', { track: t0 })).length;
  // a four-chord lane, one chord a bar
  await m.run('chord.replace', { chords: [{ bar: 1, chord: 'i' }, { bar: 2, chord: 'VI' }, { bar: 3, chord: 'III' }, { bar: 4, chord: 'VII' }] });
  const L = await m.run('chord.list');
  out.lane = { key: `${L.key} ${L.mode}`, chords: L.chords.map((c) => c.chord), bar_beats: L.bar_beats };
  if (L.resolved.length !== 4 || L.resolved.some((r) => !r.in_key || !r.pcs)) fail('lane', JSON.stringify(L.resolved));
  if (!L.triads || L.triads.length !== 7) fail('triads', JSON.stringify(L.triads));
  const pcsAt = (beat) => { let cur = L.resolved[0]; for (const r of L.resolved) if (r.t <= beat + 1e-6) cur = r; return cur.pcs; };
  // an arpeggio over the four bars: every note is a note of the chord under it
  const a = await m.run('pattern.add', { track: t0, mode: 'arp', rate: 0.5, bars: 4, from_bar: 1 });
  const id = a.pattern.id;
  const mine = async () => (await m.run('notes.get', { track: t0 })).filter((n) => n.pattern === id);
  const arp = await mine();
  out.arp = { id, notes: arp.length };
  if (!arp.length) fail('arp', 'no notes');
  const off = arp.filter((n) => !pcsAt(n.t).includes(n.p % 12));
  if (off.length) fail('arp chord tones', JSON.stringify(off.slice(0, 3)));
  // a hand edit (a softer note) survives a change of style
  const all = await m.run('notes.get', { track: t0 });
  const target = all.find((n) => n.pattern === id && n.t === 0) || all.find((n) => n.pattern === id);
  await m.run('notes.set', { track: t0, notes: all.map((n) => (n === target ? Object.assign({}, n, { v: 20 }) : n)), why: 'softer' });
  const s = await m.run('pattern.set', { track: t0, id, style: 'updown' });
  out.overrides = s.pattern.overrides;
  if (!(s.pattern.overrides || []).some((o) => o.set && o.set.v < 0.2)) fail('override kept', JSON.stringify(s.pattern.overrides));
  const after = (await mine()).find((n) => n.t === target.t && n.p === target.p);
  if (after && after.v !== 20) fail('hand edit', JSON.stringify(after));
  // a step grid on another part (or the same one)
  const t1 = (parts[1] || parts[0]).name;
  const g = await m.run('pattern.add', { track: t1, mode: 'steps', rate: 0.25, bars: 1, rows: [{ p: 36, cells: [1, 0, 0, 0] }] });
  const steps = (await m.run('notes.get', { track: t1 })).filter((n) => n.pattern === g.pattern.id);
  out.steps = steps.length;
  if (steps.length !== Math.round(L.bar_beats)) fail('steps', String(steps.length));
  // wrong ones are refused and change nothing
  const H0 = (await m.run('edit.history')).undo.length;
  for (const [cmd, args] of [['pattern.add', { track: t0, mode: 'nope' }], ['pattern.set', { track: t0, id: 'ghost', rate: 1 }],
    ['chord.set', { chord: 'i' }], ['chord.replace', { chords: [{ t: -4, chord: 'i' }] }], ['pattern.add', { track: t0, mode: 'arp', id }]]) {
    let ok = false; try { await m.run(cmd, args); } catch { ok = true; }
    if (!ok) fail('refused', `${cmd} ${JSON.stringify(args)}`);
  }
  if ((await m.run('edit.history')).undo.length !== H0) fail('refused history', 'a refused command left a step');
  // the tab: the lane's chips and the cards, and its own add button
  await m.run('track.select', { track: t0 });
  await m.run('panel.open', { panel: 'pattern' });
  await wait(300);
  const dock = document.getElementById('dock-pattern');
  out.tab = { chips: dock.querySelectorAll('.pat-chip').length, cards: dock.querySelectorAll('.pat-card').length };
  if (out.tab.chips !== 4 || out.tab.cards < 1) fail('tab', JSON.stringify(out.tab));
  const btn = [...dock.querySelectorAll('.pat-addmenu button')].find((b) => /Bass/.test(b.textContent));
  btn.click();
  for (let i = 0; i < 40 && dock.querySelectorAll('.pat-card').length <= out.tab.cards; i++) await wait(100);
  out.clicked = dock.querySelectorAll('.pat-card').length;
  if (out.clicked !== out.tab.cards + 1) fail('add click', String(out.clicked));
  const plan = await m.run('project.plan');
  out.plan = { keys: plan.changes.map((c) => c.key), problems: plan.problems };
  if (!out.plan.keys.includes('chords') || !out.plan.keys.includes('patterns')) fail('plan', JSON.stringify(out.plan));
  if (!plan.ok && !(plan.problems || []).every((p) => /fx engine unavailable/.test(p))) fail('plan ok', JSON.stringify(plan.problems));
  // remove one, then undo everything: nothing left
  await m.run('pattern.remove', { track: t0, id });
  if ((await mine()).length) fail('remove', 'notes left');
  const H = await m.run('edit.history');
  await m.run('edit.jump', { steps: -H.undo.length });
  const left = await m.run('pattern.list');
  out.left = { chords: (await m.run('chord.list')).chords.length, patterns: Object.keys(left).length, notes: (await m.run('notes.get', { track: t0 })).length, unsaved: m.state().project.unsaved };
  if (out.left.chords || out.left.patterns || out.left.notes !== notes0 || out.left.unsaved) fail('left', JSON.stringify(out.left));
  await wait(200);
  if (dock.querySelectorAll('.pat-chip').length) fail('chips after undo', String(dock.querySelectorAll('.pat-chip').length));
  await m.run('edit.clear_history');
  return out;
}
