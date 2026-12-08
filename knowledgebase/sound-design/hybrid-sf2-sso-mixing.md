---
id: hybrid-sf2-sso-mixing
title: Mixing a recorded SSO layer with a SoundFont (and a model) layer - levels, velocity slope, bands and where each earns its place
domain: sound-design
status: partly-sourced
sources: [https://sfzinstruments.github.io/orchestra/sso, https://github.com/peastman/sso]
used_by: [scripts/hybrid_balance.py, scripts/hybrid.py, scripts/instrument_notes.py, references/workflow/orchestral-hybrid-craft.md, references/data/presets/orchestra/instrument_notes.json]
updated: 2026-12-08
---

> **Not verified in the literature.** The two sources above describe what the Sonatina Symphonic Orchestra (SSO) contains and its
> licence; they say nothing about levels. Every number in the tables below is **measured here**: single notes, rendered by this
> engine's own players (`sfizz_render` for SSO, TinySoundFont for the SoundFont, the built-in physical model), summed over the stem
> only for the `hybrid` rows, with the shipped treatment chain on each stem. They describe these samples and this SoundFont, not
> "recorded libraries" or "General MIDI" in general, and they are one pitch and two velocities per row, not a mix. Anything marked
> *starting value* is a choice of this skill.

# What a hybrid of SSO and a SoundFont is for

A `hybrid:` stem sums layers from different sources (`scripts/hybrid.py`). The two sources are good at different things, which is the
only reason to pair them:

| Source | What it gives | What it lacks | Evidence |
|---|---|---|---|
| SSO (recorded, played by `sfizz_render`) | the real bow, breath or strike: a bright, fast, uneven attack; velocity changes the timbre | the installed parts hold no choir and no piano; short samples on percussion; very quiet at low velocity | measured below; the library page lists the parts |
| SoundFont (General MIDI program) | sustain that does not run out, weight in the low band, a body under a thin recording, any program SSO has not | the recorded attack; one sample layer, so velocity mostly changes level, not colour | measured below |
| Physical model (`synth:` or a `model` layer) | a band neither has (a membrane drop, a wail), notes held as long as the part asks | not a recording; its level follows the model, not a velocity layer | measured below, `thunder_timpani` |

# Level: the sources do not play at the same loudness

Raw level of one layer alone, before its `gain_db`, mean RMS over each note across velocities 45, 85 and 115, 20 hybrids of this
project's palette that pair an SSO patch with a GM program (`scripts/hybrid_balance.py`, *measured here*):

| Quantity | Value |
|---|---|
| SoundFont layer minus SSO layer at the same MIDI velocity, median over the hybrids | +6.1 dB |
| the same, range over the hybrids | -4.0 to +19.0 dB |
| level change of the SSO layer from velocity 45 to 110, median | 15.3 dB (range 11.7 to 17.3) |
| level change of the SoundFont layer from velocity 45 to 110, median | 7.7 dB (range 6.1 to 8.6) |
| level change of a model layer from velocity 45 to 110 | 5.0 to 10.6 dB (two layers) |

Consequences, each *derived from the rows above*:

1. A recipe that writes "SSO -2 dB, SoundFont -10 dB" does not put the SoundFont 8 dB under the SSO layer: with the SoundFont median
   +6 dB hotter raw, it sits about 2 dB *above* it. The written gap is the intent; the measured gap is what plays. Measure before
   believing a gain (`python scripts/hybrid_balance.py <hybrid> --project <dir>`).
2. The SSO layer is twice as steep across velocity. At pp the SoundFont layer carries the stem; at ff the SSO layer does. That is
   usually musical (weight at pp, bite at ff) but it means a balance set at one velocity is not the balance at another. Set the gap at
   the velocity where the part spends most of its time, and check the loudest and quietest bar.
3. The measured offset is a property of the pair (patch + program + pitch), not of the source type. The range above is wide enough
   (-4 to +19 dB) that no rule of thumb survives it.

# Tone: where each layer sits in frequency

*Measured here*, one pitch, velocity 45 / 110, spectral centroid in Hz (the SSO column is the recording alone, the SF2 column the
SoundFont program alone, the hybrid column the project's mix of both at its written gains at the time):

| Case (pitch) | SSO | SoundFont | hybrid | Note |
|---|---|---|---|---|
| violins legato (A4) | 962 / 970 | 681 / 695 | 972 / 1008 | the SSO colour dominates the hybrid; the SoundFont adds low-mid body, not top |
| celli marcato (A2) | 222 / 232 | 260 / 260 | 337 / 244 | at v45 the SoundFont's low band shows through; at v110 the SSO attack leads |
| horns legato (A3) | 376 / 493 | 346 / 366 | 400 / 496 | close in tone; the join is easy |
| flutes staccato (G5) | 853 / 846 | 841 / 929 | 1357 / 1351 | the hybrid is brighter than either layer: the two attacks add at the top |
| timpani (A2) | 226 / 326 | 201 / 193 | 59 / 67 | the model layer put 97-99 % of the hybrid's energy under 150 Hz: a mix fault, not a colour |

The timpani row is the reason a balance is measured: written gains of -2 (SSO), -9 (SoundFont) and -10 (model) looked like a lead and
two supports, and the model layer was in fact about 13 dB hotter than the SSO strike. After `hybrid_balance.py`, the written gaps are the
measured ones.

# Attack: which layer owns the first 100 ms

*Measured here*, time to 90 % of the note's peak envelope:

| Case | SSO | SoundFont | hybrid |
|---|---|---|---|
| celli marcato | 125 ms | 521-549 ms | 125-138 ms |
| flutes staccato | 54-56 ms | 229-230 ms | 59-64 ms |
| timpani | 13-14 ms | 3-9 ms | 3 ms |

The recorded layer sets the hybrid's attack whenever it is the louder one at the onset (strings, flutes); a model or SoundFont strike
with a 3 ms attack wins it on timpani, which is why a `delay_ms` on the second layer (a few ms to 20 ms) separates a layered strike into
"hit, then ring" instead of one smeared transient.

# Range: a patch plays nothing outside its map

An SSO patch maps samples to a key range; outside it the engine renders silence. The Glockenspiel patch's top region is b5-c6 (MIDI 83-84
in sfizz's numbering, read in `Percussion/Glockenspiel.sfz`); a probe at MIDI 93 rendered below -90 dB, which is no note at all. The
preset's `range` (72..108 for the `ice_shimmer` recipe) is wider than the patch, so the part was only safe because the written notes stayed at 74..82.
`hybrid_balance.py` reports `plays nothing at MIDI [..]` for such a pitch. A model layer is the opposite: it raises an error outside
its measured range (`hybrid.problems`), so a transposed layer cannot silently fall off the instrument.

# Choosing the layers (a decision, not a table)

Starting points *derived from the measurements above*; the recipes in `references/data/presets/orchestra/instrument_notes.json`
follow them and `scripts/instrument_notes.py suggest "<the brief>"` lists the candidates:

1. **Pick the lead by what the listener must hear first.** If it is the bow, breath or strike, SSO leads and the SoundFont sits under it.
   If it is sustained weight, the SoundFont leads and SSO is the first 100 ms on top.
2. **Give the second layer a job you can say in one sentence** (`attack`, `body`, `tail`, `sub`, `air`). A layer with no job is a
   level you pay for twice.
3. **Set the gap, then measure it.** Write the gap you want (typically the support 6 to 14 dB under the lead), run
   `hybrid_balance.py`, apply the suggestion, and re-run: the second run should report every layer `balanced`.
4. **Check the slope.** If the two layers move more than `hybrid_balance.slope_spread_warn_db` apart across velocities, the balance holds
   at one dynamic only; narrow it with a `velocity_scale` on the steeper layer or move the part's loudest and quietest bars toward the
   velocity where it was set.
5. **A layer the other already covers is removed, not turned down.** If the SoundFont layer's centroid and band match the SSO layer's,
   it adds level and cost, not sound.

# What was not measured

- Real ears: nothing here was listened to; `listen.py` and a human are the only judges of whether a pairing is pleasant.
- Other pitches and velocities than the probes; other SoundFonts and other SFZ libraries than the ones installed here.
- Phase interaction between layers (a `delay_ms` of a few ms changes comb filtering; the rows above are of single layers).
- The literature on layering samples: the sources above are the library's own pages, not a study of layering.
