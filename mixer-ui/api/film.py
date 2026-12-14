"""film.py - the picture of a film cue for the mixer's Film workspace: facts, media and the cut review.

The picture is read, never edited. Everything here is derived from what `scripts/video_score.py` already wrote
(reports/video_probe.json, analysis/reel_<id>_context.json, reports/video_rows.json) and from film.json when the
project is a cue of a film (cues/<id>/ under a folder made by `setup_project.py --new-film`).

  picture(pid)          one JSON for the page: source facts, timecode, cuts with their scdet scores, shots, scenes,
                        motion, speech, hits with their class windows, no-music windows, the video.* gate rows
  prepare(pid)          the media the browser plays from, made once with ffmpeg into analysis/picture/:
                        an all-intra low-res proxy (seeks on any frame), a filmstrip sprite, the guide audio's envelope
  frame(pid, n)         one exact frame as a JPEG, cut from the original (the proxy is for playback, not for checking)
  save_cuts(pid, body)  the cuts accepted in the review, into the spotting cut list, with provenance
  add_video(pid, body)  a picture for the project ({path} of a file on this computer): a film cue records it as the
                        film's picture (film.json); then analyse() runs
  receive_video(pid, stream, n, filename)
                        a video file sent from the browser (the raw request body, streamed to disk in pieces): kept
                        in the film's picture/ folder (the project's, outside a film), then add_video() takes it
  analyse(pid)          video_score.py --analyse-only as a job, then prepare() again, so the page shows the new picture

A film cue sees only its own window of the film (scripts/film_layout.py): its probe, stills and lanes start at the
cue's zero, its timecode at the film's start timecode plus the cue's first frame, and its accepted cuts are kept in
the film's cut list in reel time.

Only the original picture is ever muxed: the proxy and the stills are working copies.
"""
import datetime
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import time

import film_layout
from common import _load_json, _write_json, project_lock
from projects import project_dir

PICTURE_DIR = ('analysis', 'picture')
PROXY_HEIGHT = 360
STRIP_TILES_MAX = 240          # one sprite row; 240 tiles x 120 px stays well inside a browser image
STRIP_TILE_W = 120
GUIDE_HOP_S = 0.05             # one envelope point per 50 ms: finer than a frame at 24 fps, coarse enough to send whole
FFMPEG_TIMEOUT_S = 6 * 3600    # hang guard (the same as video_probe's), not a limit
UPLOAD_DIR = 'picture'         # <film>/picture/ (or <project>/picture/): where a video sent from the browser is kept
UPLOAD_MAX_BYTES = 64 * 2 ** 30                 # a feature reel in ProRes is tens of GB; the disk check is the real limit
UPLOAD_SPARE_BYTES = 512 * 2 ** 20              # left free on the disk after an upload, for the proxy and the analysis
UPLOAD_CHUNK = 4 * 2 ** 20
VIDEO_EXTS = ('.mov', '.mp4', '.m4v', '.mxf', '.mkv', '.avi', '.webm', '.mpg', '.mpeg', '.mts', '.m2ts', '.ts')


# ------------------------------------------------------------------------------------------------ timecode
def is_drop_rate(fps):
    """29.97 and 59.94 are the only rates SMPTE drop-frame counting exists for."""
    return any(abs(float(fps) - r) < 0.01 for r in (30000 / 1001, 60000 / 1001))


def nominal_rate(fps):
    """The integer frame count a timecode second holds: 24 for 23.976, 30 for 29.97."""
    return max(1, int(round(float(fps))))


def frames_to_tc(frame, fps, drop=False):
    """Frame number (0 = the first frame) -> 'HH:MM:SS:FF' (';' before the frames when drop-frame)."""
    nom, frame = nominal_rate(fps), int(frame)
    if drop and is_drop_rate(fps):
        d = 2 * (nom // 30)
        per10, per1 = nom * 600 - d * 9, nom * 60 - d
        tens, rem = divmod(frame, per10)
        frame += d * 9 * tens + (d * ((rem - d) // per1) if rem > d else 0)
    hh, rest = divmod(frame, nom * 3600)
    mm, rest = divmod(rest, nom * 60)
    ss, ff = divmod(rest, nom)
    sep = ';' if drop and is_drop_rate(fps) else ':'
    return f'{hh % 24:02d}:{mm:02d}:{ss:02d}{sep}{ff:02d}'


def tc_to_frames(tc, fps, drop=None):
    """'HH:MM:SS:FF' or 'HH:MM:SS;FF' -> frame number. `drop` defaults to what the separator says."""
    s = str(tc).strip()
    parts = s.replace(';', ':').split(':')
    if len(parts) != 4 or not all(p.isdigit() for p in parts):
        raise ValueError(f'timecode "{tc}" is not HH:MM:SS:FF')
    hh, mm, ss, ff = (int(p) for p in parts)
    nom = nominal_rate(fps)
    if ff >= nom or ss >= 60 or mm >= 60:
        raise ValueError(f'timecode "{tc}" is out of range at {nom} frames a second')
    drop = (';' in s) if drop is None else bool(drop)
    n = (hh * 3600 + mm * 60 + ss) * nom + ff
    if drop and is_drop_rate(fps):
        d = 2 * (nom // 30)
        if ss == 0 and ff < d and mm % 10:
            raise ValueError(f'timecode "{tc}" is a label drop-frame skips (no frame carries it)')
        mins = hh * 60 + mm
        n -= d * (mins - mins // 10)
    return n


# ------------------------------------------------------------------------------------------------ where things are
def _pic_dir(pdir):
    return os.path.join(pdir, *PICTURE_DIR)


_film_dir = film_layout.film_dir_of            # <film>/cues/<id> -> <film>, else None


def _window(pdir, problems=None):
    """The cue's window in its film (film_layout.cue_window), None for a plain project or a cue sheet that is wrong."""
    try:
        return film_layout.cue_window(pdir)
    except ValueError as exc:
        if problems is not None:
            problems.append(f'cue sheet: {exc}')
        return None


def _film_block(w):
    if not w:
        return None
    return dict(title=w['film'].get('title'), folder=os.path.basename(w['film_dir']), cue=w['cue'], reel=w['reel'],
                in_s=round(w['in_s'], 4), out_s=None if w['out_s'] is None else round(w['out_s'], 4), whole=w['whole'],
                video=os.path.basename(w['video']) if w['video'] else None, has_video=bool(w['video']))


def _stale(pdir, w, probe):
    """True when the cue sheet or the film's picture changed since this cue was analysed."""
    if not w or not w['video'] or not probe.get('path'):
        return False
    if w['whole']:
        return os.path.abspath(probe['path']) != w['video']
    stamp = _load_json(os.path.join(pdir, 'analysis', 'window.json'), None)
    if not stamp or os.path.abspath(probe['path']) != os.path.join(os.path.abspath(pdir), 'analysis', 'window.mov'):
        return True
    end = w['out_s'] if w['out_s'] is not None else float(w['film'].get('duration_s') or 0.0)
    return (stamp.get('source') != w['video'] or int(stamp.get('in_frame', -1)) != w['in_frame'] or
            int(stamp.get('frames', -1)) != max(1, int(round(end * w['fps'])) - w['in_frame']))


def _film_json(pdir):
    for d in (pdir, _film_dir(pdir)):
        if d and os.path.isfile(os.path.join(d, 'film.json')):
            return d, _load_json(os.path.join(d, 'film.json'), {}) or {}
    return None, {}


def _cutlist_path(pdir):
    return os.path.join(_film_dir(pdir) or pdir, 'spotting', 'cutlist.json')


def source_path(pdir):
    """The original picture: the probe's own record first, then film.json's `video`. None when there is none."""
    probe = _load_json(os.path.join(pdir, 'reports', 'video_probe.json'), {}) or {}
    cands = [probe.get('path')]
    fdir, film = _film_json(pdir)
    if film.get('video'):
        cands.append(film['video'] if os.path.isabs(film['video']) else os.path.join(fdir, film['video']))
    for c in cands:
        if c and os.path.isfile(c):
            return os.path.abspath(c)
    return None


def has_ffmpeg():
    return bool(shutil.which('ffmpeg') and shutil.which('ffprobe'))


def _run(cmd):
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL,
                           timeout=FFMPEG_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        raise RuntimeError(f'{cmd[0]} timed out') from None
    if p.returncode != 0:
        raise RuntimeError(f'{cmd[0]} failed: {p.stderr.decode("utf-8", "replace").strip()[-500:]}')
    return p.stdout


def _replace_into(tmp, path):
    os.replace(tmp, path)
    return path


# ------------------------------------------------------------------------------------------------ the page's JSON
def _latest_video_block(pdir):
    rows = _load_json(os.path.join(pdir, 'reports', 'video_rows.json'), {}) or {}
    return rows, (rows.get('video') or {})


def hit_classes(pdir):
    """{class: {after_s, window_s}} from the film's hits preset (project overrides included), {} without one."""
    try:
        import presets
        presets.add_project(pdir)
        return (presets.get('film', 'hits') or {}).get('classes') or {}
    except Exception:
        return {}


def _hits(pdir, video_block, w=None):
    """Hits as placed, each with its class window in picture seconds (relative to its picture moment).
    A cue whose hits were spotted by hand (the cue sheet) shows those, placed with their own offset or their class's."""
    classes = hit_classes(pdir)
    spotted = w.get('hits') if w else None
    if spotted is not None:
        hits = [dict(h, event_t=h['t'], t=h['t'] + float(h['offset_s'] if h.get('offset_s') is not None else
                                                         (classes.get(h['class']) or {}).get('after_s', 0.0)),
                     sync='hard' if h.get('kind') == 'cut' else 'soft', spotted=True) for h in spotted]
    else:
        hits = video_block.get('hits')
        if not hits:
            sheet = _load_json(os.path.join(pdir, 'direction', 'direction_sheet.json'), {}) or {}
            hits = sheet.get('hits') or []
    out = []
    for h in hits:
        cls = h.get('class') or 'dead_on'
        event = float(h.get('event_t', h.get('t', 0.0)))
        win = (classes.get(cls) or {}).get('window_s')
        out.append(dict(t=round(float(h.get('t', event)), 4), event_t=round(event, 4), kind=h.get('kind'),
                        sync=h.get('sync'), cls=cls, window_s=list(win) if win else None, spotted=bool(h.get('spotted'))))
    return out


def picture(pid):
    pdir = project_dir(pid)
    src = source_path(pdir)
    probe = _load_json(os.path.join(pdir, 'reports', 'video_probe.json'), {}) or {}
    rows, vblock = _latest_video_block(pdir)
    problems = []
    w = _window(pdir, problems)
    fblock = _film_block(w)
    is_cue = bool(_film_dir(pdir))
    can = dict(add=has_ffmpeg(), analyse=has_ffmpeg() and (bool(w and w['video']) or (bool(src) and not is_cue)))
    if not has_ffmpeg():
        problems.append('ffmpeg is not installed: the picture cannot be read or played (install ffmpeg and reopen)')
    if not probe:
        if w and w['video']:
            problems.append(f'the film has a picture ({fblock["video"]}); this cue\'s part of it is not analysed yet')
        elif is_cue:
            problems.append('the film has no picture yet: add the video file')
        else:
            problems.append('this project has no picture yet: add a video file')
    elif not src:
        problems.append(f'the probed picture is gone from {probe.get("path")}')
    stale = _stale(pdir, w, probe) if probe else False
    if stale:
        problems.append('the cue sheet or the film\'s picture changed since this cue was analysed: analyse it again')
    if not probe:
        return dict(ok=False, problems=problems, can=can, film=fblock, stale=False)

    facts = probe.get('source') or {}
    fdir, film = _film_json(pdir)
    meta = _load_json(os.path.join(_pic_dir(pdir), 'meta.json'), {}) or {}
    fps = float(facts.get('fps') or film.get('fps') or 25.0)
    start = film.get('timecode_start') or meta.get('timecode') or '00:00:00:00'
    drop = ';' in start or bool(film.get('drop_frame'))
    try:
        start_frame = tc_to_frames(start, fps, drop)
    except ValueError as exc:
        problems.append(f'film.json timecode_start: {exc}; counting from 00:00:00:00')
        start, start_frame = '00:00:00:00', 0
    if w and w['in_frame']:                 # a cue's first frame is the film's frame in_frame
        start_frame += w['in_frame']
        start = frames_to_tc(start_frame, fps, drop and is_drop_rate(fps))
    ctx = {}
    for name in sorted(os.listdir(os.path.join(pdir, 'analysis'))) if os.path.isdir(os.path.join(pdir, 'analysis')) else []:
        if name.startswith('reel_') and name.endswith('_context.json'):
            ctx = _load_json(os.path.join(pdir, 'analysis', name), {}) or {}
            break
    try:
        import presets
        presets.add_project(pdir)
        scdet_t = float(presets.get('film', 'analysis')['probe']['scene_cut']['threshold'])
    except Exception:
        scdet_t = None
    accepted = _load_json(_cutlist_path(pdir), None)
    if w and isinstance(accepted, dict) and accepted.get('cuts'):      # reel time -> this cue's time, its window only
        length = float(facts.get('duration_s') or 0.0)
        accepted = dict(accepted, cuts=[round(float(c) - w['in_s'], 4) for c in accepted['cuts']
                                        if w['in_s'] <= float(c) < w['in_s'] + length])
    pic = _pic_dir(pdir)
    strip = _load_json(os.path.join(pic, 'filmstrip.json'), None)
    guide = _load_json(os.path.join(pic, 'guide_env.json'), None)
    return dict(
        ok=bool(src) and has_ffmpeg(), problems=problems,
        source=dict(name=os.path.basename(src or probe.get('path') or ''), duration_s=float(facts.get('duration_s') or 0.0),
                    fps=fps, width=facts.get('width'), height=facts.get('height'), has_audio=bool(facts.get('has_audio')),
                    video_codec=facts.get('video_codec')),
        timecode=dict(start=start, start_frame=start_frame, drop_frame=drop and is_drop_rate(fps),
                      nominal=nominal_rate(fps), origin='film.json' if film.get('timecode_start') else
                      ('the file' if meta.get('timecode') else 'default')),
        cuts=probe.get('cuts') or [], cut_source=probe.get('cut_source'), scdet_threshold=scdet_t,
        accepted=(dict(cuts=accepted.get('cuts') or [], threshold=accepted.get('threshold'),
                       provenance=accepted.get('provenance')) if isinstance(accepted, dict) and accepted.get('cuts') else None),
        motion=dict(fps=float(probe.get('analysis_fps') or 0.0), curve=probe.get('motion_curve') or []),
        motion_peaks=probe.get('motion_peaks') or [],
        shots=ctx.get('shots') or [], scenes=ctx.get('scenes') or [], cut_phase=ctx.get('cut_phase') or {},
        speech=((ctx.get('speech') or {}).get('segments') or (vblock.get('mix') or {}).get('speech_segments') or []),
        silence_windows=ctx.get('silence_windows') or [],
        hits=_hits(pdir, vblock, w), hits_spotted=bool(w and w.get('hits') is not None),
        hit_classes={k: dict(after_s=float(v.get('after_s', 0.0)), window_s=v.get('window_s'))
                     for k, v in hit_classes(pdir).items()},
        gate=[dict(level=r.get('level'), check=r.get('check'), detail=r.get('detail')) for r in rows.get('rows') or []],
        prepared=dict(proxy=os.path.isfile(os.path.join(pic, 'proxy.mp4')), filmstrip=strip, guide=guide),
        can=can, film=fblock, stale=stale,
    )


# ------------------------------------------------------------------------------------------------ media
def _proxy(src, pic):
    """All-intra H.264 at PROXY_HEIGHT, every source frame kept: any frame is a keyframe, so a seek is one decode."""
    out = os.path.join(pic, 'proxy.mp4')
    tmp = os.path.join(pic, 'proxy.tmp.mp4')
    _run(['ffmpeg', '-y', '-hide_banner', '-nostdin', '-v', 'error', '-i', src, '-an', '-sn',
          '-vf', f'scale=-2:min({PROXY_HEIGHT}\\,ih)', '-fps_mode', 'passthrough',
          '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23', '-g', '1', '-pix_fmt', 'yuv420p',
          '-movflags', '+faststart', tmp])
    return _replace_into(tmp, out)


def _filmstrip(src, pic, duration_s):
    """One sprite row of thumbnails, one per `step_s`, and the index the page draws it from."""
    count = max(1, min(STRIP_TILES_MAX, int(math.ceil(max(duration_s, 0.1)))))
    step = max(duration_s, 0.1) / count
    tmp, out = os.path.join(pic, 'filmstrip.tmp.jpg'), os.path.join(pic, 'filmstrip.jpg')
    _run(['ffmpeg', '-y', '-hide_banner', '-nostdin', '-v', 'error', '-i', src, '-an', '-sn',
          '-vf', f'fps=1/{step:.6f}:round=down,scale={STRIP_TILE_W}:-2,tile={count}x1',
          '-frames:v', '1', '-q:v', '5', tmp])
    _replace_into(tmp, out)
    idx = dict(step_s=round(step, 6), count=count, tile_w=STRIP_TILE_W)
    _write_json(os.path.join(pic, 'filmstrip.json'), idx)
    return idx


def _guide(pdir, src, pic):
    """The film's own sound: out/dialogue.wav when the scoring run extracted it, else extracted here; then its level
    envelope in dBFS for the speech lane (the page draws it without downloading the audio)."""
    import numpy as np
    import soundfile as sf
    wav = os.path.join(pdir, 'out', 'dialogue.wav')
    if not os.path.isfile(wav):
        wav = os.path.join(pic, 'guide.wav')
        tmp = os.path.join(pic, 'guide.tmp.wav')
        _run(['ffmpeg', '-y', '-hide_banner', '-nostdin', '-v', 'error', '-i', src, '-vn', '-ac', '2', '-ar', '44100', tmp])
        _replace_into(tmp, wav)
    y, sr = sf.read(wav, always_2d=True, dtype='float32')
    mono = y.mean(axis=1)
    hop = max(1, int(round(GUIDE_HOP_S * sr)))
    n = len(mono) // hop
    rms = np.sqrt(np.mean(mono[:n * hop].reshape(n, hop).astype(np.float64) ** 2, axis=1)) if n else np.zeros(0)
    db = np.maximum(-90.0, 20.0 * np.log10(np.maximum(rms, 1e-9)))
    env = dict(hop_s=hop / sr, db=[round(float(v), 1) for v in db], file=os.path.relpath(wav, pdir))
    _write_json(os.path.join(pic, 'guide_env.json'), env)
    return env


def _meta(src, pic):
    """The file's own start timecode (a stream or format `timecode` tag), when it carries one."""
    info = json.loads(_run(['ffprobe', '-v', 'error', '-print_format', 'json', '-show_format', '-show_streams', src]))
    tc = None
    for s in [info.get('format') or {}] + (info.get('streams') or []):
        tc = tc or (s.get('tags') or {}).get('timecode')
    meta = dict(timecode=tc)
    _write_json(os.path.join(pic, 'meta.json'), meta)
    return meta


def prepare(pid, body=None):
    """Make what the browser plays from. Each piece is made once; `force` remakes them (a new cut of the film)."""
    pdir = project_dir(pid)
    src = source_path(pdir)
    if not has_ffmpeg():
        raise ValueError('ffmpeg is not installed: the picture cannot be prepared')
    if not src:
        raise ValueError('this project has no picture to prepare (run scripts/video_score.py on it first)')
    pic = _pic_dir(pdir)
    os.makedirs(pic, exist_ok=True)
    force = bool((body or {}).get('force'))
    probe = _load_json(os.path.join(pdir, 'reports', 'video_probe.json'), {}) or {}
    duration = float((probe.get('source') or {}).get('duration_s') or 0.0)
    made = []
    if force or not os.path.isfile(os.path.join(pic, 'meta.json')):
        _meta(src, pic); made.append('meta')
    if force or not os.path.isfile(os.path.join(pic, 'proxy.mp4')):
        _proxy(src, pic); made.append('proxy')
    if force or not os.path.isfile(os.path.join(pic, 'filmstrip.json')):
        _filmstrip(src, pic, duration); made.append('filmstrip')
    if (force or not os.path.isfile(os.path.join(pic, 'guide_env.json'))) and (probe.get('source') or {}).get('has_audio'):
        _guide(pdir, src, pic); made.append('guide')
    if force:
        shutil.rmtree(os.path.join(pic, 'frames'), ignore_errors=True)
    return dict(ok=True, made=made)


def media_path(pid, name):
    """A prepared file the page may fetch: the proxy, the filmstrip, the guide audio or the program bus's voice."""
    pdir = project_dir(pid)
    pic = _pic_dir(pdir)
    if name in ('proxy.mp4', 'filmstrip.jpg', 'program_voice.wav'):
        return os.path.join(pic, name)
    if name == 'guide.wav':
        env = _load_json(os.path.join(pic, 'guide_env.json'), {}) or {}
        return os.path.join(pdir, env['file']) if env.get('file') else os.path.join(pic, 'guide.wav')
    raise KeyError(f'no such picture file {name}')


def frame(pid, n):
    """Frame n of the original as a JPEG path, cut once and cached. An accurate input seek lands on the first frame at
    or after the asked time, so the time asked is a quarter frame before frame n's own timestamp."""
    pdir = project_dir(pid)
    src = source_path(pdir)
    if not src:
        raise KeyError('no such picture (this project has no probed picture)')
    n = int(n)
    if n < 0:
        raise ValueError('a frame number is 0 or more')
    probe = _load_json(os.path.join(pdir, 'reports', 'video_probe.json'), {}) or {}
    fps = float((probe.get('source') or {}).get('fps') or 25.0)
    cache = os.path.join(_pic_dir(pdir), 'frames')
    out = os.path.join(cache, f'{n}.jpg')
    if not os.path.isfile(out):
        os.makedirs(cache, exist_ok=True)
        tmp = os.path.join(cache, f'{n}.{os.getpid()}.tmp.jpg')
        t = max(0.0, (n - 0.25) / fps)
        _run(['ffmpeg', '-y', '-hide_banner', '-nostdin', '-v', 'error', '-ss', f'{t:.6f}', '-i', src,
              '-frames:v', '1', '-an', '-q:v', '3', tmp])
        if not os.path.isfile(tmp):
            raise KeyError(f'no such frame {n} (past the end of the picture)')
        _replace_into(tmp, out)
    return out


def save_cuts(pid, body):
    """The cuts accepted in the review become the spotting cut list. The probe's own list is left as it is: it stays
    the candidate list, and the review says which candidates are cuts."""
    pdir = project_dir(pid)
    cuts = body.get('cuts')
    if not isinstance(cuts, list) or not all(isinstance(c, (int, float)) and c >= 0 for c in cuts):
        raise ValueError('cuts must be a list of times in seconds')
    probe = _load_json(os.path.join(pdir, 'reports', 'video_probe.json'), {}) or {}
    path = _cutlist_path(pdir)
    from common import load_json_strict
    data = load_json_strict(path, {}) or {}
    today = datetime.date.today().isoformat()
    w = _window(pdir)
    cuts = sorted(round(float(c), 4) for c in cuts)
    if w:       # the film's cut list is in reel time: this cue replaces the cuts inside its own window only
        length = float((probe.get('source') or {}).get('duration_s') or 0.0)
        lo, hi = w['in_s'], w['in_s'] + length
        keep = [float(c) for c in data.get('cuts') or [] if not lo <= float(c) < hi]
        cuts = sorted(round(c, 4) for c in keep + [lo + c for c in cuts if c < length])
    data.update(source=(w['video'] if w else None) or source_path(pdir),
                fps=float((probe.get('source') or {}).get('fps') or data.get('fps') or 25.0), cuts=cuts)
    if body.get('threshold') is not None:
        data['threshold'] = float(body['threshold'])
    prov = dict(data.get('provenance') or {})
    prov['cuts'] = (f'accepted in the mixer cut review on {today}, from the scdet candidates in reports/video_probe.json'
                    + (f'; cue {w["cue"]} set the cuts from {w["in_s"]:.3f} s, in reel time' if w else ''))
    if body.get('threshold') is not None:
        prov['threshold'] = f'scdet score the review accepted from, set in the mixer on {today}'
    data['provenance'] = prov
    _write_json(path, data)
    return dict(ok=True, path=os.path.relpath(path, pdir), cuts=len(data['cuts']))


# ------------------------------------------------------------------------------------------------ adding a picture
def analyse(pid, video=None):
    """Read the picture (video_score.py --analyse-only) as a job, then remake the proxy, strip and guide."""
    import jobs
    pdir = project_dir(pid)
    if not has_ffmpeg():
        raise ValueError('ffmpeg is not installed: the picture cannot be read')
    w = _window(pdir)
    if _film_dir(pdir):
        if w is None:
            film_layout.cue_window(pdir)          # raises the cue sheet's own message
        if not w['video'] and not video:
            raise ValueError('the film has no picture yet: add the video file first')
    elif not video:
        video = source_path(pdir)
        if not video:
            raise ValueError('this project has no picture yet: add a video file first')

    def after():
        with project_lock(pdir):
            prepare(pid, dict(force=True))
    return dict(jobs.start_picture(pid, video, after), log=[])


def add_video(pid, body):
    """A video file on this computer becomes the picture: the film's (film.json) for a cue, the project's otherwise."""
    pdir = project_dir(pid)
    path = str((body or {}).get('path') or '').strip().strip('"')
    if not path:
        raise ValueError('give the path of the video file')
    src = os.path.abspath(os.path.expanduser(path))
    if not os.path.isfile(src):
        raise ValueError(f'no file at {src}')
    if not has_ffmpeg():
        raise ValueError('ffmpeg is not installed: the picture cannot be read')
    fdir = _film_dir(pdir)
    notes = []
    if fdir:
        _film, notes = film_layout.attach_video(fdir, src)
        job = analyse(pid)
    else:
        film_layout.probe_facts(src)               # refuses a file with no picture before a job starts
        job = analyse(pid, src)
    return dict(job, notes=notes)


# ------------------------------------------------------------------------------------------------ a video from the browser
def upload_name(filename):
    """A safe file name for a video sent from the page: its own name, kept to letters, digits, space, . _ - ( )."""
    base = os.path.basename(str(filename or '').replace('\\', '/')).strip()
    stem, ext = os.path.splitext(base)
    if ext.lower() not in VIDEO_EXTS:
        raise ValueError(f'"{base or filename}" is not a video file this page takes ({", ".join(VIDEO_EXTS)})')
    stem = re.sub(r'[^A-Za-z0-9 ._()-]+', '_', stem).strip(' ._') or 'picture'
    return stem[:100] + ext.lower()


def _sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for block in iter(lambda: fh.read(UPLOAD_CHUNK), b''):
            h.update(block)
    return h.hexdigest()


def _upload_home(pdir):
    return os.path.join(_film_dir(pdir) or pdir, UPLOAD_DIR)


def receive_video(pid, stream, n, filename):
    """Write `n` bytes of `stream` (the request body) into the film's picture/ folder, then make it the picture.

    The body is copied in UPLOAD_CHUNK pieces, never held whole: a reel is gigabytes. It goes to a hidden .part file
    first and is renamed only once every byte has arrived, so a dropped connection leaves nothing behind that looks
    like a picture. A file of the same name is kept: an identical one is reused, a different one gets -2, -3...
    Returns add_video()'s answer (the analysis job) with the file's name and whether it was reused.
    """
    pdir = project_dir(pid)
    name = upload_name(filename)
    n = int(n)
    if n <= 0:
        raise ValueError('the video file is empty')
    if n > UPLOAD_MAX_BYTES:
        raise ValueError(f'the video is larger than {UPLOAD_MAX_BYTES // 2 ** 30} GB: give its path instead')
    if not has_ffmpeg():
        raise ValueError('ffmpeg is not installed: the picture cannot be read')
    home = _upload_home(pdir)
    os.makedirs(home, exist_ok=True)
    free = shutil.disk_usage(home).free
    if free < n + UPLOAD_SPARE_BYTES:
        raise ValueError(f'not enough free disk for this video: it needs {(n + UPLOAD_SPARE_BYTES) / 2 ** 30:.1f} GB '
                         f'and {free / 2 ** 30:.1f} GB is free where the film is kept')
    part = os.path.join(home, f'.upload-{os.getpid()}-{time.time_ns()}.part')
    digest = hashlib.sha256()
    try:
        left = n
        with open(part, 'wb') as out:
            while left > 0:
                block = stream.read(min(UPLOAD_CHUNK, left))
                if not block:
                    raise ValueError(f'the upload stopped after {(n - left) / 2 ** 20:.1f} of {n / 2 ** 20:.1f} MB: '
                                     'nothing was kept, send the file again')
                out.write(block)
                digest.update(block)
                left -= len(block)
        sha = digest.hexdigest()
        with project_lock(pdir):
            stem, ext = os.path.splitext(name)
            dest, k, reused = os.path.join(home, name), 1, False
            while os.path.exists(dest):
                if os.path.getsize(dest) == n and _sha256(dest) == sha:
                    reused = True
                    break
                k += 1
                dest = os.path.join(home, f'{stem}-{k}{ext}')
            if reused:
                os.remove(part)
            else:
                os.replace(part, dest)
            try:
                res = add_video(pid, dict(path=dest))
            except Exception:
                if not reused and os.path.exists(dest):       # a file that is not a picture is not kept
                    os.remove(dest)
                raise
    finally:
        if os.path.exists(part):
            os.remove(part)
    notes = list(res.get('notes') or [])
    notes.insert(0, (f'{os.path.basename(dest)} is already in the film\'s picture folder: that copy is used'
                     if reused else f'kept as {os.path.relpath(dest, _film_dir(pdir) or pdir)}'))
    return dict(res, notes=notes, file=os.path.basename(dest), reused=reused)
