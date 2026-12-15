# Plan sheet

<!-- Written by scripts/plan_gate.py from direction/plan.json. Edit plan.json, not this file. -->

**Status:** Approved by the person.

**What the person asked for:** "re-render as v07 with updated vocals (living long-note formant wander, ragged choir onsets, distinct sections, dynEQ) and render the whole project with full immersive stereo; update project if needed and fix latest engine gate failures"

**Approved by the person** (2026-12-15T20:07:04+00:00): "continue, use the v06 score that includes instruments, stereo only, rust on"

Plan digest: `934b3ca656c2`

## The plan, in everyday words

```text
A listener stands still on an Amazon stream bank for one minute while night loosens into dawn around them, with a wordless distant choir that sounds like real people breathing in a big space.

Where it plays: Headphones or speakers, one minute inside the dawn; delivered in stereo only.
Length: about 1:00
Feeling: starts still, dark, the night loosening at the water, ends settled morning; the place continues past the cut
  0s: night layers hold while streams run underneath
  15s: songbirds enter and the dawn chorus rises as frogs thin out
  35s: full dawn: chorus and cicadas at peak over both streams
  50s: levels ease; nothing concludes, the place continues
The tune is carried by: the dawn chorus and cicadas over the running streams; the wordless voices float above, never a tune
Sounds like: an ethereal dawn place-record, with invented organic instruments (breath flute, low bowed thread, droplet plucks, woody piano) and a distant choir/hum that breathes and drifts like people, not a synth pad
Leaves out: a lead hero or tune, a narrator, synth pads or SFZ, harsh or robotic singing, a constant wind bed, any instrument-sized event
Singing: vowels
A recorded voice: none
How adventurous: balanced
When the tune comes back: a little different each time
Output licence: All rights reserved: You keep every right. Nobody may copy, share or reuse the audio without asking you.
Delivery format: stereo only; gate-certified
Dynamic swells: none added; rises come from layer cross-fades already in the ambience preset
Trailer SFX kit: none
Modular Grid: none

I guessed these (say if any is wrong):
  - Which is the v07 source: main_score.json or a v06-based score?: main_score_v06.json (the v06 score with the invented instruments and dawn hums), same piece, updated vocal presets
From "projects/amazon_dawn_ambience/scores/main_score_v06.json": take the 60s dawn structure, the env bed, the invented organic instruments (woody piano, breath flute, bow thread, pluck drops) and the dawn hum vocal track with its long phrases; not the certified v06 stereo master itself; v07 is a fresh certified render with living vocals and dynEQ
From "projects/amazon_dawn_ambience/presets/vocals/ethereal_choir.json": take the three-layer wordless choir (air_high/women/men_low) and its spatial placement; not the old frozen-filter sound; v07 adds living wander, ragged onsets, distinct tracts and dynEQ
From "projects/amazon_dawn_ambience/presets/vocals/dawn_hum_voices.json": take the closed-mouth hum model and its breath-gap phrasing; not the old static hum; v07 adds slow formant wander on the long hums
```

<!-- render-checks plan 934b3ca656c2 -->
## The last render, checked against this plan

Checked 2026-12-15T21:07:20+00:00.

- **PASS** `plan.approved`: approved by the person: "continue, use the v06 score that includes instruments, stereo only, rust on"
- **PASS** `plan.length`: 1:02 rendered against 1:00 planned (allowed +-9 s)
- **PASS** `plan.singing`: singing "vowels" as planned
- **PASS** `plan.voice`: voice "none" as planned
<!-- /render-checks -->
