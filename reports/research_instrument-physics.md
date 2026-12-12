# Research: instrument physics for a declarable instrument engine

Status: RESEARCH DONE, engine built and measured. Date: 2026-12-01.
Topic: what the physical parameters of real instruments are, family by family, and which of them can be declared in JSON.
Method: one deep web-research run (TinyFish, `run_id 01a23161-4784-79bc-acac-1714a4b36308`, 46,676 characters, saved
during the session and since deleted) plus a verification pass with this repo's own renderer.

Evidence labels: **[lit]** from the research run, cited to the paper named; **[measured]** measured in this session on this
repo's renderer; **[start]** a starting value with no source. Nothing here was auditioned — no `listen.py` run, no listening
test; every "sounds like" statement is a measurement of a spectrum or an envelope.

## 0. Findings that changed the design

1. **A General MIDI program is not the only option, and a model is not a sampler.** A modal bank reproduces *inharmonic*
   families (bar, membrane, plate, bell) more cheaply and more accurately than sampling does, because the mode ratios are
   the instrument and one preset line is one partial. It cannot reproduce a player, a maker's voicing or a recorded room.
2. **The mechanism decides the family, and there are six of them**: impact, stick-slip friction, pressure-controlled reed,
   lip reed, air jet and free reed [lit, §1 of `instrument-acoustics.md`]. A struck or plucked instrument is impulsively
   excited and nearly linear; bowed, blown and rubbed instruments are driven by a nonlinear *periodic* source. A model that
   uses noise where it needs a periodic source cannot work: noise fills a high-Q mode only as fast as the mode decays.
3. **Two arithmetic limits decide what is achievable** (measured, §3 below): a smooth impact pulse of duration tau gives
   out at about `1/tau`, and a resonator fills in about `T60/6.9`. A physically plausible 3 ms mallet contact barely
   excites 2 kHz, so `tau` has to be set for the spectrum the part needs and said so, not copied from a contact time.
4. **A struck bar's decay is inverse to frequency** (constant loss factor, eta ~ 0.0045 for rosewood), so one `t60` for a
   whole register is wrong: `t60_at_hz` was added to the schema so `T60 = 2.2 / (eta * f)`.
5. **A unison partial list is not enough for a real body.** A narrow series "body" stage after a bar bank kills the upper
   partials (measured: the marimba lost its 4x and 10x modes). The body had to become a second *radiator* (a parallel
   voice) for the marimba tube and the timpani kettle, not a series filter.
6. **Friction is a periodic source, not a white noise rub.** Stick-slip happens once per cycle of the rim, so a friction
   voice needs `slip_hz: "note"`; with white noise, a Q of 260 fills over about a second and the instrument "sings up"
   instead of speaking.

## 1. What each family gives a preset

| Family | Exciter | Mode law | Fixed body | Velocity to brightness | Measured movement |
|---|---|---|---|---|---|
| Bowed string | periodic, 26 harmonics, light bow noise | `string`, 16 partials | formants A0 280, 900, 3 kHz | spectral centroid up with velocity | 5-7.5 Hz vibrato, arriving after the attack |
| Reed (clarinet) | periodic **odd** harmonics | `tube_closed`, 8 | reed resonance 1.5 and 3 kHz | more high partials at forte | not measured |
| Brass | periodic, many harmonics | `string`, wide | mouthpiece 200 Hz-1.5 kHz | brassy = fast harmonic growth | 4.7 Hz, 15.4 cents, 1.5 dB AM [lit] |
| Flute | periodic + turbulent noise | `string` | jet/embouchure band | breath noise at soft | not measured |
| Struck bar | impact, tau 0.4 ms | `bar`, 1 : 3.92 : 9.24 : 16.27 | tube under the bar | harder mallet = more partials | — |
| Membrane (timpani) | impact, tau 1.5 ms | `membrane`, 1 : 1.5 : 1.98 : 2.44 : 2.9 | kettle as a second radiator | harder = brighter | — |
| Bell | impact, tau 0.6 ms | `free`, hum/prime/tierce/quint/nominal | — | — | — |
| Piano | impact + aftersound voice | `string` with B (inharmonicity) per register | soundboard formant above 1.2 kHz | harder hammer = more partials | — |
| Free reed | periodic, near-square | `string` | — | — | not measured |
| Electronic (theremin) | periodic, one harmonic | `string`, 1 partial | — | — | 13 Hz pitch spread at 40 cents [measured] |

## 2. Unconventional instruments: what is measured and what is not

Full table in `knowledgebase/sound-design/unconventional-instruments.md`. The honest summary:

- **Measured enough to declare**: Cristal Baschet (friction law, 9 modes 20-500 Hz, 0.12 s to periodicity), singing bowl
  (1 : 2.96 : 5.41 : 8.74 : 12.56, Q ~ 260, 187-428 Hz fundamentals), waterphone rods (f = 0.128/L^2, R^2 0.984), siren
  (530/636 Hz two-tone, 550 Hz single), ondes Martenot (50 dB intensity key, nonlinear diffuseur).
- **Only partly measured**: musical saw (localised mode, S-shape Q, ranges), glass harmonica ((2,0) mode, 4-8 pulses/s).
- **Not measured at all**: blaster beam (promotional material only), siren upper partial amplitudes.
- Every one of these needed a *friction* or an *impact* excitation plus one or more fixed bodies; none needed a new DSP block.

## 3. Measurements taken on this engine (the verification pass)

`instrument_synth.render_note(preset, midi, dur, vel)`, 44.1 kHz, mono sum. Attack = 10-90 % of peak RMS in 5 ms frames;
slope = spectral-tilt fit in dB/octave; centroid at velocity 40 vs 118; vibrato = peak-tracking spread over a 0.2 s window
with 4x zero padding.

| Preset | Attack | Slope dB/oct | Centroid soft/hard | Vibrato p-p | Verdict against [lit] |
|---|---|---|---|---|---|
| violin | 75 ms | -3.5 | 312 / 303 | 4.83 Hz vs 0.08 | [lit] 20-40 ms attack: slower, because the model speaks in T60/6.9 |
| clarinet | 60 ms | odd+31.3 dB over even | 394 / 405 | 0.0 | [lit] 20-60 ms, odd-only spectrum: matches |
| trumpet | 55 ms | — | 453 / 463 | 4.68 Hz | [lit] 4.7 Hz vibrato: matches |
| flute | 55 ms | — | 772 / 755 (breath louder at soft) | 0.0 | [lit] 20-60 ms: matches |
| marimba | 5 ms | -6.6 | 525 / 528 | 0.0 | [lit] 1:3.92:9.24:16.27 tuned; decay now 1/f |
| piano C4 | 15 ms | -12.2 | 304 / 387 | 0.0 | [lit] 20-60 ms: slightly fast; brightness law works |
| piano C7 | — | -17.1 | — | — | fewer partials and faster decay up there, as measured |
| timpani | 15 ms | -10.6 | 227 / 240 | 0.0 | [lit] 10-18 ms: matches |
| bell | 5 ms | — | 704 / 789 | 0.0 | — |
| cristal_baschet | — | — | 503 / 527 | — | friction voices have no clean attack: the envelope is noise-driven |
| singing_bowl | 30 ms | — | 262 / 262 | 0.0 | transient speaks, then the friction swells |
| theremin | 50 ms | -28.2 | — | 13.15 Hz vs 0.02 | pure tone; vibrato is a declared control, not a physics law |

Corrections this pass produced: marimba ratios replaced with the measured 1 : 3.92 : 9.24 : 16.27 and `t60_at_hz`;
timpani ratios replaced with the measured 1 : 1.5 : 1.98 : 2.44 : 2.9; trumpet vibrato set to 4.7 Hz / 15 cents; piano
hammer `tau` 1.5 ms; cristal and bowl re-voiced with a `touch` transient; a Nyquist check added per register (it caught a
piano aftersound voice with six partials at C8 and a violin bank of sixteen partials at E7).

## 4. Decisions taken from this research

1. **The engine is a schema, not a catalogue.** `instrument/2` declares exciters (`impact`, `burst`, `noise`, `periodic`,
   `friction`), resonator stages (`modal` with `string`/`tube_closed`/`bar`/`membrane`/`power`/`free` laws, `formant`,
   `bandpass`), events, vibrato, velocity laws and per-register patches. No Python file names an instrument; a new sound is
   a JSON file. This is why the answer to "can it make any instrument" is "any instrument whose exciters and modes you can
   name", not "these forty".
2. **Each note compiles into `sound_model` primitives** (`excitation`, `resonate`) rather than new DSP: a periodic exciter,
   formant bodies, chained resonators, LFO pitch and velocity laws came for free, and the primitives are the ones the
   ambience and SFX paths already use.
3. **Parallel voices are radiators; a `resonators` list is series filters.** Discovered by measurement (finding 5). A body
   that must keep the upper partials is a second voice, not a filter.
4. **`tau` is calibrated by measurement, not by contact time** (finding 3), and each preset says so in its `notes`.
5. **`t60_at_hz` added** so a struck body's decay follows 1/f (finding 4).
6. **`slip_hz: "note"` added** so friction tracks the written pitch (finding 6).
7. **Presets carry `sources`, and `check` refuses one without them**; the acoustic numbers live in three new knowledge-base
   files rather than in code (`instrument-acoustics.md`, `unconventional-instruments.md`, `modal-synthesis-limits.md`).
8. **Registers, not a single bank.** A bank that is clean at C4 aliases at C7: the schema now checks the top mode against
   the band edge per register and fails the preset, and three of the eleven shipped presets were fixed because of it.
9. **`modal/1` is frozen.** The two presets that shipped before this work (handpan, glass harmonica) keep their old code
   path byte for byte; `instrument/2` is a new engine string, so no existing project changes its sound.
10. **The limits are written down, not discovered later**: no player, no maker's voicing, no nonlinear coupling, no formant
    motion inside a note, no glissando inside a note, and a sample still wins when one exists.

## 5. What was not checked

- Nothing was auditioned. The tables above are spectra and envelopes, not a judgement of sound.
- The attack times for the bowed and blown models are longer than the literature's because a resonator's speak time is its
  decay time; that is a property of the method, stated rather than hidden.
- The blaster beam and the siren's upper partials have no measurements, so no preset was written for them.
- No commercial library was compared against these presets.

## Sources

See the "Sources" section of `knowledgebase/sound-design/instrument-acoustics.md` and
`knowledgebase/sound-design/unconventional-instruments.md`; the research run's reference list is reproduced there.
