import numpy as np
import soundfile as sf

SR = 44100

def f0_track(path):
    x, sr = sf.read(path)
    m = x.mean(axis=1) if x.ndim == 2 else x
    E = int(0.04 * SR)          # 40 ms frames
    HOP = int(0.01 * SR)        # 10 ms hop
    win = np.hanning(E)
    freqs = np.fft.rfftfreq(E, 1.0 / SR)
    out = []
    for s in range(0, len(m) - E, HOP):
        seg = m[s:s+E]
        rms = np.sqrt(np.mean(seg**2))
        if rms < 1e-4:
            out.append((s / SR, 0.0, rms, 0.0))
            continue
        spec = np.abs(np.fft.rfft(seg * win))
        spec[freqs < 80] = 0
        spec[freqs > 1200] = 0
        if spec.max() <= 0:
            out.append((s / SR, 0.0, rms, 0.0))
            continue
        peak = freqs[int(np.argmax(spec))]
        # parabolic refine
        i = int(np.argmax(spec))
        if 0 < i < len(spec) - 1:
            a, b, c = spec[i-1], spec[i], spec[i+1]
            d = 0.5 * (a - c) / (a - 2*b + c + 1e-12)
            peak = freqs[i] + d * (freqs[1] - freqs[0])
        cen = float((spec * freqs).sum() / (spec.sum() + 1e-12))
        out.append((s / SR, float(peak), float(rms), cen))
    return out

for tag, path in [('V3 ragged', 'projects/amazon_dawn_ambience/reports/_heron_v3.wav'),
                  ('V2 smooth', 'projects/amazon_dawn_ambience/reports/_heron_v2.wav')]:
    tr = f0_track(path)
    loud = [(t, f, r, c) for (t, f, r, c) in tr if r > 0.02 and f > 0]
    if not loud:
        print(tag, ': no loud pitched frames')
        continue
    # first bout only: from first loud frame until 1.5 s of silence
    t0 = loud[0][0]
    bout = []
    gap = 0.0
    prev_t = t0
    for (t, f, r, c) in loud:
        if t - prev_t > 1.5 and bout:
            break
        bout.append((t, f, r, c))
        prev_t = t
    print(f'\n{tag} first bout {bout[0][0]:.2f}-{bout[-1][0]:.2f}s ({len(bout)} frames):')
    line = []
    for (t, f, r, c) in bout:
        line.append(f'{t:.2f}:{f:.0f}Hz@{r:.2f}')
    for i in range(0, len(line), 8):
        print('  ' + '  '.join(line[i:i+8]))
    cents = [c for (_, _, _, c) in bout]
    print(f'  centroid(first/mid/last): {cents[0]:.0f} / {cents[len(cents)//2]:.0f} / {cents[-1]:.0f} Hz')
