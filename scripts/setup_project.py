# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

#!/usr/bin/env python3
"""setup_project.py - set up the music-generator skill in one command.

    python3 scripts/setup_project.py              # core: .venv, packages, SoundFont, smoke test
    python3 scripts/setup_project.py --ears       # also earshot (listen.py hears the music) and its models (about 1 GB)

What it does, in order:
  1. makes a virtual environment in .venv (with uv when uv is installed, otherwise python -m venv and pip)
  2. installs requirements.txt into it
  3. installs tinysoundfont with --no-deps (see requirements.txt for why)
  4. with --ears: installs torch (CPU build), then requirements-ears.txt, then downloads earshot's models
  5. runs the SoundFont download and a render smoke test inside the environment
  6. downloads the measured head data for "binaural": "hrtf": the FABIAN fallback (scripts/spatial_hrtf, about 150 MB once)
     and the primary SADIE II H11 set (libs/hrtf, about 10 MB); failure is not fatal

Only the standard library is used, so this runs before anything else is installed. Needs Python 3.10 or newer.
Install uv for faster installs: pip install uv   (or see https://docs.astral.sh/uv/)
"""
import argparse
import copy
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent


def _master_targets():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import mix_schema as _ms
    return _ms.master_targets()


TINYSOUNDFONT = 'tinysoundfont==0.3.7'
TORCH = 'torch==2.14.1'
TORCH_INDEX = 'https://download.pytorch.org/whl/cpu'
EARSHOT_HOME = Path.home() / '.cache' / 'music-generator' / 'earshot'


def run(cmd, **kw):
    cmd = [str(c) for c in cmd]
    print('$ ' + ' '.join(cmd), flush=True)
    r = subprocess.run(cmd, **kw)
    if r.returncode != 0:
        sys.exit(f'stopped: "{cmd[0]}" exited with code {r.returncode}. Fix the error above and run this again.')


def venv_python(venv):
    return venv / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')


def make_venv(venv, uv):
    if uv:
        # the pins in requirements.txt (numpy 2.5) need Python 3.12+; uv fetches one when this interpreter is older
        run([uv, 'venv', '--allow-existing', '--python', '3.12' if sys.version_info < (3, 12) else sys.executable, venv])
    else:
        if not venv_python(venv).exists():
            run([sys.executable, '-m', 'venv', venv])
        run([venv_python(venv), '-m', 'pip', 'install', '--quiet', '--upgrade', 'pip'])


def install(venv, uv, *args):
    if uv:
        run([uv, 'pip', 'install', '--python', venv_python(venv), *args])
    else:
        run([venv_python(venv), '-m', 'pip', 'install', *args])


def scaffold_project(proj_path, title="New Composition", ambience=False, genre=None, media=None, platform=None):
    """ambience=False (default): no environment preset or track. Ambience is added only when the user asked for it."""
    proj_dir = Path(proj_path).resolve()
    direction_dir = proj_dir / 'direction'
    presets_dir = proj_dir / 'presets'
    inst_dir = presets_dir / 'instruments'
    vocal_dir = presets_dir / 'vocals'
    env_dir = presets_dir / 'environments'
    scores_dir = proj_dir / 'scores'
    midi_dir = proj_dir / 'midi'
    stems_dir = proj_dir / 'stems'
    reports_dir = proj_dir / 'reports'
    scripts_dir = proj_dir / 'scripts'
    out_dir = proj_dir / 'out'
    spaces_dir = presets_dir / 'spaces'
    mix_dir = presets_dir / 'mix'
    perf_dir = presets_dir / 'performance'   # what a bank or a model does beyond one note per key (bank_performance.py)
    sfx_dir = presets_dir / 'sfx'            # one-hit effect presets (optional: the shipped defaults work without it)
    fx_dir = presets_dir / 'fx'              # project-authored fx chain presets (mandatory: CHECKLIST.md 4.9g; shipped chains are starting points only)
    hrtf_dir = presets_dir / 'hrtf'          # this listener's measured head set for a binaural deliverable (scripts/headsets.py)
    video_dir = presets_dir / 'video'        # scoring to picture: probe, direction map, mix, master, mux (scripts/video_score.py)
    gate_dir = presets_dir / 'gate'          # this piece's gate profile (gate_profiles.py new <name> --project <dir>)
    ref_dir = proj_dir / 'reference'         # measured real-sound metrics (reference/<slug>.json), URLs and licences
    slug = ''.join(c if c.isalnum() else '_' for c in title.lower()).strip('_') or 'piece'

    for d in (direction_dir, inst_dir, vocal_dir, spaces_dir, mix_dir, perf_dir, sfx_dir, fx_dir, hrtf_dir, video_dir, gate_dir, ref_dir, scores_dir, midi_dir, stems_dir, reports_dir, scripts_dir, out_dir) + ((env_dir,) if ambience else ()):
        d.mkdir(parents=True, exist_ok=True)

    # A listener's own measured head is the largest single step towards externalisation, and the engine already
    # loads one (`immersive.hrtf.dataset`). The folder exists so the file has a home the resolver looks in; the
    # README says which formats it takes and how to compare two sets with numbers instead of adjectives.
    hrtf_readme = hrtf_dir / 'README.md'
    if not hrtf_readme.exists():
        hrtf_readme.write_text(
            '# This listener\'s measured head set (optional, recommended for a binaural deliverable)\n'
            '\n'
            'Put a SOFA or MAT file here (hrir_l / hrir_r / azi / zen for .mat) and name it in the mix preset:\n'
            '\n'
            '    "immersive": {"hrtf": {"dataset": "<the file name without extension>"}}\n'
            '\n'
            'A bare name resolves to presets/hrtf/<name>.sofa or .mat in any project; a path is used as given.\n'
            'Measure a set before trusting it: `python scripts/headsets.py measure <name>` reports its centre\n'
            'balance, the ITD/ILD at 60 deg and its diffuse tilt, and `python scripts/headsets.py list` shows what\n'
            'is on this machine. The set a render used is recorded in the delivery report.\n'
            'Without a set of your own the primary set is used: SADIE II subject H11, a measured human head\n'
            '(University of York, Apache License 2.0), fetched once with `python scripts/hrtf_libs.py get h11`.\n'
            'When it is not installed, the bundled FABIAN dummy head is used (its centre sits 1.6 dB off-axis,\n'
            'which is why `immersive.hrtf.symmetrise` exists); `"dataset": "fabian"` pins FABIAN.\n', encoding='utf-8')

    # The fx plan is mandatory (CHECKLIST.md 4.9g, AGENTS.md section 1). The presets/fx/ folder holds the project-authored
    # chains the plan names; a shipped chain in references/data/presets/fx/ is a starting point to copy, rename, retime and
    # restate, never to place verbatim. The README is documentation only (presets.py loads .json files, not this).
    fx_readme = fx_dir / 'README.md'
    if not fx_readme.exists():
        fx_readme.write_text(
            '# Project fx chains (mandatory)\n'
            '\n'
            'Every treatment the STATUS.md fx_plan calls for is authored here as a JSON chain preset '
            'with name, character and chain keys, and the instrument preset points at it. '
            'A shipped chain is a starting point only: copy it here, rename it, '
            'retime it from this piece sections and hits, and restate its parameters. '
            'Placing a shipped name with no file here fails preflight.fx_project. '
            'See references/sound-design/fx-engine.md.\n', encoding='utf-8')

    # The emotion arc is mandatory too (CHECKLIST.md step 4.10). The template is invalid on purpose - an empty brief, no research and
    # placeholder words - so the pipeline's [EMOTION] stage says it is unfilled until the brief and the research are written in.
    chem_dir = gate_dir / 'chem'
    chem_dir.mkdir(parents=True, exist_ok=True)
    arc_path = chem_dir / 'emotion_arc.json'
    if not arc_path.exists():
        tpl = Path(__file__).resolve().parent.parent / 'templates' / 'emotion_arc.json'
        try:
            arc_path.write_text(tpl.read_text(encoding='utf-8'), encoding='utf-8')
        except OSError:
            pass

    # A custom gate profile is mandatory for a project: the shipped profiles are starting points, and a piece is
    # judged by its own document. The file starts as a clone of `melodic` with the character still to be written.
    prof_path = gate_dir / f'{slug}.json'
    if not prof_path.exists():
        base = Path(__file__).resolve().parent.parent / 'references' / 'data' / 'presets' / 'gate' / 'melodic.json'
        try:
            body = json.loads(base.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            body = {'name': 'melodic', 'extends': 'melodic'}
        body['name'] = slug
        # `--genre` starts the piece's own profile from a shipped genre profile by `extends`, so its rows are inherited
        # (one source) and the project states only where it departs. No genre means `melodic`, the old behaviour.
        if genre:                      # a shipped profile name, a compose.py genre or an alias (gate_profiles.genre_profile)
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            import gate_profiles
            genre = gate_profiles.genre_profile(genre)
        body['extends'] = genre or 'melodic'
        if genre:                      # inherit the genre's focus, flags and rows; a copy of melodic's would override them
            body = {k: v for k, v in body.items() if k not in ('focus', 'flags', 'rows', 'detect')}
        body['character'] = ('ONE SENTENCE: why this piece is judged by these rows and where it departs from '
                            '`' + (genre or 'melodic') + '` (fill before the first render; the project gate blocks a placeholder)')
        prof_path.write_text(json.dumps(body, indent=1), encoding='utf-8')

    # The project manifest (project.mgproj.json): what makes this folder a project of the DAW, its own delivery
    # metadata and, once the person chooses it in the plan step, the output licence (null until then). The standard
    # tags live in the skill (presets/metadata/metadata.json); scripts/helpers/ingest_metadata.py reads both.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import project_manifest
    film_dir = project_manifest.film_of(proj_dir)
    if film_dir:
        film_id = (project_manifest.read(film_dir) or {}).get('id') if project_manifest.has_manifest(film_dir) else None
        project_manifest.create(proj_dir, title, kind='cue', film=dict(id=film_id, cue=proj_dir.name))
    else:
        project_manifest.create(proj_dir, title, kind='game' if media == 'game' else 'piece')

    skill_scripts = (SKILL / 'scripts').resolve()
    skill_scripts_str = str(skill_scripts).replace('\\', '/')
    
    # 1. Generate direction/direction_sheet.json: a director's sheet, not a checklist.
    #    Every block is one a director decides before a note exists (spotting: where the cue starts and stops, the
    #    arc, the motif plan, the hits with a reason, how it ends). The gate rejects a sheet whose sections overlap,
    #    whose hits disagree with hits_at, or whose video block names no picture. Detail: references/workflow/music-direction.md.
    room = f'{slug}_room'
    direction_content = {
        "title": title,
        "project": "TODO: the client, film, album or game this cue belongs to",
        "version": 1,
        "medium": "TODO: film, ad, game, album, social or installation",
                "brief": "TODO: a refined, meaningful production brief distilled from the user's raw request (never a verbatim copy of vague chat wording). State the place/scene, the listener's position, what must happen in time, what must never happen, the palette and the delivery in plain checkable sentences; name every assumption you made for the user.",
        "audience": "TODO: who hears it, where, and what they already know",
        "purpose": "TODO: what this piece must do for the listener or the picture",
        "point_of_view": "TODO: whose ears we are in, and what that forbids (a character walks, a narrator floats)",
        "job": ["TODO: three or four jobs the music must do, in order of importance"],
        "story": "TODO: the cue in one sentence, from its first moment to its last",
        "duration_s": 45.0,
        "in_point_s": 0.0,
        "out_point_s": 45.0,
        "ending": "tail_out",
        "feel": ["TODO: plain feeling words"],
        "avoid_feel": ["synthetic", "robotic", "flat", "harsh"],
        "sections": [
            {"name": "TODO: first section", "start_s": 0.0, "end_s": 10.0, "energy": 0.2,
             "action": "TODO: what happens on screen or in the piece",
             "music": "TODO: what enters and what it does", "role": "place"},
            {"name": "TODO: build", "start_s": 10.0, "end_s": 24.0, "energy": 0.45,
             "action": "TODO", "music": "TODO", "role": "build"},
            {"name": "TODO: peak", "start_s": 24.0, "end_s": 34.0, "energy": 0.8,
             "action": "TODO", "music": "TODO", "role": "peak"},
            {"name": "TODO: ending", "start_s": 34.0, "end_s": 45.0, "energy": 0.25,
             "action": "TODO", "music": "TODO", "role": "button"}
        ],
        "motifs": [{"name": "TODO: motif name", "first_at_s": 4.0, "shape": "TODO: its few notes",
                    "returns": "TODO: where it comes back, and changed how"}],
        "instruments": ["lead_flute", "warm_piano", "acoustic_bass"],
        "avoid_sounds": ["TODO: sounds that must never appear in this piece"],
        "pulse": "steady",
        "tempo_bpm": [78, 92],
        "key": "D",
        "mode": "dorian",
        "energy": 0.5,
        "space": room,
        "hits_at": [16.0, 32.0],
        "hits": [
            {"t": 16.0, "kind": "musical", "sync": "soft", "sound": "TODO: what lands here",
             "why": "TODO: the reason this moment needs an accent"},
            {"t": 32.0, "kind": "musical", "sync": "soft", "sound": "TODO", "why": "TODO"}
        ],
        "mix_intent": {"hero": "lead_flute", "support": ["warm_piano", "acoustic_bass"], "sits_under": [],
                       "must_hear": ["TODO: what has to be audible, and by when"], "leave_free_hz": []},
        "loudness_lufs": _master_targets()['default']['lufs'],    # references/data/master_targets.json; a piece with registers is levelled to its register instead (intent.register_loudness)
        "true_peak_max": -1.5,
        "delivery": {"format": "wav", "sample_rate": 48000, "bit_depth": 24,
                     "stage": "TODO: web, broadcast or cinema", "output_targets": ["stereo"]},
        "references": ["TODO: in words, never a copyrighted track (references/workflow/music-direction.md section 2)"],
        "spatial_staging": {
            "lead_flute": {"azimuth": 0.0, "elevation": 4.0, "distance": 1.4, "space": room},
            "warm_piano": {"azimuth": -45.0, "elevation": 0.0, "distance": 2.0, "space": room},
            "acoustic_bass": {"azimuth": 0.0, "elevation": -6.0, "distance": 1.2, "space": room},
            "vocal_hum": {"azimuth": 45.0, "elevation": 8.0, "distance": 2.8, "space": room}
        },
        "immersive": {
            "enabled": False,
            "why": "TODO: one sentence on the job the space does (a camera drifting, a herd passing behind). "
                   "If it cannot be written, leave enabled false.",
            "engine": "hoa_bus",
            "anchors": ["lead_flute"],
            "movers": [{"part": "vocal_hum", "why": "TODO: the reason a listener could name",
                        "path": "TODO: enters where, crosses what, settles where, in words"}],
            "height": {"lead_flute": 4.0, "vocal_hum": 8.0},
            "room_changes": [],
            "objects": [],
            "make_way_for": [],
            "must_hear": ["TODO: what movement or room change has to be audible, and when"],
            "deliverables": ["stereo"],
            "notes": "the sheet records intent; the presets execute it. Section names above are the vocabulary a "
                     "trajectory or a room scene is anchored to. A scene format (ambix, adm_bw64) has no loudness "
                     "until something folds it, so loudness_lufs stays the two-channel master's number."
        },
        "focus": "melody",
        "intent": {"emotions": ["hopeful"], "registers": ["cinematic"], "scenes": ["establish"],
                   "tensions": [], "avoid": ["tense"]},
        "piece_type": slug,
        "gate_reason": "TODO: one line on why this gate profile fits this piece; the gate runs it. "
                       f"`{slug}` is this project's own profile (presets/gate/{slug}.json, cloned from melodic); "
                       "a shipped name is blocked by the project gate",
        "video": {"enabled": False, "source": None, "fps": None, "cuts": [], "cut_source": None,
                  "cut_sync": {"early_ms": 45, "late_ms": 125},
                  "dialogue": {"present": False, "duck_db": -9.0, "snr_min_db": 15.0},
                  "master_profile": None, "deliverable": None, "preset": "default",
                  "notes": "music-only piece: leave enabled false. For a cue against a cut, run scripts/video_score.py and it fills this block."},
        "notes": "TODO: anything in the brief that has no field of its own"
    }
    if media:        # a game or a film scene score: the register carries the platform's loudness (intent.register_loudness)
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import media_profile
        reg = media_profile.default_register(media, platform)
        direction_content["intent"]["registers"] = [reg]
        import intent as _intent
        direction_content["loudness_lufs"] = _intent.register_loudness([reg])
        if media == "film":
            lo, hi = media_profile.state("film", "dialogue_underscore")["duck_db"]
            direction_content["video"]["dialogue"]["duck_db"] = -round((lo + hi) / 2.0, 1)
        direction_content["notes"] = (f"{media} score: register {reg}; read `python scripts/media_profile.py show {media} <"
                                      f"{'state' if media == 'game' else 'scene'}>` and `rules {media}` before choosing instruments and mixing. "
                                      "TODO: anything in the brief that has no field of its own")
    with open(direction_dir / "direction_sheet.json", "w", encoding="utf-8") as f:
        json.dump(direction_content, f, indent=2)

    # 1b. direction/plan.json: the plan the person approves before any note (scripts/plan_gate.py; preflight.plan
    # FAILs a draft, so composing waits for their yes or their words asking to skip it).
    plan_tmpl = SKILL / 'templates' / 'plan.json'
    if plan_tmpl.exists() and not (direction_dir / 'plan.json').exists():
        shutil.copy(plan_tmpl, direction_dir / 'plan.json')
    # 1b'. direction/variation.json: how the tune comes back (scripts/variation.py). Empty level = follow the plan.
    var_tmpl = SKILL / 'templates' / 'variation.json'
    if var_tmpl.exists() and not (direction_dir / 'variation.json').exists():
        shutil.copy(var_tmpl, direction_dir / 'variation.json')
    # ... and its sheet, direction/plan_sheet.md: the same plan as a page the person reads (pipeline.py refuses to render
    # the project until that plan is approved or skipped in the person's words)
    try:
        sys.path.insert(0, str(SKILL / 'scripts'))
        import plan_gate
        plan_gate.write_sheet(str(proj_dir))
    except (ImportError, OSError, ValueError) as exc:
        print(f"  [WARN] direction/plan_sheet.md was not written ({exc}); `python scripts/plan_gate.py sheet <dir>` writes it")

    # 2. Generate presets/
    flute_preset = {
        "name": "lead_flute",
        "description": "Solo expressive acoustic flute with breath dynamics and 3D spatial staging",
        "instrument": "flute",
        "role": "melody",
        "humanize": {"preset": "natural", "timing_ms": 5.0, "drift_ms": 6.0, "vel_sigma": 4.0},
        "spatial": {"azimuth": 0.0, "elevation": 4.0, "distance": 1.4, "space": "hall", "binaural": True},
        "eq": [
            {"type": "hp", "f": 180.0},
            {"type": "peak", "f": 2200.0, "gain": 1.8, "q": 1.2},
            {"type": "lp", "f": 12000.0}
        ],
        "gain_db": -2.0,
        "reverb": 0.24
    }
    with open(inst_dir / "lead_flute.json", "w", encoding="utf-8") as f:
        json.dump(flute_preset, f, indent=2)

    piano_preset = {
        "name": "warm_piano",
        "description": "Acoustic piano arpeggiations with stereo width and vocal pocket carving",
        "instrument": "piano",
        "role": "chord",
        "spatial": {"azimuth": -40.0, "elevation": 0.0, "distance": 2.0, "space": "hall"},
        "eq": [
            {"type": "hp", "f": 80.0},
            {"type": "peak", "f": 250.0, "gain": 1.5, "q": 1.0},
            {"type": "notch", "f": 2000.0, "gain": -2.0, "q": 1.5}
        ],
        "gain_db": -6.0,
        "reverb": 0.22
    }
    with open(inst_dir / "warm_piano.json", "w", encoding="utf-8") as f:
        json.dump(piano_preset, f, indent=2)

    bass_preset = {
        "name": "acoustic_bass",
        "description": "Grounded acoustic bass foundation",
        "instrument": "cello",
        "role": "bass",
        "spatial": {"azimuth": 0.0, "elevation": -6.0, "distance": 1.2, "space": "hall"},
        "eq": [
            {"type": "hp", "f": 35.0},
            {"type": "peak", "f": 90.0, "gain": 2.0, "q": 1.1},
            {"type": "lp", "f": 1200.0}
        ],
        "gain_db": -4.0,
        "reverb": 0.0
    }
    with open(inst_dir / "acoustic_bass.json", "w", encoding="utf-8") as f:
        json.dump(bass_preset, f, indent=2)

    vocal_preset = {
        "name": "vocal_hum",
        "description": "Warm organic humming formant choir in mid-backstage",
        "synthesis": "formant",
        "vowel": "m",
        "character": "a small close group humming with the mouth closed, warm and a little shy, breathing between phrases",
        "hum": True,
        "expression": "gentle",
        "ensemble": {"voices": 4, "cohesion": 0.4, "pitch_spread_cents": 8.0},
        "vibrato": {"depth_cents": 18.0, "rate_hz": 4.8},
        "articulation": {"attack_ms": 250.0, "release_ms": 400.0},
        "gain_db": -10.0,
        "reverb": 0.38,
        "spatial": {"azimuth": 20.0, "elevation": 6.0, "distance": 2.8, "space": "hall", "binaural": True}
    }
    with open(vocal_dir / "vocal_hum.json", "w", encoding="utf-8") as f:
        json.dump(vocal_preset, f, indent=2)

    if ambience:      # only when the user asked for ambience; the layers are a starting point to rewrite from the research
        env_preset = {
            "name": "forest_canopy_3d",
            "character": "ONE SENTENCE: the place, the time, and why these layers make it",
            "description": "Spatialized gentle canopy breeze and distant birds",
            "layers": [
                {"name": "distant_breeze", "primitive": "noise_bed", "kind": "bed", "color": "pink", "low_hz": 100.0,
                 "high_hz": 1100.0, "gain_db": -22.0, "spatial": {"azimuth": 0.0, "distance": 5.0}},
                {"name": "far_bird", "primitive": "fm_chirp_cluster", "kind": "spot", "event_rate": 0.25, "gain_db": -24.0,
                 "spatial": {"azimuth": -45.0, "distance": 9.0}}
            ]
        }
        with open(env_dir / "forest_canopy_3d.json", "w", encoding="utf-8") as f:
            json.dump(env_preset, f, indent=2)

    # a room and a mix preset of this project: the gate blocks until their "character" sentences are written
    shipped_hall = json.loads((SKILL / 'references' / 'data' / 'presets' / 'spaces' / 'hall.json').read_text(encoding='utf-8'))
    shipped_hall.update(name=f'{slug}_room', character='ONE SENTENCE: the place and why its tail, walls and distance law suit this piece')
    shipped_hall.pop('kind', None)
    with open(spaces_dir / f'{slug}_room.json', 'w', encoding='utf-8') as f:
        json.dump(shipped_hall, f, indent=2)
    # This project's own mix preset. It states only what the piece decides (a key left out is the shipped default of
    # references/data/mix_defaults.json, so nothing has to be restated to be enforced); `presets.py scaffold mix --full` writes every
    # section out as a starting point. The gate requires the score to name a mix preset of the project with a written `character`.
    mix_preset = {"name": f"{slug}_mix", "character": "ONE SENTENCE: what this music is (genre, mood, density) and why the mix below suits it",
                  "carve_db": -4.0, "max_boost_db": 12.0,
                  "note": "list only what differs from references/data/mix_defaults.json; mastering.highpass_hz stays the shipped 24 Hz unless a measured row asks for more"}
    with open(mix_dir / f'{slug}_mix.json', 'w', encoding='utf-8') as f:
        json.dump(mix_preset, f, indent=2)
    # This piece's declaration of what it needs from a SoundFont bank: round robin, key-off samples, legato transitions,
    # microphone sets. It is named `performance` so it deep-merges over the shipped defaults of
    # references/data/presets/performance/performance.json: write only the blocks this piece changes. An empty file (defaults
    # only) is correct for a piece that plays the shipped General MIDI bank, which holds none of these.
    perf_preset = {"name": "performance",
                    "character": "ONE SENTENCE: what this piece needs of its parts and why (a repeated line that needs "
                                 "round robin, a sustaining part that needs key-off samples, a section with two mics, "
                                 "a modelled strike that needs takes)",
                    "note": "list only what differs from references/data/presets/performance/performance.json; a feature is "
                            "inert until the engine can deliver it: a bank built with soundbank_build.py, or a model that has takes"}
    with open(perf_dir / 'performance.json', 'w', encoding='utf-8') as f:
        json.dump(perf_preset, f, indent=2)

    # 3. Generate declarative scores/main_score.json
    score_content = {
        "title": title,
        "bpm": 84.0,
        "ts": [4, 4],
        "key": "D",
        "mode": "dorian",
        "space": f"{slug}_room",
        "mix_preset": f"{slug}_mix",
        # how the piece is miked (scripts/mics_gate.py): pick a mic_rigs preset and say why, or "mics": false with a
        # "mics_reason". CHOOSE stops the preflight until the choice is made (references/spatial/mic-rigs.md)
        "mics": {"rig": "CHOOSE", "why": ""},
        # each placed track says whether it is 3D on headphones (scripts/spatial_choice_gate.py): "binaural" true or
        # false with a one-line "binaural_why". CHOOSE stops the preflight until every part has chosen
        "piece_type": slug,          # the project's own gate profile (presets/gate/<slug>.json): a project is judged by it, never by a shipped one
        "dynamics": [[0.0, 0.4], [8.0, 0.5], [16.0, 0.7], [24.0, 0.9], [28.0, 0.75], [32.0, 0.4]],
        "ritard": 0.35,
        "ritard_beats": 6,
        "master": {"lufs": -16.0, "true_peak": -1.5, "tone": "warm"},
        "tracks": [
            {
                "name": "flute_melody",
                "instrument": "lead_flute",
                "role": "melody",
                "binaural": "CHOOSE", "binaural_why": "",
                "notes": [
                    {"t": 0.0, "d": 1.5, "p": 69, "v": 78},
                    {"t": 1.5, "d": 0.5, "p": 71, "v": 74},
                    {"t": 2.0, "d": 2.0, "p": 74, "v": 82},
                    {"t": 4.0, "d": 1.5, "p": 72, "v": 76},
                    {"t": 5.5, "d": 0.5, "p": 71, "v": 72},
                    {"t": 6.0, "d": 2.0, "p": 69, "v": 80}
                ]
            },
            {
                "name": "piano_chords",
                "instrument": "warm_piano",
                "role": "chord",
                "binaural": "CHOOSE", "binaural_why": "",
                "notes": [
                    {"t": 0.0, "d": 3.8, "p": 50, "v": 62},
                    {"t": 0.5, "d": 3.2, "p": 57, "v": 58},
                    {"t": 1.0, "d": 2.8, "p": 62, "v": 60},
                    {"t": 4.0, "d": 3.8, "p": 53, "v": 64},
                    {"t": 4.5, "d": 3.2, "p": 57, "v": 60},
                    {"t": 5.0, "d": 2.8, "p": 65, "v": 62}
                ]
            },
            {
                "name": "bass_foundation",
                "instrument": "acoustic_bass",
                "role": "bass",
                "binaural": "CHOOSE", "binaural_why": "",
                "notes": [
                    {"t": 0.0, "d": 3.9, "p": 26, "v": 72},
                    {"t": 4.0, "d": 3.9, "p": 29, "v": 74}
                ]
            },
            {
                "name": "vocal_pad",
                "instrument": "vocal_hum",
                "role": "pad",
                "binaural": "CHOOSE", "binaural_why": "",
                "gain_db": -7.0,          # a bed sits under the lead; unshaped it read +9 dB against the flute
                "notes": [
                    {"t": 0.0, "d": 7.8, "p": 50, "v": 65},
                    {"t": 0.0, "d": 7.8, "p": 57, "v": 60}
                ]
            }
        ]
    }
    if ambience:
        score_content["tracks"].append({"name": "forest_texture", "instrument": "env:forest_canopy_3d", "role": "environment", "notes": []})
    with open(scores_dir / "main_score.json", "w", encoding="utf-8") as f:
        json.dump(score_content, f, indent=2)

    # 4. Generate scripts/compose_main.py (Custom composing script that authors notes, saves score, & triggers pipeline)
    compose_script_content = f'''#!/usr/bin/env python3
"""compose_main.py - Custom composition script for '{title}'.

Project Architecture:
  1. Direction : direction/direction_sheet.json
  2. Presets   : presets/instruments/, presets/vocals/, presets/spaces/, presets/mix/, presets/sfx/, presets/video/ (+ environments/ if ambience was asked)
  3. Score     : scores/main_score.json
  4. Execution : pipeline.py scores/main_score.json
"""
import os
import sys
import json
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(HERE)
SKILL_SCRIPTS = os.environ.get("MUSIC_SKILL_SCRIPTS") or "{skill_scripts_str}"

if SKILL_SCRIPTS not in sys.path:
    sys.path.insert(0, SKILL_SCRIPTS)

from theory import Key, parse_progression, voice_lead, bass_note, TEXTURES, NOTE_PC  # noqa: E402
import pipeline                                                                         # noqa: E402

SCORE_JSON = os.path.join(PROJECT_DIR, 'scores', 'main_score.json')
OUT_WAV = os.path.join(PROJECT_DIR, 'out', 'master.wav')
OUT_MIDI = os.path.join(PROJECT_DIR, 'out', 'song.mid')
REPORT_JSON = os.path.join(PROJECT_DIR, 'reports', 'ci_report.json')

BPM = 84.0
bb = 4
KEY = Key('D', 'dorian')
SEED = 42

rng = np.random.default_rng(SEED)
chords = parse_progression(KEY, 'i-IV-i-VII   i-IV-VII-i')
total_beats = len(chords) * bb

def line(*items, vel=0.65):
    out = []
    for t, d, p in items:
        if isinstance(p, str):
            p = 12 * (int(p[-1]) + 1) + NOTE_PC[p[:-1]]
        out.append(dict(t=float(t), d=float(d), p=int(p), v=int(vel * 127)))
    return out

# 1. Melodic Theme (references presets/instruments/lead_flute.json)
theme = line((0, 1.5, 'A4'), (1.5, .5, 'B4'), (2, 2, 'D5'),
             (4, 1.5, 'C5'), (5.5, .5, 'B4'), (6, 2, 'A4'),
             (8, 1.5, 'A4'), (9.5, .5, 'B4'), (10, 1, 'D5'), (11, 1, 'E5'),
             (12, 3.5, 'D5'), vel=0.68)

# 2. Harmonic Voicings (references presets/instruments/warm_piano.json)
piano_notes, bass_notes, pad_notes = [], [], []
prev, pprev, pbass = None, None, None
for bar, ch in enumerate(chords):
    t0 = bar * bb
    prev = voice_lead(ch, prev, 48, 69)
    for p in prev:
        pad_notes.append(dict(t=t0, d=bb * 0.98, p=int(p), v=60))
    pprev = voice_lead(ch, pprev, 55, 76)
    for n in TEXTURES['arp8' if bar >= 4 else 'sparse'](pprev, bb, vel=0.52, rng=rng):
        piano_notes.append(dict(t=float(n['t'] + t0), d=float(n['d']), p=int(n['p']), v=int(n['v'] * 127)))
    pbass = bass_note(ch, pbass, 26, 42)
    bass_notes.append(dict(t=t0, d=bb * 0.95, p=int(pbass), v=72))

score_data = {{
    "title": "{title}",
    "bpm": BPM,
    "ts": [bb, 4],
    "key": "D",
    "mode": "dorian",
    "space": "{slug}_room",
    "mix_preset": "{slug}_mix",
    "dynamics": [[0.0, 0.45], [8.0, 0.60], [16.0, 0.85], [24.0, 0.95], [28.0, 0.70], [total_beats, 0.40]],
    "master": {{"lufs": -16.0, "true_peak": -1.5, "tone": "warm"}},
    "tracks": [
        {{"name": "flute_lead", "instrument": "lead_flute", "role": "melody", "binaural": "CHOOSE", "binaural_why": "", "notes": theme}},
        {{"name": "piano_arps", "instrument": "warm_piano", "role": "chord", "binaural": "CHOOSE", "binaural_why": "", "notes": piano_notes}},
        {{"name": "acoustic_bass", "instrument": "acoustic_bass", "role": "bass", "binaural": "CHOOSE", "binaural_why": "", "notes": bass_notes}},
        {{"name": "vocal_pad", "instrument": "vocal_hum", "role": "pad", "binaural": "CHOOSE", "binaural_why": "", "notes": pad_notes}}
    ]
}}
if {ambience!r}:      # ambience only when the user asked for it
    score_data["tracks"].append({{"name": "forest_env", "instrument": "env:forest_canopy_3d", "role": "environment", "binaural": "CHOOSE", "binaural_why": "", "notes": []}})

with open(SCORE_JSON, 'w', encoding='utf-8') as f:
    json.dump(score_data, f, indent=2)

print(f"[OK] Wrote declarative score to: {{SCORE_JSON}}")

if __name__ == '__main__':
    pipe = pipeline.MusicPipeline(verbose=True)
    pipe.execute(SCORE_JSON, out_wav=OUT_WAV, out_midi=OUT_MIDI, json_report=REPORT_JSON)
'''
    (scripts_dir / 'compose_main.py').write_text(compose_script_content, encoding='utf-8')

    # 2. Generate scripts/analyze_music21.py from template
    tmpl_src = SKILL / 'templates' / 'analyze_music21_template.py'
    if tmpl_src.exists():
        shutil.copy(tmpl_src, scripts_dir / 'analyze_music21.py')
    
    # 3. Research stub: honest placeholder; the pipeline blocks until research_kb.py + web sources replace it
    research_content = f"""# Research: {title}

TODO. Not researched yet. Run:

    python scripts/research_kb.py {proj_dir.as_posix()} --topic "<topic>" --tags <culture,genre,...>

then add web sources under "Web research" in the generated reports/research_<topic>.md.
The pipeline will not render until a note cites the knowledge base and lists at least one web URL.
"""
    (reports_dir / 'research_brief.md').write_text(research_content, encoding='utf-8')

    # 4. Generate STATUS.md
    status_content = f'''# Project Status: {title}

## Flow (SKILL.md): tick each step, note decisions below
- [x] 1. Project scaffolded (direction/ presets/ scores/ midi/ stems/ reports/ scripts/ out/)
- [ ] 1b. Plan approved by the person (direction/plan.json, references/workflow/intake.md): their words, or their words
      asking to skip it (`plan_gate.py approve | skip`); then the piano sketch and their verdict (`sketch.py`, step 4.9a)
- [ ] 2. Research: `research_kb.py` note citing the knowledge base + web sources (reports/research_<topic>.md);
      for every ambience or effect the score uses: `--sounds a,b` and fill each "Real-world references" section (2 sources, licence)
- [ ] 3. Direction sheet filled (direction/direction_sheet.json)
- [ ] 4. Presets for every non-built-in instrument / vocal (presets/instruments, presets/vocals), each ambience (presets/environments)
      and tuned one-hit effect (presets/sfx), each listing its "sources"
- [ ] 5. Score written (scores/*.json) referencing presets by exact name
- [ ] 6. `pipeline.py scores/<title>_score.json --project .` renders out/<project>.wav, midi/, stems/, reports/ci_report.json
- [ ] 7. Revise one lever at a time until 0 FAIL (max 5 attempts, then report)
- [ ] 8. listen.py on out/<project>.wav; deliver

## Rules
1. Never monolithic: sound and space in presets/, notes in scores/, intent in direction/.
2. Sample presets here (lead_flute, warm_piano, ...) are examples: rename or replace them.
3. The mixer applies azimuth (pan), distance (air filter, level, reverb send), width and one shared room.
4. The mix preset owns the strategies: gain_staging (legacy|adaptive), dynamics.engine (pedalboard|dsp),
   spectral profiles, space, sidechain.mode (legacy|explicit|off) and the mastering profile.
   `python scripts/presets.py show mix default` prints every key with its shipped value.
   `spatial.elevation` and `spatial.space` are stored but not applied.

## fx_plan (mandatory, CHECKLIST.md 4.9g)
TODO: one line per stem x section - the treatment (project chain in presets/fx/, start_s/end_s from the sheet's sections/hits)
or `dry` with a `why`. A shipped chain is a starting point to copy, rename, retime and restate, never to place verbatim.
- TODO: <stem> / <section>: <project_chain> @ <start_s>-<end_s>s; why: <the section's job>
- TODO: <stem> / <section>: dry; why: <recorded_wet room already on the sample / one corrective law already covers it / ...>

## Decisions / feedback
'''
    (proj_dir / 'STATUS.md').write_text(status_content, encoding='utf-8')

    # 5. Generate project requirements.txt from template
    req_tmpl = SKILL / 'templates' / 'requirements_template.txt'
    if req_tmpl.exists():
        shutil.copy(req_tmpl, proj_dir / 'requirements.txt')
    elif (SKILL / 'requirements.txt').exists():
        shutil.copy(SKILL / 'requirements.txt', proj_dir / 'requirements.txt')

    print(f"\nSuccessfully scaffolded music project at: {proj_dir}")
    print("  Structure created:")
    print("    requirements.txt       (Project dependencies for uv pip install)")
    print("    direction/             (Direction sheets & 3D spatial staging)")
    print("      direction_sheet.json")
    print("      plan.json            (the plan the person approves before any note: plan_gate.py)")
    print("      plan_sheet.md        (the same plan as a page to show them; no render until they approve it)")
    print("    presets/               (Modular sound design & spatial definitions)")
    print("      instruments/         (lead_flute.json, warm_piano.json, acoustic_bass.json)")
    print("      vocals/              (vocal_hum.json)")
    print("      spaces/              (<title>_room.json: write its character sentence)")
    print("      mix/                 (<title>_mix.json: character sentence + the strategies: gain staging, dynamics,")
    print("                            spectral profiles, space, sidechain, mastering profile; role_chains written out)")
    print("      sfx/                 (one-hit effects; empty: the shipped defaults work until you tune one)")
    print("      fx/                  (MANDATORY: project-authored fx chains named by the STATUS.md fx_plan; shipped chains are starting points only, never verbatim)")
    print("      gate/                (this piece's gate profile: gate_profiles.py new <name> --project <dir>)")
    print("      gate/chem/emotion_arc.json   (MANDATORY: the emotions each section carries, from the brief and the research; CHECKLIST.md 4.10)")
    if ambience:
        print("      environments/        (forest_canopy_3d.json)")
    print("    reference/             (measured real-sound metrics: reference/<slug>.json; empty until the research measures one)")
    print("    scores/                (Declarative score JSONs referencing presets)")
    print("      main_score.json")
    print("    scripts/               (Custom composition & dynamic music21 analysis)")
    print("      compose_main.py")
    print("      analyze_music21.py")
    print("    reports/               (Research preflight & CI/CD quality reports)")
    print("      research_brief.md")
    print("      ci_report.json")
    print("    project.mgproj.json    (the project manifest: format, id, delivery metadata, output licence; references/schemas/)")
    print("    out/                   (Master WAV and exported MIDI)")
    print("      <project>.wav        (the certified stereo master: a copy of the newest version, named after the folder)")
    print("      <project>_vNN.wav    (every certified version; earlier ones are never overwritten; other formats are <project>_<format>.wav)")
    print("      versions.json        (each version with the gate failures it cleared)")
    print("    STATUS.md              (Project tracking and decisions)")
    print("\nNext: 2) research_kb.py  3) fill direction/  4) presets  5) score  6) pipeline.py (blocked until 2-4 are done):")
    print(f"  {venv_python(SKILL / '.venv')} {skill_scripts_str}/pipeline.py {scores_dir / 'main_score.json'} --project {proj_dir}")


FILM_CUES = ('M01_open',)


def scaffold_film_project(proj_path, title='Untitled Film', fps=25.0, cues=None, ambience=False):
    """A film project: the reel, the spotting, and one folder per cue.

    A film's unit of work is a cue, not a piece. Each cue folder is a complete music project
    (direction/, presets/, scores/, reports/, out/), so every rule in AGENTS.md applies to it
    unchanged, and the reel only assembles what was certified.
    """
    film_dir = Path(proj_path).resolve()
    cue_ids = list(cues or FILM_CUES)
    for d in ('spotting', 'analysis', 'deliver', 'cues'):
        (film_dir / d).mkdir(parents=True, exist_ok=True)
    # the film's own manifest first, so each cue records the film's id
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import project_manifest
    film_doc = project_manifest.blank(title, kind='film')
    film_doc['metadata']['derive_from_score'] = {'title': False, 'genre': False, 'comment': False, 'year': True}
    if not project_manifest.has_manifest(film_dir):
        project_manifest.write(film_dir, film_doc, stamp=False)
    for cid in cue_ids:
        scaffold_project(film_dir / 'cues' / cid, title=f'{title} {cid}', ambience=ambience)

    film = {
        'title': title,
        'fps': float(fps),
        'timecode_start': '00:00:00:00',
        'duration_s': None,
        'video': None,
        'reels': [1],
        'delivery': {'sample_rate': 48000, 'fade_in_s': 0.02, 'fade_out_s': 0.05, 'cue_gain_db': 0.0},
        'notes': 'video is the picture path; duration_s is the reel length once the cut is locked',
    }
    (film_dir / 'film.json').write_text(json.dumps(film, indent=2) + '\n', encoding='utf-8')

    cutlist = {
        'source': None,
        'fps': float(fps),
        'cuts': [],
        'shots': [],
        'scenes': [],
        'notes': 'fill from analysis/reel_<id>_context.json once the probe has run; a cut is a candidate, not an edit list',
    }
    (film_dir / 'spotting' / 'cutlist.json').write_text(json.dumps(cutlist, indent=2) + '\n', encoding='utf-8')

    cuesheet = {
        'cues': [dict(id=cid, title='TODO: what this cue is for', reel=1,
                      in_s=0.0, out_s=None, duration_s=None,
                      master=f'cues/{cid}/out/master.wav',
                      purpose='TODO: the job the music does here',
                      music='TODO: sustained / sparse / none', silence=False) for cid in cue_ids],
        'notes': 'in_s/out_s are reel time; duration_s is the cue\'s own length. A silent cue keeps its gap.',
    }
    (film_dir / 'spotting' / 'cuesheet.json').write_text(json.dumps(cuesheet, indent=2) + '\n', encoding='utf-8')

    (film_dir / 'spotting' / 'notes.md').write_text(
        '# Spotting notes\n\n'
        'The human words from the spotting pass: where the music breathes, where it must not play, '
        'which moments the director called out. Write here, then fill the sheets.\n',
        encoding='utf-8')

    (film_dir / 'STATUS.md').write_text(
        f'# {title} - film status\n\n'
        '## Per cue\n' + ''.join(f'- [ ] {cid}: research, direction, presets, score, render, video gate\n' for cid in cue_ids) +
        '\n## Reel\n- [ ] cuesheet filled in reel time\n- [ ] every cue certified\n- [ ] reel assembled (deliver/reel.py)\n- [ ] muxed and compared\n',
        encoding='utf-8')

    print(f'\nFilm project: {film_dir}')
    print('  project.mgproj.json    the film manifest (each cue has its own, naming the film)')
    print('  film.json              reel facts (fps, video, duration, delivery)')
    print('  spotting/              cutlist.json, cuesheet.json, notes.md')
    print('  analysis/              reel_<id>_probe.json, reel_<id>_context.json')
    print('  cues/<id>/             one complete music project per cue')
    print('  deliver/               reel_<id>_program.wav, reel_<id>_report.json, muxed file')
    print('\nNext: probe the picture, fill spotting/cuesheet.json, then score cue by cue.')
    return film_dir


def main():
    ap = argparse.ArgumentParser(description='Set up the music-generator skill or scaffold a music project.')
    ap.add_argument('--ambience', action='store_true', help='with --new-project: also scaffold an environment preset and track (only when the user asked for ambience)')
    ap.add_argument('--new-project', metavar='DIR', help='scaffold a project: direction/ presets/ scores/ midi/ stems/ reports/ scripts/ out/ STATUS.md')
    ap.add_argument('--new-film', metavar='DIR', help='scaffold a film: film.json, spotting/, analysis/, cues/<id>/ (one music project each), deliver/')
    ap.add_argument('--fps', type=float, default=25.0, help='with --new-film: the picture rate (default 25)')
    ap.add_argument('--cues', default=None, help='with --new-film: comma-separated cue ids (default M01_open)')
    ap.add_argument('--genre', default=None, help='with --new-project: start the piece\'s own gate profile from a shipped genre profile (python scripts/gate_profiles.py list), e.g. orchestral, rock_band, hiphop, jazz_ensemble, world_percussion, game_loop, dance, ambient, cinematic')
    ap.add_argument('--media', choices=['game', 'film'], default=None, help='with --new-project: a game score or a film scene score; seeds the sheet\'s register (the master\'s loudness) from references/data/media/ (scripts/media_profile.py)')
    ap.add_argument('--platform', choices=['console', 'mobile', 'vr', 'underscore'], default=None, help='with --media game: console (default), mobile or vr')
    ap.add_argument('--title', default='New Composition', help='title of the piece when scaffolding a new project')
    ap.add_argument('--ears', action='store_true', help='also install earshot and download its models (about 1 GB)')
    ap.add_argument('--soundfonts', nargs='?', const='all', default=None, metavar='NAMES',
                    help='download optional SoundFont banks into assets/soundfonts/ (all, or a comma-separated list: '
                         'timgm6mb, muse_general, fluid_r3_gm, sonatina_sf2; generaluser_gs is the default and is fetched by setup itself), '
                         'verify them and write assets/soundfonts/LICENSES.md; then exit. Without this flag only generaluser_gs is used')
    ap.add_argument('--venv', default=str(SKILL / '.venv'), help='where the virtual environment goes (default: .venv)')
    ap.add_argument('--earshot-home', default=str(EARSHOT_HOME), help='where earshot keeps its models')
    args = ap.parse_args()

    if args.new_project:
        scaffold_project(args.new_project, title=args.title, ambience=args.ambience, genre=args.genre, media=args.media, platform=args.platform)
        return

    if args.new_film:
        cues = [c.strip() for c in (args.cues or '').split(',') if c.strip()] or None
        scaffold_film_project(args.new_film, title=args.title, fps=args.fps, cues=cues, ambience=args.ambience)
        return

    if args.soundfonts is not None:
        # standard library only: this runs before (and without) the virtual environment
        sys.path.insert(0, str(SKILL / 'scripts'))
        import soundfont_fetch
        sys.exit(soundfont_fetch.run(args.soundfonts))

    if sys.version_info < (3, 10):
        sys.exit('Python 3.10 or newer is needed. Found ' + sys.version.split()[0])
    venv = Path(args.venv).resolve()
    uv = shutil.which('uv')
    if uv is None:
        print('uv is not installed, so this uses python -m venv and pip (slower). '
              'For faster installs: pip install uv', flush=True)

    print(f'\n[1/5] virtual environment: {venv}', flush=True)
    make_venv(venv, uv)

    print('\n[2/5] core packages (requirements.txt)', flush=True)
    install(venv, uv, '-r', SKILL / 'requirements.txt')

    print('\n[3/5] tinysoundfont (--no-deps)', flush=True)
    install(venv, uv, '--no-deps', TINYSOUNDFONT)

    if args.ears:
        print('\n[4/5] earshot: torch (CPU), then requirements-ears.txt, then the models', flush=True)
        install(venv, uv, '--index-url', TORCH_INDEX, TORCH)
        install(venv, uv, '-r', SKILL / 'requirements-ears.txt')
        home = Path(args.earshot_home).expanduser().resolve()
        home.mkdir(parents=True, exist_ok=True)
        env = dict(os.environ, EARSHOT_HOME=str(home))
        run([venv_python(venv), '-m', 'earshot', 'doctor', '--fetch'], env=env)
    else:
        print('\n[4/5] earshot: skipped (run with --ears to let listen.py hear the music)', flush=True)

    print('\n[5/5] SoundFont and render smoke test', flush=True)
    smoke_code = (
        "import sys, os; sys.path.insert(0, 'scripts'); "
        "import soundbank, render_natural as rn, numpy as np; "
        "print('SoundFont:', soundbank.ensure_soundfont()); "
        "score = dict(bpm=90, tracks=[dict(name='p', instrument='piano', role='melody', "
        "notes=[dict(t=0, d=1, p=60, v=0.7), dict(t=1, d=1, p=64, v=0.7)])]); "
        "stems, _ = rn.build_stems(score, verbose=False); "
        "peak = float(np.abs(stems['p']).max()); "
        "print('Smoke test OK' if peak > 0.001 else 'Smoke test failed: silent output'); "
        "sys.exit(0 if peak > 0.001 else 1)"
    )
    run([venv_python(venv), '-c', smoke_code], cwd=SKILL)

    # measured head data for "binaural": "hrtf" (about 150 MB once, kept in scripts/spatial_hrtf/data). Not fatal: without it the mixer uses spatial.py.
    print('\n[+] head data for binaural rendering (scripts/spatial_hrtf, FABIAN set, CC BY 4.0); '
          'a listener\'s own set goes in <project>/presets/hrtf/ and is chosen with immersive.hrtf.dataset '
          '(compare sets with: python scripts/headsets.py measure <name>)', flush=True)
    r = subprocess.run([str(venv_python(venv)), '-m', 'spatial_hrtf.data'], cwd=SKILL / 'scripts')
    if r.returncode != 0:
        print('  head data not downloaded (offline?). Run later:  python -m spatial_hrtf.data   (from scripts/). Until then "hrtf" falls back to spatial.py.')
    # the primary head set: SADIE II subject H11, a measured human head (about 10 MB once, kept in <skill>/libs/hrtf,
    # gitignored). Not fatal: without it a piece that names no set renders with the FABIAN set above.
    print('\n[+] primary head set for binaural rendering (SADIE II H11, University of York, Apache License 2.0)', flush=True)
    r = subprocess.run([str(venv_python(venv)), str(SKILL / 'scripts' / 'hrtf_libs.py'), 'get', 'h11'], cwd=SKILL)
    if r.returncode != 0:
        print('  SADIE II H11 not downloaded (offline?). Run later:  python scripts/hrtf_libs.py get h11. '
              'Until then binaural renders use the FABIAN set.')

    activate = (r'.venv\Scripts\activate' if os.name == 'nt' else 'source .venv/bin/activate')
    print('\nSetup finished.')
    print(f'  Activate: {activate}   (or call {venv_python(venv)} directly)')
    print('  Try:      python scripts/compose.py --list')
    if args.ears:
        print('  Listen:   python scripts/listen.py cue.wav --direction templates/direction_sheet.json')
        print(f'            (models live in {Path(args.earshot_home).expanduser()}; listen.py finds them there)')
    else:
        print('  Listen:   run again with --ears to enable listen.py')


if __name__ == '__main__':
    main()
