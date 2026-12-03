---
section: arrangement
title: Notes and rhythm
lessons:
- id: A01
  title: a chase that is not a loop
  keywords: [ostinato, repeater, loop, odd cycle, 3+3+2, Rahman, rhythm, accents, hand-off, hole, polyrhythm]
  symptom: a 16th ostinato every bar reads as a machine
  cause: the same figure at the same accents
  fix: five odd cycles (3+3+2+3+3+2, 3+2+3+3+3+2, 3+3+3+3+2+2, 2+3+3+2+3+3, 4+3+3+3+3) that never repeat the bar before; violins a sixteenth behind the cellos; violas answer on the open steps; drums take the accents the strings did not; one or two rested sixteenths in most bars
  evidence: trailer build_piece.cycle
- id: A02
  title: anything after a rest starts late
  keywords: [rest, humanizer, jitter, silence, beat 2, entrance, quarter beat, 25 ms]
  symptom: a note meant to start at the rest's end leaks into the silence
  cause: the humanizer moves onsets by up to 25 ms
  fix: start it at least a quarter beat after the rest ends
  evidence: M02
- id: A03
  title: low notes in a General MIDI bank
  keywords: [low register, MIDI 24, F1, sample range, flutter, bass, swell, sub]
  symptom: a flutter or a thin note under about 40 Hz
  cause: the sample is outside its range and loops
  fix: nothing below MIDI 29 on a SoundFont part; the sub is the master's virtual bass and the kick/taiko
  evidence: S05
- id: A04
  title: the ending
  keywords: [ending, unresolved, curious, cliffhanger, no happy ending, subdominant, device]
  symptom: a brief asks for an unresolved end and the gate fails the outro
  cause: see M05
  fix: end near the key but off the tonic (iv over the tonic pedal), a single hit, a ring; do not add notes after the hit
  evidence: trailer bars 56-60
- id: A05
  title: the first act is sound design
  keywords: [trailer, structure, three acts, silence before the hit, opening, sound design, 120 s]
  symptom: a trailer that starts at full energy has nowhere to go
  cause: no contrast
  fix: about 24 s of alarm, radio, pulse and one low note; one declared second of nothing before the second peak; the second peak louder than the first
  evidence: web research note (Violet Recording, Scripps)
- id: A06
  title: every piece lands in 4/4
  keywords: [meter, 4/4, time signature, flat, default, odd meter, 7/8, 6/8, 5/4, groove, bar]
  symptom: a cue about a limp, a chase, a lullaby or a ritual is written in a flat 4/4 because nobody chose the bar
  cause: ts defaults to 4/4 and the sheet's meter block was left at its template text
  check: python scripts/meter.py score.json (feature.meter) and the sheet's meter.why / meter.considered
  fix: run meter.py --suggest with the brief, pick one bar and a grouping (2+2+3, 3+2, 3+3+2), write why and two rejected bars, use a meter_plan at a section turn
  avoid: a 7/8 written as a 4/4 bar with a missing beat; a 3/4 bridge added because the form wanted air
  evidence: natural-12 meter upgrade
- id: A07
  title: A development made in the scale is not yet in the chord
  keywords: [inversion, sequence, motivic, candidates, develop, harmonic_resolution_feel, tension]
  rows: [harmonic_resolution_feel]
  symptom: 'harmonic_resolution_feel FAILs on a figure whose returns were developed (inverted, sequenced): most tension notes sit a semitone from a sounding chord tone and leap away'
  cause: motivic transforms snap to the key's scale, not to the chord sounding under each note; an inversion of a chord-tone theme lands on passing tones
  check: list the developed notes against the harmony pitch classes active at each onset (pattern_audit.harmonic_resolution_feel on the score, no render needed)
  fix: 'after the development, run scripts/harmony_fit.py on the developed windows: each clashing note moves to the nearest scale pitch that does not clash, a chord tone first, in the line''s direction'
  avoid: relaxing feel.resolution; deleting the development to quiet the row
  evidence: 'antigravity_theme_after: 6 of 8 tension notes unresolved (75 %, limit 40 %) -> PASS after 9 horn notes moved'
- id: A08
  title: A recorded part must connect the way its GM design does
  keywords: [recorded, sampler, legato, spiccato, pedal, gaps, funky, sustain, patch, bow attack]
  symptom: the recorded render sounds bouncy and separate (tan ... tun) where the GM render of the same notes is connected and cinematic
  cause: short-articulation patches (spiccato) on parts the GM design plays sustained; a sustain recording restarting at its own bow attack on every note; no sustain pedal on piano and harp parts, which the GM path presses automatically; a soft take that blooms for a second
  check: 'render both modes and run scripts/helpers/sampling_parity.py: silent-while-written and onset burst per part, recorded against GM'
  fix: sustain patch plus legato for connected parts, spiccato only for written staccato, the pedal by the part's gm name (sampler_engine legato and pedal)
  avoid: 'judging a recorded part by loudness or gate rows: they were all green'
  evidence: 'antigravity_theme_after: cello pulse silent 21 % (GM 3 %), horn 20 % (GM 5 %), piano arp 17 % (GM 2 %), cello onset burst +28 dB (GM +2 dB); the sustained cello then exposed the re-strike stacking (E08)'
---
