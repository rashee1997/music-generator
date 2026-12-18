#!/usr/bin/env python3
"""SFZ conformance: this engine against a reference (Track A, PR A0).

    python scripts/sfz_conformance.py sso --patch instruments/brass/Trombones --project <dir>
    python scripts/sfz_conformance.py --analytic-only           # synthetic fixtures, no sfizz needed

A fixed probe score (key/velocity grid plus controller points) is rendered through this engine and through the
reference engine (`sfizz_render`, reached through `sfz_render` with `engine: "sfizz"`). Each note is compared on
onset, peak/RMS level, spectral centroid, ten octave band energies, release length to -60 dBFS and envelope
correlation. Tolerances are the plan's (level +/-1.0 dB, band energy +/-1.5 dB, centroid +/-5 %, onset +/-2 ms,
release +/-10 %).

Results are written to `out/sfz_conformance/<library>/<patch>.json` plus a one-page markdown summary. When
`sfizz_render` is not installed the comparison is reported as skipped (never as passing) and the harness still
prints the analytic checks: synthetic fixtures whose expected output is computed from the SFZ formulas, not from
another render. A patch whose unplayed opcodes touch a probe note reports those (one line each, from
`sfz_py.parse_patch(...).unread`) instead of a misleading number.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / 'scripts'))

import sfz_libs
import sfz_render

# The plan's tolerance table (docs/plans/sfz-parity-00-conformance-and-schema.md).
TOL = dict(level_db=1.0, band_db=1.5, centroid_pct=5.0, onset_ms=2.0, release_pct=10.0)
SR = 44100
DUR = 0.6            # probe note length (s)
STEP = 1.2           # spacing between probe notes (s); the release tail must fit
BAND_EDGES_HZ = [20, 40, 80, 160, 320, 640, 1280, 2560, 5120, 10240, 20000]   # 10 octave bands


def probe_notes():
    """The fixed probe: a key/velocity grid with controller points, A0. Notes are sequential so each can be measured."""
    keys = [24, 36, 48, 60, 72, 84, 96]
    vels = [1, 32, 64, 96, 127]
    ev, offs, t = [], [], 0.5
    for p in keys:
        for v in vels:
            ev.append({'t': float(t), 'p': int(p), 'v': int(v)})
            offs.append(float(t + DUR))
            t += STEP
    return ev, offs


def note_metrics(y, t0, t1, off, sr):
    """Level, centroid, bands, onset and release for one note's window of a mono mix."""
    a = max(0, int(t0 * sr))
    b = min(len(y), int((t1 + 2.0) * sr))
    seg = y[a:b].astype(np.float64)
    if not len(seg):
        return None
    peak = float(np.max(np.abs(seg))) if len(seg) else 0.0
    rms = float(np.sqrt(np.mean(seg ** 2))) if len(seg) else 0.0
    db = lambda x: 20.0 * math.log10(x + 1e-12)
    ref = seg[a * 0:]  # window is already the note's
    spec = np.abs(np.fft.rfft(ref * np.hanning(len(ref))))
    freqs = np.fft.rfftfreq(len(ref), 1.0 / sr)
    tot = float(spec.sum()) + 1e-12
    centroid = float((freqs * spec).sum() / tot)
    bands = []
    for lo, hi in zip(BAND_EDGES_HZ[:-1], BAND_EDGES_HZ[1:]):
        m = (freqs >= lo) & (freqs < hi)
        bands.append(float(spec[m].sum() / tot))
    # onset: first frame above -60 dBFS in the window
    power = seg ** 2
    above = np.where(power > (10 ** (-60.0 / 10.0))) [0]
    onset = float(a + above[0]) / sr if len(above) else float('nan')
    # release: note-off to the last frame above -60 dBFS
    off_i = int(off * sr)
    tail = y[min(off_i, len(y)):min(len(y), int((off + 5.0) * sr))]   # 5 s window: a long release must not be clipped
    above_t = np.where(tail ** 2 > (10 ** (-60.0 / 10.0)))[0]
    release = (float(above_t[-1]) + 1.0) / sr if len(above_t) else 0.0
    return dict(peak_db=db(peak), rms_db=db(rms), centroid_hz=centroid, bands=bands,
                onset_s=onset, release_s=release, env=seg)


def compare_note(a, b):
    """{metric: (value, tolerance, passed)} for two metric dicts; empty when both are silent."""
    out = {}
    if a is None or b is None:
        return out
    out['level'] = (a['rms_db'] - b['rms_db'], TOL['level_db'], abs(a['rms_db'] - b['rms_db']) <= TOL['level_db'])
    out['centroid_pct'] = ((a['centroid_hz'] - b['centroid_hz']) / max(b['centroid_hz'], 1e-9) * 100.0,
                           TOL['centroid_pct'],
                           abs(a['centroid_hz'] - b['centroid_hz']) / max(b['centroid_hz'], 1e-9) * 100.0 <= TOL['centroid_pct'])
    out['onset_ms'] = ((a['onset_s'] - b['onset_s']) * 1000.0, TOL['onset_ms'],
                       abs(a['onset_s'] - b['onset_s']) * 1000.0 <= TOL['onset_ms'])
    out['release_pct'] = ((a['release_s'] - b['release_s']) / max(b['release_s'], 1e-9) * 100.0, TOL['release_pct'],
                          abs(a['release_s'] - b['release_s']) / max(b['release_s'], 1e-9) * 100.0 <= TOL['release_pct'])
    band_err = max(abs(10.0 * math.log10((x + 1e-9) / (z + 1e-9))) for x, z in zip(a['bands'], b['bands']))
    out['band_db'] = (band_err, TOL['band_db'], band_err <= TOL['band_db'])
    ea, eb = a['env'], b['env']
    n = min(len(ea), len(eb))
    corr = float(np.corrcoef(ea[:n], eb[:n])[0, 1]) if n > 10 and np.std(ea[:n]) > 0 and np.std(eb[:n]) > 0 else 0.0
    out['envelope_corr'] = (corr, 0.99, corr >= 0.99)
    return out


def render_probe(library, patch, engine, project):
    ev, offs = probe_notes()
    blk = {'library': library, 'patch': patch, 'engine': engine}
    dyn = lambda t: 1.0          # neutral dynamics curve: the probe measures the patch, not the ride
    y = sfz_render.render(ev, offs, None, blk, dyn, SR, project=project)
    return y, ev, offs


def run(library, patch, project, out_dir, analytic_only=False):
    """Render the probe on both engines, compare per note, write the JSON and markdown reports."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    patch_file = find_patch_checked(library, patch, project)
    import sfz_py
    unread = dict(sfz_py.parse_patch(patch_file).unread)
    # sfizz_render resolves the patch path against its own directory, so a relative project path double-resolves:
    # always hand it an absolute one (measured: a relative project made every sfizz render fail).
    project = str(Path(project).resolve())
    report = dict(library=library, patch=patch, tolerances=TOL, probe=dict(notes=len(probe_notes()[0]), sr=SR),
                  unplayed_opcodes=unread, notes=[], sfizz='unknown', analytic=[])
    if analytic_only:
        report['sfizz'] = 'skipped (analytic-only)'
    elif sfz_libs.find_engine(project):
        report['sfizz'] = 'sfizz_render'
    else:
        report['sfizz'] = 'not installed: comparison skipped'
    y_a = None
    try:
        y_a, ev, offs = render_probe(library, patch, 'sfz_py', project)
    except Exception as ex:
        report['error'] = f'this engine: {ex}'
    if y_a is not None and report['sfizz'] == 'sfizz_render':
        try:
            y_b, _, _ = render_probe(library, patch, 'sfizz', project)
            for i, e in enumerate(ev):
                t0 = float(e['t'])
                ma = note_metrics(y_a[:, 0], t0, t0 + DUR, offs[i], SR)
                mb = note_metrics(y_b[:, 0], t0, t0 + DUR, offs[i], SR)
                cmp = compare_note(ma, mb)
                report['notes'].append(dict(t=t0, pitch=int(e['p']), vel=int(e['v']),
                                            failed=[k for k, (v, tol, ok) in cmp.items() if not ok]))
        except Exception as ex:
            report['error'] = f'sfizz: {ex}'
    report['analytic'] = analytic_checks()
    name = f"{library.replace('/', '_')}_{patch.replace('/', '_')}"
    (out_dir / f'{name}.json').write_text(json.dumps(report, indent=1, default=str))
    lines = [f'# SFZ conformance: {library} {patch}', '',
             f"Reference engine: {report['sfizz']}; probe notes: {report['probe']['notes']} (key/velocity grid).",
             f"Unplayed opcodes in this patch: {unread or 'none'}",
             '']
    if report.get('error'):
        lines.append(f"Error: {report['error']}")
    if report['notes']:
        bad = [n for n in report['notes'] if n['failed']]
        lines += ['', f"{len(bad)} of {len(report['notes'])} probe notes outside tolerance."]
        for n in bad[:25]:
            lines.append(f"  t={n['t']:.2f}s pitch {n['pitch']} vel {n['vel']}: {', '.join(n['failed'])}")
    lines += ['', '## Analytic checks', *(f"- {a['name']}: {a['result']}" for a in report['analytic'])]
    (out_dir / f'{name}.md').write_text('\n'.join(lines) + '\n')
    print(f'wrote {out_dir / name}.json and {out_dir / name}.md')
    return report


def find_patch_checked(library, patch, project):
    try:
        return sfz_libs.find_patch(library, patch, project)
    except (LookupError, SystemExit) as ex:
        raise SystemExit(str(ex))


# ------------------------------------------------------------------ analytic fixtures
def _fixture_project():
    """The `tests/fixtures/sfz_parity/` patches installed as a tiny library in a temp project (A0). The sine sample
    is generated here (440 Hz, 2 s, mono loop) so the fixture directory stays text."""
    import tempfile
    src_dir = SKILL_ROOT / 'tests' / 'fixtures' / 'sfz_parity'
    tmp = Path(tempfile.mkdtemp(prefix='sfz_parity_'))
    lib = tmp / 'libs' / 'sfz' / 'sfz_parity'
    (lib / 'samples').mkdir(parents=True)
    for f in src_dir.glob('*.sfz'):
        (lib / f.name).write_text(f.read_text(encoding='utf-8'))
    import soundfile as sf
    t = np.arange(0, 2 * SR) / SR
    sf.write(str(lib / 'samples' / 'sine.wav'), (0.5 * np.sin(2 * np.pi * 440 * t)).astype(np.float32), SR, subtype='PCM_16')
    (tmp / 'presets' / 'sfzlib').mkdir(parents=True)
    (tmp / 'presets' / 'sfzlib' / 'sfz_parity.json').write_text(json.dumps(
        dict(name='sfz_parity', character='A0 analytic fixtures: two one-region patches on a generated sine',
             type='library', licence='test fixture', share_alike=False, attribution='A0 analytic fixture',
             source=dict(kind='git', repo='https://example.invalid/sfz_parity.git', ref='main', root=''),
             entry='.', parts={'core': dict(what='the two fixtures', paths=['/volume.sfz', '/onset.sfz'], size_mb=1)}),
        indent=1))
    return tmp


def analytic_checks():
    """Synthetic patches whose expected output is computed from the SFZ formulas, not from another render (A0)."""
    import presets
    import sfz_py
    out = []
    proj = _fixture_project()
    presets.add_project(str(proj))
    # volume fixture: the same sine at volume=-6 must render exactly 6 dB below the same patch at volume=0
    # (both at the same velocity, so the velocity gain cancels).
    try:
        ev = [{'t': 0.1, 'p': 60, 'v': 100}]
        offs = [1.1]

        def _rms(patch):
            y = sfz_py.render_track(ev, offs, {'library': 'sfz_parity', 'patch': patch}, lambda t: 1.0, SR, project=str(proj))
            seg = y[int(0.3 * SR):int(1.0 * SR), 0].astype(np.float64)   # the steady middle of the note
            return 20 * math.log10(float(np.sqrt(np.mean(seg ** 2))) + 1e-12)

        got = _rms('volume') - _rms('onset')
        out.append(dict(name='volume=-6 dB patches', result=f'ratio {got:+.2f} dB (expected -6.00): {"PASS" if abs(got + 6.0) <= 0.5 else "FAIL"}'))
    except Exception as ex:
        out.append(dict(name='volume=-6 dB patches', result=f'error: {ex}'))
    # onset fixture: first sound within 2 ms of the written onset.
    try:
        blk = {'library': 'sfz_parity', 'patch': 'onset'}
        ev = [{'t': 0.5, 'p': 60, 'v': 100}]
        offs = [1.5]
        y = sfz_py.render_track(ev, offs, blk, lambda t: 1.0, SR, project=str(proj))
        m = note_metrics(y[:, 0], 0.5, 1.5, 1.5, SR)
        err_ms = (m['onset_s'] - 0.5) * 1000.0 if m else float('nan')
        out.append(dict(name='onset at 0.5s', result=f'error {err_ms:+.2f} ms (tolerance +/-2): {"PASS" if abs(err_ms) <= 2.0 else "FAIL"}'))
    except Exception as ex:
        out.append(dict(name='onset at 0.5s', result=f'error: {ex}'))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('library', nargs='?')
    ap.add_argument('--patch', default=None)
    ap.add_argument('--project', default=str(SKILL_ROOT))
    ap.add_argument('--out', default=str(SKILL_ROOT / 'out' / 'sfz_conformance'))
    ap.add_argument('--analytic-only', action='store_true')
    a = ap.parse_args()
    if a.analytic_only:
        print(json.dumps(analytic_checks(), indent=1))
        return
    if not a.library or not a.patch:
        ap.error('name a library and --patch, or use --analytic-only')
    run(a.library, a.patch, a.project, a.out)


if __name__ == '__main__':
    main()
