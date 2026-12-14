// recording.js - a recorded part: a file dropped on the timeline (or chosen in the ⋯ menu) is uploaded to
// stems/custom/, gets an instrument preset with its source and licence, and a track in the score that starts where it
// was dropped (api/uploads.py). The engine plays a recorded file only with its source and licence stated.
import { api } from './api.js';
import { h } from './strip.js';
import { choose, modal, setBusy, toast } from './ui.js';

// A file dropped on the timeline (or chosen in the ⋯ menu) is uploaded to stems/custom/, gets an instrument preset
// with its source and licence, and a track in the score that starts where it was dropped (uploads.py).
const ROLES = ['vocal', 'melody', 'lead', 'counter', 'chord', 'pad', 'bass', 'drum', 'percussion', 'texture', 'drone', 'fx'];
export async function addRecording(file, atSec, c) {
  const S = c.session(), clock = c.clock();
  if (!S) return toast('Open a project first', true);
  if (!/\.(wav|flac|ogg|oga|aif|aiff)$/i.test(file.name) && !(file.type || '').startsWith('audio/')) return toast(`${file.name} is not an audio file`, true);
  const base = file.name.replace(/\.[^.]+$/, '').toLowerCase().replace(/[^a-z0-9_]+/g, '_').replace(/^[^a-z]+/, '').slice(0, 40) || 'recording';
  let name = base, i = 2; while (S.tracks.some((t) => t.name === name)) name = `${base}_${i++}`;
  const nm = h('input', { value: name }), role = h('select', {}, ...ROLES.map((r) => h('option', { value: r }, r)));
  // which lane: Auto listens to the file (voice_engine/classify.py) and asks only when it is unsure
  const lane = h('select', {}, ...[['auto', 'Auto: listen and decide'], ['voice', 'Voice (speech or singing)'], ['music', 'Music'],
    ['sfx', 'Sound effect'], ['ambience', 'Ambience']].map(([v, l]) => h('option', { value: v }, l)));
  role.value = /vox|vocal|voice|sing/.test(base) ? 'vocal' : /bass/.test(base) ? 'bass' : /drum|kick|snare|perc/.test(base) ? 'drum' : 'melody';
  const sb = clock.beat(atSec || 0), start = h('input', { type: 'number', value: +sb.toFixed(3), step: 0.25, min: 0 });
  const src = h('input', { placeholder: 'e.g. my own recording, 2026' }), lic = h('input', { placeholder: 'e.g. mine, all rights reserved · CC-BY 4.0' });
  const body = h('div', {},
    h('div', { class: 'note' }, `${file.name} · ${(file.size / 1048576).toFixed(1)} MB. It is copied to stems/custom/, gets its own preset (presets/instruments/<name>.json) and a part in the score. Its effects and place are then saved like any part's.`),
    h('label', { class: 'ctl' }, h('span', { class: 'lbl' }, 'Name'), nm), h('label', { class: 'ctl' }, h('span', { class: 'lbl' }, 'Lane'), lane),
    h('label', { class: 'ctl' }, h('span', { class: 'lbl' }, 'Role (music)'), role),
    h('label', { class: 'ctl' }, h('span', { class: 'lbl' }, `Start (beats) ${clock.label(sb)}`), start),
    h('label', { class: 'ctl' }, h('span', { class: 'lbl' }, 'Source'), src), h('label', { class: 'ctl' }, h('span', { class: 'lbl' }, 'Licence'), lic),
    h('div', { class: 'note' }, 'The engine plays a recorded file only with its source and licence stated.'));
  if (!await modal('Add a recorded part', body, 'Add')) return;
  setBusy(`Uploading ${file.name}…`);
  try {
    const send = async (laneValue) => {
      const q = new URLSearchParams({ name: nm.value, role: role.value, start: start.value, source: src.value, licence: lic.value,
        filename: file.name, score: S.score_file || '', lane: laneValue });
      const res = await fetch(api.url(`/api/project/${c.pid()}/upload?${q}`), { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: file });
      return [res, await res.json()];
    };
    let [res, data] = await send(lane.value);
    if (!res.ok && (data.needs || []).includes('lane')) {          // unsure: ask, never guess
      setBusy(null);
      const pick = await askLane(file.name, data);
      if (!pick) return;
      setBusy(`Adding ${file.name}…`);
      [res, data] = await send(pick);
    }
    if (!res.ok) throw new Error(data.error || res.statusText);
    const where = data.lane ? ` in the ${data.lane} lane${data.voice ? ` with the ${data.voice.replace(/_/g, ' ')} voice preset` : ''}` : '';
    toast(`Added ${data.track}${where}: ${data.seconds} s (${data.beats} beats). Written: ${data.written.join(', ')}`);
    await c.openProjectQuiet(data.track);
    c.openEditor(data.track);
  } catch (e) { toast(e.message, true); }
  setBusy(null);
}

// "Voice, music or SFX?": the classifier's guess first (the primary button), with its reason; the answer is saved on the part.
function askLane(fileName, d) {
  const lanes = [['voice', 'Voice'], ['music', 'Music'], ['sfx', 'SFX'], ['ambience', 'Ambience']];
  return choose('Voice, music or SFX?',
    `I am not sure what ${fileName} is. My best guess is ${d.guess} (${Math.round(100 * (d.confidence || 0))}% sure): ${d.why || 'its sound'}.`,
    [...lanes.map(([value, label]) => ({ label, value, primary: value === d.guess })), { label: 'Cancel', value: null }]);
}
