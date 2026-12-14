// wiring/filmcommands.js - the Film workspace's named commands (control.js): the picture, the cue sheet and the
// bar fit, each calling what its own button calls (film.js, spotting.js, picturelanes.js, app.js fitBarAt).
// Times: picture and cue sheet times are seconds of the picture (reel time for the cue sheet, which also takes
// timecode text); a bar fit takes a hit number or a timeline second.
import { command } from '../control.js';
import { api } from '../api.js';

export function installFilmCommands(x) {
  const { st } = x;
  const need = () => { if (!st.S || !st.pid) throw new Error('no project is open (project.open opens one)'); return st.S; };
  const film = () => { need(); const f = x.film(); if (!f) throw new Error('the Film workspace is not ready'); return f; };
  const sheet = () => {
    need(); const s = x.spotting();
    if (!s || !s.data) throw new Error('this project is not a cue of a film (or its cue sheet has not loaded: panel.open spotting)');
    return s;
  };
  const picRow = (p) => (p ? { source: p.source ? { file: p.source.name || null, fps: p.source.fps, duration_s: p.source.duration_s } : null,
    prepared: !!(p.prepared && p.prepared.proxy), stale: !!p.stale, hits: (p.hits || []).length, cuts: (p.accepted ? p.accepted.cuts : p.cuts || []).length,
    can: p.can || {}, problems: p.problems || [], film: p.film || null } : null);

  command('film.picture', { title: 'The open cue\'s picture: its file, frame rate, length, whether it is prepared and analysed, and what can be done', run: () => {
    const f = film(); return Object.assign(picRow(f.picture) || {}, { offset_frames: Math.round(f.offset * f.fps), busy: f.busy });
  } });
  command('film.add_video', { title: 'Use a video file already on the server\'s disk as the picture, then analyse it (a job; film.picture shows the result)',
    danger: true, args: { path: { type: 'string', required: true, desc: 'the file\'s full path on the machine the mixer API runs on' } },
    run: ({ path }) => { film().addVideo(path); return { started: true }; } });
  command('film.upload', { title: 'Open the file picker to send a video from this computer (the person picks the file; it is kept in the film\'s picture folder and analysed)',
    danger: true, run: () => { film().chooseFile(); return { picker: 'open' }; } });
  command('film.cancel_upload', { title: 'Stop a video upload that is under way: nothing is kept', run: () => { need(); api.cancelUpload(st.pid); return { cancelled: true }; } });
  command('film.analyse', { title: 'Analyse the picture again (cuts, motion, speech, hits, then the playback copy)', danger: true,
    run: () => { film().analyse(); return { started: true }; } });
  command('film.hits', { title: 'The picture\'s hits as placed, numbered, in picture seconds', run: () => { need(); return x.lanes().hits(); } });
  command('film.fit_bar', {
    title: 'Put a bar line on a picture hit: stages the tempo points that land the bar there (the bar before the previous hit stays put) and keeps the picture\'s own sounds on their frames. Save writes it',
    args: {
      hit: { type: 'number', desc: 'the hit\'s number (film.hits); or give time_s' },
      time_s: { type: 'number', desc: 'the timeline second the bar line must fall on' },
      bar: { type: 'number', desc: 'the bar to move there (default: the nearest bar line)' },
      anchor_bar: { type: 'number', desc: 'the bar line that stays put (default: the last one at or before the previous hit, else bar 1)' },
    },
    run: async (a) => {
      need();
      if (a.hit == null && a.time_s == null) throw new Error('give hit (film.hits numbers them) or time_s');
      let t = a.time_s, after = null;
      if (a.hit != null) {
        const hs = x.lanes().hits(), h = hs[a.hit - 1];
        if (!h) throw new Error(`no hit ${a.hit}: there are ${hs.length}`);
        const off = x.film() ? x.film().offset : 0;
        t = h.t + off;
        const prev = hs.map((q) => q.t).filter((q) => q < h.t - 1e-3).sort((p, q) => p - q).pop();
        if (prev != null) after = prev + off;
      }
      const r = await x.fitBarAt(t, { bar: a.bar, anchor_bar: a.anchor_bar, after_t: a.anchor_bar == null ? after : null });
      return { bar: r.bar, at_s: r.t, was_s: r.was_t, anchor_bar: r.anchor_bar, bpm: r.bpm, written_bpm: r.written_bpm, change_pct: r.change_pct,
        error_ms: r.error_ms, kept_on_picture: Object.keys(r.keep), notes: r.notes, unsaved: x.changed() };
    },
  });

  command('spotting.list', { title: 'The film\'s cue sheet: each cue\'s reel, in and out, title, purpose, music, silence, no-music windows and state; cue folders not on the sheet', run: () => {
    const s = sheet(), d = s.data;
    return { film: d.film, pending_changes: s.pending, loose: d.loose || [],
      cues: d.cues.map((c) => ({ id: c.id, title: c.title, reel: c.reel, in_s: c.in_s, out_s: c.out_s, purpose: c.purpose || null, music: c.music || null,
        silence: !!c.silence, no_music: c.no_music, open: !!c.open, status: c.status || null })) };
  } });
  command('spotting.set_cue', { title: 'Change a cue on the cue sheet (staged until spotting.save, as the table\'s edits are)', args: {
    id: { type: 'string', required: true }, title: { type: 'string' }, reel: { type: 'string' },
    in_s: { type: 'any', desc: 'reel seconds, or the film\'s timecode as text' }, out_s: { type: 'any', desc: 'reel seconds, or timecode text' },
    purpose: { type: 'string', desc: 'what the music does in the scene' }, music: { type: 'string', desc: 'what the music is' },
    silence: { type: 'boolean', desc: 'a planned silence' }, no_music: { type: 'array', desc: '[[start, end]] in reel seconds' },
  }, run: (a) => { const { id, ...patch } = a; return sheet().setCue(id, patch); } });
  command('spotting.set_film', { title: 'Change the film\'s title or start timecode (staged until spotting.save)', args: {
    title: { type: 'string' }, timecode_start: { type: 'string', desc: 'e.g. 01:00:00:00' } },
  run: (a) => { const s = sheet(), p = {}; if (a.title != null) p.title = a.title; if (a.timecode_start != null) p.timecode_start = a.timecode_start; s.setFilm(p); return { pending_changes: s.pending }; } });
  command('spotting.save', { title: 'Write the staged cue sheet changes (spotting/cuesheet.json, film.json)', danger: true,
    run: async () => { const s = sheet(); await s.save(); return { pending_changes: s.pending }; } });
  command('spotting.add_cue', { title: 'Add a cue: makes its folder (its own music project) and puts it on the sheet; an existing cue folder not on the sheet is put back',
    danger: true, args: { id: { type: 'string', required: true, desc: 'e.g. 1m4' }, title: { type: 'string' }, reel: { type: 'string' },
      in_s: { type: 'any', required: true }, out_s: { type: 'any', required: true } },
    run: (a) => sheet().addCue(a) });
  command('spotting.remove_cue', { title: 'Take a cue off the cue sheet (its folder and music stay on disk, and it can be put back)', danger: true,
    args: { id: { type: 'string', required: true } }, run: ({ id }) => sheet().removeCue(id) });
}
