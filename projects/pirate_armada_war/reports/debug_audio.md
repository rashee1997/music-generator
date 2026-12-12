# Debug autopsy - pirate_armada_war

20261212T141734  ·  level FAIL  ·  plan solved
sources: score=D:\Vasima\.agents\skills\music-generator\projects\pirate_armada_war\scores\pirate_armada_war_score.json, gate_data=['attempts.json', 'emotion.json', 'feedback.json', 'level.json', 'rows.json', 'section_energy.json', 'spectrogram.json', 'stem_gate.json', 'stem_levels.json', 'stereo.json', 'waveform.json'], stems=10 processed stems from .cache/mix, master=out\_draft_pirate_armada_war.wav, verdict=2026-12-12T09:53:56Z

## In question (2)
- **clicks**: 14.0 events against 0.0 -> FAILS by 14.00 tolerance units
  - 14 clustered impulse event(s) (MAD), 10 LPC frame(s); 2171 event(s) rejected as a dense burst, 191 as a steep attack; max cluster span 1.497 ms
  - transient attributed to epic_percussion 81%, gale_hurdy 10%, abyssal_hull_drum 9%
- **dropout**: 89.99999999997499 ms against 20.0 -> FAILS by 3.50 tolerance units
  - longest hole 90 ms (limit 20-1000 ms), floor -67.7 dBFS; 1 hole(s)
  - transient attributed to gale_hurdy 100%, leviathan_horn 0%

## Forensics (signal level)
- **52.052s** coincident transients: epic_percussion 39%, gale_hurdy 25%, abyssal_hull_drum 24%; step 0.0220 vs threshold 0.0200 (+0.8 dB over, z 24.0) - decomposition fit 0.0x, treat as indicative
  - under it: gale_hurdy pitch 67 vel 92, event is +52 ms from that note's onset (written 0.5 beats)
- **54.544s** coincident transients: gale_hurdy 43%, epic_percussion 26%; step 0.0211 vs threshold 0.0200 (+0.5 dB over, z 23.0) - decomposition fit 0.0x, treat as indicative
- **59.568s** mixed: epic_percussion 42%, abyssal_hull_drum 36%; step 0.0225 vs threshold 0.0200 (+1.0 dB over, z 24.5) - decomposition fit -0.0x, treat as indicative
- **59.583s** single source: epic_percussion 73%; step 0.0254 vs threshold 0.0200 (+2.1 dB over, z 27.8) - decomposition fit -0.0x, treat as indicative
- **71.653s** single source: epic_percussion 93%; step 0.0218 vs threshold 0.0200 (+0.7 dB over, z 23.8) - decomposition fit 0.02x, treat as indicative
- **87.643s** single source: epic_percussion 98%; step 0.0323 vs threshold 0.0200 (+4.2 dB over, z 35.3) - decomposition fit 0.01x, treat as indicative
- **116.318s** single source: epic_percussion 93%; step 0.0318 vs threshold 0.0200 (+4.0 dB over, z 34.7) - decomposition fit 0.01x, treat as indicative
- **126.310s** single source: epic_percussion 95%; step 0.0323 vs threshold 0.0200 (+4.2 dB over, z 35.3) - decomposition fit -0.01x, treat as indicative

## Domains
ran: master, stems
advisory, never binding: 17 row(s) - section.energy, stem.cut, stem.dropout, stem.edge, stem.tick

## Proposed (first-order prediction)
no admissible move improves the binding rows

  clicks::-: -14.00    -14.00
  dropout::-: -3.50    -3.50
  clipping::-: +0.00    +0.00
  stem.clipping::epic_percussion: +0.00    +0.00
  stem.clicks::epic_percussion: +0.00    +0.00
  loudness::-: +0.02    +0.02

## Replay-verified candidates (each priced by running the gate's own checker on the modelled mix)
- hf.epic_percussion -9 dB: 14 -> 11 (better)
- hf.epic_percussion -12 dB: 14 -> 11 (better)
- hf.epic_percussion -9 dB, hf.gale_hurdy -3 dB: 14 -> 11 (better)
- hf.epic_percussion -9 dB, hf.abyssal_hull_drum -3 dB: 14 -> 11 (better)
- hf.epic_percussion -9 dB, hf.gale_hurdy -6 dB: 14 -> 11 (better)
- hf.epic_percussion -9 dB, hf.abyssal_hull_drum -6 dB: 14 -> 11 (better)
- hf.epic_percussion -9 dB, hf.gale_hurdy -9 dB: 14 -> 11 (better)
- hf.epic_percussion -9 dB, hf.abyssal_hull_drum -9 dB: 14 -> 11 (better)
  - a cut is a high shelf at the row's corner added to `inst_eq.<stem>` in the mix preset; the model replaces the stem's band by a scaled copy, so the real shelf is the measurement

## Conflicts (no value satisfies both)
- `hf.epic_percussion` (epic_percussion high shelf at 5500 Hz: inst_eq["hybrid:epic_percussion_ensemble"]): epic_percussion high shelf at 5500 Hz: inst_eq["hybrid:epic_percussion_ensemble"] cannot satisfy clicks at once: the moves that pass one row fail the other, and the bounds leave no value between
  - feasible move interval +63.00 .. +0.00 dB within bounds -12.00 .. +0.00
  - clicks needs +63.00 (safety now -14.00)

## Closed rows
dropout - no declared lever moves these; they need a score, preset or dataset change rather than a knob

## Measurements behind this
- 'clicks: the sham replay does NOT reproduce the gate (model 14 vs gate 8; missing at [], extra at [130.752, 130.762, 133.766]): every candidate below is UNVERIFIED and is shown for direction only'
- "clicks: model resolution 52.8 dB (90th percentile error of its steps against the master's); a candidate counts as proved only when it clears with at least that margin"
- 'decomposition: master ~ sum of gain x stem in the click band (R^2 0.00); gains gale_hurdy 0.05, sea_swell_organ -0.15'
- 'event 52.052s [coincident transients] epic_percussion 39%, gale_hurdy 25%, abyssal_hull_drum 24%; step 0.0220 vs threshold 0.0200 (+0.8 dB over); nearest onset gale_hurdy p67 v92 +52 ms  (fit unreliable)'
- 'event 54.544s [coincident transients] gale_hurdy 43%, epic_percussion 26%; step 0.0211 vs threshold 0.0200 (+0.5 dB over)  (fit unreliable)'
- 'event 59.568s [mixed] epic_percussion 42%, abyssal_hull_drum 36%; step 0.0225 vs threshold 0.0200 (+1.0 dB over)  (fit unreliable)'
- 'event 59.583s [single source] epic_percussion 73%; step 0.0254 vs threshold 0.0200 (+2.1 dB over)  (fit unreliable)'
- 'event 71.653s [single source] epic_percussion 93%; step 0.0218 vs threshold 0.0200 (+0.7 dB over)  (fit unreliable)'
- 'event 87.643s [single source] epic_percussion 98%; step 0.0323 vs threshold 0.0200 (+4.2 dB over)  (fit unreliable)'
- 'event 116.318s [single source] epic_percussion 93%; step 0.0318 vs threshold 0.0200 (+4.0 dB over)  (fit unreliable)'
- 'event 126.310s [single source] epic_percussion 95%; step 0.0323 vs threshold 0.0200 (+4.2 dB over)  (fit unreliable)'
- 'clicks: iterative replay, profile (events at 0/1/2/3 dB tighter) (14, 16, 14, 11) -> (13, 14, 14, 11) after epic_percussion -3 dB, abyssal_hull_drum -3 dB'
- 'dropout has 1 event(s) at 173.240s; the transient is gale_hurdy 100%, leviathan_horn 0%'
- 'epic_percussion: the tightest gap in the score is 208 ms at beat spacing 0.417 s (144 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'epic_percussion: the tightest gap in the score is 208 ms at beat spacing 0.417 s (144 bpm sixteenths); the note lengths and the ramp share this number, so they cannot be moved independently'
- 'risk closure: the levers that move this row belong to epic_percussion, so every row of those stems was loaded as a constraint before the plan was solved'

## Solver
- no admissible move improves the binding rows: every lever is burned, closed or already optimal
- the best candidate comes from a model that failed its sham test, so it is not adopted as a plan
