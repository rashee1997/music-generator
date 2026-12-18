# Musical structure: development, counterpoint, meter, form and delivery

Status: **IMPLEMENTED** (2026-11-30). This note is the design record for the musical-structure layer added beside
the existing gate: what it does, where it lives, what it measures and what it does not claim.

## Why it exists

The engine could already write a theme, perform it and prove the render was clean. The honest critique was narrower:
a green gate and a correct arc still left a piece that repeated one cell, doubled its melody in thirds, stayed in one
meter and never handed the result to a person or a game. Those are compositional and delivery gaps, not DSP faults,
and none of them could be fixed by another threshold.

## What was added

| Module | What it does | Row (tier 3, advisory) |
|---|---|---|
| `scripts/motivic.py` | retrograde, augmentation, diminution, fragmentation, sequence, expansion/contraction, development plans and motif economy | `feature.theme` |
| `scripts/counterpoint.py` | contrary motion, parallel/direct perfects, crossings, species dissonance, imitation, invertibility, a deterministic first-species counterline | `feature.counterpoint` |
| `theory.py` (extended) | secondary dominants (`V/V`), slash basses (`I/E`), cadence classification, pivot chords | `feature.harmony` |
| `scripts/meter.py` | validated `meter_plan`, shared bar map, metric modulation, tuplets | `feature.meter` |
| `scripts/form.py` | section windows, hook returns, payoff check | `feature.form` |
| `scripts/quality/features_report.py` (`scripts/features_report.py` remains the CLI/import shim) | the structural rows in one scoreboard; called by `quality_gate._features_rows` | `feature.report` on failure |
| `scripts/notation_export.py` | MusicXML 4.0 parts and expressive MIDI (CC11, pitch bends, tempo map) | delivery |
| `scripts/adaptive_export.py` | adaptive manifest (sections, layers, curves, transitions, stingers) + validation + seam verification | delivery |
| `scripts/reference_match.py` | tonal balance, loudness/LRA/crest/width/true peak against a reference, bounded proposal | mixing |

Data and references:

- `references/data/presets/development/{transforms,plans}.json`
- `references/data/presets/counterpoint/species.json`
- `references/scoring/{thematic-development,counterpoint,harmonic-function,form-and-hook,form-edits}.md`
- `references/workflow/{meter-and-tempo,notation-and-midi,delivery-adaptive}.md`
- `references/mixing/reference-matching.md`

## How the rows are classified

Every new row is tier 3 (advisory) in `references/data/presets/gate/data/tiers.json` under `reported`. They can print
PASS, WARN or INFO and can never FAIL. The reason is in the tier contract: none of these numbers has been calibrated
on a corpus, and a form is a decision about the piece. The gate now prints them beside the other telemetry, so a
certified render carries its structural report with it.

## What was measured

- 69 new unit tests: exact transform behaviour, plan placement, economy classification (including the two-note
  ambiguity that made a motif its own retrograde), the counterpoint checks, meter validation and mapping, form flags,
  MusicXML parsing and tie splitting, MIDI bends and CC11, manifest validation and seam verification, and reference
  tonal-gap detection.
- The existing suites that touch the same code (`test_expression`, `test_gate_profiles`, `test_spiral_series`,
  `test_arrange`) still pass, and `gate_tiers check` reports every row classified exactly once.

Nothing in this layer was auditioned. The modules measure; whether the development is good is still a listener's
judgement, which is why every row is advisory.

## What it deliberately does not do

- No neural generation, no style transfer, no reference audio as a preset.
- No automatic application of a reference match: the proposal is data.
- No claim that MusicXML engraves beautifully or that a manifest imports into Wwise without a mapping step.
- No meter change in every per-bar generator: the plan is authoritative for the bar map and the exports that use it,
  and a piece that changes meter should still be checked with `arc_report.py` and `listen.py`.

## Where to go next

The natural next step is to let the development plan drive `compose.py` from the brief (a `development` key on the
score that `compose` reads), and to give the adaptive manifest a real Wwise/FMOD importer. Both are integrations of
the modules above, not new theory.
