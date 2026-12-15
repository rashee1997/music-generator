import re
p = 'scripts/stem_gate.py'
s = open(p, encoding='utf-8').read()
start = s.index('def _clock(score, problems=None):')
end = s.index('\n\n\ndef _secs', start)
new = '''def _clock(score, problems=None):
    """What turns a beat into seconds for this score: the renderer's own tempo map.

    The renderer always humanizes (render_natural builds tempo_map_for with the score's rubato, wander and
    ritard), so a gate that counted at the flat bpm measured notes where they were never played: a bed that
    entered exactly on the map read 90 ms late against the flat clock (measured on an env bed: beat 15 plays
    at 15.086 s on a 60 BPM rubato map, the flat clock said 15.000 s, and stem.edge failed a correct stem).
    The map is therefore built whenever the score does not declare `tempo_points` at the flat bpm... the
    humanized map always applies; the flat bpm is only the fallback when the map cannot be built, which is
    reported through `problems`, never swallowed. A score that declares `tempo_points` was already counted
    on its map; that path is unchanged.
    """
    if score.get('tempo_points'):
        return gate_clock.seconds_fn(score, problems)
    try:
        import humanize as hz
        tm = hz.tempo_map_for(score, seed=score.get('seed', 7))

        def _to_sec(b):
            if np.ndim(b):
                return np.asarray(tm.sec(np.asarray(b, dtype=float)), dtype=float)
            return float(tm.sec(float(b)))

        return _to_sec
    except Exception as exc:
        msg = (f'the tempo map could not be built ({type(exc).__name__}: {exc}); beats were counted at the flat '
               f'{gate_clock.flat_bpm(score):g} BPM, which is not the tempo the renderer plays')
        if problems is None:
            raise ValueError(msg) from exc
        problems.append(msg)
        return gate_clock.seconds_fn(score)'''
s2 = s[:start] + new + s[end:]
assert s2 != s
open(p, 'w', encoding='utf-8', newline='').write(s2)
print('patched stem_gate')

p2 = 'scripts/render_natural.py'
t = open(p2, encoding='utf-8').read()
old_bpm = "        bpm = float(bpm or getattr(tm, 'base_bpm', 100.0) or 100.0)\n        start = min(a for a, _ in sg._note_intervals(tr, bpm))"
old_bpm_crlf = old_bpm.replace('\n', '\r\n')
new_block = ("        # the gate now measures on the renderer's own tempo map (stem_gate._clock builds the same\n"
             "        # humanized map), so the lead is measured against that map, not the flat bpm: the two\n"
             "        # clocks could differ by the rubato drift (measured 86 ms at beat 15 on a 60 BPM piece)\n"
             "        start = min(a for a, _ in sg._note_intervals(tr, tm))")
if old_bpm_crlf in t:
    t = t.replace(old_bpm_crlf, new_block.replace('\n', '\r\n'))
    print('patched render_natural (crlf)')
elif old_bpm in t:
    t = t.replace(old_bpm, new_block)
    print('patched render_natural (lf)')
else:
    # fallback: regex over the two lines
    t2, n = re.subn(r"        bpm = float\(bpm or getattr\(tm, 'base_bpm', 100\.0\) or 100\.0\)\r?\n        start = min\(a for a, _ in sg\._note_intervals\(tr, bpm\)\)", new_block, t)
    print('patched render_natural (regex)', n)
    t = t2
open(p2, 'w', encoding='utf-8', newline='').write(t)
print('done')
