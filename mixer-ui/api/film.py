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

Only the original picture is ever muxed: the proxy and the stills are working copies.
"""
import datetime
import json
import math
import os
import shutil
import subprocess

from common import _load_json, _write_json
from projects import project_dir

PICTURE_DIR = ('analysis', 'picture')
PROXY_HEIGHT = 360
STRIP_TILES_MAX = 240          # one sprite row; 240 tiles x 120 px stays well inside a browser image
STRIP_TILE_W = 120
GUIDE_HOP_S = 0.05             # one envelope point per 50 ms: finer than a frame at 24 fps, coarse enough to send whole
FFMPEG_TIMEOUT_S = 6 * 3600    # hang guard (the same as video_probe's), not a limit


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


def _film_dir(pdir):
    """The film folder when this project is one of its cues (<film>/cues/<id>), else None."""
    up = os.path.dirname(os.path.dirname(os.path.abspath(pdir)))
    if os.path.basename(os.path.dirname(os.path.abspath(pdir))) == 'cues' and os.path.isfile(os.path.join(up, 'film.json')):
        return up
    return None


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


def _hits(pdir, video_block):
    """Hits as placed, each with its class window in picture seconds (relative to its picture moment)."""
    classes = {}
    try:
        import presets
        presets.add_project(pdir)
        classes = (presets.get('film', 'hits') or {}).get('classes') or {}
    except Exception:
        pass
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
                        sync=h.get('sync'), cls=cls, window_s=list(win) if win else None))
    return out


def picture(pid):
    pdir = project_dir(pid)
    src = source_path(pdir)
    probe = _load_json(os.path.join(pdir, 'reports', 'video_probe.json'), {}) or {}
    rows, vblock = _latest_video_block(pdir)
    problems = []
    if not has_ffmpeg():
        problems.append('ffmpeg is not installed: the picture cannot be read or played (install ffmpeg and reopen)')
    if not probe:
        problems.append('no picture has been probed in this project yet: run scripts/video_score.py --video <file> '
                        '--project <this project> first')
    elif not src:
        problems.append(f'the probed picture is gone from {probe.get("path")}')
    if not probe:
        return dict(ok=False, problems=problems)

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
        hits=_hits(pdir, vblock),
        gate=[dict(level=r.get('level'), check=r.get('check'), detail=r.get('detail')) for r in rows.get('rows') or []],
        prepared=dict(proxy=os.path.isfile(os.path.join(pic, 'proxy.mp4')), filmstrip=strip, guide=guide),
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
    """A prepared file the page may fetch: the proxy, the filmstrip or the guide audio."""
    pdir = project_dir(pid)
    pic = _pic_dir(pdir)
    if name in ('proxy.mp4', 'filmstrip.jpg'):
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
    data.update(source=source_path(pdir), fps=float((probe.get('source') or {}).get('fps') or data.get('fps') or 25.0),
                cuts=sorted(round(float(c), 4) for c in cuts))
    if body.get('threshold') is not None:
        data['threshold'] = float(body['threshold'])
    prov = dict(data.get('provenance') or {})
    prov['cuts'] = f'accepted in the mixer cut review on {today}, from the scdet candidates in reports/video_probe.json'
    if body.get('threshold') is not None:
        prov['threshold'] = f'scdet score the review accepted from, set in the mixer on {today}'
    data['provenance'] = prov
    _write_json(path, data)
    return dict(ok=True, path=os.path.relpath(path, pdir), cuts=len(data['cuts']))
