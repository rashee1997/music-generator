import numpy as np
import soundfile as sf

SR = 44100

def track(path):
    x, sr = sf.read(path)
    m = x.mean(axis=1) if x.ndim == 2 else x
    print(path, 'peak', float(np.abs(m).max()), 'rms', float(np.sqrt(np.mean(m**2))))
    m = m / (np.abs(m).max() + 1e-12)
    E = int(0.04 * SR); HOP = int(0.01 * SR)
    win = np.hanning(E)
    freqs = np.fft.rfftfreq(E, 1.0 / SR)
    out = []
    for s in range(0, len(m) - E, HOP):
        seg = m[s:s+E]
        rms = float(np.sqrt(np.mean(seg**2)))
        if rms < 0.03:
            continue
        spec = np.abs(np.fft.rfft(seg * win))
        spec[freqs < 80] = 0; spec[freqs > 1200] = 0
        if spec.max() <= 0:
            continue
        i = int(np.argmax(spec))
        peak = freqs[i]
        if 0 < i < len(spec) - 1:
            a, b, c = spec[i-1], spec[i], spec[i+1]
            d = 0.5 * (a - c) / (a - 2*b + c + 1e-12)
            peak = freqs[i] + d * (freqs[1] - freqs[0])
        cen = float((spec * freqs).sum() / (spec.sum() + 1e-12))
        out.append((s / SR, float(peak), rms, cen))
    return out

for tag, path in [('V3 ragged', 'projects/amazon_dawn_ambience/reports/_heron_v3.wav'),
                  ('V2 smooth', 'projects/amazon_dawn_ambience/reports/_heron_v2.wav')]:
    tr = track(path)
    if not tr:
        print(tag, ': nothing'); continue
    bout = []
    prev = tr[0][0]
    for row in tr:
        t = row[0]
        if bout and t - prev > 1.2:
            break
        bout.append(row); prev = t
    print(f'\n{tag} bout {bout[0][0]:.2f}-{bout[-1][0]:.2f}s, {len(bout)} frames')
    line = [f'{t:.2f}:{f:.0f}@{r:.2f}' for (t, f, r, c) in bout]
    for i in range(0, len(line), 8):
        print('  ' + '  '.join(line[i:i+8]))
    cents = [c for (_, _, _, c) in bout]
    print(f'  centroid first/mid/last: {cents[0]:.0f}/{cents[len(cents)//2]:.0f}/{cents[-1]:.0f} Hz')
