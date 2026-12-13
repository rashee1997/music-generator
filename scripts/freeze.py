"""Frozen parts: a part whose stem is kept as it is, so a render does not play it again.

Freezing a part copies its current stem (`stems/<part>.wav`, which the pipeline writes trimmed to its sound, with
`start_s` in stems/stems.json) to `stems/frozen/<part>.wav`, and the score says so:

    "frozen": {"<part>": {"file": "stems/frozen/<part>.wav", "start_s": 1.25}}

A render (render_natural.build_stems) then puts that file back where it started instead of rendering the part, so a
heavy instrument costs nothing until it is unfrozen. The mix bus still runs, and its chain output is cached by the
stem's content (mix_engine/chains.py), so an unchanged frozen part skips that too. Its notes stay in the score: an edit
to them is heard only after unfreezing, which the page says.
"""
import os

import presets

NAME_OK = set('abcdefghijklmnopqrstuvwxyz0123456789_-.')


def project_root():
    """The project folder whose presets are registered (presets.add_project), or None."""
    return os.path.dirname(presets.PROJECT_ROOTS[-1]) if presets.PROJECT_ROOTS else None


def resolve(entry, root=None):
    """The absolute path of a frozen entry's file."""
    f = str(entry.get('file') or '')
    if os.path.isabs(f):
        return f
    return os.path.join(root or project_root() or os.getcwd(), f)


def problems(score, root=None):
    """Problems with the score's `frozen` block (empty = good)."""
    block = score.get('frozen')
    if block is None:
        return []
    if not isinstance(block, dict):
        return ['frozen: an object {part: {"file": ..., "start_s": ...}}']
    names = {str(t.get('name') or t.get('instrument')) for t in score.get('tracks') or [] if isinstance(t, dict)}
    out = []
    for name, e in block.items():
        if name not in names:
            out.append(f'frozen: {name} is not a part of the score')
            continue
        if not isinstance(e, dict) or not str(e.get('file') or '').strip():
            out.append(f'frozen.{name}: {{"file": "stems/frozen/<part>.wav", "start_s": seconds}}')
            continue
        f = str(e['file']).replace('\\', '/')
        if os.path.isabs(f) or '..' in f.split('/') or not f.startswith('stems/frozen/') or not f.endswith('.wav'):
            out.append(f'frozen.{name}: the file is a .wav under stems/frozen/')
            continue
        try:
            if float(e.get('start_s', 0.0)) < 0:
                out.append(f'frozen.{name}: start_s is >= 0')
        except (TypeError, ValueError):
            out.append(f'frozen.{name}: start_s is a number of seconds')
        if root and not os.path.isfile(resolve(e, root)):
            out.append(f'frozen.{name}: {f} does not exist (freeze the part again)')
    return out


def load(entry, sr, root=None):
    """(frames, 2) float32: the frozen stem put back at its start."""
    import numpy as np
    import audio_clip
    x = audio_clip.load(resolve(entry, root), sr)
    lead = int(round(max(0.0, float(entry.get('start_s', 0.0))) * sr))
    return np.pad(x, ((lead, 0), (0, 0))).astype(np.float32) if lead else np.array(x, np.float32)
