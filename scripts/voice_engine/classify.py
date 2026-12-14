# SPDX-License-Identifier: AGPL-3.0-or-later
"""classify.py - which lane a dropped recording belongs to: voice, music, sfx or ambience, with a confidence.

What decides it, strongest first:
  1. what the person chose (an explicit lane) - always wins;
  2. a sidecar beside the file (<file>.json, or the sounds manifest) that states its kind;
  3. what the audio does (below), nudged by its name and tags ("vo", "vocal", "dialogue", "amb", "sfx"...).
A dragged preset never comes here: it carries its own kind (a voice preset is a voice).

The audio features (numpy only; starting values, checked by tests/test_voice_lanes.py on synthetic signals):
  speech_share   share of the file the speech detector calls active (voice_engine.detect.speech_mask)
  voiced_share   share of active frames with a pitch in the voice range, 70-400 Hz (autocorrelation)
  syllable_hz    the strongest rate of the level envelope between 2 and 8 Hz: speech moves at about 3-6 syllables a
                 second (Greenberg 1999, "Speaking in shorthand"), a held note or a drone does not
  pitch_steady   how long the pitch holds within a semitone: singing holds notes, speech glides
  flatness       spectral flatness: noise-like ambience is flat, a voice is not
  seconds        a short burst with no voice is an effect; a long flat bed is ambience
The scores are added up, and the confidence is the winner's share of the total. Below `ASK_BELOW` the mixer asks the
person ("Voice, music or SFX?") instead of guessing.
"""
import json
import os
import re

import numpy as np

from . import detect

LANES = ('voice', 'music', 'sfx', 'ambience')
ASK_BELOW = 0.6
NAME_HINTS = (
    ('voice', r'(^|[^a-z])(vo|vox|voice|vocal|vocals|dialog|dialogue|narrat|podcast|speech|spoken|host|sing|lyric|adlib|acapella|a_cappella)([^a-z]|$)'),
    ('sfx', r'(^|[^a-z])(sfx|fx|hit|whoosh|impact|riser|foley|click|boom|swoosh|stinger)([^a-z]|$)'),
    ('ambience', r'(^|[^a-z])(amb|ambience|ambient|roomtone|room_tone|atmos|bed|wind|rain|forest|city|crowd|birds)([^a-z]|$)'),
    ('music', r'(^|[^a-z])(music|song|beat|loop|drum|drums|bass|piano|guitar|synth|pad|strings|stem|mix)([^a-z]|$)'),
)


def _hint(text):
    t = str(text or '').lower().replace('-', '_').replace(' ', '_')
    return [lane for lane, rx in NAME_HINTS if re.search(rx, t)]


def sidecar_kind(path):
    """The lane a sidecar beside the file states ({"kind": "voice"} or {"lane": ...}), or None."""
    for p in (path + '.json', os.path.splitext(path)[0] + '.json'):
        if os.path.isfile(p):
            try:
                with open(p, encoding='utf-8') as fh:
                    d = json.load(fh)
            except (OSError, ValueError):
                continue
            k = str((d or {}).get('lane') or (d or {}).get('kind') or '').lower()
            k = {'dialogue': 'voice', 'vocal': 'voice', 'vo': 'voice', 'env': 'ambience', 'environment': 'ambience',
                 'effect': 'sfx', 'fx': 'sfx'}.get(k, k)
            if k in LANES:
                return k
    return None


def features(x, sr):
    x = detect.mono(np.asarray(x, dtype=np.float32))
    seconds = len(x) / float(sr)
    if seconds < 0.05 or not np.any(np.abs(x) > 1e-5):
        return dict(seconds=round(seconds, 3), silent=True)
    mask, hop = detect.speech_mask(x, sr)
    on = float(np.mean(mask)) if len(mask) else 0.0
    lvl = detect.level_db(detect.frames(x, int(0.02 * sr)))
    loud = lvl > np.max(lvl) - 30.0                    # sounding frames, whatever the dynamics (a held note too)
    hop = 0.02
    # pitch every 20 ms on active frames
    fl = int(0.04 * sr)
    step = int(0.02 * sr)
    f0 = []
    for i in range(0, max(1, len(x) - fl), step):
        k = min(len(loud) - 1, int(i / sr / hop))
        if not loud[k]:
            f0.append(0.0)
            continue
        f = x[i:i + fl] - np.mean(x[i:i + fl])
        e = float(np.dot(f, f))
        if e < 1e-8:
            f0.append(0.0)
            continue
        ac = np.correlate(f, f, 'full')[fl - 1:]
        lo, hi = int(sr / 400), min(len(ac) - 1, int(sr / 70))
        if hi <= lo:
            f0.append(0.0)
            continue
        j = lo + int(np.argmax(ac[lo:hi]))
        f0.append(sr / j if ac[j] / e > 0.45 else 0.0)
    f0 = np.asarray(f0)
    act = f0 > 0
    voiced = float(np.mean(act)) if len(act) else 0.0
    steady = 0.0
    if act.sum() > 4:
        cents = 1200 * np.log2(np.maximum(f0, 1e-6) / 55.0)
        d = np.abs(np.diff(cents))
        both = act[1:] & act[:-1]
        steady = float(np.mean(d[both] < 50)) if both.any() else 0.0
    # syllable rate: the envelope's modulation spectrum, 2-8 Hz against 0.5-16 Hz
    env_hop = int(0.01 * sr)
    env = np.sqrt(np.convolve(x.astype(np.float64) ** 2, np.ones(env_hop) / env_hop, 'same')[::env_hop] + 1e-12)
    depth = float(np.std(env) / (np.mean(env) + 1e-12))
    env = env - env.mean()
    syl, syl_share = 0.0, 0.0
    if len(env) > 200:
        spec = np.abs(np.fft.rfft(env * np.hanning(len(env))))
        fr = np.fft.rfftfreq(len(env), 0.01)
        band = (fr >= 2) & (fr <= 8)
        wide = (fr >= 0.5) & (fr <= 16)
        if band.any() and spec[wide].sum() > 0:
            syl = float(fr[band][np.argmax(spec[band])])
            syl_share = float(spec[band].sum() / spec[wide].sum())
    n = 2048
    seg = x[:n * (len(x) // n)].reshape(-1, n) if len(x) >= n else x[None, :]
    mag = np.abs(np.fft.rfft(seg * np.hanning(seg.shape[1]), axis=1)) + 1e-12
    flat = float(np.median(np.exp(np.mean(np.log(mag), axis=1)) / np.mean(mag, axis=1)))
    return dict(seconds=round(seconds, 3), speech_share=round(on, 3), voiced_share=round(voiced, 3),
                syllable_hz=round(syl, 2), syllable_share=round(syl_share * min(1.0, depth / 0.4), 3),
                sounding_share=round(float(np.mean(loud)), 3), pitch_steady=round(steady, 3),
                flatness=round(flat, 3), silent=False)


def classify(x=None, sr=None, name='', tags=(), path=None, lane=None):
    """{lane, confidence, sung, by, why, features}. `lane` given by the person wins at full confidence."""
    if lane in LANES:
        return dict(lane=lane, confidence=1.0, sung=None, by='person', why='chosen by the person')
    if path:
        k = sidecar_kind(path)
        if k:
            return dict(lane=k, confidence=0.95, sung=None, by='sidecar', why='its sidecar file says so')
    hints = _hint(name) + [h for t in (tags or ()) for h in _hint(t)]
    score = dict.fromkeys(LANES, 0.0)
    why = []
    f = features(x, sr) if x is not None and sr else dict(silent=True, seconds=0.0)
    if not f.get('silent'):
        talk = max(f['speech_share'], f['sounding_share']) * f['voiced_share']
        sylly = f["syllable_share"] * (1.0 if 2.0 <= f["syllable_hz"] <= 8.0 else 0.4)   # syllables and words, 2-8 Hz
        # a voice: pitched in the voice range and moving at syllable rate (speech), or pitched and holding notes (song)
        score['voice'] += 2.0 * talk * (sylly + 0.5 * f['pitch_steady']) + 1.5 * sylly * f['voiced_share']
        # music: steady pitch with no syllable movement, or a long full sound with no voice in it
        score['music'] += 1.5 * f['pitch_steady'] * max(0.0, 1.0 - 2.0 * sylly) * (1.0 - 0.5 * f['voiced_share'])
        long_ = f['seconds'] > 6
        score['music'] += 1.0 if long_ and f['flatness'] < 0.15 and sylly < 0.2 else 0.0      # long and tonal
        score['ambience'] += (2.0 * max(0.0, f['flatness'] - 0.2) if f['seconds'] > 4 else 0.0) \
            + (0.6 if f['voiced_share'] < 0.1 and long_ and f['flatness'] > 0.2 else 0.0)
        score['sfx'] += (1.5 if f['seconds'] < 4 and f['voiced_share'] < 0.25 else 0.0)
        if talk > 0.25 and sylly > 0.3:
            why.append(f'it has a voice moving at {f["syllable_hz"]:g} syllables a second')
        if f['pitch_steady'] > 0.6:
            why.append('it holds steady notes')
        if f['flatness'] > 0.35:
            why.append('it is mostly noise-like sound')
        if f['seconds'] < 4 and f['voiced_share'] < 0.25:
            why.append(f'it is short ({f["seconds"]:g} s) with no voice')
    for h in hints:
        score[h] += 1.0
        why.append(f'its name says {h}')
    tot = sum(score.values())
    if tot <= 0:
        return dict(lane='music', confidence=0.0, sung=None, by='guess', why='nothing to go on', features=f)
    lane = max(score, key=score.get)
    conf = score[lane] / tot
    sung = None
    if lane == 'voice' and not f.get('silent'):
        sung = bool(f['pitch_steady'] > 0.8 and f['syllable_share'] < 0.25)
    return dict(lane=lane, confidence=round(conf, 2), sung=sung, by='analysis' if not hints else 'analysis and name',
                why='; '.join(why) or 'its sound', scores={k: round(v, 2) for k, v in score.items()}, features=f)


ROLE = dict(voice='vocal', music=None, sfx='fx', ambience='environment')


def default_voice_preset(sung):
    return 'lead_vocal' if sung else 'podcast_host'
