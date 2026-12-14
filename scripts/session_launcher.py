"""session_launcher.py - Session-style Clip Launcher compiler (scenes, quantized launch, follow actions)."""
import numpy as np

FOLLOW_ACTIONS = ('next', 'stop', 'loop', 'random')


def compile_scenes(scenes, order=None, total_beats=None, seed=0):
    """Compile a list of launcher scenes into linear per-track note lists ({track_name: [notes]}).

    Each scene: {'name': str, 'beats': float, 'follow_action': 'next'|'stop'|'loop'|'random',
                 'clips': {track_name: {'notes': [...], 'loop_beats': float?}}}
    """
    if not scenes:
        return {}
    rng = np.random.default_rng(int(seed))
    seq = list(order) if order is not None else []
    if not seq:
        idx = 0
        t_acc = 0.0
        max_b = float(total_beats) if total_beats is not None else sum(float(s.get('beats', 8.0)) for s in scenes)
        while t_acc < max_b - 1e-6 and 0 <= idx < len(scenes):
            sc = scenes[idx]
            seq.append(idx)
            t_acc += float(sc.get('beats', 8.0))
            fa = str(sc.get('follow_action', 'next')).lower()
            if fa == 'stop':
                break
            elif fa == 'loop':
                continue
            elif fa == 'random':
                idx = int(rng.integers(0, len(scenes)))
            else:
                idx += 1

    out = {}
    t_cur = 0.0
    for si in seq:
        sc = scenes[si]
        sc_beats = float(sc.get('beats', 8.0))
        for tname, clip in (sc.get('clips') or {}).items():
            notes = clip.get('notes') or []
            loop_b = float(clip.get('loop_beats') or sc_beats)
            dst = out.setdefault(tname, [])
            rep = 0
            while rep * loop_b < sc_beats - 1e-6:
                off = t_cur + rep * loop_b
                for n in notes:
                    nt = float(n['t'])
                    if nt < loop_b and off + nt < t_cur + sc_beats - 1e-6:
                        nd = min(float(n.get('d', 0.5)), (t_cur + sc_beats) - (off + nt))
                        if nd > 1e-4:
                            dst.append(dict(n, t=round(off + nt, 4), d=round(nd, 4)))
                rep += 1
        t_cur += sc_beats
    for tname in out:
        out[tname].sort(key=lambda x: float(x['t']))
    return out
