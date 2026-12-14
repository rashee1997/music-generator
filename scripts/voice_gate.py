# SPDX-License-Identifier: AGPL-3.0-or-later
"""voice_gate.py - the quality gate's voice rows: every recorded voice part (`voice:` tracks) measured against its own
voice preset, with the music the render ducked under it, and the words read back for an agent that cannot hear.

Rows (references/data/presets/gate/data/rows.json; the numbers are the voice preset's `target` and `checks`, each with
its source, and voice_engine/measure.py's cited defaults):
  voice.loudness, voice.true_peak, voice.clipping, voice.noise_floor   FAIL when out of the preset's limit
  voice.music_difference                                               FAIL: the voice must sit over the music
  voice.sibilance, voice.plosives, voice.breath, voice.clicks,
  voice.rate, voice.intelligibility                                    WARN: starting values or a judgement
  voice.script                                                         voice_script.gate_rows
  voice.report                                                         INFO: the whole voice in words
"""
import numpy as np

CHECK_ROWS = ('voice.loudness', 'voice.true_peak', 'voice.clipping', 'voice.noise_floor', 'voice.sibilance',
              'voice.plosives', 'voice.breath', 'voice.clicks', 'voice.rate', 'voice.music_difference',
              'voice.intelligibility')


def _words_for(project_dir, track):
    """The words the approved script gives this track's voice (for the speaking rate), or None."""
    try:
        import voice_script
        doc = voice_script.load(project_dir) if project_dir else None
    except Exception:
        return None
    if not isinstance(doc, dict):
        return None
    names = {n for n, v in (doc.get('voices') or {}).items() if isinstance(v, dict) and v.get('track') == track}
    n = sum(voice_script.words_in(ln.get('text')) for ln in doc.get('lines') or []
            if isinstance(ln, dict) and ln.get('voice') in names)
    return n or None


def _music_under(score, stems, voice_names, sr):
    """The sum of the music stems after the render's own ducking (voice_engine.mixing.duck on copies)."""
    from voice_engine import mixing
    music = {k: np.array(v, dtype=np.float64, copy=True) for k, v in stems.items()
             if k not in voice_names and isinstance(v, np.ndarray) and v.size}
    if not music:
        return None
    try:
        mixing.duck(score, dict(music, **{k: stems[k] for k in voice_names if k in stems}), sr, {})
    except Exception:
        pass
    n = max(len(v) for v in music.values())
    out = np.zeros((n, 2))
    for v in music.values():
        v2 = v if v.ndim == 2 else v[:, None]
        out[:len(v2)] += v2[:, :2] if v2.shape[1] >= 2 else np.repeat(v2, 2, axis=1)
    return out


def rows(score, stems, project_dir=None, sr=44100, gp=None):
    """[(status, row, text)] for every voice part with a stem."""
    import gate_profiles
    from voice_engine import measure, mixing, preset as voice_preset
    gp = gp or gate_profiles.resolve(score)
    on = lambda r: (gp.on(r) if gp is not None else True)  # noqa: E731
    out = []
    tracks = [t for t in (score or {}).get('tracks') or [] if isinstance(t, dict) and mixing.is_voice(t)
              and t.get('mute') is not True]
    if on('voice.script'):
        try:
            import voice_script
            out.extend(voice_script.gate_rows(project_dir, score))
        except Exception as exc:
            out.append(('WARN', 'voice.script', f'the script could not be read: {exc}'))
    if not tracks:
        return out
    if not stems:
        out.append(('INFO', 'voice.report', 'voice parts not measured: no stems were rendered'))
        return out
    names = [str(t.get('name')) for t in tracks]
    music = _music_under(score, stems, set(names), sr)
    for t in tracks:
        name = str(t.get('name'))
        st = stems.get(name)
        if not isinstance(st, np.ndarray) or not st.size:
            out.append(('INFO', 'voice.report', f'voice "{name}": no stem, not measured'))
            continue
        vp = voice_preset.for_track(t)
        rep = measure.report(st, sr, music=music, limits=vp.get('checks'), target=vp.get('target'),
                             words=_words_for(project_dir, name))
        for c in rep['checks']:
            if c['id'] not in CHECK_ROWS or not on(c['id']):
                continue
            status = 'PASS' if c['passed'] else ('WARN' if c['advisory'] else 'FAIL')
            unit = f' {c["unit"]}' if c.get('unit') else ''
            at = f' (first at {c["at_s"]} s)' if c.get('at_s') is not None and not c['passed'] else ''
            why = f'; {c["why"]}' if c.get('why') and not c['passed'] else ''
            out.append((status, c['id'], f'voice "{name}" ({vp.get("name")}): {c["label"].lower()} {c["value"]}{unit}, '
                                         f'limit {c["limit"]}{at}{why}'))
        out.append(('INFO', 'voice.report', f'voice "{name}": ' + ' '.join(rep['words_out'])))
        # pitch correction check: is the sung pitch now near the scale?
        pitch_cfg = vp.get('pitch') if isinstance(vp, dict) else None
        if pitch_cfg and on('voice.pitch_accuracy'):
            try:
                import librosa
                from fx_engine.pitchfx import _nearest_cents, SCALES
                mono = np.mean(st, axis=1).astype(np.float32) if st.ndim == 2 else st.astype(np.float32)
                f0 = librosa.yin(mono, fmin=50.0, fmax=1000.0, sr=sr, frame_length=2048, hop_length=512)
                root = int(pitch_cfg.get('root') or 0) % 12
                scale = SCALES.get(str(pitch_cfg.get('scale') or 'major'), SCALES['major'])
                errs = [abs(_nearest_cents(69.0 + 12.0 * np.log2(max(float(f), 1.0) / 440.0), root, scale)) for f in f0]
                med = float(np.median(errs)) if errs else 0.0
                status = 'PASS' if med <= 50.0 else 'WARN'
                out.append((status, 'voice.pitch_accuracy', f'voice "{name}": median pitch error {med:.0f} cents after correction (target <= 50)'))
            except Exception as exc:
                out.append(('INFO', 'voice.pitch_accuracy', f'voice "{name}": pitch not measured: {exc}'))
    return out
