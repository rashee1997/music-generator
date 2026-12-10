"""No existing gate threshold was loosened, and a fault row never becomes a judgement without a review.

`tests/fixtures/gate/thresholds.json` is a snapshot of every row's default parameters taken when the bigger gate work
landed. This test fails when a number moves without the fixture being regenerated in a reviewed commit, so a relaxed
threshold cannot slip in as a side effect of another change.

Regenerate deliberately (and say why in the commit message):

    .venv/Scripts/python.exe tests/test_gate_no_loosening.py --update
"""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'scripts'))

import gate_profiles as gp  # noqa: E402

SNAP = os.path.join(HERE, 'fixtures', 'gate', 'thresholds.json')

# A decoded fault, not a taste call: these must stay protected whatever else a review decides. `loudness` was
# moved to tier 2 on 2026-12-04 (a cue written more dynamic than its delivery target can be right and still miss
# the number), and it did not belong in this list even before that; the rest of it does.
MUST_STAY_PROTECTED = ('channels', 'clicks', 'clipping', 'render.finite', 'silence', 'stem.clipping',
                       'true_peak', 'video.duration_lock', 'video.gating_mode', 'video.master_compliance',
                       'vocal.integrity')


def current():
    """Every row's default parameters, and the rows that cannot be skipped."""
    return dict(
        rows={rid: {k: v[0] for k, v in (r.get('params') or {}).items()} for rid, r in gp.ROWS.items()},
        protected=sorted(rid for rid, r in gp.ROWS.items() if r.get('protected')),
        no_skip=sorted(rid for rid, r in gp.ROWS.items() if r.get('no_skip')),
    )


class NoThresholdWasLoosened(unittest.TestCase):
    def test_the_snapshot_exists(self):
        self.assertTrue(os.path.isfile(SNAP), f'missing {SNAP}: run tests/test_gate_no_loosening.py --update')

    def test_every_default_matches_the_snapshot(self):
        with open(SNAP, encoding='utf-8') as fh:
            want = json.load(fh)
        got = current()
        self.assertEqual(sorted(got['rows']), sorted(want['rows']), 'a row was added or removed')
        for rid in sorted(want['rows']):
            self.assertEqual(got['rows'][rid], want['rows'][rid], f'row {rid} changed a default')

    def test_a_protected_row_cannot_be_switched_off(self):
        with open(SNAP, encoding='utf-8') as fh:
            want = json.load(fh)
        self.assertEqual(current()['protected'], want['protected'])
        self.assertEqual(current()['no_skip'], want['no_skip'])

    def test_a_decoded_fault_is_always_protected(self):
        protected = set(current()['protected'])
        missing = [rid for rid in MUST_STAY_PROTECTED if rid not in protected]
        self.assertEqual(missing, [], f'{missing} are faults, not judgements: they must stay protected')


def update():
    os.makedirs(os.path.dirname(SNAP), exist_ok=True)
    # newline='' keeps the snapshot's line endings LF on every OS: the file is compared byte for byte in
    # review, and a regenerated copy that is CRLF on Windows reads as a 600-line change with one row in it.
    with open(SNAP, 'w', encoding='utf-8', newline='') as fh:
        json.dump(current(), fh, indent=2, sort_keys=True)
        fh.write('\n')
    print('wrote', SNAP)


if __name__ == '__main__':
    if '--update' in sys.argv:
        update()
    else:
        unittest.main()
