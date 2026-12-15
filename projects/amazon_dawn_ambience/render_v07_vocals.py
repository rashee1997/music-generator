"""v07 vocal render for Amazon Dawn (updated living-note choir + dynEQ).

Renders the ethereal_voices track of scores/main_score.json through the
transparent vocal engine with the updated presets/vocals/ethereal_choir.json
(which now carries slow F1/F2 formant wander and the open-vowel onset glide),
then applies a musical dynamic EQ using the engine's own split-band de-esser
(dynamic presence/sibilance control) plus a gentle spectral tilt, and writes a
stereo 44.1 kHz WAV.

This is a vocal-stem/audition render, not the certified immersive master:
the full pipeline.py master (stereo/7.1.4/ambix/atmos) also runs the room,
spatial and loudness gate and needs the project output licence chosen.
Nothing here downloads models; the choir is formant synthesis, no samples.

Usage (from repo root):
    .venv\\Scripts\\python.exe projects\\amazon_dawn_ambience\\render_v07_vocals.py
"""
import json
import os
import sys

import numpy as np
import soundfile as sf

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PROJ = os.path.join(ROOT, "projects", "amazon_dawn_ambience")
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import vocals  # noqa: E402
from fx_engine import mixfx  # noqa: E402

SR = 44100
SCORE = os.path.join(PROJ, "scores", "main_score.json")
PRESET = os.path.join(PROJ, "presets", "vocals", "ethereal_choir.json")
OUTDIR = os.path.join(PROJ, "out", "v07")
OUTWAV = os.path.join(OUTDIR, "amazon_dawn_v07_ethereal_voices.wav")


def load_events():
    score = json.load(open(SCORE, encoding="utf-8"))
    track = next(t for t in score["tracks"] if t.get("name") == "ethereal_voices")
    events = []
    for n in track.get("notes", []):
        # score note: {t, d, p, v}; render_choir event: t, dur, p, v (+ optional vowel)
        events.append(dict(t=float(n["t"]), dur=float(n["d"]), p=int(n["p"]),
                           v=int(n.get("v", 80)), vowel="o"))
    events.sort(key=lambda e: e["t"])
    return events


def dyn_eq(y, sr):
    """Dynamic EQ: only the harsh/presence band is turned down, and only while
    it is loud (split-band de-esser), so quiet breath and air are untouched;
    then a soft darkening tilt for the distant forest choir."""
    rng = np.random.default_rng(7)
    # presence/sibilance dynamic cut around 5.2 kHz, gentle ratio, capped depth
    p = dict(freq_hz=5200.0, q=2.2, threshold_db=-24.0, ratio=2.5,
             max_cut_db=4.5, release_ms=180.0)
    y = mixfx.de_esser(y, sr, p, rng)
    # distant, airy choir: very slight dark tilt (-0.6 dB), keeps highs but removes edge
    y = mixfx.tilt_eq(y, sr, dict(pivot_hz=3200.0, tilt_db=-0.6), rng)
    return y


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    preset = json.load(open(PRESET, encoding="utf-8"))
    events = load_events()
    print(f"events: {len(events)} notes, {events[0]['t']:.1f}s .. {events[-1]['t'] + events[-1]['dur']:.1f}s")
    print(f"preset: {preset.get('name')} voices={preset.get('ensemble', {}).get('voices')} "
          f"wander={preset.get('phrasing', {}).get('formants', {}).get('formant_wander_hz')} Hz")

    # The preset is the config: render_choir -> config.resolve deep-merges over defaults.
    y = vocals.render_choir(events, sr=SR, seed=11, config=preset)
    y = np.asarray(y, dtype=np.float32)
    print(f"rendered {y.shape}, {y.shape[0]/SR:.1f}s, peak {float(np.abs(y).max()):.3f}")

    # preset gain (dB) as a static stem trim; the real mix staging lives in the pipeline.
    gain_db = float(preset.get("gain_db", 0.0))
    y = y * (10.0 ** (gain_db / 20.0))

    y = dyn_eq(y, SR)

    # Stem makeup only: the raw 12-voice sum at low velocities lands near -40 dBFS RMS, too quiet to
    # audition. Bring the vocal stem to a conservative -23 dBFS RMS with a 0.9 ceiling. This is NOT
    # loudness mastering (the pipeline does LUFS/true-peak + room); it is a fixed audition trim that
    # changes level only, never the timbre or dynamics. Reported as makeup_db.
    target_rms = 10.0 ** (-23.0 / 20.0)
    rms = float(np.sqrt(np.mean(y ** 2))) + 1e-12
    makeup = min(target_rms / rms, 0.9 / (float(np.abs(y).max()) + 1e-12))
    y = y * makeup
    makeup_db = round(20.0 * np.log10(makeup), 2)

    # safety ceiling, no loudness normalisation (mastering is the pipeline's job)
    peak = float(np.abs(y).max())
    if peak > 0.999:
        y = y * (0.999 / peak)
    y = np.nan_to_num(y, nan=0.0, posinf=0.0, neginf=0.0).astype(np.float32)

    sf.write(OUTWAV, y, SR, subtype="PCM_16")
    rep = dict(out=OUTWAV, sr=SR, samples=int(y.shape[0]), duration_s=round(y.shape[0] / SR, 2),
               channels=int(y.shape[1]) if y.ndim == 2 else 1,
               peak_dbfs=round(20 * np.log10(float(np.abs(y).max()) + 1e-12), 2),
               rms_dbfs=round(20 * np.log10(float(np.sqrt(np.mean(y ** 2))) + 1e-12), 2),
               gain_db=gain_db, makeup_db=makeup_db,
               dyn_eq="de_esser 5.2k q2.2 -24thr 2.5:1 max4.5dB + tilt -0.6dB",
               preset=preset.get("name"), seed=11)
    json.dump(rep, open(os.path.join(OUTDIR, "v07_render_report.json"), "w", encoding="utf-8"), indent=2)
    print("wrote", OUTWAV)
    print(json.dumps(rep, indent=2))


if __name__ == "__main__":
    main()
