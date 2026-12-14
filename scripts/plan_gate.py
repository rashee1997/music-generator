# SPDX-License-Identifier: AGPL-3.0-or-later
"""plan_gate.py - the plan the person agreed to before any note is written, and the gate that holds composing until they do.

A person who asks for "a sad cinematic piece" cannot read a score, a mode name or a chord chart, so they cannot tell
from the agent's own notes whether the piece will be what they meant. The plan is the one page they can check: what the
music does, in everyday words, section by section, with the choices the agent made for them marked as guesses. The agent
asks a few questions first (references/workflow/intake.md), writes the plan, shows it, and composes only after the person
approves it in their own words or says to skip planning. A short piano sketch of the tune and chords comes next (scripts/
sketch.py) and the person's verdict on it is kept here too.

    python scripts/plan_gate.py new <project> --request "the person's words"
    python scripts/plan_gate.py check <project>               # problems and the status, exit 1 on a FAIL
    python scripts/plan_gate.py show <project>                # the plan as the person reads it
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
              "experiment": "safe" | "balanced" | "bold"},
     "approved": {"by_user": true, "at": "ISO time", "words": "...", "sha256": "the plan's digest"} | null,
     "skip_plan": {"by_user": true, "at": "...", "words": "..."} | null,
     "sketch": [{"verdict": "go" | "change", "words": "...", "score": "...", "at": "..."}] }

The digest covers every field except approved, skip_plan and sketch, so a plan edited after it was approved shows as
changed and needs the person's yes again. `approve` and `skip` take the person's own words: an agent never approves its
own plan, and a quoted approval that the person did not give is a lie in the project's record.

Status, and the preflight row (preflight.plan)
    missing    WARN  no plan.json: a project made before the plan existed still renders, and is told what it skipped
    draft      FAIL  the plan is written but nobody said yes
    changed    FAIL  the plan changed after it was approved
    skipped    PASS  the person said to skip planning (their words are shown)
    approved   WARN  no sketch verdict yet; PASS once the person heard the sketch and said go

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
RECORD = ('approved', 'skip_plan', 'sketch')          # what the person did, outside the digest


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
    p = path_of(project)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as fh:
        json.dump(doc, fh, indent=2, ensure_ascii=False)
        fh.write('\n')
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
    return doc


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
                     ('Singing', 'singing'), ('How adventurous', 'experiment')):
        if plan.get(k):
            lines.append(f'{label}: {plan[k]}')
    guesses = [q for q in (doc or {}).get('questions') or [] if isinstance(q, dict) and q.get('from') == 'assumed']
    if guesses:
        lines += ['', 'I guessed these (say if any is wrong):'] + [f'  - {q.get("q")}: {q.get("answer")}' for q in guesses]
    for r in (doc or {}).get('references') or []:
        if isinstance(r, dict):
            lines.append(f'From "{r.get("track")}": take {r.get("borrow")}' + (f'; not {r.get("not_copy")}' if r.get('not_copy') else ''))
    return '\n'.join(lines)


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
        return [('WARN', name, 'no direction/plan.json: the piece was composed without a plan the person agreed to '
                 '(references/workflow/intake.md; scripts/plan_gate.py)')]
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
    for name in ('new', 'check', 'show', 'approve', 'skip', 'sketch'):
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
        doc = load(a.project)
        if a.cmd == 'show':
            print(readable(doc) if doc else f'no {REL}')
            return 0
        probs = problems(doc) if doc is not None else []
        for lvl, m in probs:
            print(f'{lvl:4}  {m}')
        print(f'status: {status(doc)}')
        return 1 if any(lvl == 'FAIL' for lvl, _ in probs) or status(doc) in ('draft', 'changed') else 0
    except (ValueError, FileNotFoundError) as exc:
        print(f'error: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
