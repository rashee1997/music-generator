# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
"""emotion_trace.py - the time series the chem and affect layers already compute, kept on disk, and a diagnostic read of them.

Until now the arousal proxy, the seven pool traces, the section arousal/valence of `affect.arc` and the loudness series were
computed, collapsed into a row string and thrown away, so every report that wanted them ran the ear model again.
This module persists them once (`<project>/presets/gate/data/emotion.json`, the gate-artefact directory) and reads them back:

    trace = emotion_trace.build(score, wav, sheet, rep=chem_report_or_None)   # measures
    emotion_trace.save(project_dir, trace)                                    # writes emotion.json
    emotion_trace.load(project_dir)                                           # reads it back, or None
    emotion_trace.analyse(trace, cfg)                                         # sections, hit responses, five flags

Nothing here is a gate row and nothing here can fail a piece. A flag whose sheet declares the opposite (a drone declared flat,
a hit declared as silence) is reported as `matches declaration`, never as a defect. The numbers are in
`references/data/presets/gate/chem/emotion_trace.json` (starting values, each with its reason); a project overrides a block by
name. docs/EMOTION-MODEL-AUDIT.md is the design; knowledgebase/sound-design/affect-dynamics-sources.md says what was read.

Deterministic: no clock, floats rounded to the preset's `float_decimals`, keys sorted. The one place that shuffles (the surrogate ceiling of the
habituation flag, the reordered arcs of `section_emotion`) uses a generator seeded from the preset, so two runs agree.
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SCHEMA = 2
HERE = os.path.dirname(os.path.abspath(__file__))
PRESET = os.path.join(os.path.dirname(HERE), 'references', 'data', 'presets', 'gate', 'chem', 'emotion_trace.json')
BLOCKS = ('hit', 'flat', 'habituation', 'valence', 'groove', 'loudness', 'emotion_arc')
ARC_KEYS = ('name', 'character', 'provenance', 'brief', 'research', 'sections')
REPO = os.path.dirname(HERE)
ARC_SECTION_KEYS = ('section', 'emotions', 'why')


class EmotionTraceError(ValueError):
    """The preset is missing a block, has an unknown key, or a number that is not a number."""


# ---- the preset ----------------------------------------------------------------------------------------------------
def config(project_dir=None):
    """The shipped preset, with the project's own blocks laid over it. Unknown keys and non-numbers raise."""
    with open(PRESET, encoding='utf-8') as fh:
        cfg = json.load(fh)
    if project_dir:
        own = os.path.join(project_dir, 'presets', 'gate', 'chem', 'emotion_trace.json')
        if os.path.isfile(own):
            with open(own, encoding='utf-8') as fh:
                over = json.load(fh)
            for block, vals in over.items():
                if block in BLOCKS and isinstance(vals, dict):
                    if not str(vals.get('why', '')).strip():
                        raise EmotionTraceError(f'{own}: block "{block}" changes a threshold and needs its own "why": the '
                                                f'research note or the measurement that justifies it (CHECKLIST.md step 4.10)')
                    cfg[block] = {**cfg[block], **vals}
                elif block not in ('name', 'character', 'provenance', 'float_decimals'):
                    raise EmotionTraceError(f'{own}: unknown key "{block}"; known: {list(BLOCKS)}')
    for block in BLOCKS:
        b = cfg.get(block)
        if not isinstance(b, dict):
            raise EmotionTraceError(f'emotion_trace preset needs a "{block}" block')
        if not str(b.get('why', '')).strip():
            raise EmotionTraceError(f'emotion_trace.{block} needs a "why" (a source, or the words "starting value")')
        for k, v in b.items():
            if k in ('why', 'focus_names'):
                continue
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                raise EmotionTraceError(f'emotion_trace.{block}.{k} must be a number, not {v!r}')
    return cfg


def _audio_sha1(path):
    """SHA-1 of the decoded samples and the sample rate. Not of the file's bytes: certification embeds metadata tags in the
    published master, so the draft the pipeline measured and out/<project>.wav differ in bytes and not in sound."""
    import hashlib
    import soundfile as sf
    h = hashlib.sha1()
    with sf.SoundFile(path) as fh:
        h.update(f'{fh.samplerate}:{fh.channels}:'.encode())
        for block in fh.blocks(blocksize=1 << 20, dtype='float32', always_2d=True):
            h.update(block.tobytes())
    return h.hexdigest()


def _round(obj, nd):
    if isinstance(obj, dict):
        return {k: _round(v, nd) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_round(v, nd) for v in obj]
    if isinstance(obj, np.ndarray):
        return _round(obj.tolist(), nd)
    if isinstance(obj, (np.floating, float)):
        f = float(obj)
        return round(f, nd) if np.isfinite(f) else None
    if isinstance(obj, (np.integer,)):
        return int(obj)
    return obj


def arc_path(project_dir):
    return os.path.join(project_dir, 'presets', 'gate', 'chem', 'emotion_arc.json')


def load_arc(project_dir, plan=None):
    """The piece's own emotion arc, or None when the project has none: `<project>/presets/gate/chem/emotion_arc.json`.
    CHECKLIST.md section 2 step 4.10 makes it mandatory for a project.

        {"name": ..., "character": ..., "provenance": ...,
         "brief": "the user's brief, quoted",
         "research": ["reports/research_<topic>.md", "knowledgebase/sound-design/valence-arousal.md"],
         "sections": [{"section": "dawn", "emotions": ["calm", "hopeful"], "why": ...}]}

    `brief` is the user's own words that ask for the emotions; `research` lists the notes the choice of words and thresholds rests on
    (each path must exist, under the project or the repository); a section names the plan section it is for and the emotion
    words it should carry. The words are the repository's (references/data/presets/intent/): each must resolve to one emotion, and
    its valence and arousal are read from valence_arousal.json and averaged, so no coordinate is typed here. A section's `why` says
    what in the brief, the sheet or the notes asks for it. Unknown keys, an empty `brief` or `research`, a research path that does
    not exist, a word that resolves to nothing or to two emotions, a missing `why`, and (with `plan`) a section the plan does not
    have, are errors, never defaults."""
    if not project_dir or not os.path.isfile(arc_path(project_dir)):
        return None
    import intent
    import presets
    where = arc_path(project_dir)
    with open(where, encoding='utf-8') as fh:
        d = json.load(fh)
    extra = sorted(set(d) - set(ARC_KEYS))
    if extra:
        raise EmotionTraceError(f'{where}: unknown key(s) {extra}; known: {list(ARC_KEYS)}')
    if not str(d.get('brief', '')).strip():
        raise EmotionTraceError(f'{where}: "brief" is empty: quote the user\'s words that ask for these emotions')
    res = d.get('research')
    if not isinstance(res, list) or not res or not all(isinstance(r, str) and r.strip() for r in res):
        raise EmotionTraceError(f'{where}: "research" must list the notes the words and thresholds rest on '
                                f'(reports/research_<topic>.md, knowledgebase/...)')
    for r in res:
        if not (os.path.isfile(os.path.join(project_dir, r)) or os.path.isfile(os.path.join(REPO, r))):
            raise EmotionTraceError(f'{where}: research note "{r}" does not exist under the project or the repository')
    secs = d.get('sections')
    if not isinstance(secs, list) or not secs:
        raise EmotionTraceError(f'{where}: "sections" must be a non-empty list')
    coords = (presets.load('intent').get('valence_arousal') or {}).get('emotions') or {}
    known = {s['name'] for s in plan} if plan else None
    out, seen = [], set()
    for i, s in enumerate(secs):
        extra = sorted(set(s) - set(ARC_SECTION_KEYS))
        if extra:
            raise EmotionTraceError(f'{where}: sections[{i}] has unknown key(s) {extra}; known: {list(ARC_SECTION_KEYS)}')
        name, words = s.get('section'), s.get('emotions')
        if not isinstance(name, str) or not name:
            raise EmotionTraceError(f'{where}: sections[{i}] needs a "section" name')
        if name in seen:
            raise EmotionTraceError(f'{where}: section "{name}" is listed twice')
        seen.add(name)
        if known is not None and name not in known:
            raise EmotionTraceError(f'{where}: no section "{name}" in the plan; known: {sorted(known)}')
        if not isinstance(words, list) or not words or not all(isinstance(w, str) for w in words):
            raise EmotionTraceError(f'{where}: section "{name}" needs a non-empty list of "emotions"')
        if not str(s.get('why', '')).strip():
            raise EmotionTraceError(f'{where}: section "{name}" needs a "why" (what in the sheet or the notes asks for these emotions)')
        ids = []
        for w in words:
            hits = sorted({cid for kind, cid in intent.resolve_word(w) if kind == 'emotions'})
            if len(hits) != 1 or hits[0] not in coords:
                raise EmotionTraceError(f'{where}: section "{name}": "{w}" resolves to {hits or "nothing"}, not to one emotion '
                                        f'with coordinates; known: {sorted(coords)}')
            ids.append(hits[0])
        out.append(dict(section=name, emotions=ids, why=s['why'],
                        valence=float(np.mean([coords[c]['valence'] for c in ids])),
                        arousal=float(np.mean([coords[c]['arousal'] for c in ids]))))
    return dict(path=where, name=d.get('name'), brief=d['brief'], research=list(res), sections=out)


# ---- measuring -----------------------------------------------------------------------------------------------------
def plan_sections(score):
    """[{name, start_s, end_s, energy}] from the score's plan (energy None when the section carries none)."""
    out = []
    for s in (score.get('plan') or {}).get('sections') or []:
        if 'start_s' in s and 'end_s' in s:
            e = s.get('energy')
            out.append(dict(name=str(s.get('name', '?')), start_s=float(s['start_s']), end_s=float(s['end_s']),
                            energy=float(e) if isinstance(e, (int, float)) and not isinstance(e, bool) else None))
    return out


def _sheet_hits(sheet):
    out = []
    for h in (sheet or {}).get('hits') or []:
        try:
            out.append(dict(t=float(h['t']), kind=str(h.get('kind', '')), silence_after_s=h.get('silence_after_s')))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def build(score, wav, sheet=None, rep=None, summary=None, gp=None):
    """Measure one rendered master against its score and sheet. `rep` is a `chem_model.evaluate` report the caller already
    holds (the gate does); without it the model runs here, and without `summary` roughness and fatigue are reported
    unmeasured, exactly as in chem_model."""
    import affect
    import chem_model
    import loudness
    import naturalness_check as nc
    cfg = config()
    if rep is None:
        rep = chem_model.evaluate(score, wav, sheet or {}, summary, gp)
    x, sr = nc.load(wav)
    dur = len(x) / float(sr)
    blocks = loudness.Blocks(x, sr)
    secs = plan_sections(score)
    arc = affect.arc(x, sr, [(s['name'], s['start_s'], s['end_s']) for s in secs]) if secs else dict(names=[], arousal=[], valence=[], sections=[])
    on = np.asarray(nc.onsets(x, sr), dtype=float)
    feats = rep['features']
    pools = {p: np.asarray(v, dtype=float) for p, v in rep['pools']['P'].items()}
    ear = {}
    if summary is not None and summary.get('frame_s'):
        ear = dict(frame_s=float(summary['frame_s']))
        for k in ('roughness', 'fatigue'):
            if summary.get(k) is not None:
                ear[k] = np.asarray(summary[k], dtype=float)
    trace = dict(
        schema=SCHEMA,
        source=dict(wav=os.path.basename(wav), audio_sha1=_audio_sha1(wav), duration_s=dur, sr=int(sr),
                    piece_type=score.get('piece_type'), focus=score.get('focus') if isinstance(score.get('focus'), str) else None),
        loudness=dict(integrated_lufs=float(blocks.integrated()), lra_lu=float(blocks.lra()),
                      momentary_hop_s=blocks.hop / float(blocks.sr), momentary_lufs=blocks._db(blocks.z),
                      short_hop_s=cfg['loudness']['short_hop_s'], short_term_lufs=np.asarray(blocks.short_term(cfg['loudness']['short_hop_s']), dtype=float)),
        chem=dict(step_s=float(rep['step_s']), proxy=np.asarray(feats['proxy'], dtype=float), pools=pools,
                  measured=dict(feats['measured']),
                  groove_lock=np.asarray(feats['u']['groove_lock'], dtype=float) if feats['measured'].get('groove_lock') else None,
                  tempo_hz=np.asarray(feats['entrain']['tempo_hz'], dtype=float) if feats.get('entrain') else None,
                  onset_edge=np.asarray(feats['u']['onset_edge'], dtype=float) if feats['measured'].get('onset_edge') else None,
                  looming=np.asarray(feats['u']['looming'], dtype=float) if feats['measured'].get('looming') else None,
                  relief=np.asarray(feats['u']['relief'], dtype=float),
                  predictive_drive=np.asarray(feats['u']['predictive_drive'], dtype=float) if feats['measured'].get('predictive_drive') else None,
                  valence_t=np.asarray(feats['valence_t'], dtype=float) if feats.get('valence_t') is not None else None,
                  arrivals=[dict(at_s=float(a['at_s']), declared=bool(a['declared']), strength=float(a['strength']))
                            for a in feats['arrivals']]),
        affect=dict(names=list(arc['names']), arousal=np.asarray(arc['arousal'], dtype=float),
                    valence=np.asarray(arc['valence'], dtype=float), spans=[list(s) for s in arc.get('spans', [])],
                    target_valence=affect.target_valence(sheet) if sheet else None),
        plan=secs, onsets_s=on, ear=ear, hits=_sheet_hits(sheet))
    return _round(trace, int(cfg['float_decimals']))


# ---- the file ------------------------------------------------------------------------------------------------------
def path_for(project_dir):
    return os.path.join(project_dir, 'presets', 'gate', 'data', 'emotion.json')


def save(project_dir, trace):
    """Write `<project>/presets/gate/data/emotion.json` (sorted keys, so two runs on one master are byte-identical)."""
    dest = path_for(project_dir)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        json.dump(trace, fh, sort_keys=True, separators=(',', ':'))
    os.replace(tmp, dest)
    return dest


def load(project_dir, wav=None):
    """The saved trace, or None when there is none, it is of another schema, or (with `wav`) it was measured on a different
    file: the SHA-1 of the master's decoded samples must match (not its name or its tags: the pipeline measures a draft that is then published as
    out/<project>.wav), so a re-render never reads the previous render's trace."""
    p = path_for(project_dir)
    if not os.path.isfile(p):
        return None
    try:
        with open(p, encoding='utf-8') as fh:
            t = json.load(fh)
    except (OSError, ValueError):
        return None
    if t.get('schema') != SCHEMA:
        return None
    if wav is not None:
        src = t.get('source') or {}
        if src.get('audio_sha1') != _audio_sha1(wav):
            return None
    return t


def project_of(score_path):
    """`<project>/scores/<x>_score.json` -> `<project>` (None when the score is not in a project folder)."""
    d = os.path.dirname(os.path.abspath(score_path))
    return os.path.dirname(d) if os.path.basename(d) == 'scores' else None


# ---- reading -------------------------------------------------------------------------------------------------------
def _z(v):
    a = np.asarray(v, dtype=float)
    s = float(np.std(a))
    return (a - a.mean()) / s if s > 1e-9 else np.zeros_like(a)


def _mean_over(series, hop_s, a, b):
    s = np.asarray(series, dtype=float)
    i, j = int(a / hop_s), max(int(a / hop_s) + 1, int(b / hop_s))
    seg = s[i:j]
    return float(np.mean(seg)) if seg.size else None


def novelty(features, hop_s, half_s, eps):
    """Foote's novelty: a Gaussian-tapered checkerboard kernel slid along the diagonal of a cosine self-similarity matrix of
    `features` (frames x dims, rows already z-scored). The kernel is normalised by its absolute sum, so the value lies in
    -1..1 whatever the half-width. The first and last half-width frames are 0: the kernel there would see the edge of the
    matrix, not the music, and zero-padding it reports a boundary that is not there."""
    f = np.asarray(features, dtype=float)
    n = len(f)
    half = max(1, int(round(half_s / hop_s)))
    if n < 2 * half + 1:
        return None
    nrm = np.linalg.norm(f, axis=1, keepdims=True)
    f = f / np.maximum(nrm, 1e-9)
    S = f @ f.T
    idx = np.arange(-half, half) + 0.5
    sign = np.sign(idx)
    K = np.outer(sign, sign) * np.exp(-(eps * hop_s) ** 2 * (idx[:, None] ** 2 + idx[None, :] ** 2))
    K = K / np.abs(K).sum()
    P = np.pad(S, half, mode='constant')
    out = np.zeros(n)
    for i in range(half, n - half + 1):
        if i < n:
            out[i] = float((K * P[i:i + 2 * half, i:i + 2 * half]).sum())
    return out


def _autocorr_max(v, lo, hi):
    """(largest Pearson correlation of the series with itself `lag` frames later, that lag) over lo..hi frames. The two
    overlapping segments are correlated on their own means, so a short series is not biased low by the lag; a lag whose
    segments are constant has no correlation and is skipped. None when no lag is measurable."""
    a = np.asarray(v, dtype=float)
    best = None
    for lag in range(max(1, int(lo)), min(int(hi), len(a) - 8) + 1):
        x, y = a[:-lag], a[lag:]
        sx, sy = float(np.std(x)), float(np.std(y))
        if sx < 1e-9 or sy < 1e-9:
            continue
        r = float(np.mean((x - x.mean()) * (y - y.mean())) / (sx * sy))
        if best is None or r > best[0]:
            best = (r, lag)
    return best


def _pulse(on, a, b, min_s):
    import chem_model.features as cf
    sel = np.asarray([t - a for t in on if a <= t < b], dtype=float)
    return float(cf._pulse_clarity(sel, b - a)) if b - a >= min_s else None


def _best_autocorr_shuffled(x, lo, hi, block, n, pct, seed):
    """The `pct` percentile of the strongest self-correlation in lo..hi frames over `n` block-shuffles of x (seeded)."""
    a = np.asarray(x, dtype=float)
    block = max(1, int(block))
    nb = len(a) // block
    if nb < 3:
        return None
    rng = np.random.default_rng(int(seed))
    best = []
    for _ in range(int(n)):
        order = rng.permutation(nb)
        sh = np.concatenate([a[i * block:(i + 1) * block] for i in order])
        r = _autocorr_max(sh, lo, hi)
        if r is not None:
            best.append(r[0])
    return float(np.percentile(best, pct)) if best else None


def _channel_rise(series, hop_s, t0, pre_s, post_s, spread):
    """How far a series rises over a hit: mean of `post_s` after minus mean of `pre_s` before, in robust spreads of the series."""
    a = np.asarray(series, dtype=float)
    a = np.where(np.isfinite(a), a, np.nan)
    if a.size < 8 or np.all(np.isnan(a)):
        return None
    i0, i1, i2 = int(max(0.0, t0 - pre_s) / hop_s), int(t0 / hop_s), int((t0 + post_s) / hop_s) + 1
    pre, post = a[i0:max(i0 + 1, i1)], a[i1:i2]
    if not len(pre) or not len(post) or np.all(np.isnan(pre)) or np.all(np.isnan(post)):
        return None
    sp = max(1.4826 * float(np.nanmedian(np.abs(a - np.nanmedian(a)))), spread)
    return float((np.nanmean(post) - np.nanmean(pre)) / sp)


def _arc_shape(sections, proxy, step, ea):
    """The piecewise arc the emotion words ask for against the arousal trace, as Pearson r at the best lag (0 to `lag_max_s`), and the
    median of the same r over reorderings of the sections' asked values (all of them up to `perm_max`, seeded). None under `min_sections`."""
    secs = [s for s in sections if s.get('want_arousal') is not None]
    if len(secs) < int(ea['min_sections']):
        return None
    n = len(proxy)
    z = np.asarray(proxy, dtype=float)
    if np.std(z) < 1e-9:
        return None
    lags = range(0, int(ea['lag_max_s'] / step) + 1)

    def target(vals):
        t = np.full(n, np.nan)
        for s, v in zip(secs, vals):
            t[int(s['start_s'] / step):min(n, int(s['end_s'] / step))] = v
        return t

    def best(t):
        out = []
        for lag in lags:
            a, b = z[lag:], t[:n - lag]
            m = np.isfinite(b)
            if m.sum() < 8 or np.std(a[m]) < 1e-9 or np.std(b[m]) < 1e-9:
                continue
            out.append((float(np.corrcoef(a[m], b[m])[0, 1]), lag * step))
        return max(out) if out else None

    want = [s['want_arousal'] for s in secs]
    obs = best(target(want))
    if obs is None:
        return None
    import itertools
    perms = list(itertools.permutations(range(len(want)))) if len(want) <= 5 else None
    if perms is None:
        rng = np.random.default_rng(int(ea['perm_seed']))
        perms = [tuple(rng.permutation(len(want))) for _ in range(int(ea['perm_max']))]
    perms = perms[:int(ea['perm_max'])]
    rs = [b[0] for b in (best(target([want[i] for i in p])) for p in perms) if b is not None]
    if not rs:
        return None
    return dict(r=obs[0], lag_s=obs[1], median_perm=float(np.median(rs)), n=len(rs))


def _row(name, status, detail):
    return dict(id=name, status=status, detail=detail)


def analyse(trace, cfg=None, arc=None):
    """Sections, hit responses and the six flags of a trace. `arc` is `load_arc(...)`: the emotions the piece asks for, section by
    section. Pure: the same trace, preset and arc give the same dict."""
    from scipy.stats import spearmanr
    cfg = cfg or config()
    plan, aff, ch = trace['plan'], trace['affect'], trace['chem']
    short, hop = trace['loudness']['short_term_lufs'], trace['loudness']['short_hop_s']
    step = float(ch['step_s'])
    proxy = _z(ch['proxy'])
    on = trace.get('onsets_s') or []
    a_of = dict(zip(aff['names'], aff['arousal']))
    v_of = dict(zip(aff['names'], aff['valence']))
    groove_piece = (trace['source'].get('focus') in cfg['groove']['focus_names'])

    sections = []
    for s in plan:
        sections.append(dict(name=s['name'], start_s=s['start_s'], end_s=s['end_s'], energy=s['energy'],
                             arousal=a_of.get(s['name']), valence=v_of.get(s['name']),
                             lufs=_mean_over(short, hop, s['start_s'], max(s['start_s'] + hop, s['end_s'] - cfg['loudness']['section_tail_trim_s'])),
                             proxy=_mean_over(proxy, step, s['start_s'], s['end_s']),
                             pulse=_pulse(on, s['start_s'], s['end_s'], cfg['groove']['min_section_s'])))
    pairs = [(s['energy'], s['arousal']) for s in sections if s['energy'] is not None and s['arousal'] is not None]
    rho = None
    if len(pairs) >= 3 and np.std([p[0] for p in pairs]) > 1e-9 and np.std([p[1] for p in pairs]) > 1e-9:
        rho = float(spearmanr([p[0] for p in pairs], [p[1] for p in pairs])[0])

    # hit-aligned response of the arousal proxy: z units, peak lag after the hit, rise over the window before it, relief after
    h = cfg['hit']
    hits = []
    sheet_hits = trace.get('hits') or []
    for a in ch['arrivals']:
        if not a['declared']:
            continue
        t0 = a['at_s']
        pre = proxy[int(max(0.0, t0 - h['pre_s']) / step):max(1, int(t0 / step))]
        post_i0, post_i1 = int(t0 / step), min(len(proxy), int((t0 + h['post_s']) / step) + 1)
        post = proxy[post_i0:post_i1]
        if not len(pre) or not len(post):
            continue
        k = int(np.argmax(post))
        rise = float(post[k] - np.mean(pre))
        tail = post[k:]
        silent = any(abs(sh['t'] - t0) <= h['match_s'] and sh.get('silence_after_s') for sh in sheet_hits)
        # cross-modal coherence: a change that is real is seen by more than one independent channel (the arousal proxy is one of them)
        chans = {'proxy': rise}
        mom = trace['loudness'].get('momentary_lufs')
        if mom is not None:
            chans['loudness'] = _channel_rise(mom, trace['loudness']['momentary_hop_s'], t0, h['pre_s'], h['post_s'], 1.0)
        for key in ('onset_edge', 'groove_lock'):
            if ch.get(key) is not None:
                chans[key] = _channel_rise(ch[key], step, t0, h['pre_s'], h['post_s'], 0.05)
        if trace.get('ear', {}).get('roughness') is not None:
            chans['roughness'] = _channel_rise(trace['ear']['roughness'], trace['ear'].get('frame_s', 1.0), t0, h['pre_s'], h['post_s'], 0.05)
        seen = {k: v for k, v in chans.items() if v is not None}
        rising = [k for k, v in seen.items() if v >= 1.0]
        hits.append(dict(at_s=t0, lag_s=k * step, rise=rise, relief=float(post[k] - np.min(tail)), declared_silence=bool(silent),
                         channels=len(seen), rising=rising))

    flags = []
    # 1. the piece does not move
    energies = [s['energy'] for s in sections if s['energy'] is not None]
    lufs = [s['lufs'] for s in sections if s['lufs'] is not None]
    f = cfg['flat']
    if len(energies) < 2 or len(lufs) < 2:
        flags.append(_row('flat_arousal', 'not measured', 'fewer than two plan sections with an energy and a loudness'))
    else:
        erange, spread = max(energies) - min(energies), max(lufs) - min(lufs)
        if erange < f['min_energy_range']:
            flags.append(_row('flat_arousal', 'matches declaration', f'the plan declares an energy range of {erange:.2f} (< {f["min_energy_range"]:g}): a flat trace is what it asked for; section loudness spreads {spread:.1f} LU'))
        elif spread < f['min_spread_lu']:
            flags.append(_row('flat_arousal', 'FLAG', f'the plan declares an energy range of {erange:.2f} but section loudness spreads only {spread:.1f} LU (< {f["min_spread_lu"]:g}): the sections do not move in level'))
        else:
            flags.append(_row('flat_arousal', 'ok', f'energy range {erange:.2f}, section loudness spread {spread:.1f} LU'))

    # 2. a declared hit with no change after it
    if not hits:
        flags.append(_row('hit_response', 'not measured', 'no declared hit in the sheet (hits_at / hits)'))
    else:
        weak = [x for x in hits if x['rise'] < h['min_rise']]
        quiet = [x for x in weak if x['declared_silence']]
        real = [x for x in weak if not x['declared_silence']]
        if real:
            flags.append(_row('hit_response', 'FLAG', 'no visible rise after ' + ', '.join(f'{x["at_s"]:.1f} s (rise {x["rise"]:+.2f})' for x in real) + f' (< {h["min_rise"]:g} z over the {h["pre_s"]:g} s before it): the hit is not a change in the arousal trace'))
        elif quiet:
            flags.append(_row('hit_response', 'matches declaration', 'the weak hit(s) at ' + ', '.join(f'{x["at_s"]:.1f} s' for x in quiet) + ' declare silence_after_s: a cut is not meant to rise'))
        else:
            lone = [x for x in hits if x['channels'] >= 3 and len(x['rising']) <= 1]
            flags.append(_row('hit_response', 'ok', f'{len(hits)} declared hit(s), smallest rise {min(x["rise"] for x in hits):+.2f} z'
                              + ('; seen by ' + ', '.join(f'{x["at_s"]:.1f} s: {len(x["rising"])} of {x["channels"]} channels' for x in hits if x["channels"] >= 2)
                                 if any(x['channels'] >= 2 for x in hits) else '')
                              + ('; a single channel moves at ' + ', '.join(f'{x["at_s"]:.1f} s' for x in lone) + ' (the others do not follow: a spike, not a change)' if lone else '')))

    # 3. it repeats: the arousal trace correlates with itself at some lag in the habituation range. The self-similarity novelty
    # is reported beside it for context; it is not a condition, because a periodic trace has periodic novelty
    hb = cfg['habituation']
    hop1 = hb['feature_hop_s']
    n1 = int(len(proxy) * step / hop1)
    lag_lo, lag_hi = hb['lag_min_s'], hb['lag_max_s']
    if n1 < 2 * int(hb['kernel_half_s'] / hop1) + 2 or n1 * hop1 < 2 * lag_lo:
        flags.append(_row('habituation', 'not measured', f'the piece is shorter than the {max(2 * hb["kernel_half_s"], 2 * lag_lo):g} s the novelty kernel and the lag range need'))
    else:
        k4 = max(1, int(round(hop1 / step)))
        prox1 = np.asarray([np.mean(proxy[i * k4:(i + 1) * k4]) for i in range(n1)])
        mom = np.asarray(trace['loudness']['momentary_lufs'], dtype=float)
        k10 = max(1, int(round(hop1 / trace['loudness']['momentary_hop_s'])))
        lou1 = np.asarray([np.mean(mom[i * k10:(i + 1) * k10]) if len(mom[i * k10:(i + 1) * k10]) else -70.0 for i in range(n1)])
        rate1 = np.histogram(np.asarray(on, dtype=float), bins=np.arange(n1 + 1) * hop1)[0].astype(float)
        nov = novelty(np.column_stack([_z(prox1), _z(lou1), _z(rate1)]), hop1, hb['kernel_half_s'], hb['taper_eps'])
        best = _autocorr_max(prox1, lag_lo / hop1, lag_hi / hop1)
        peak = float(np.max(np.abs(nov))) if nov is not None else None
        ctx = '' if peak is None else f'; largest novelty {peak:.2f} at {int(np.argmax(np.abs(nov)) * hop1)} s'
        if best is None:
            flags.append(_row('habituation', 'not measured', f'the arousal trace is constant or too short for a correlation at {lag_lo:g}-{lag_hi:g} s'))
        else:
            null = _best_autocorr_shuffled(prox1, lag_lo / hop1, lag_hi / hop1, hb['surrogate_block_s'] / hop1, hb['surrogate_n'],
                                           hb['surrogate_pct'], hb['surrogate_seed'])
            ceiling = hb['max_autocorr'] if null is None else min(hb['max_autocorr'], max(hb['min_autocorr'], null))
            how = f'(ceiling {ceiling:.2f}: ' + ('the preset limit, the piece is too short to shuffle' if null is None else f'its own shuffled self reaches {null:.2f}, held between {hb["min_autocorr"]:g} and {hb["max_autocorr"]:g}') + ')'
            if best[0] > ceiling:
                flags.append(_row('habituation', 'FLAG', f'the arousal trace correlates {best[0]:+.2f} with itself {best[1] * hop1:g} s later {how}, searched {lag_lo:g}-{lag_hi:g} s: it repeats more than its own reordered self, so a listener habituates{ctx}'))
            else:
                flags.append(_row('habituation', 'ok', f'strongest self-correlation {best[0]:+.2f} at {best[1] * hop1:g} s {how}{ctx}'))

    # 4. valence never takes the sign the intent words ask for
    target = aff.get('target_valence')
    vals = [s['valence'] for s in sections if s['valence'] is not None]
    mn = cfg['valence']['min_abs']
    if target is None or not vals:
        flags.append(_row('valence_sign', 'not measured', 'the sheet names no intent word with valence coordinates, or no section is long enough'))
    elif abs(target) < mn:
        flags.append(_row('valence_sign', 'matches declaration', f'the intent words ask for a neutral valence ({target:+.2f})'))
    elif not any(np.sign(v) == np.sign(target) and abs(v) > mn for v in vals):
        flags.append(_row('valence_sign', 'FLAG', f'the intent words ask for valence {target:+.2f}; no section reaches that sign beyond {mn:g} (sections {min(vals):+.2f}..{max(vals):+.2f}). Audio-only valence is a weak measure: listen before changing notes'))
    else:
        flags.append(_row('valence_sign', 'ok', f'target {target:+.2f}, sections {min(vals):+.2f}..{max(vals):+.2f}'))

    # 5. a groove piece with a section that has no pulse to lock to (a time-resolved lock needs the oscillator bank, not built yet)
    g = cfg['groove']
    if not groove_piece:
        flags.append(_row('groove_lock', 'not measured', f'the piece\'s focus is not one of {g["focus_names"]}'))
    else:
        pulses = [(s['name'], s['pulse']) for s in sections if s['pulse'] is not None]
        lost = [(n, p) for n, p in pulses if p < g['min_pulse']]
        lock = ch.get('groove_lock')
        if lock is not None:
            lk = [(s['name'], _mean_over(np.asarray(lock, dtype=float), step, s['start_s'], s['end_s'])) for s in sections
                  if s['end_s'] - s['start_s'] >= g['min_section_s']]
            lk = [(n, v) for n, v in lk if v is not None]
            ref = float(np.median([v for _, v in lk])) if lk else 0.0
            lost_lk = [(n, v) for n, v in lk if v < g['min_lock'] or v < g['lock_frac'] * ref]
            if not lk:
                flags.append(_row('groove_lock', 'not measured', 'no section is long enough for the beat-oscillator bank'))
            elif lost_lk:
                flags.append(_row('groove_lock', 'FLAG', f'beat-oscillator lock under {g["min_lock"]:g}, or under {g["lock_frac"]:g} of the piece\'s own median {ref:.2f}, in '
                                  + ', '.join(f'{n} ({v:.2f})' for n, v in lost_lk) + ': the groove loses its pulse there'))
            else:
                flags.append(_row('groove_lock', 'ok', 'beat-oscillator lock ' + ', '.join(f'{n} {v:.2f}' for n, v in lk)))
        elif not pulses:
            flags.append(_row('groove_lock', 'not measured', 'no section is long enough for a pulse measurement'))
        elif lost:
            flags.append(_row('groove_lock', 'FLAG', 'pulse clarity under ' + f'{g["min_pulse"]:g} in ' + ', '.join(f'{n} ({p:.2f})' for n, p in lost) + ': the groove loses its pulse there'))
        else:
            flags.append(_row('groove_lock', 'ok', 'pulse clarity ' + ', '.join(f'{n} {p:.2f}' for n, p in pulses)))
    # 6. the piece's own emotion arc (the project's emotion_arc.json): arousal in the order the words ask for, valence of the right sign
    ea = cfg['emotion_arc']
    arc_rho = None
    want = {s['section']: s for s in (arc or {}).get('sections', [])}
    for s in sections:
        w = want.get(s['name'])
        s['emotions'] = w['emotions'] if w else None
        s['want_arousal'] = w['arousal'] if w else None
        s['want_valence'] = w['valence'] if w else None
    if arc is None:
        flags.append(_row('section_emotion', 'not measured', 'the project has no presets/gate/chem/emotion_arc.json'))
    else:
        pr = [(s['want_arousal'], s['arousal']) for s in sections if s['want_arousal'] is not None and s['arousal'] is not None]
        if len(pr) >= 3 and np.std([p[0] for p in pr]) > 1e-9 and np.std([p[1] for p in pr]) > 1e-9:
            arc_rho = float(spearmanr([p[0] for p in pr], [p[1] for p in pr])[0])
        shape = _arc_shape(sections, proxy, step, ea)
        mn = cfg['valence']['min_abs']
        opp = [s for s in sections if s['want_valence'] is not None and s['valence'] is not None
               and abs(s['want_valence']) > mn and abs(s['valence']) > mn and np.sign(s['want_valence']) != np.sign(s['valence'])]
        parts = []
        if arc_rho is not None and arc_rho < ea['min_rho']:
            parts.append(f'arousal follows the asked order at rank correlation {arc_rho:+.2f} (want {ea["min_rho"]:g} or more)')
        if shape is not None and shape['r'] <= shape['median_perm']:
            parts.append(f'the arousal trace follows the asked arc at r = {shape["r"]:+.2f} (lag {shape["lag_s"]:g} s), no better than the median of '
                         f'{shape["n"]} reorderings of its sections ({shape["median_perm"]:+.2f})')
        if opp:
            parts.append('valence has the opposite sign in ' + ', '.join(f'{s["name"]} (asks {"/".join(s["emotions"])} {s["want_valence"]:+.2f}, measures {s["valence"]:+.2f})' for s in opp))
        if parts:
            flags.append(_row('section_emotion', 'FLAG', '; '.join(parts) + '. Audio-only valence is a weak measure: listen before changing notes'))
        else:
            flags.append(_row('section_emotion', 'ok', 'arousal order ' + ('not measured (under 3 sections)' if arc_rho is None else f'{arc_rho:+.2f}')
                              + ('' if shape is None else f'; shape r = {shape["r"]:+.2f} against a median {shape["median_perm"]:+.2f} over {shape["n"]} reorderings')
                              + '; no section has the opposite valence sign'))
    return dict(sections=sections, rho=rho, arc_rho=arc_rho, arc_shape=shape if arc is not None else None, hits=hits, flags=flags, target_valence=target)


def summary_lines(res):
    """Short text for a log: the rank correlation, each hit's response and every flag that is not simply ok."""
    out = []
    r = res['rho']
    out.append('section energy against measured arousal: ' + ('not measured' if r is None else f'rank correlation {r:+.2f}'))
    for h in res['hits']:
        out.append(f'hit {h["at_s"]:.1f} s: rise {h["rise"]:+.2f} z, peak {h["lag_s"]:.2f} s later')
    for f in res['flags']:
        out.append(f'{f["status"]:<19} {f["id"]:<15} {f["detail"]}')
    return out


def run(score, wav, project_dir):
    """What the pipeline does after the gate: measure the master with the project's direction sheet and the ear model, save
    `emotion.json`, and return (trace, analysis). The gate verdict is not an input and not an output."""
    import chem_model
    import cut_windows
    import ear_rows
    import gate_profiles
    sheet = cut_windows.read_sheet(project_dir)
    summary = ear_rows.summary_for(wav)
    rep = chem_model.evaluate(score, wav, sheet, summary, gate_profiles.resolve(score))
    trace = build(score, wav, sheet, rep=rep, summary=summary)
    save(project_dir, trace)
    return trace, analyse(trace, config(project_dir), load_arc(project_dir, trace['plan']))
