---
title: The performance model inside the humanizer
summary: The timing, motor, swing, phrase, harmony and mood models the humanizer runs, and the declared limit of the coupling.
tags: [humanize, model, timing, motor, swing, phrase, harmony, mood, coupling]
load_when:
  - tuning the humanizer beyond a preset
  - a timing or phrasing row fails and the model behind it matters
---

# The newer parts of the model (§1d)

The continuation of `references/mixing/humanization.md`, section 1d.

## 1d. The newer parts of the model

- **Two scales, one exponent.** Timing error is generated as 1/f^beta noise in the frequency domain, split at
  `short_scale_beats` (8): the short band (`timing_ms`, per player, larger in jazz/loose) and the long band
  (`drift_ms`, shared by the whole section). The old Gaussian-smoothed white noise had one correlation length
  and no scale-free regime, which is what listeners rate as less human than 1/f.
- **One motor stream per limb/finger.** The lag-1 correction now runs inside each stream: one limb on a kit
  (kick {35,36}, snare {37,38,40}, hats/ride {42,44,46,51,53,59}, ...) and one pitch on a keyboard. A simultaneous
  kick and hi-hat are two limbs; two notes of one chord are two fingers. Correlating the flat sorted list made the
  hi-hat's error depend on the kick's and note 2 of a chord on note 1, which is not motor behaviour.
- **The close is kinematics, not a parabola.** `ritard_q` (default 3) sets v(x) = [1 + (w^q - 1)x]^(1/q) with
  w = 1 - ritard: constant braking power, the curve that fits measured final ritardandi and the best-rated
  decelerations (Friberg & Sundberg 1999). `ritard_q: 2` gives constant braking force.
- **Swing has a tempo.** `swing: "auto"` derives the beat-upbeat ratio from the tempo, the figure roles swing at
  60 % of the accompaniment's depth, and no swung pair is allowed a short side under 95 ms, so fast passages
  straighten themselves instead of asking for an unplayable note.
- **The phrase is one structure.** `tempo_map_for(score)` reads the figure's real phrase spans and puts the rubato
  arches on them; `humanize_track` reads the same spans for its velocity arches and its phrase-end relax, and its
  velocity follows the local tempo factor (`phrase_tempo_vel`). A fixed 16-beat rubato over a 5-beat phrase swelled
  where the line did not.
- **The humanizer can hear the harmony.** `tempo_map_for` also carries the tonic and the sounding chord roots (the
  lowest note of each chord/pad/bass cluster). A figure note's distance from the root on the circle of fifths, and a
  root's distance from the tonic, raise velocity and length a little (KTH melodic/harmonic charge).
- **Moods are a separate axis.** `MOODS` (`tender`, `bright`, `solemn`, `urgent`) scale level, gate, accent,
  duration contrast, strum and rubato on top of any groove preset (GERM: Juslin, Friberg & Bresin 2001). Set
  `"mood"` on the score, or pass `mood=` to `humanize_track`; an unknown name raises.
- **A declared limit: the coupling is first-order and score-level.** Each part is corrected once, toward one
  anchor, from the onsets it shares with it; there is no iterative re-estimation after the correction, no
  part-to-part network (a string section correcting toward the cello while the cello follows the bass), and
  ensemble expansion's per-player jitter is not in the estimate (the curve is per written onset, and the render
  applies it to every player). Breath and hand-span constraints are still not modelled: a phrase a player cannot
  play is not shortened by the engine.
