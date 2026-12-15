// wiring/editcmds.js - named commands (control.js) for a part's articulation map, a clip's warp markers and a part's
// take lanes with their comp (scripts/articulation_map.py, warp.py, comping.py). Each is one undoable edit, written to
// the score by a save; the JSON is the same the score holds, so an agent can write it directly.
import { command, provideState } from '../control.js';
import { SHIPPED_MAPS, scoreNote } from '../lanesview.js';

const TRACK = { track: { type: 'string', desc: 'part name; the selected part when left out' } };

export function installEditingCommands(x) {
  const { st } = x;
  const track = (name) => {
    if (!st.S) throw new Error('no project is open (project.open opens one)');
    const n = name || st.selected;
    if (!n) throw new Error('name a part (track) or select one first');
    const t = st.S.tracks.find((p) => p.name === n) || st.S.tracks.find((p) => p.name.toLowerCase() === String(n).toLowerCase());
    if (!t) throw new Error(`no part "${n}" (track.list shows them)`);
    return t;
  };
  const put = (t, patch) => { x.edit(t, patch); x.commit(); return x.valuesOf(t); };
  const lanes = (t) => { const v = x.valuesOf(t); return { track: t.name, articulation_map: v.articulation_map, takes: (v.takes || []).map((tk, i) => ({ take: i, name: tk.name || `Take ${i + 1}`, notes: (tk.notes || []).length })), comp_regions: v.comp_regions || [] }; };
  provideState('lanes', () => (st.S && st.selected ? lanes(track()) : null));

  // ------------------------------------------------------------------ articulation maps
  command('art.map.get', { title: 'A part\'s articulation map (a shipped name, or {extends, default, articulations}) and the names its notes may use', args: TRACK, run: (a) => {
    const t = track(a.track), v = x.valuesOf(t);
    return { track: t.name, articulation_map: v.articulation_map, names: t.articulations || [], shipped: SHIPPED_MAPS };
  } });
  command('art.map.set', { title: 'Give a part an articulation map (one undo step): a shipped name (orchestral_strings, sampler_keyswitch) or {extends, default, articulations: {name: {art, group, type: attribute|direction, length, velocity, transpose, keyswitch, program, cc, channel}}}; null removes it',
    args: Object.assign({ map: { type: 'any', desc: 'null or left out removes the map' } }, TRACK), run: (a) => {
      const t = track(a.track); put(t, { articulation_map: a.map || null }); return { track: t.name, articulation_map: x.valuesOf(t).articulation_map, note: 'names are checked on save' };
    } });
  command('notes.art', { title: 'Set the articulation name of a part\'s notes in a beat range (one undo step); "a+b" plays two groups at once; null clears it',
    args: Object.assign({ art: { type: 'string' }, from_beat: { type: 'number' }, to_beat: { type: 'number' }, pitch: { type: 'number', desc: 'only notes of this MIDI pitch' } }, TRACK), run: (a) => {
      const t = track(a.track);
      if (t.audio) throw new Error(`${t.name} is a recorded part: its clips have no articulations`);
      let hit = 0;
      const arr = x.notesBeats(t).map((n) => {
        const m = Object.assign({}, n);
        if ((a.from_beat == null || n.t >= a.from_beat - 1e-6) && (a.to_beat == null || n.t < a.to_beat) && (a.pitch == null || n.p === a.pitch)) { m.art = a.art || null; hit++; }
        return m;
      });
      if (hit) x.setNotes(t, arr, a.art ? `art: ${a.art}` : 'clear art');
      return { track: t.name, changed: hit };
    } });

  // ------------------------------------------------------------------ warp markers
  const clipAt = (t, n) => { if (!t.audio) throw new Error(`${t.name} is not a recorded part`); const i = Math.round(Number(n)) - 1, c = x.notesBeats(t)[i]; if (!c) throw new Error(`${t.name} has no clip ${n} (clip.list shows them)`); return [i, c]; };
  const CLIP = Object.assign({ clip: { type: 'number', required: true, desc: 'clip number, 1 = the first (clip.list)' } }, TRACK);
  command('clip.warp.get', { title: 'A clip\'s warp markers: {markers: [[file_s, beat]], source_bpm}', args: CLIP, run: (a) => {
    const t = track(a.track), [i, c] = clipAt(t, a.clip); return { track: t.name, clip: i + 1, length_beats: c.d, warp: (c.kw && c.kw.warp) || null };
  } });
  command('clip.warp.set', { title: 'Warp a clip (one undo step): markers [[seconds into the clip\'s audio, beat of the clip], ...] pin the file to beats and the render stretches between them, pitch kept; source_bpm alone makes the clip follow the tempo map; null removes it',
    args: Object.assign({ warp: { type: 'any', desc: 'null or left out removes the warp' } }, CLIP), run: (a) => {
      const t = track(a.track), [i] = clipAt(t, a.clip); return { track: t.name, clip: i + 1, warp: x.setClipWarp(t.name, i, a.warp || null, 'warp') };
    } });

  // ------------------------------------------------------------------ take lanes and comping
  command('take.list', { title: 'A part\'s takes and its comp ({from, to, take, xfade_s} regions in beats)', args: TRACK, run: (a) => lanes(track(a.track)) });
  command('take.add', { title: 'Keep a take (one undo step): the part\'s current notes, or the notes given (score form {t, d, p, v, art, kw})',
    args: Object.assign({ name: { type: 'string' }, notes: { type: 'array' } }, TRACK), run: (a) => {
      const t = track(a.track), takes = (x.valuesOf(t).takes || []).map((tk) => JSON.parse(JSON.stringify(tk)));
      if (takes.length >= 64) throw new Error('a part keeps at most 64 takes');
      takes.push({ name: a.name || `Take ${takes.length + 1}`, notes: a.notes || x.notesBeats(t).map(scoreNote) });
      put(t, { takes }); return lanes(t);
    } });
  command('take.remove', { title: 'Remove a take (one undo step); a comp region that plays it must go first', args: Object.assign({ take: { type: 'number', required: true } }, TRACK), run: (a) => {
    const t = track(a.track), v = x.valuesOf(t), takes = (v.takes || []).slice();
    if (!takes[a.take]) throw new Error(`${t.name} has no take ${a.take} (take.list)`);
    if ((v.comp_regions || []).some((r) => (Array.isArray(r) ? r[2] : r.take) === a.take)) throw new Error(`the comp plays take ${a.take}; change it with comp.set first`);
    takes.splice(a.take, 1);
    const comp = (v.comp_regions || []).map((r) => (Array.isArray(r) ? { from: r[0], to: r[1], take: r[2] } : Object.assign({}, r))).map((r) => Object.assign(r, { take: r.take > a.take ? r.take - 1 : r.take }));
    put(t, { takes: takes.length ? takes : null, comp_regions: comp.length ? comp : null }); return lanes(t);
  } });
  command('comp.set', { title: 'Set a part\'s comp (one undo step): regions [{from, to, take, xfade_s}] in beats, take numbers from 0; a recorded part crossfades each join (xfade_s, 0.01 s by default); [] plays the part\'s own notes. A save writes the notes as the comp plays them',
    args: Object.assign({ regions: { type: 'array', required: true } }, TRACK), run: (a) => {
      const t = track(a.track), n = (x.valuesOf(t).takes || []).length;
      for (const r of a.regions) {
        if (!(r && r.to > r.from && r.from >= 0)) throw new Error('each region is {from, to, take} with 0 <= from < to');
        if (!(r.take >= 0 && r.take < n)) throw new Error(`take ${r && r.take} is not one of the ${n} takes (take.list)`);
      }
      put(t, { comp_regions: a.regions.length ? a.regions.slice().sort((p, q) => p.from - q.from) : null }); return lanes(t);
    } });
  command('lanes.open', { title: 'Open a part\'s Lanes dialog (articulation map, takes, comp)', args: TRACK, run: (a) => { const t = track(a.track); x.openLanes(t); return { track: t.name }; } });
}
