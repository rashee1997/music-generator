import sys
sys.path.insert(0, 'scripts')
import numpy as np
import soundfile as sf
from scipy.ndimage import median_filter

SR = 44100
def body(x):
    mono = x.mean(axis=1) if x.ndim == 2 else x
    win = int(0.5 * SR)
    k = len(mono) // win
    blocks = mono[:k*win].reshape(k, win)
    rms = np.sqrt(np.mean(blocks.astype(np.float64)**2, axis=1) + 1e-12)
    db = 20*np.log10(rms)
    idx_start = int(8.0/0.5); idx_end = k - int(8.0/0.5)
    return db[idx_start:idx_end], idx_start

def jumps(path):
    x, sr = sf.read(path)
    print(path, x.shape, sr)
    b, ist = body(x)
    base = median_filter(b, size=11, mode='nearest')
    meas = np.minimum(b, base + 2.0)
    d = np.abs(np.diff(meas))
    order = np.argsort(d)[::-1][:8]
    for i in order:
        print(f"  jump {d[i]:.2f} dB at {(ist+i)*0.5:.1f}s  blocks: " + " ".join(f"{v:.1f}" for v in b[max(0,i-3):i+4]))
    return b, ist

jumps('projects/amazon_dawn_ambience/stems/amazon_dawn.wav')
print()
b, ist = jumps('projects/amazon_dawn_ambience/out/_draft_amazon_dawn_ambience.wav')

# clicks on draft master via gate_checks
try:
    import gate_checks as gc
    from gate_audio import GateAudio
    res = gc.check_clicks(GateAudio('projects/amazon_dawn_ambience/out/_draft_amazon_dawn_ambience.wav'))
    print('CLICKS master:', res)
except Exception as e:
    print('click check failed', repr(e))
