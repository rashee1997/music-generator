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
  title: a velocity arch at the ceiling clicks the finale; a stopping drone makes holes
  keywords: [velocity arch, click, finale, harmonium, drone, dropout, overlap, pattern]
  rows: [clicks, stem.dropout, stem.cut, pattern]
  symptom: a +-28 % arch cleared pattern but the finale hit 127 and clicks failed 0.12 s after the crash; a held model drone re-attacked on the same pitch left 65-205 ms holes
  cause: velocity clamped at 127 and limiter work; the cleaner trims a held note re-attacked on the same pitch
  fix: arch that peaks at the written velocity (0.60-1.00); alternate drone voicings that share no pitch and overlap by 0.5 beat; keep the drone sounding under rests
  avoid: same-pitch re-attack of a held model note
  evidence: world_dawn_90
- id: A09
  title: a high-tension cue written as triads
  keywords: [tension, dissonance, cluster, minor ninth, tritone, consonant, harmony_fit, roughness, notes plan, devices, thriller]
  rows: [cochlear_roughness, preflight.notes_plan]
  symptom: the brief asks for high tension and the cue sounds like a dark hymn
  cause: 'every tool placed notes on the chord: idioms are scale degrees over a chord plan, harmony_fit moved semitone clashes onto chord tones, and the roughness row judged a cluster as a fault'
  check: 'python scripts/notes_plan.py report <project>: tense% of each tense section'
  fix: write direction/notes.json with sections (tension 0-1, devices) and the pitches of each part; use device phrases (semitone_cluster, minor_ninth_stack, polychord_tritone, octatonic_cell); build the score with notes_plan.py build. Tense sections keep their clashes in harmony_fit and are not judged by the roughness ceiling
  evidence: scripts/notes_plan.py; tests/test_notes_plan.py
- id: A10
  title: a VSCO climax sounds polite
  keywords: [VSCO, velocity layers, brass climax, horn ff, top layer, chamber orchestra, doubling, octave, weight]
  symptom: the brass climax has no blare and the strings sound small
  cause: VSCO dynamics are velocity layers; the brassy horn layer only sounds above v 95, and the library is chamber-sized
  fix: write climax velocities 100-120 on brass, ramp with cresc or vel_step, double celli with contrabass an octave down and violins with flute/piccolo above D6
  evidence: vsco2_ce.json instruments measured 2026-12-09
- id: A11
  title: 'Re-orchestrating an arranged score: build the tension into it, do not rewrite it'
  keywords: [notes plan, into, arrange, meter_plan, re-orchestrate, vsco, climax, triad]
  rows: [preflight.notes_plan, harmonic_resolution_feel]
  symptom: 'An arrange.py piece (Antigravity) held a D-minor triad at its climax: Singularity measured 14% tense, Debris 0%.'
  cause: The arrangement puts every bed on the section's chord. A plan measured alone missed the base's pedal, and its bars ignored the meter changes.
  check: python3 scripts/notes_plan.py report <project> (with "into" set) before and after; the calm sections should not move.
  fix: 'Keep the arrangement as the source of the theme and form; write only the tension parts in direction/notes.json with "into": "scores/<base>.json"; build arrange.py -> (harmony_fit as the original did) -> notes_plan.py build. Bars follow the score''s meter_plan. In the declared tense windows harmony_fit, the roughness ceiling and harmonic_resolution_feel keep the clash.'
  avoid: Rewriting a whole arranged score into notes.json, or a cluster in every section to raise a number.
  evidence: 'projects/antigravity_vsco: Singularity 14% -> 100%, Debris 0% -> 83%, Weightless and Drift 0% before and after.'
- id: A12
  title: octave and unison doublings at one distance thicken into a mass, not a depth
  keywords: [doubling, unison, octave, layering, weight, fusing, mass, section size]
  symptom: a climax is loud and wide but the parts cannot be told apart, and adding another doubled section only makes it blunter
  cause: 'weight is bought with copies: 76% of the celli+bass simultaneous slots are the octave, violins and violas share the same pitches on 54 slots, and 9-14 parts sound at once at neighbouring azimuths and identical radius, so they fuse'
  check: 'per section: count simultaneous parts, and how many pairs are unison/octave; a doubled pair whose azimuths differ by under ~15 deg and whose distance is equal cannot be heard as two players'
  fix: keep the doubling only where it must be heard as one bigger section; instead of a third copy, move the copy back in radius, thin it rhythmically, or give it a different articulation so the ear separates it by depth and envelope
  avoid: answering 'it sounds small' with one more unison layer at the same seat
  evidence: jaguar_vsco 2026-12-11
- id: A13
  title: high tension is an arc, not a level
  keywords: [tension, chase, thriller, arc, pulse, dissonance, suck-back, cut]
  rows: [tension, dynamics]
  symptom: a chase holds a steady comfortable groove, resolves cleanly, and plateaus - dramatic, not high-tension
  cause: steady quarters/eighths, resolving harmony, flat dynamics, no suck-back, no escalation, fade instead of a cut
  check: per-section density and dynamics - tenseness must subdivide, clash, and step 70% to 100% with a gap before the lift
  fix: 16th pulse with semitone rubs, off-beat drums, D pedal under Eb/tritone clusters, icy tremolo, creep low-pass, suck-back to a tick, braam/riser escalation, climax stinger then hard silence, saturation with intensity
  avoid: rock beat, clean resolutions, fading the climax
  evidence: jaguar_vsco 2026-12-11
- id: A14
  title: a section change on the barline is a seam; glue it with a carry-over gesture
  keywords: [structure, transition, boundary, barline, roll, crash, tail, riser, seam]
  rows: [preflight.composer_brief, dynamics, witek_groove_curve]
  symptom: 'every section arrives cleanly on the beat and the cue still feels like blocks stacked end to end: the drums cut and the next section just starts'
  cause: the form was written section by section, so each boundary is a stop-start. A written score has no room tail and no player pickup across the cut, which is what makes a take sound continuous
  check: per boundary, name the one gesture that spans it (roll, crash, riser, held pedal). A boundary with none is the one heard as a splice
  fix: 'write one carrying gesture in the section that ends: a 2-bar timpani roll into the new groove, a crash plus sub-boom with a long body where the drums stop, a snare swell plus rising string run into a climax. Use an existing part of the right family'
  avoid: a transition preset or fx sweep in the mix to hide a cut the score did not write
  evidence: 'pirate_armada_war 2026-12-12 (bars 7-9, 72, 91-93): the 1:29 cut carries a crash and a cannon sub-boom across the barline'
- id: A15
  title: the last act must outgrow the middle by a new ceiling, not by more of the same
  keywords: [climax, escalation, act 3, ceiling, register, lift, tiers, brass, woodwind]
  rows: [melodic_contour_feel, dynamic_range, preflight.composer_brief]
  symptom: the climax feels as big as the section 40 seconds earlier, so a 3-minute cue plateaus and the last minute is loud without being higher
  cause: escalation bought with density and velocity in the same register, harmony and doubling. The high line already has the melody, so another copy adds mass, not altitude
  check: 'compare the two climaxes on register, harmony and timbre, not level: does act 3 add a part above the top, a modulation, or a new family?'
  fix: 'give act 3 a ceiling: fast ascending flute runs above the strings, 4-6 horns in unison an octave down for chest weight, syncopated trombone punches, and a whole-tone lift at the last phrase. A minor-third lift already in the score is not the last one'
  avoid: a second copy of the same high line, or raising the master to answer the energy ask
  evidence: 'pirate_armada_war 2026-12-12: bar 109 was already Fm (+3); a lift at 117, horn unison at 41/93 and a flute ceiling at 108 passed melodic_contour_feel and cut copy rates 10-20%'
- id: A16
  title: a rhythm section on the grid sounds programmed; players vary the last bar
  keywords: [grid, stiff, velocity, flam, ruff, pickup, accent, variation, groove]
  rows: [witek_groove_curve, dynamics, humanize]
  symptom: 'the snare is perfectly steady once it locks in, velocity moves in even steps and every 4th bar is the same bar: correct and audibly a loop'
  cause: 'the phrase is one cell repeated with a velocity offset per repeat (vel_step), which is a ramp, not playing: no pickup, no accent that moves, no shape inside the phrase'
  check: 'per percussion part: a gesture at the end of every 4th bar, accents that move between bars, and a melody that pushes into its peak and eases the held note'
  fix: a flam or two-note ruff in the last eighth of every fourth bar, crash/tom accents moving every two bars, and crescendo shapes so the peak is 10-20 velocity above the start
  avoid: randomising velocity after the fact, or a humanize preset covering for a part with no written shape
  evidence: 'pirate_armada_war 2026-12-12: flams at bars 47-71 and moving accents at 61-71 took witek_groove_curve from 0.39/bar to passing'
- id: A17
  title: a held bass smears an odd meter
  keywords: [sub bass, held note, 7/8, odd meter, 2+2+3, spiccato, smear, groups, pedal]
  symptom: the producer heard the 7/8 as mush under a held sub
  cause: one sustained low note per bar hides the 2+2+3 grouping; the groove lives in the low end
  fix: play short separated bass notes on each group's first eighth (2+2+3, or 3+3+2 in 4/4) and hold only where the meter rests
  evidence: last_carriage 2026-12-18 sub_bass bars 8-49
- id: A18
  title: avoiding the word calm in intent forbids staccato and sudden loud
  keywords: [intent, avoid, calm, forbidden gestures, bright_staccato, sudden_loud, intent.avoid]
  symptom: intent.avoid fails an action cue for staccato and sudden hits it needs
  cause: avoid expands each word to its concept's forbidden gestures; calm's are bright_staccato and sudden_loud
  fix: read the concept file before adding a word to avoid; avoid only what the piece truly must not do (here joyful)
  evidence: last_carriage 2026-12-18
---
