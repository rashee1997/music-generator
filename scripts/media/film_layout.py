# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""film_layout.py - where a film's picture is, and which part of it a cue scores.

A film (scripts/setup_project.py --new-film) is a folder with film.json, spotting/cuesheet.json and one music
project per cue under cues/<id>/. The picture belongs to the film, not to a cue: film.json `video` names it once.
A cue scores only its own window of that picture, [in_s, out_s) in reel time from the cue sheet, so it is cut
from the film's picture (frame-exact, re-encoded once, cached) and the cue's probe, context, hits and master all
start at the cue's own zero. deliver/reel.py then places each master back at its in_s.

  film_dir_of(project)          the film folder when the project is one of its cues, else None
  film_video(film_dir)          the film's picture as an absolute path, or None
  cue_window(project)           the cue's film, id, reel, window, no-music windows and spotted hits (cue time), or None
  spotted_hits(entry)           a cue sheet entry's hand-placed hits, or None when the picture places them
  attach_video(film_dir, path)  record the picture in film.json with the facts read from the file
  window_clip(window, out_dir)  the picture of the cue's window as a file (the film's own file when it is all of it)

Standard library and ffmpeg only: the mixer and the scripts both import it.
"""
import json
import os
import subprocess

FFMPEG_TIMEOUT_S = 6 * 3600
DEFAULT_TC = '00:00:00:00'


def _load(path, default=None):
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return default


def _write(path, data):
    tmp = f'{path}.{os.getpid()}.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(data, fh, indent=2)
        fh.write('\n')
    os.replace(tmp, path)


def is_film(d):
    return bool(d) and os.path.isfile(os.path.join(d, 'film.json')) and os.path.isdir(os.path.join(d, 'cues'))


def cue_dirs(film_dir):
    """The cue folders of a film, sorted by id."""
    root = os.path.join(film_dir, 'cues')
    try:
        names = sorted(os.listdir(root))
    except OSError:
        return []
    return [os.path.join(root, n) for n in names if not n.startswith('.') and os.path.isdir(os.path.join(root, n))]


def film_dir_of(project):
    """<film>/cues/<id> -> <film>, when <film> has film.json. Anything else -> None."""
    p = os.path.abspath(project)
    up = os.path.dirname(os.path.dirname(p))
    if os.path.basename(os.path.dirname(p)) == 'cues' and os.path.isfile(os.path.join(up, 'film.json')):
        return up
    return None


def load_film(film_dir):
    return _load(os.path.join(film_dir, 'film.json'), {}) or {}


def film_video(film_dir, film=None):
    film = load_film(film_dir) if film is None else film
    v = film.get('video')
    if not v:
        return None
    p = v if os.path.isabs(v) else os.path.join(film_dir, v)
    return os.path.abspath(p) if os.path.isfile(p) else None


def _num(v, what):
    try:
        return float(v)
    except (TypeError, ValueError):
        raise ValueError(f'{what} is not a number: {v!r}') from None


def cue_window(project):
    """The cue's place in its film, or None for a project that is not a film cue.

    in_s/out_s are reel time. An out_s that is not filled in yet means "to the end of the picture", so a fresh
    scaffold scores the whole film, as before; `whole` says so. `no_music` is the cue's spotted no-music windows
    ([[a, b], ...] in reel time in the cue sheet), returned in the cue's own time and clipped to its window.
    """
    film_dir = film_dir_of(project)
    if not film_dir:
        return None
    film = load_film(film_dir)
    cue_id = os.path.basename(os.path.abspath(project))
    sheet = _load(os.path.join(film_dir, 'spotting', 'cuesheet.json'), {}) or {}
    entry = next((c for c in sheet.get('cues') or [] if str(c.get('id')) == cue_id), None)
    if entry is None:
        raise ValueError(f'cue {cue_id} is not in {os.path.join(film_dir, "spotting", "cuesheet.json")}: add it there first')
    in_s = _num(entry.get('in_s') or 0.0, f'cue {cue_id} in_s')
    out_s = entry.get('out_s')
    if out_s is None and entry.get('duration_s') is not None:
        out_s = in_s + _num(entry['duration_s'], f'cue {cue_id} duration_s')
    out_s = None if out_s is None else _num(out_s, f'cue {cue_id} out_s')
    dur = film.get('duration_s')
    dur = float(dur) if dur else None
    if in_s < 0:
        raise ValueError(f'cue {cue_id}: in_s {in_s} is before the start of the picture')
    if out_s is not None and out_s <= in_s:
        raise ValueError(f'cue {cue_id}: out_s {out_s} must be after in_s {in_s}')
    if dur is not None and in_s >= dur:
        raise ValueError(f'cue {cue_id}: in_s {in_s} is past the end of the picture ({dur:.3f} s)')
    if dur is not None and (out_s is None or out_s > dur):
        out_s = dur
    fps = float(film.get('fps') or 25.0)
    in_frame = int(round(in_s * fps))
    whole = in_frame == 0 and (out_s is None or dur is None or out_s >= dur - 0.5 / fps)
    # the picture starts on a frame: a cue sheet time between two frames is moved to the nearest one, and said
    off_frame = abs(in_frame / fps - in_s) > 1e-4
    start = in_frame / fps
    end = out_s if out_s is not None else float('inf')
    no_music = []
    for w in entry.get('no_music') or []:
        a, b = _num(w[0], f'cue {cue_id} no_music start'), _num(w[1], f'cue {cue_id} no_music end')
        a, b = max(a, start), min(b, end)
        if b > a:
            no_music.append((round(a - start, 4), round(b - start, 4)))
    return dict(film_dir=film_dir, film=film, cue=cue_id, entry=entry, reel=entry.get('reel') or 1,
                in_s=start, sheet_in_s=in_s, off_frame=off_frame, in_frame=in_frame,
                out_s=out_s, whole=whole, no_music=no_music, hits=spotted_hits(entry, start, end),
                video=film_video(film_dir, film), fps=fps)


def spotted_hits(entry, start=0.0, end=float('inf')):
    """The cue's hand-spotted hits in its own time, or None when the cue sheet has none (the picture decides).

    A cue sheet entry may carry `hits: [{t, class, offset_s?, kind?}]`, `t` being the picture moment in reel time.
    Once present (even empty) they are the cue's hits: the analysis never overwrites them, because the analysis
    rebuilds the direction sheet on every run and a hand decision has to live where the analysis does not write.
    """
    raw = entry.get('hits')
    if raw is None:
        return None
    out = []
    for h in raw:
        t = _num(h.get('t'), f'cue {entry.get("id")} hit t')
        if not start <= t < end:
            continue
        hit = {'t': round(t - start, 4), 'class': str(h.get('class') or 'dead_on'), 'kind': str(h.get('kind') or 'cut')}
        if h.get('offset_s') is not None:
            hit['offset_s'] = round(_num(h['offset_s'], f'cue {entry.get("id")} hit offset_s'), 4)
        out.append(hit)
    return sorted(out, key=lambda h: h['t'])


def probe_facts(path):
    """duration_s, fps, has_video, has_audio and the file's own start timecode, read with ffprobe."""
    p = subprocess.run(['ffprobe', '-v', 'error', '-print_format', 'json', '-show_format', '-show_streams', path],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, timeout=120)
    if p.returncode != 0:
        raise ValueError(f'{path} is not a picture ffprobe can read: {p.stderr.decode("utf-8", "replace").strip()[-300:]}')
    info = json.loads(p.stdout)
    streams = info.get('streams') or []
    v = next((s for s in streams if s.get('codec_type') == 'video'), None)
    if v is None:
        raise ValueError(f'{path} has no video stream')
    fps = 0.0
    for key in ('avg_frame_rate', 'r_frame_rate'):
        num, _, den = (v.get(key) or '').partition('/')
        try:
            if den and float(den) > 0 and float(num) > 0:
                fps = float(num) / float(den)
                break
        except ValueError:
            pass
    fmt = info.get('format') or {}
    dur = 0.0
    for cand in (fmt.get('duration'), v.get('duration')):
        try:
            dur = float(cand)
            if dur > 0:
                break
        except (TypeError, ValueError):
            pass
    tc = None
    for s in [fmt] + streams:
        tc = tc or (s.get('tags') or {}).get('timecode')
    return dict(duration_s=dur, fps=fps, has_video=True, timecode=tc,
                has_audio=any(s.get('codec_type') == 'audio' for s in streams))


def attach_video(film_dir, path):
    """Record `path` as the film's picture: its path (relative when it sits inside the film), length and rate.

    The picture's own rate wins over the one typed at scaffold time, because timecode counts the picture's frames.
    A start timecode in the file is taken only while film.json still has the default one.
    Returns (film dict, notes).
    """
    if not is_film(film_dir):
        raise ValueError(f'{film_dir} is not a film folder (no film.json and cues/)')
    src = os.path.abspath(os.path.expanduser(str(path or '').strip()))
    if not os.path.isfile(src):
        raise ValueError(f'no file at {src}')
    facts = probe_facts(src)
    film = load_film(film_dir)
    notes = []
    rel = os.path.relpath(src, film_dir)
    film['video'] = rel if not rel.startswith('..') else src
    film['duration_s'] = round(facts['duration_s'], 3)
    if facts['fps'] > 0:
        old = film.get('fps')
        film['fps'] = round(facts['fps'], 6)
        if old and abs(float(old) - facts['fps']) > 1e-3:
            notes.append(f'the picture runs at {facts["fps"]:.3f} fps, not the {float(old):g} set when the film was '
                         f'made; film.json now says {film["fps"]}')
    if facts['timecode'] and (film.get('timecode_start') or DEFAULT_TC) == DEFAULT_TC:
        film['timecode_start'] = facts['timecode']
        notes.append(f'start timecode {facts["timecode"]} taken from the file')
    _write(os.path.join(film_dir, 'film.json'), film)
    return film, notes


def _stamp(src, in_f, n_f, fps):
    st = os.stat(src)
    return dict(source=src, size=st.st_size, mtime=round(st.st_mtime, 3), in_frame=in_f, frames=n_f, fps=round(fps, 6))


def window_clip(window, out_dir, verbose=False):
    """The cue's window of the film's picture as one file. The film's own file when the window is all of it.

    Cut frame-exact (the start and length are snapped to whole frames), the video re-encoded once at high quality,
    the sound kept as 24-bit PCM, so the cue's probe, dialogue and mux read what the reel will play.
    The clip is remade only when the source file or the window changes.
    """
    src = window.get('video')
    if not src:
        raise ValueError(f'the film {window["film_dir"]} has no picture yet: add one (film.json "video")')
    if window['whole']:
        return src
    fps = float(window['fps'])
    in_f = int(window['in_frame'])
    end_s = window['out_s'] if window['out_s'] is not None else probe_facts(src)['duration_s']
    n_f = max(1, int(round(end_s * fps)) - in_f)
    os.makedirs(out_dir, exist_ok=True)
    out, meta = os.path.join(out_dir, 'window.mov'), os.path.join(out_dir, 'window.json')
    stamp = _stamp(src, in_f, n_f, fps)
    if os.path.isfile(out) and _load(meta) == stamp:
        return out
    tmp = os.path.join(out_dir, f'window.{os.getpid()}.tmp.mov')
    cmd = ['ffmpeg', '-y', '-hide_banner', '-nostdin', '-loglevel', 'error', '-ss', f'{in_f / fps:.6f}', '-i', src,
           '-map', '0:v:0', '-map', '0:a:0?', '-frames:v', str(n_f), '-t', f'{n_f / fps:.6f}',
           '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '12', '-pix_fmt', 'yuv420p',
           '-c:a', 'pcm_s24le', tmp]
    if verbose:
        print(f'  window: frames {in_f}..{in_f + n_f} of {os.path.basename(src)} -> {os.path.relpath(out, out_dir)}')
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                           timeout=FFMPEG_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f'ffmpeg timed out cutting the cue window from {src}') from None
    if p.returncode != 0 or not os.path.isfile(tmp):
        raise RuntimeError(f'ffmpeg failed cutting the cue window: {p.stderr.decode("utf-8", "replace").strip()[-600:]}')
    os.replace(tmp, out)
    _write(meta, stamp)
    return out
