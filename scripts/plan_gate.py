# SPDX-License-Identifier: AGPL-3.0-or-later
"""plan_gate.py - the plan the person agreed to before any note is written, and the gate that holds composing until they do.

A person who asks for "a sad cinematic piece" cannot read a score, a mode name or a chord chart, so they cannot tell
from the agent's own notes whether the piece will be what they meant. The plan is the one page they can check: what the
music does, in everyday words, section by section, with the choices the agent made for them marked as guesses. The agent
asks a few questions first (references/workflow/intake.md), writes the plan, shows it, and composes only after the person
approves it in their own words or says to skip planning. A short piano sketch of the tune and chords comes next (scripts/
sketch.py) and the person's verdict on it is kept here too.

    python scripts/plan_gate.py new <project> --request "the person's words"
    python scripts/plan_gate.py check <project>               # problems and the status (and the sheet), exit 1 on a FAIL
    python scripts/plan_gate.py show <project>                # the plan as the person reads it
    python scripts/plan_gate.py sheet <project>               # (re)write direction/plan_sheet.md
    python scripts/plan_gate.py approve <project> --words "the person's own words of approval"
    python scripts/plan_gate.py skip <project> --words "the person's own words asking to skip the plan"
    python scripts/plan_gate.py sketch <project> --verdict go|change --words "what they said" [--score <sketch score>]

<project>/direction/plan.json (templates/plan.json)
    {"plan_version": 1,
     "request": "the person's own words",
     "questions": [{"q": "...", "answer": "...", "from": "user" | "assumed"}],
     "references": [{"track": "a song they named", "borrow": "what to take from it", "not_copy": "what to leave"}],
     "taste_read": "what their saved taste (scripts/taste.py) says, or empty",
     "directions_offered": [{"name": "...", "in_plain_words": "..."}],
     "plan": {"in_one_sentence": "...", "where_it_plays": "...", "length_s": 90,
              "feel_start": "...", "feel_end": "...",
              "what_happens": [{"at": "0:00", "what": "..."}],
              "tune_carried_by": "...", "sound_like": "...", "avoid": "...",
              "singing": "none" | "vowels" | "lyrics for a real singer",
              "voice": "none" | "spoken words" | "sung lyrics" | "spoken and sung" | "recorded vocals"
                       (a recorded voice track: voiceover, podcast, advert, dialogue, a singer's take; its words go on
                       the script sheet, direction/script.json, which the person approves the same way: voice_script.py),
              "experiment": "safe" | "balanced" | "bold",
              "returns": "" | "the same each time" | "a little different each time" | "changes a lot each time"
                         (optional: when the tune comes back; scripts/variation.py reads it),
              "output_license": "all_rights_reserved" | "cc_by_4" | ... (references/data/licenses/output_licenses.json)},
     "approved": {"by_user": true, "at": "ISO time", "words": "...", "sha256": "the plan's digest"} | null,
     "skip_plan": {"by_user": true, "at": "...", "words": "..."} | null,
     "sketch": [{"verdict": "go" | "change", "words": "...", "score": "...", "at": "..."}] }

The digest covers every field except approved, skip_plan and sketch, so a plan edited after it was approved shows as
changed and needs the person's yes again. `approve` and `skip` take the person's own words: an agent never approves its
own plan, and a quoted approval that the person did not give is a lie in the project's record.

<project>/direction/plan_sheet.md
    The plan as the person reads it, written by this script every time plan.json is saved and every time the gate looks
    at it: the status in one line, their words of approval (or of skipping), the plan in everyday words, the guesses,
    the sketch verdicts and the last render's checks against the plan. It is generated: edit plan.json, never the sheet.

The gate (one path for a CLI agent and for the mixer's co-pilot, which renders through pipeline.py --project)
    pipeline.py stage 1c   `render_problems`: a project render stops before any audio while the plan is missing (the
                           gate then writes a draft plan.json and the sheet, for the agent to fill and show), a draft,
                           or changed after the yes, or when the score contradicts the plan in a way the score shows
                           (a part that sings in a piece planned with no singing)
    quality gate rows      `gate_rows`, after the render: plan.approved (tier 1, protected), plan.length (the master's
                           length against plan.length_s), plan.singing and plan.voice; the sheet records what they found
                           (a voice track's words are checked against the approved script by voice.script, voice_script.py)

Status, and the preflight row (preflight.plan)
    missing    FAIL  no plan.json: nothing is composed or rendered until there is a plan the person agreed to
    draft      FAIL  the plan is written but nobody said yes
    changed    FAIL  the plan changed after it was approved
    skipped    PASS  the person said to skip planning (their words are shown)
    approved   WARN  no sketch verdict yet; PASS once the person heard the sketch and said go

The output licence (plan.output_license)
    The terms the finished audio goes out under, asked in the plan step with every choice in plain words
    (output_license.readable_choices(); the recommendation is all_rights_reserved, said as a suggestion, never chosen for
    the person). A plan without one cannot be approved. Approving the plan copies it into the project manifest
    (project.mgproj.json output.license, with the person's words), where the exporter reads it for the tags.

The plain-words check, the enums and the question limit are data: references/data/presets/composition/composition.json,
block `plan`.
"""
import argparse
import datetime as _dt
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

ROOT = os.path.dirname(HERE)
TEMPLATE = os.path.join(ROOT, 'templates', 'plan.json')
REL = os.path.join('direction', 'plan.json')
SHEET = os.path.join('direction', 'plan_sheet.md')
RECORD = ('approved', 'skip_plan', 'sketch')          # what the person did, outside the digest
STATUS_WORDS = {
    'missing': 'No plan yet: nothing is composed or rendered until the person agrees to one',
    'draft': 'Waiting for the person\'s yes: nothing is composed or rendered until they approve it or ask to skip it',
    'changed': 'Changed after the person approved it: waiting for their yes again',
    'skipped': 'Planning skipped at the person\'s word',
    'approved': 'Approved by the person',
}
CHECKS_START, CHECKS_END = '<!-- render-checks', '<!-- /render-checks -->'


def config():
    import engine_data
    return engine_data.block('composition', 'plan')


def path_of(project):
    return os.path.join(str(project), REL)


def load(project):
    p = path_of(project)
    if not os.path.exists(p):
        return None
    with open(p, encoding='utf-8') as fh:
        return json.load(fh)


def save(project, doc):
    """Write plan.json and refresh the plan sheet beside it, so the sheet never shows an older plan."""
    p = path_of(project)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as fh:
        json.dump(doc, fh, indent=2, ensure_ascii=False)
        fh.write('\n')
    write_sheet(project, doc)
    return p


def template():
    with open(TEMPLATE, encoding='utf-8') as fh:
        return json.load(fh)


def digest(doc):
    """sha256 of the plan without the person's record, keys sorted: the same plan always gives the same digest."""
    body = {k: v for k, v in (doc or {}).items() if k not in RECORD and not k.startswith('_')}
    text = json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _now():
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def _texts(plan):
    """Every sentence the person reads in the plan, with where it is."""
    out = []
    for k in ('in_one_sentence', 'where_it_plays', 'feel_start', 'feel_end', 'tune_carried_by', 'sound_like', 'avoid'):
        if isinstance(plan.get(k), str):
            out.append((k, plan[k]))
    for i, step in enumerate(plan.get('what_happens') or []):
        if isinstance(step, dict) and isinstance(step.get('what'), str):
            out.append((f'what_happens[{i}]', step['what']))
    return out


def jargon(doc, cfg=None):
    """[(where, word)] for music-theory words in the plan that the person did not use first in their request or answers."""
    cfg = cfg or config()
    plan = (doc or {}).get('plan') or {}
    theirs = ' '.join([str((doc or {}).get('request') or '')] +
                      [str(q.get('answer') or '') for q in (doc or {}).get('questions') or [] if isinstance(q, dict) and q.get('from') == 'user']).lower()
    found = []
    for where, text in _texts(plan):
        low = f' {text.lower()} '
        for word in cfg.get('jargon', []):
            if word in low and word not in theirs:
                found.append((where, word.strip()))
    return found


def problems(doc, cfg=None):
    """[(level, message)]: FAIL what makes the plan unusable to approve, WARN what makes it hard for a person to check."""
    cfg = cfg or config()
    out = []
    if not isinstance(doc, dict):
        return [('FAIL', 'plan.json is not a JSON object')]
    if not str(doc.get('request') or '').strip():
        out.append(('FAIL', 'request: the person\'s own words are missing (keep them as they wrote them)'))
    qs = doc.get('questions')
    if not isinstance(qs, list):
        out.append(('FAIL', 'questions: a list of {q, answer, from}'))
        qs = []
    for i, q in enumerate(qs):
        if not isinstance(q, dict) or not str(q.get('q') or '').strip():
            out.append(('FAIL', f'questions[{i}]: {{q, answer, from}}'))
        elif q.get('from') not in ('user', 'assumed'):
            out.append(('FAIL', f'questions[{i}].from: "user" when the person answered, "assumed" when the agent chose'))
        elif not str(q.get('answer') or '').strip():
            out.append(('FAIL', f'questions[{i}].answer: empty (an unanswered question is marked assumed, with the guess)'))
    asked = sum(1 for q in qs if isinstance(q, dict) and q.get('from') == 'user')
    if asked > int(cfg.get('max_questions', 5)):
        out.append(('WARN', f'questions: {asked} asked; more than {cfg.get("max_questions", 5)} wears a person out, so guess the rest and mark them assumed'))
    plan = doc.get('plan')
    if not isinstance(plan, dict):
        return out + [('FAIL', 'plan: the plan block is missing')]
    if not str(plan.get('in_one_sentence') or '').strip():
        out.append(('FAIL', 'plan.in_one_sentence: what the piece is, in one everyday sentence'))
    ln = plan.get('length_s')
    if not isinstance(ln, (int, float)) or isinstance(ln, bool) or ln <= 0:
        out.append(('FAIL', 'plan.length_s: the length in seconds'))
    steps = plan.get('what_happens')
    if not isinstance(steps, list) or len(steps) < int(cfg.get('min_what_happens', 2)):
        out.append(('FAIL', f'plan.what_happens: at least {cfg.get("min_what_happens", 2)} moments, each {{at, what}}'))
    else:
        for i, s in enumerate(steps):
            if not isinstance(s, dict) or not str(s.get('at') or '').strip() or not str(s.get('what') or '').strip():
                out.append(('FAIL', f'plan.what_happens[{i}]: {{at, what}}'))
    for k in ('feel_start', 'feel_end', 'tune_carried_by'):
        if not str(plan.get(k) or '').strip():
            out.append(('FAIL', f'plan.{k}: empty'))
    if plan.get('singing') not in cfg.get('singing', []):
        out.append(('FAIL', f'plan.singing: one of {cfg.get("singing")}'))
    if plan.get('experiment') not in cfg.get('experiment', []):
        out.append(('FAIL', f'plan.experiment: one of {cfg.get("experiment")}'))
    if plan.get('returns') and plan['returns'] not in cfg.get('returns', []):
        out.append(('FAIL', f'plan.returns: one of {cfg.get("returns")} (or empty, and the experiment answer decides)'))
    if 'voice' in plan and plan.get('voice') not in cfg.get('voice', []):
        out.append(('FAIL', f'plan.voice: one of {cfg.get("voice")}'))
    if not str(plan.get('mics') or '').strip():
        out.append(('WARN', 'plan.mics: say in plain words how the piece is miked: which microphones, how many, how far from the '
                            'players and how high (the score\'s "mics" rig), or "none" and why (references/spatial/mic-rigs.md)'))
    lic = plan.get('output_license')
    try:
        import output_license
        known = output_license.ids()
    except Exception:
        known = []
    if lic not in known:
        out.append(('FAIL', 'plan.output_license: ask the person under what terms the finished audio goes out, with every '
                            f'choice in plain words (output_license.py list), and write their pick: one of {known}'))
    for where, word in jargon(doc, cfg):
        out.append(('WARN', f'plan.{where}: "{word}" is a word a person without music training cannot check; say what it sounds like'))
    for i, r in enumerate(doc.get('references') or []):
        if not isinstance(r, dict) or not str(r.get('track') or '').strip() or not str(r.get('borrow') or '').strip():
            out.append(('FAIL', f'references[{i}]: {{track, borrow, not_copy}}: name what is taken from it'))
    return out


def status(doc):
    """missing | draft | changed | skipped | approved"""
    if doc is None:
        return 'missing'
    ap, sk = doc.get('approved'), doc.get('skip_plan')
    if isinstance(sk, dict) and sk.get('by_user'):
        return 'skipped'
    if isinstance(ap, dict) and ap.get('by_user'):
        return 'approved' if ap.get('sha256') == digest(doc) else 'changed'
    return 'draft'


def last_sketch(doc):
    sk = (doc or {}).get('sketch')
    if isinstance(sk, dict):
        sk = [sk]
    return sk[-1] if isinstance(sk, list) and sk and isinstance(sk[-1], dict) else None


def _need_words(words):
    words = str(words or '').strip()
    if not words:
        raise ValueError('the person\'s own words are needed: quote what they said, never write it for them')
    return words


def approve(project, words):
    doc = load(project)
    if doc is None:
        raise FileNotFoundError(f'no {REL} in {project}')
    bad = [m for lvl, m in problems(doc) if lvl == 'FAIL']
    if bad:
        raise ValueError('the plan is incomplete, so there is nothing whole to approve: ' + '; '.join(bad))
    doc['approved'] = dict(by_user=True, at=_now(), words=_need_words(words), sha256=digest(doc))
    doc['skip_plan'] = None
    save(project, doc)
    sync_license(project, doc)
    return doc


def sync_license(project, doc=None):
    """Copy an approved plan's output licence into the project manifest, with the person's words of approval. A folder
    without a manifest (an older project not yet adopted, or a scratch folder) is left alone. Returns the licence id
    written, or None."""
    doc = doc if doc is not None else load(project)
    if status(doc) != 'approved':
        return None
    lic = ((doc or {}).get('plan') or {}).get('output_license')
    try:
        import project_manifest
    except ImportError:
        return None
    if not lic or not project_manifest.has_manifest(project):
        return None
    if project_manifest.license_of(project) == lic:
        return lic
    words = str((doc.get('approved') or {}).get('words') or '')
    project_manifest.set_license(project, lic, words, via='plan')
    return lic


def skip(project, words, request=''):
    doc = load(project)
    if doc is None:
        doc = template()
        doc['request'] = request
    doc['skip_plan'] = dict(by_user=True, at=_now(), words=_need_words(words))
    save(project, doc)
    return doc


def record_sketch(project, verdict, words, score=None):
    if verdict not in ('go', 'change'):
        raise ValueError('verdict: go or change')
    doc = load(project)
    if doc is None:
        raise FileNotFoundError(f'no {REL} in {project}')
    sk = doc.get('sketch')
    sk = [sk] if isinstance(sk, dict) else (sk if isinstance(sk, list) else [])
    sk.append(dict(verdict=verdict, words=_need_words(words), score=score, at=_now()))
    doc['sketch'] = sk
    save(project, doc)
    return doc


def new(project, request):
    if os.path.exists(path_of(project)):
        doc = load(project)
        if str((doc or {}).get('request') or '').strip():
            raise ValueError(f'{REL} exists already with a request; edit it')
    else:
        doc = template()
    doc['request'] = str(request or '')
    save(project, doc)
    return doc


def readable(doc):
    """The plan as the person reads it, in everyday words (the text the agent shows before asking for a yes)."""
    plan = (doc or {}).get('plan') or {}
    lines = [plan.get('in_one_sentence') or '(no one-sentence summary yet)', '']
    if plan.get('where_it_plays'):
        lines.append(f'Where it plays: {plan["where_it_plays"]}')
    if plan.get('length_s'):
        m, s = divmod(int(plan['length_s']), 60)
        lines.append(f'Length: about {m}:{s:02d}')
    if plan.get('feel_start') or plan.get('feel_end'):
        lines.append(f'Feeling: starts {plan.get("feel_start") or "?"}, ends {plan.get("feel_end") or "?"}')
    for step in plan.get('what_happens') or []:
        if isinstance(step, dict):
            lines.append(f'  {step.get("at")}: {step.get("what")}')
    for label, k in (('The tune is carried by', 'tune_carried_by'), ('Sounds like', 'sound_like'), ('Leaves out', 'avoid'),
                     ('Singing', 'singing'), ('A recorded voice', 'voice'), ('How adventurous', 'experiment'),
                     ('When the tune comes back', 'returns'), ('Microphones', 'mics')):
        if plan.get(k):
            lines.append(f'{label}: {plan[k]}')
    if plan.get('voice') and plan.get('voice') != 'none' and (doc or {}).get('_project'):
        import voice_script
        lines.append(f'The words: {voice_script.readable_status(doc["_project"])}')
    if plan.get('output_license'):
        try:
            import output_license
            lic = output_license.get(plan['output_license'])
        except Exception:
            lic = None
        lines.append(f'Output licence: {lic["short"]}: {lic["plain"]}' if lic else f'Output licence: {plan["output_license"]}')
    if plan.get('delivery_spec'):
        ds = str(plan['delivery_spec'])
        ds_plain = {
            '48k_24bit_bwf': '48 kHz / 24-bit BWF with timecode and un-ducked dialogue-safe music stems',
            '44k_16bit': '44.1 kHz / 16-bit stereo WAV',
        }.get(ds, ds)
        lines.append(f'Delivery format: {ds_plain}')
    if plan.get('swell_style'):
        sw = str(plan['swell_style'])
        sw_plain = {
            'phase_aligned': 'Phase-aligned dynamic swells (correlation-aware layer blending and continuous spectral bloom)',
            'standard': 'Standard velocity-layer playback',
        }.get(sw, sw)
        lines.append(f'Dynamic swells: {sw_plain}')
    if plan.get('trailer_sfx'):
        lines.append(f'Trailer SFX kit: {plan["trailer_sfx"]}')
    if plan.get('modular_grid'):
        lines.append(f'Modular Grid: {plan["modular_grid"]}')
    if plan.get('launcher_mode'):
        lines.append(f'Arrangement mode: {plan["launcher_mode"]}')
    if plan.get('note_fx'):
        lines.append(f'Note FX: {plan["note_fx"]}')
    guesses = [q for q in (doc or {}).get('questions') or [] if isinstance(q, dict) and q.get('from') == 'assumed']
    if guesses:
        lines += ['', 'I guessed these (say if any is wrong):'] + [f'  - {q.get("q")}: {q.get("answer")}' for q in guesses]
    for r in (doc or {}).get('references') or []:
        if isinstance(r, dict):
            lines.append(f'From "{r.get("track")}": take {r.get("borrow")}' + (f'; not {r.get("not_copy")}' if r.get('not_copy') else ''))
    return '\n'.join(lines)


def sheet_path(project):
    return os.path.join(str(project), SHEET)


def _old_checks(project, dig):
    """The render-checks block of the sheet on disk, kept only while it was written for this same plan (digest)."""
    try:
        with open(sheet_path(project), encoding='utf-8') as fh:
            text = fh.read()
    except OSError:
        return None
    i, j = text.find(CHECKS_START), text.find(CHECKS_END)
    if i < 0 or j < i or f'plan {dig[:12]}' not in text[i:text.find('-->', i)]:
        return None
    return text[i:j + len(CHECKS_END)]


def _checks_block(rows, dig, when=None):
    lines = [f'{CHECKS_START} plan {dig[:12]} -->', '## The last render, checked against this plan', '',
             f'Checked {when or _now()}.', '']
    for lvl, name, msg in rows:
        lines.append(f'- **{lvl}** `{name}`: {msg}')
    lines.append(CHECKS_END)
    return '\n'.join(lines)


def sheet_text(doc, checks=None):
    """The plan sheet, in markdown: what the person agreed to and where it stands, readable without plan.json."""
    st = status(doc)
    dig = digest(doc) if doc is not None else ''
    lines = ['# Plan sheet', '',
             '<!-- Written by scripts/plan_gate.py from direction/plan.json. Edit plan.json, not this file. -->', '',
             f'**Status:** {STATUS_WORDS[st]}.', '']
    if doc is None:
        return '\n'.join(lines)
    if str(doc.get('request') or '').strip():
        lines += [f'**What the person asked for:** "{doc["request"]}"', '']
    ap, sk = doc.get('approved'), doc.get('skip_plan')
    if st == 'skipped':
        lines += [f'**Skipped by the person** ({sk.get("at")}): "{sk.get("words")}"', '']
    elif isinstance(ap, dict) and ap.get('by_user'):
        tag = 'Approved by the person' if st == 'approved' else 'Approved earlier, for an older version of the plan'
        lines += [f'**{tag}** ({ap.get("at")}): "{ap.get("words")}"', '']
    lines += [f'Plan digest: `{dig[:12]}`', '', '## The plan, in everyday words', '', '```text', readable(doc), '```', '']
    bad = problems(doc)
    if bad:
        lines += ['## Still to fix before it can be approved', ''] + [f'- **{lvl}** {m}' for lvl, m in bad] + ['']
    sketches = doc.get('sketch')
    sketches = [sketches] if isinstance(sketches, dict) else (sketches if isinstance(sketches, list) else [])
    if sketches:
        lines += ['## The piano sketch', '']
        for k in sketches:
            if isinstance(k, dict):
                lines.append(f'- {k.get("at")}: **{k.get("verdict")}**, "{k.get("words")}"')
        lines.append('')
    if checks:
        lines += [checks, '']
    return '\n'.join(lines)


def write_sheet(project, doc=None, check_rows=None):
    """Write <project>/direction/plan_sheet.md. `check_rows` [(level, name, message)] from the gate replace the
    render-checks block; without them the block on disk is kept while it belongs to the same plan."""
    if doc is None:
        doc = load(project)
    dig = digest(doc) if doc is not None else ''
    checks = _checks_block(check_rows, dig) if check_rows else _old_checks(project, dig)
    p = sheet_path(project)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(sheet_text(doc, checks).rstrip('\n') + '\n')
    return p


def ensure(project, request=''):
    """The project's plan, creating a draft from templates/plan.json (and its sheet) when there is none."""
    doc = load(project)
    if doc is None:
        doc = template()
        doc['request'] = str(request or '')
        save(project, doc)
    else:
        write_sheet(project, doc)
    return doc


def _voices(score):
    """Names of the score's parts that sing (the stem gate's own reading of a vocal track). A recorded voice track
    whose voice preset is for speech (a voiceover, a podcast host) talks, it does not sing."""
    import stem_gate
    return [str(t.get('name') or t.get('instrument') or '?') for t in (score or {}).get('tracks', []) or []
            if isinstance(t, dict) and stem_gate._is_vocal(t) and t.get('notes', True) and not _speaks(t)]


def _speaks(track):
    if not str(track.get('instrument', '')).lower().startswith('voice:'):
        return False
    try:
        from voice_engine import preset as voice_preset
        return voice_preset.for_track(track).get('use') == 'speech'
    except Exception:
        return False


def _voice_tracks(score):
    return [t for t in (score or {}).get('tracks', []) or [] if isinstance(t, dict)
            and str(t.get('instrument', '')).lower().startswith('voice:') and t.get('mute') is not True and t.get('notes')]


def voice_rows(doc, score):
    """plan.voice: the score's recorded voice tracks against the plan's `voice`. "none" with a voice track is a voice
    the person did not agree to; a planned voice with no voice track is reported (the music may be rendered first)."""
    plan = (doc or {}).get('plan') or {}
    want = plan.get('voice')
    if score is None or status(doc) != 'approved' or not want:
        return []
    names = [str(t.get('name') or '?') for t in _voice_tracks(score)]
    if want == 'none' and names:
        return [('FAIL', 'plan.voice', f'the approved plan has no recorded voice, but {", ".join(names[:4])} speak or '
                 'sing: take the voice out, or show the person a plan with it')]
    if want != 'none' and not names:
        return [('WARN', 'plan.voice', f'the approved plan has a voice ("{want}") and no voice track is placed yet')]
    return [('PASS', 'plan.voice', f'voice "{want}" as planned' + (f': {", ".join(names[:4])}' if names else ''))]


def singing_rows(doc, score):
    """plan.singing: the score against the plan's `singing`. "none" with a part that sings, or "vowels" with no part
    that sings, is the piece doing something the person did not agree to. "lyrics for a real singer" is not checked:
    the render may be an instrumental guide for that singer."""
    plan = (doc or {}).get('plan') or {}
    want = plan.get('singing')
    if score is None or status(doc) != 'approved' or want not in ('none', 'vowels'):
        return []
    voices = _voices(score)
    if want == 'none' and voices:
        return [('FAIL', 'plan.singing', f'the approved plan has no singing, but {", ".join(voices[:4])} sing'
                 f'{" (and more)" if len(voices) > 4 else ""}: take the voice out, or show the person a plan with singing')]
    if want == 'vowels' and not voices:
        return [('FAIL', 'plan.singing', 'the approved plan has a voice singing vowels, but no part of the score sings: '
                 'add the voice, or show the person a plan without singing')]
    return [('PASS', 'plan.singing', f'singing "{want}" as planned')]


def length_rows(doc, duration_s, tolerance_share=0.15, min_s=8.0):
    """plan.length: the rendered master's length against plan.length_s, within max(min_s, share x planned)."""
    plan = (doc or {}).get('plan') or {}
    want = plan.get('length_s')
    if status(doc) != 'approved' or not isinstance(want, (int, float)) or isinstance(want, bool) or want <= 0:
        return []
    if duration_s is None:
        return [('WARN', 'plan.length', 'the master could not be read, so its length was not compared with the plan')]
    tol = max(float(min_s), float(tolerance_share) * float(want))
    diff = float(duration_s) - float(want)
    msg = f'{_mmss(duration_s)} rendered against {_mmss(want)} planned (allowed +-{tol:.0f} s)'
    if abs(diff) > tol:
        return [('FAIL', 'plan.length', f'{msg}: change the score to the planned length, or show the person the new '
                 'length in the plan and ask again')]
    return [('PASS', 'plan.length', msg)]


def _mmss(sec):
    m, s = divmod(int(round(float(sec))), 60)
    return f'{m}:{s:02d}'


def hold(doc):
    """Why composing and rendering wait, in one sentence for the agent (the co-pilot's refusal and the mixer's plan
    panel read this), or None when the plan lets them go on (approved, or skipped at the person's word)."""
    st = status(doc)
    if st == 'missing':
        return ('This project has no plan yet, so notes, new parts and renders are held. Ask the person a few questions '
                '(references/workflow/intake.md), propose the plan (plan action propose) and wait for their answer.')
    if st == 'draft':
        return ('The project\'s plan is waiting for the person\'s approval, so notes, new parts and renders are held. '
                'Propose the plan (plan action propose) and wait for their answer.')
    if st == 'changed':
        return ('The plan changed after the person approved it, so notes, new parts and renders are held. Show it again '
                '(plan action propose) and wait for their answer.')
    return None


def render_problems(project_dir, score=None, request=''):
    """Pipeline stage 1c: the reasons a project render must not start, [] when it may. A missing plan is created as
    a draft (with its sheet) so the agent has the page to fill and show; the person's yes is still theirs to give."""
    if not project_dir:
        return []
    try:
        st0 = status(load(project_dir))
    except ValueError as exc:
        return [f'direction/plan.json is not valid JSON ({exc}): fix it, then show the plan to the person']
    doc = ensure(project_dir, request)
    st = status(doc)
    where = f'{SHEET.replace(os.sep, "/")}'
    if st0 == 'missing':
        return [f'no plan the person agreed to: a draft was written to direction/plan.json and {where}. Ask the person a '
                'few questions (references/workflow/intake.md), fill the plan in everyday words, show it, and render '
                'after their yes (plan_gate.py approve --words "their words") or their words asking to skip it '
                '(plan_gate.py skip --words "...")']
    if st == 'draft':
        bad = [m for lvl, m in problems(doc) if lvl == 'FAIL']
        tail = f' ({len(bad)} parts still empty, first: {bad[0]})' if bad else ''
        return [f'the plan has not been approved: show {where} to the person and render after their yes, or record '
                f'their words asking to skip it (plan_gate.py approve | skip){tail}']
    if st == 'changed':
        return [f'the plan changed after the person approved it: show the new plan ({where}) and ask again']
    out = [m for lvl, _, m in singing_rows(doc, score) + voice_rows(doc, score) if lvl == 'FAIL']
    if _voice_tracks(score):
        import voice_script
        try:
            vst = voice_script.status(voice_script.load(project_dir))
        except ValueError:
            vst = 'draft'
        if vst in ('draft', 'changed'):
            out.append(f'the words of the voice are waiting for the person\'s yes: show {voice_script.SHEET} and render '
                       'after it (voice_script.py approve --words "their words")')
    return out


def gate_rows(project_dir, score=None, duration_s=None, gp=None):
    """The quality gate's plan rows for one render: plan.approved, plan.length, plan.singing, plan.voice. The sheet
    records them.
    A folder that is not a project (no direction/) reports INFO, since there is nothing to hold a plan."""
    if not project_dir:
        return [('INFO', 'plan.approved', 'no project folder, so no plan: the render is not checked against one')]
    if not os.path.isdir(os.path.join(str(project_dir), 'direction')):
        return [('INFO', 'plan.approved', 'no direction/ folder here, so no plan: the render is not checked against one')]
    try:
        doc = load(project_dir)
    except ValueError as exc:
        return [('FAIL', 'plan.approved', f'direction/plan.json is not valid JSON ({exc})')]
    st = status(doc)
    on = (lambda rid: gp.on(rid)) if gp is not None else (lambda rid: True)
    rows = []
    if st == 'missing':
        rows.append(('FAIL', 'plan.approved', 'no direction/plan.json: this master was made without a plan the person '
                     'agreed to (pipeline.py writes a draft and stops; plan_gate.py)'))
        return rows
    if st == 'draft':
        rows.append(('FAIL', 'plan.approved', 'the plan was never approved by the person: show the plan sheet and ask'))
    elif st == 'changed':
        rows.append(('FAIL', 'plan.approved', 'the plan changed after the person approved it: show it again and ask'))
    elif st == 'skipped':
        rows.append(('PASS', 'plan.approved', f'the person asked to skip planning: "{doc["skip_plan"].get("words")}"'))
    else:
        rows.append(('PASS', 'plan.approved', f'approved by the person: "{doc["approved"].get("words")}"'))
    if on('plan.length'):
        share = gp.param('plan.length', 'tolerance_share') if gp is not None else 0.15
        min_s = gp.param('plan.length', 'min_s') if gp is not None else 8.0
        rows += length_rows(doc, duration_s, share, min_s)
    if on('plan.singing'):
        rows += singing_rows(doc, score)
    if on('plan.voice'):
        rows += voice_rows(doc, score)
    try:
        write_sheet(project_dir, doc, rows)
    except OSError:
        pass
    return rows


def preflight_rows(project_dir):
    """`preflight.plan` (see the module docstring)."""
    if not project_dir:
        return []
    name = 'preflight.plan'
    try:
        doc = load(project_dir)
    except ValueError as exc:
        return [('FAIL', name, f'plan.json is not valid JSON: {exc}')]
    st = status(doc)
    if st == 'missing':
        return [('FAIL', name, 'no direction/plan.json: nothing is composed or rendered without a plan the person agreed '
                 'to (references/workflow/intake.md; plan_gate.py new | check, or pipeline.py writes a draft)')]
    if st == 'draft':
        bad = [m for lvl, m in problems(doc) if lvl == 'FAIL']
        tail = f' ({len(bad)} parts still empty: {bad[0]})' if bad else ''
        return [('FAIL', name, 'the plan has not been approved: show it to the person and compose after their yes, or '
                 'record their words asking to skip it (plan_gate.py approve | skip)' + tail)]
    if st == 'changed':
        return [('FAIL', name, 'the plan changed after it was approved: show the new plan and ask again')]
    if st == 'skipped':
        return [('PASS', name, f'the person asked to skip planning: "{doc["skip_plan"].get("words")}"')]
    rows = [('WARN', name, m) for lvl, m in problems(doc) if lvl == 'WARN']
    sk = last_sketch(doc)
    if not sk:
        rows.append(('WARN', name, 'plan approved; no sketch heard yet: render the piano sketch of the tune and chords '
                     '(scripts/sketch.py) and record the person\'s verdict before the full arrangement (CHECKLIST 4.9a)'))
    elif sk.get('verdict') == 'change':
        rows.append(('WARN', name, f'the person asked for changes after the sketch: "{sk.get("words")}"; '
                     'record their go on the new sketch'))
    else:
        rows.append(('PASS', name, f'plan approved ("{doc["approved"].get("words")}") and the sketch heard ("{sk.get("words")}")'))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name in ('new', 'check', 'show', 'sheet', 'approve', 'skip', 'sketch'):
        p = sub.add_parser(name)
        p.add_argument('project')
        if name in ('new', 'skip'):
            p.add_argument('--request', default='')
        if name in ('approve', 'skip', 'sketch'):
            p.add_argument('--words', required=True, help='the person\'s own words, quoted')
        if name == 'sketch':
            p.add_argument('--verdict', required=True, choices=('go', 'change'))
            p.add_argument('--score')
    a = ap.parse_args(argv)
    try:
        if a.cmd == 'new':
            new(a.project, a.request)
            print(f'wrote {path_of(a.project)}: fill it, show it, ask')
            return 0
        if a.cmd == 'approve':
            approve(a.project, a.words)
            print('approved')
            return 0
        if a.cmd == 'skip':
            skip(a.project, a.words, a.request)
            print('planning skipped at the person\'s word')
            return 0
        if a.cmd == 'sketch':
            record_sketch(a.project, a.verdict, a.words, a.score)
            print(f'sketch verdict: {a.verdict}')
            return 0
        if a.cmd == 'sheet':
            print(f'wrote {write_sheet(a.project)}')
            return 0
        doc = load(a.project)
        if a.cmd == 'show':
            print(readable(doc) if doc else f'no {REL}')
            return 0
        probs = problems(doc) if doc is not None else []
        for lvl, m in probs:
            print(f'{lvl:4}  {m}')
        print(f'status: {status(doc)}')
        if doc is None:
            print(f'no {REL}: write one with plan_gate.py new <project> --request "the person\'s words"')
        else:
            print(f'sheet: {write_sheet(a.project, doc)}')
        return 1 if any(lvl == 'FAIL' for lvl, _ in probs) or status(doc) in ('missing', 'draft', 'changed') else 0
    except (ValueError, FileNotFoundError) as exc:
        print(f'error: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
