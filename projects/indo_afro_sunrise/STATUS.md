# Project Status: Indo-Afro Sunrise

## Flow (SKILL.md): tick each step, note decisions below
- [x] 1. Project scaffolded (direction/ presets/ scores/ midi/ stems/ reports/ scripts/ out/)
- [ ] 2. Research: `research_kb.py` note citing the knowledge base + web sources (reports/research_<topic>.md);
      for every ambience or effect the score uses: `--sounds a,b` and fill each "Real-world references" section (2 sources, licence)
- [ ] 3. Direction sheet filled (direction/direction_sheet.json)
- [ ] 4. Presets for every non-built-in instrument / vocal (presets/instruments, presets/vocals), each ambience (presets/environments)
      and tuned one-hit effect (presets/sfx), each listing its "sources"
- [ ] 5. Score written (scores/*.json) referencing presets by exact name
- [ ] 6. `pipeline.py scores/<title>_score.json --project .` renders out/master.wav, midi/, stems/, reports/ci_report.json
- [ ] 7. Revise one lever at a time until 0 FAIL (max 5 attempts, then report)
- [ ] 8. listen.py on out/master.wav; deliver

## Rules
1. Never monolithic: sound and space in presets/, notes in scores/, intent in direction/.
2. Sample presets here (lead_flute, warm_piano, ...) are examples: rename or replace them.
3. The mixer applies azimuth (pan), distance (air filter, level, reverb send), width and one shared room.
4. The mix preset owns the strategies: gain_staging (legacy|adaptive), dynamics.engine (pedalboard|dsp),
   spectral profiles, space, sidechain.mode (legacy|explicit|off) and the mastering profile.
   `python scripts/presets.py show mix default` prints every key with its shipped value.
   `spatial.elevation` and `spatial.space` are stored but not applied.

## Decisions / feedback

## State at the 2026-11-25 render (attempt 1)

- Gate profile: `presets/gate/indo_afro_sunrise.json` (own profile, `extends: melodic`, no row changed), and the
  score declares `piece_type: indo_afro_sunrise`. Gate data in `presets/gate/data/`, figures in `presets/gate/figures/`.
- Stem gate: **green** — 102 rows, 0 FAIL. The kit needed its hi-hats at 16ths with a note shorter than the step
  (a longer written length puts a short GM sample's dead tail inside a sounding note and the row calls it a dropout).
- Master: **2 FAIL**
  - `clicks` — 69 high-pass-MAD events on the summed master, none of them single-sample jumps; each stem passes on
    its own, so the row is reading the stack of on-beat percussion attacks, not a cut. Changes tried and measured:
    a softer master (`dynamics.engine: dsp`, knee 6 dB, 5 ms lookahead), −15 LUFS and a crest floor of 8 dB, hats moved
    off the beat. None moved the count; the arrangement fix (spreading the percussion onsets by 10–30 ms) raised the
    kit's dropout count instead, so it was reverted.
  - `spectral.equal_loudness` — shekere 17.2 dB bright in 2.5–5 kHz. The `inst_eq` cuts written for it (−4, then −10 dB
    at 3536 Hz plus a 6 kHz low-pass) do not reach the processed stem: the value is identical before and after, so the
    instrument preset's own `eq` is not in the chain the row measures.
- Not run yet: `listen.py` (nothing auditioned), `arc_report.py`, `expression_report.py`, `chem_report.py`, and the
  CI report is not written because the run stopped at the master rows.
- Cache note: `projects/<dir>/.cache` holds the processed stems; a stale entry there hides a preset change, so clear it
  before judging an EQ edit.


## State at the 2026-11-25 benchmark run (debug-engine work)

- Gate: **certified PASS, 0 FAIL** (render 5). `clicks` went 3 -> 1 -> 2 -> 0 events.
- Cause (measured, not guessed): master `clicks` were 8-9 sigma events only 0.2-1.1 dB over a MAD threshold that moves with
  the HF floor; owners were `shekere`, the `canopy` bed (insects layer) and `tabla`, never `guitar`/`kit` as the first autopsy said.
- Changes in the mix preset (`inst_eq`, keyed by instrument name): high shelf 5.5 kHz: shekere -9, tabla -3, djembe -3, kit -3,
  `env:amazon_rainforest` -3 dB. The earlier `canopy` key was dead (stem byte-identical in three renders) and was removed.
- The final plan was a **direction inside model error** (0 dB margin, model resolution 1.7 dB); the render held it. One render is
  not a proof it will hold on another seed.
- Not checked: `listen.py`, `arc_report.py`, `expression_report.py`; the HF cuts were not auditioned. `spectral.equal_loudness`
  on `kit` is still a WARN (9.0 dB, fail at 10).

## State at the 2026-11-27 pattern-gate pass

- The score was rebuilt (`scripts/build_score.py`) against the tightened pattern audit: every part now has bar-phase
  variants, a fill or turnaround, a rest at each section seam and a level that follows its section (`gain()` from the
  plan's energy). Pattern row: **16 flags -> 0**, no part carries a flag on its own (`pattern.track_flags_max`), and
  `shape.contrast` PASSes (dawn 44 against high_sun 63: spread 18 of 12 MIDI units, density 3.3x).
- Composition fixes made for the gate, in the notes and not in the mixer: a bass turnaround on the fourth bar of each
  phrase and a legato hold that reaches the next onset (the humanizer's 0.9 gate left a 107 ms hole, `stem.dropout`);
  the tambourine flammed 12 ms after the snare (`percussion_flam`); the open hat lifted to 0.62 so no note jumps 0.4 of
  the scale inside a beat (`intent.avoid`); sitar and horns given two note lengths; each shekere hand a different set of
  played steps.
- Render (attempt 3, stereo + immersive_7_1): 136 PASS, 26 WARN, **2 FAIL - not certified**.
  - `clicks`: 15 high-pass-MAD events, 0 single-sample jumps. The mix preset's 5.5 kHz shelves (shekere -9, tabla -3,
    djembe -3, kit -3, canopy -3) were tuned for the quieter percussion of the previous score; the raised shaker and
    tambourine levels bring the row back. Not re-tuned in this pass.
  - `ambient_bed`: canopy gains 4.3 dB at 33.5 s (limit 4.0/delta) when the bed is ducked at the high_sun crash. Needs a
    slower ducker release or a sigmoid crossfade in the mix preset.
- `scripts/debug_audio.py` was started for these two rows and produced nothing inside 200 s (killed), so the leaves
  below the two rows are named from the row text and the previous diagnosis, not re-measured.
- Not checked: `listen.py` (nothing was heard), `arc_report.py`, `expression_report.py`.

## State at the 2026-11-29 re-render (render 5, no change to notes or presets)

- Render: `pipeline.py --max-attempts 1 --only stereo`, 373 s. **CERTIFIED PASS, 0 FAIL** (194 PASS, 25 WARN). Stem gate 0 FAIL on
  122 rows. Only the stereo master was rendered, so `immersive_7_1` was not re-delivered or re-measured. The earlier "2 FAIL, not
  certified" section above (attempt 3) is superseded by the certified render 4 and by this one.
- Lint before the render: no FAIL; WARNs for tanpura re-attacks over a still-sounding note, sitar and horns stepwise share
  (31 %, 39 % against 45 %), bar syncopation 0.12 (pocket 0.4), a roughness forecast at 24 s (554 Hz against 587 Hz).
- **Emotion arc (new, `arc_report.py --emotion`, trace in `presets/gate/data/emotion.json`, ear model included):**
  - Section arousal follows the plan's energy exactly: rank correlation +1.00 (dawn -1.18, grove +0.22, high_sun +1.23,
    golden_hour -0.28 in z); section loudness spreads 14.9 LU; both declared hits (34.3 s, 51.4 s) are followed by a rise of
    +1.47 and +1.73 z; no repetition (strongest self-correlation -0.01 over 15-30 s). Five flags: 4 ok, groove_lock not measured
    (the piece's focus is `melody`).
  - Valence is the weak side: the intent words (joyful, energetic) ask for +0.75, the sections measure -0.28 (dawn) to +0.24.
    The flag passes because three sections are positive, but only slightly. Audio-only valence is a weak measure; not changed.
  - Chem rows with the sheet loaded: `chem.reward_build` WARN (rank correlation -0.41 into the 34.3 s hit, want +0.40; the
    pools peak at 10.8 s, 23 s before the hit), `chem.reward_arrival` WARN (+2.9 dB at the hit, want 3; the second hit at 51.4 s
    is -2.6 dB), `chem.affiliation` WARN, `chem.motor_drive` WARN (syncopation 0.12 outside 0.4-4.8). Mood signature distance
    0.20 from joyful/energetic; the gaps are motor_drive (0.20 against 0.76) and affiliation (0.28 against 0.72).
- **Finding (pre-existing, not changed): `pipeline.py` calls `run_gate(None, ..., score=score)` with no project folder, so the gate
  runs without the direction sheet.** The log and the certified report at HEAD both contain no `direction.*`, `metadata.*`,
  `scene.*` or `emotion.arc_*` rows, and the chem rows in the pipeline run read "no hits_at" and "no mood word" (build rank
  correlation +0.47 there, -0.41 with the sheet). "0 FAIL" therefore does not include the sheet-dependent rows.
- **Fixed afterwards (renders 6 and 7, same notes and presets, both CERTIFIED PASS, 0 FAIL, 191 PASS / 25 WARN):** the pipeline now
  writes `presets/gate/data/emotion.json` itself (stage after the gate, with the sheet and the ear model) and prints `[EMOTION]`
  lines; `arc_report.py --emotion` reads it for the published master (matched by decoded samples). Verified by deleting the file
  and running the real pipeline. The gate still runs without the sheet (finding above, unchanged).
- Not checked: `listen.py` ran only its loudness, true-peak, clipping and length rows (earshot not installed, so feel, pulse,
  key and instrument checks were skipped); nothing was auditioned; the 7.1 delivery; `rca.py` (no FAIL to diagnose).

## State at the 2026-11-29 emotions preset (render 8, notes and mix unchanged)

- **New: `presets/gate/chem/emotion_arc.json`** - the emotion words each section should carry, taken from the direction sheet:
  dawn calm/hopeful, grove playful/joyful, high_sun joyful/energetic, golden_hour tender/hopeful (avoid_feel rules out nostalgic).
  The valence and arousal each section asks for are read from `references/data/presets/intent/valence_arousal.json`, not typed.
  The loader rejects unknown keys, a word that is not one emotion, a missing `why`, and a section the plan does not have.
  The pipeline's `[EMOTION]` stage and `arc_report.py --emotion` compare the measured arc with it (flag `section_emotion`).
- Render 8 (real pipeline run, `emotion.json` deleted first): CERTIFIED PASS, 0 FAIL, 191 PASS / 25 WARN. The log shows the flag.
- **Result: `section_emotion` FLAG.** Arousal follows the words: rank correlation +1.00. Valence does not in `dawn`: it asks
  calm/hopeful (+0.55) and measures -0.28. The other three sections have the right sign but a small size: they measure
  +0.19 to +0.24 against the +0.60 to +0.80 the words ask for. Audio-only valence is a weak measure (mode template minus
  adjacent-pitch-class clash), and nothing was auditioned, so no note was changed.

- **Instructions changed (2026-11-29): the emotion arc is now mandatory for every project** (AGENTS.md step 4.10 and rule 23,
  SKILL.md step 3c, `references/workflow/emotion-arc.md`, `templates/emotion_arc.json`, scaffolded by `setup_project.py`). This
  project's `emotion_arc.json` now quotes its brief ("happy upbeat indo afro ...") and cites the research note that carries the
  "happy upbeat" cues and the two knowledge-base notes; the loader refuses a file without them. Renders 9 and 10 (arc file
  moved away, then restored): both CERTIFIED PASS; the first printed `[WARN] emotion_arc.json is missing`, the second the
  `section_emotion` FLAG on dawn. A missing arc does not fail the gate: the check is advisory.
