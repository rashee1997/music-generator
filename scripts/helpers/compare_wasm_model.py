"""Compare the browser (Rust/WASM) model engine with the Python render, note by note.

    python scripts/helpers/compare_wasm_model.py marimba violin shehnai santoor

Builds nothing: run `cargo build --release --example model_note` in scripts/rust_engine/wasm_preview first. For each preset
and note it prints loudness (RMS dB of the note), the peak, the spectral centroid, the decay time to -40 dB and the energy
in four bands for both engines, so a difference in level, brightness or ring shows as a number.
"""
import json
import os
import subprocess
import sys
import tempfile

import numpy as np
from scipy.signal import butter, sosfilt

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from instrument_engine import preset as preset_mod  # noqa: E402
from instrument_engine.render import render_note  # noqa: E402

SR = 44100
EXE = os.path.join(ROOT, "scripts", "rust_engine", "wasm_preview", "target", "release", "examples", "model_note")
HP = butter(2, 30, "hp", fs=44100, output="sos")
SEEDS = (1, 2, 3)
BANDS = [(20, 250), (250, 1000), (1000, 4000), (4000, 16000)]


def stats(y):
    m = y.mean(axis=1) if y.ndim == 2 else y
    m = sosfilt(HP, m)                       # a contact string holds a DC offset in both engines: measure what is heard
    rms = 20 * np.log10(np.sqrt(np.mean(m ** 2)) + 1e-12)
    pk = 20 * np.log10(np.max(np.abs(m)) + 1e-12)
    spec = np.abs(np.fft.rfft(m * np.hanning(len(m)))) ** 2
    f = np.fft.rfftfreq(len(m), 1 / SR)
    cen = float((f * spec).sum() / (spec.sum() + 1e-20))
    tot = spec.sum() + 1e-20
    bands = [10 * np.log10(spec[(f >= lo) & (f < hi)].sum() / tot + 1e-12) for lo, hi in BANDS]
    env = np.convolve(m ** 2, np.ones(2205) / 2205, "same")
    env_db = 10 * np.log10(env + 1e-20)
    top = env_db.max()
    after = np.where(env_db[np.argmax(env_db):] < top - 40)[0]
    t40 = (after[0] / SR) if len(after) else len(m) / SR
    return rms, pk, cen, t40, bands


def rust(p, midi, dur, vel, seed):
    with tempfile.TemporaryDirectory() as d:
        pj, out = os.path.join(d, "p.json"), os.path.join(d, "o.f32")
        with open(pj, "w") as fh:
            json.dump(p, fh)
        r = subprocess.run([EXE, pj, str(midi), str(dur), str(vel), str(seed), out], capture_output=True, text=True)
        if r.returncode:
            return None, r.stderr.strip()
        x = np.fromfile(out, dtype="<f4")
        return x.reshape(2, -1).T, ""


def main(names):
    """Each row is the mean over three seeds: the noise and the random strike details differ between the engines' random
    generators, so one seed against one seed measures the dice as much as the engine."""
    print(f"{'preset':14} {'note':>4} | {'RMS dB py/rs':>13} | {'centroid Hz':>13} | {'-40 dB s':>11} | band diff dB (<250, 250-1k, 1-4k, >4k)")
    for name in names:
        p = preset_mod.preset(name)
        lo, hi = p.get("range", [36, 96])
        for midi in sorted({int(lo + (hi - lo) * 0.3), int(lo + (hi - lo) * 0.6)}):
            sa, sb = [], []
            for seed in SEEDS:
                yr, why = rust(p, midi, 1.0, 100, seed)
                if yr is None:
                    break
                sa.append(stats(render_note(p, midi, 1.0, 100, seed=seed)))
                sb.append(stats(yr))
            if not sb:
                print(f"{name:14} not ported: {why}")
                break
            a = [np.mean([s[i] for s in sa], axis=0) for i in range(5)]
            b = [np.mean([s[i] for s in sb], axis=0) for i in range(5)]
            bd = " ".join(f"{x:+.1f}" for x in b[4] - a[4])
            print(f"{name:14} {midi:4} | {a[0]:6.1f} {b[0]:6.1f} | {a[2]:6.0f} {b[2]:6.0f} | {a[3]:5.2f} {b[3]:5.2f} | {bd}")


if __name__ == "__main__":
    main(sys.argv[1:] or ["marimba", "violin", "shehnai", "santoor", "kanjira", "flute"])
