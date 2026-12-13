// checks_clips.mjs - a recorded clip's layers, the cut at a position, freezing a part and the clip editor: layers set
// and read back, wrong lists refused with no history step, a split that keeps the file where it was, a freeze that
// copies the stem and goes into the save plan, the clip editor opened by command, and everything undone at the end.
// Needs a project with a recorded part and a part with a rendered stem (the scratch project the check is run on).
export default async function ({ window, document }) {
  const m = window.mixer, out = { failed: {} };
  const fail = (k, v) => { out.failed[k] = v; };
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  for (const n of ['clip.list', 'clip.layers.set', 'clip.layers.add', 'clip.split', 'clip.open', 'track.freeze', 'track.unfreeze', 'track.bounce'])
    if (!m.list().some((c) => c.name === n)) fail('command', n);
  await m.run('edit.clear_history');
  const parts = await m.run('track.list'), rec = parts.find((p) => p.audio);
  if (!rec) { fail('setup', 'no recorded part'); return out; }
  const clips0 = await m.run('clip.list', { track: rec.name });
  out.clips = clips0.map((c) => ({ beat: c.beat, len: c.length_beats, off: c.offset_s }));
  // layers in order, read back as set
  const layers = [{ type: 'gain', points: [[0, -12], [1, 0]] }, { type: 'reverse' }, { type: 'normalise', peak_db: -3 }];
  const set = await m.run('clip.layers.set', { track: rec.name, clip: 1, layers });
  if (JSON.stringify(set.layers) !== JSON.stringify(layers)) fail('layers', JSON.stringify(set.layers));
  const add = await m.run('clip.layers.add', { track: rec.name, clip: 1, layer: { type: 'varispeed', semitones: 12 } });
  out.layers = add.layers.map((l) => l.type);
  if (add.layers.length !== 4 || add.layers[3].type !== 'varispeed') fail('add', JSON.stringify(add.layers));
  // wrong lists are refused and leave no step
  const H0 = (await m.run('edit.history')).undo.length;
  for (const bad of [[{ type: 'warp' }], [{ type: 'gain', points: [[0.5, 0], [0.2, 0]] }], [{ type: 'varispeed', semitones: 2 }, { type: 'varispeed', semitones: 1 }],
    [{ type: 'normalise', peak_db: 6 }]]) {
    let ok = false; try { await m.run('clip.layers.set', { track: rec.name, clip: 1, layers: bad }); } catch { ok = true; }
    if (!ok) fail('refused', JSON.stringify(bad));
  }
  let notRec = false; try { await m.run('clip.list', { track: parts.find((p) => !p.audio).name }); } catch { notRec = true; }
  if (!notRec) fail('refused', 'clip.list on a composed part');
  if ((await m.run('edit.history')).undo.length !== H0) fail('refused history', 'a refused command left a step');
  // a cut inside the second clip: two clips, the right one reading on from where the left stopped
  const c2 = clips0[1] || clips0[0], n2 = clips0[1] ? 2 : 1;
  const mid = c2.beat + c2.length_beats / 2;
  const two = await m.run('clip.split', { track: rec.name, clip: n2, beat: mid });
  const after = await m.run('clip.list', { track: rec.name });
  out.split = two.map((c) => ({ beat: c.beat, len: c.length_beats, off: c.offset_s }));
  if (after.length !== clips0.length + 1) fail('split count', String(after.length));
  const secsLeft = two[1].time_s - two[0].time_s;
  if (Math.abs(two[1].offset_s - (c2.offset_s + secsLeft)) > 0.01) fail('split offset', JSON.stringify(out.split));
  let outside = false; try { await m.run('clip.split', { track: rec.name, clip: 1, beat: 1e4 }); } catch { outside = true; }
  if (!outside) fail('split outside', 'a cut past the clip was taken');
  // freeze a part that has a stem: the entry is in the state and in the save plan; unfreeze is an undo step
  const stemmed = parts.find((p) => !p.audio && ['sub', 'flute_melody'].includes(p.name));
  if (stemmed) {
    const fz = await m.run('track.freeze', { track: stemmed.name });
    out.freeze = fz.frozen;
    if (!fz.frozen || fz.frozen.file !== `stems/frozen/${stemmed.name}.wav`) fail('freeze', JSON.stringify(fz));
    if (!(await m.run('track.list')).find((p) => p.name === stemmed.name).frozen) fail('frozen row', stemmed.name);
    const plan = await m.run('project.plan');
    out.plan = (plan.changes || []).map((c) => c.key);
    if (!out.plan.includes('frozen')) fail('plan frozen', JSON.stringify(out.plan));
    if ((plan.problems || []).length) fail('plan problems', JSON.stringify(plan.problems));
    await m.run('track.unfreeze', { track: stemmed.name });
    if ((await m.run('track.list')).find((p) => p.name === stemmed.name).frozen) fail('unfreeze', stemmed.name);
    let noStem = false; try { await m.run('track.freeze', { track: rec.name }); } catch { noStem = true; }
    if (!noStem) fail('freeze recorded', 'a recorded part was frozen');
  } else fail('setup', 'no part with a stem');
  // the clip editor, opened by command: its layer rows and the split button
  m.run('clip.open', { track: rec.name, clip: 1 });
  await wait(200);
  const dlg = document.getElementById('modal');
  out.editor = { rows: dlg.querySelectorAll('.clip-ly').length, split: [...dlg.querySelectorAll('button')].some((b) => /Split/.test(b.textContent)) };
  if (out.editor.rows !== 4 || !out.editor.split) fail('editor', JSON.stringify(out.editor));
  const rm = [...dlg.querySelectorAll('.clip-ly button')].find((b) => /Remove Reverse/.test(b.getAttribute('aria-label') || ''));
  if (rm) { rm.click(); await wait(100); } else fail('editor remove', 'no remove button');
  const now = (await m.run('clip.list', { track: rec.name }))[0].layers.map((l) => l.type);
  if (now.includes('reverse') || now.length !== 3) fail('editor removed', JSON.stringify(now));
  const close = [...dlg.querySelectorAll('button')].find((b) => b.textContent === 'Close');
  if (close) close.click();
  // undo everything: the clips as they came
  const steps = (await m.run('edit.history')).undo.length;
  for (let i = 0; i < steps; i++) await m.run('edit.undo');
  const back = await m.run('clip.list', { track: rec.name });
  if (JSON.stringify(back.map((c) => [c.beat, c.offset_s, c.layers.length])) !== JSON.stringify(clips0.map((c) => [c.beat, c.offset_s, c.layers.length]))) fail('undo', JSON.stringify(back));
  if (stemmed && (await m.run('track.list')).find((p) => p.name === stemmed.name).frozen) fail('undo freeze', stemmed.name);
  out.steps = steps;
  return out;
}
