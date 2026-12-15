---
section: sfx-realism
title: Sound-model effects that sounded fake, loud or repetitive
lessons:
- id: X01
  title: ghost wail ("oiii") from pitched pulse trains
  keywords: [ghost, wail, theremin, oiii, engine, tyre squeal, walkie, alarm, klaxon, periodic, pulse train, pitch sweep, noise_mix, jitter, realistic]
  symptom: engines, tyres, radio and device sound like an old horror film
  cause: a clean periodic excite through a fixed formant filter, with the pitch swept, is a tone that glides
  fix: engines jitter 0.10 and noise_mix 0.30 with 40 harmonics (V8 0.05, 0.20); tyre squeal 4 harmonics and noise_mix 0.5, wobble 2 %; radio carrier 95 % noise; alarm as 1 kHz beeps (3 a second, soft edges); a device as band-limited noise with a smooth AM, no rising tone
  avoid: judging by the number of harmonics; real sources are mostly noise with a faint pitch
  evidence: trailer listening note, 2026-11-28
- id: X02
  title: continuous beds mask the strings and brass
  keywords: [roar, wind, road, ambience, masking, broadband noise, midrange, intake, jet, bed, tilt, strings, brass]
  symptom: a roar at the peaks clouds the orchestra at 1-4 kHz
  cause: road, wind and intake noise ran to 3-6 kHz at the same level through the peaks
  fix: road 100-1400 Hz at -16 dB, wind (brown) 120-1200 Hz, intake 500-1800 Hz at -28 dB, a tilt_eq of -3 dB about 900 Hz on engines in the mix `fx` table
  evidence: trailer 0:48-1:00 and 1:25-1:44
- id: X03
  title: the same sound event repeated is abrasive
  keywords: [repeat, identical, radio, transmission, walkie, mechanical burst, abrasive, 1 kHz, 4 kHz, variation]
  symptom: five bursts at one level and tone read as a buzz at the ear's sensitive band
  cause: one carrier, one level, one length for every event
  fix: 'a table per event: level (-2 to -15 dB), length, voice colour (bright and dark formants), lighter distortion, top cut at 2.8 kHz'
  evidence: qf_walkie TX table
- id: X04
  title: engine and gear-shift model facts
  keywords: [engine, gear, shift, rpm, firing frequency, single cylinder, V8, quickshifter, downshift, blip, ratio]
  symptom: a shift that sounds wrong or a script error "over the limit"
  cause: f0 = rpm x cylinders / 120; a shift multiplies the rpm by the new ratio over the old; a downshift two gears down can pass the limit
  fix: 'Drive.shift raises when the target is over the limit: lift (lower the rpm) first and shift one gear at a time; an upshift has a 90 ms power gap, a downshift a blip'
  evidence: scripts/timeline.py in quiet_frequency_trailer
- id: X05
  title: no sound before the first audible event, no late fades
  keywords: [sfx, preset, start, trigger, begin, window, fade, 0.5 s, audible]
  symptom: stem.dead on an effect that works in the mix
  cause: see S02
  fix: begin() at the first event; fades of 0.15 s or less
  evidence: S02
- id: X06
  title: SFX bursts and the opening pulse sit dry and sharp on top
  keywords: [dry sfx, walkie, burst, opening pulse, alarm, 3-4 kHz, reverb send, ping-pong, sub snap, reverse suck]
  symptom: 'listening note: stutters sit dry above the booms, the opening pulse is sharp on headphones, the last hit lacks weight'
  cause: fx role send 0.12 and no EQ on the alarm; the last hit had no lead-in or sub tail
  check: list the events at the noted times from the story clock (P08), then read the part's send and EQ
  fix: raise orchestral and fx sends and darken the return (9 kHz); PeakFilter -5 dB at 3.5 kHz plus ducked ping_delay on the alarm; 58 Hz sub snap on each walkie close; reverse suck then sub boom into the last hit
  avoid: 'a sfx spec envelope with tau and a long attack: tau decays from t=0 so the sound peaks at once (attack is a fraction of the length). A swell uses attack near 0.97 and no tau. Do not claim it works before a render and a listen'
  evidence: quiet_frequency_trailer v05 certified 2026-11-28 (0 FAIL, 119 WARN). Clicks at 116.4 s fixed by a rising suck envelope; then dropout 70 ms at 120.3 s (boom tail wobbling at the floor) fixed by a faster decay and an earlier end (119.6 s). Not listened to
- id: E08
  title: a biome bed at its physical level is silent in the mix; trimmed too high it overpowers
  keywords: [biome, ambience, bird, level, stem.dead, overpowered, trim]
  rows: [stem.dead, ambient_bed]
  symptom: world_air stem at -82 dBFS (stem.dead); after +38 dB the bed sat at the fiddle's RMS and the user said the air overpowered the music
  cause: biome levels are physical; fauna take power_w (no gain_db key), generators take gain_db
  check: 'stem RMS of the env against the hero stem, and 0.5 s block RMS: calls at most about 3 dB over the bed'
  fix: 'bed about 20 dB under the hero: wind gain_db 33, bird power_w down 15 dB, ecology margin_db 6, turbulence intensity 0.07, stationary true'
  avoid: 'judging the level from the gate alone: stem.dead wants it audible, the listener wants it under'
  evidence: world_dawn_90 renders 3-16
- id: X07
  title: no two bouts of one bird are the same: jitter pitch, level and gaps per bout, remove the flat hum
  keywords: [animal_call, identical repeat, loop, template, drone hum, field recording, dawn chorus]
  symptom: 'listening note: two-note hoot repeats verbatim at 0:02/0:09/0:15, rapid trill repeats, heavy uniform echo over a steady flat low hum; sounds like a looped soundscape app, not a field recording; missing Malabar Whistling Thrush, drongo, koel depth'
  cause: one_call normalized every bout to peak 1.0; a single bird had one pitch (individual_spread only applies between individuals) and near-fixed gaps; every place preset carried a drone_d hum plus one uniform space mix, so all calls sat in the same flat room
  check: render 45 s of each place alone; scan frame-energy patterns (0.25 s hops, 3 s windows) for repeats within 2 dB, and check the 5-95 percentile frame spread: a field recording spreads widely, a loop bed sits flat
  fix: per-bout pitch_jitter/level_jitter_db/gap_jitter in synth_animal_call (apply for count==1 too), rest_every pauses, wide ms/gap_ms/repeat ranges in the call presets, remove drone hum layers, lower space mix per place, add the missing regional species modelled from published descriptions with sources cited in the preset
  avoid: 'more individuals at the same template (still loops), louder reverb (still one room), copying recordings of the species instead of modelling the variation'
  evidence: kurinji_dawn 2026-12-15, 45 s place tests: hillside spread 16.9 dB no template repeat, clearing 18.9 dB, stream 25.6 dB (reports/place_check.json); full render pending at time of writing
---
- id: X08
  title: a 3D bed is not a point; no reverb on reverb; fill the low mids so birds sit in air; move the bird, not only its timing
  keywords: [bed, point source, azimuth 0, distance 2 m, HRTF, binaural, double reverb, room tail, mid-frequency void, 200 Hz, 1.5 kHz, canopy, dispersion, IAMF, field]
  symptom: 'the user / a reviewer / numbers: a stereo scene is collapsed to the centre at 2 m; a hollow metal echo (800 Hz-2.5 kHz) as if in a stone room; the sound is only high insects and sparse chirps with nothing in the middle, so every repeat stands out; every call comes from the same spot every time'
  cause: the mixer runs a whole environment stem through the point-source head filter at azimuth 0 / distance 2 m, after the place file already placed each layer in 3D; each layer also fed its own small room while the mix adds the shared room again; the place had quiet low/mid air and loud high insects, so the calls fired against a vacuum; one bird used one distance, one air-damping and one wet/dry mix for every bout
  fix: set spatial.binaural false on every environment track so the mixer skips the point pass and keeps the place file's own 3D (the flute and hum keep a point pass); remove per-layer space sends in the place presets when the shared room will add the tail, or keep one small tail only; raise a warm, slow-moving low-mid bed (about 120-1200 Hz) under the birds and keep the insect top faint; spread each call type over several layers at different azimuth, elevation and distance (5-60 m), and vary distance/damping per bout where the engine allows it
  check: read the bed track's spatial values in the score (kind bed, binaural false, no point placement at the mixer); read the layer list of each place preset (one room only, low-mid bed present, several distances per species); measure the spectrum of a 45 s place render in bands (sub, low-mid 200-1500 Hz, bird band, top) - the low-mid band must not sit far below the bird band
  avoid: turning immersive off to stop the collapse (the user asked for true binaural); adding a pad instrument to fill the middle (Amazon fills it with moving air, water and dense birds, no pad); boosting bird gain alone (the calls then stand out more)
  evidence: kurinji_dawn 2026-12-15, user pasted analysis of the full render (bed collapse, double reverb, mid-frequency void, stagnant emitters); Amazon Dawn has no pad - canopy_air pink 120-1200 Hz with slow gain curves, earth_rumble 28-180 Hz, two water voices, dense dawn_chorus, faint cicadas on top
- id: X09
  title: keep wind and stream under the birds: cut low rumble and swell peaks, cut stream level and hiss
  keywords: [wind, gust, buffeting, mic rumble, high-pass 120 Hz, stream, water_flow, hiss, masking, level]
  symptom: 'wind gusts jump out as heavy low-frequency surges against the microphone, worst in the dawn clearing; the stream runs as a constant broadband wall from about 400 Hz to 8 kHz, like standing next to a rapid, and masks bird-call tails and insect sparkle'
  cause: the wind and air layers start at 60-100 Hz with deep slow gain swelling, so each swell peak pushes a low surge; the whole-place high-pass sits at 40-60 Hz and lets the rumble through; the water_flow layers sit only 16-20 dB under full scale with foam reaching into the bird band, so the stream behaves like a white-noise wall
  fix: start every wind and air layer at 140-150 Hz and raise the place high-pass to about 120 Hz; cut wind layer gain 4-6 dB and halve the swell depth (mod_depth) so peaks fall but air movement stays; cut stream layers 6-8 dB and pull the foam cutoff down (about 1700-1800 Hz) so the 2.5-4 kHz hiss lifts off the birds; keep the warm low-mid cushion from X08 but keep it quiet and slow
  check: read the layer list (low_hz at or above 140, high-pass about 120, wind gains cut, stream gains cut 6-8 dB, low foam cutoff); measure a 45 s place render in bands - low rumble must fall, the stream band must sit under the bird band, and the low-mid cushion must not vanish; listen check by the user, the agent cannot hear
  avoid: 'cutting the birds to make room for wind or water; filling the low mids with loud swelling air (X08 meant a quiet cushion, not a louder bed); adding a pad or a drone to cover the wind'
  evidence: kurinji_dawn 2026-12-15, user listening note on the X08 render (wind noise in clearing_dawn, stream masking the mix); fix applied to breath_winds wind layers and all place air layers plus both stream layers; listen check pending
- id: X10
  title: wind turbulence with abrupt digital transitions - smooth the curves and the gust series, keep the wind subtle
  keywords: [wind, turbulence, gust, abrupt, digital, step, kink, gain_curve, clip, PCHIP, smooth, subtle, compression, glue]
  symptom: 'wind turbulence reads as abrupt digital transitions: level steps and flat swell tops over a short-corner gust hiss; the wind feels over-compressed and too present for a quiet dawn'
  cause: 'gain_curve was linear-interpolated, so every point was a slope kink and close points several dB apart stepped the level; _slow_mod hard-clipped at +-1, stamping flat tops where sine and gust crossed the bound; _turbulence kept its -5/3 tail well past the corner, so the envelope moved near 1 Hz like a fader; resonant_gust stepped its centre every 10 ms and hard-clipped its gust gain; project wind layers then ran hot (mod_turbulence 0.8-0.9, mod_depth up to 0.225) under a master glue compressor'
  check: 'render 45 s of the wind layer alone; read 50 ms block RMS and its second difference - a smooth wind has no repeated sharp corners and no flat tops; keep peak-to-median swell under about 6 dB for a quiet place'
  fix: 'engine: gain_curve by PCHIP through its points (environment._curve_db, both layer paths); _slow_mod soft-clips with tanh; _turbulence low-passes above about 8x the corner; resonant_gust smooths its centre control over 50 ms and soft-clips its gust gain. Project: wind and air layers 3-4 dB down again, mod_turbulence 0.35-0.5, mod_depth about 0.10-0.14, gust centres lower and Q gentler; master glue off (ratio 1.0) so gain riding cannot pump the wind - ride levels in the presets instead'
  avoid: 'fixing abruptness with a faster or harder compressor (that is the over-compressed wind the user hears); raising turbulence share for "realism" on a quiet place; cutting the birds to make room'
  evidence: kurinji_dawn 2026-12-15, user listening note (wind turbulence abrupt digital transitions, make it smooth and subtle, not over-compressed); engine fix in scripts/environment.py; project fix in breath_winds/ghats_*/stream_along_way/rain_leaves_end and the mix glue; listen check pending - the agent cannot hear
  review_note: '2026-12-15 user review added three mechanics, all the same family (a control signal changed in steps): (1) filter cutoff/gain updated once per buffer block without slew limiting zippers - smooth every control line with a one-pole ~20-80 ms (resonant_gust centre now smoothed 50 ms); (2) sample-and-hold turbulence targets kink - use a cubic/Hermite (PCHIP here) modulator so surges accelerate smoothly; this engine gust_series is FFT-shaped continuous noise, not sample-and-hold, so the kink came from the linear gain_curve and the hard clip, not the generator; (3) a noise bed switched at a section marker needs a 2-4 s equal-power cosine ramp - a linear ramp in dB halves energy audibly mid-fade; per-track fades now default to cosine in this project mix preset'

- id: X11
  title: pitch-wobble effects on a sustained tone read as FM noise
  keywords: [fm noise, warble, tape_wobble, chorus, vibrato, sustained, hum, flute, electronic, zipper]
  symptom: 'user: "some fm noises" on the long hum and flute notes; a held tone sounds electronic and seasick, not human'
  cause: tape_wobble bends pitch with wow (0.25 Hz) plus flutter (4.8 Hz); chorus on a sustained tone is a moving comb and a moving pitch; a fast deep vibrato (4.4 Hz, 20 cents) on a 50 s hum note reads as a synth LFO. All three stack on one long note.
  check: list every pitch-moving effect on each sustained part (tape_wobble, chorus depth_ms, vibrato cents/Hz, ensemble spread); measure the pitch track of the loudest 5 s and look for a steady oscillation
  fix: 'no tape_wobble on sustained vocal/instrument parts; chorus depth 2-3 ms max, wet -30 dB or lower, or none; vibrato 8-12 cents at 3.5-4.0 Hz with a slow ease-in; one movement source per part, never three at once'
  avoid: 'adding movement to "make it alive": on a long note movement is the defect. Life comes from slow level drift and breath, not pitch bend'
  evidence: kurinji_dawn hw 2026-12-15, kurinji_hum_veil tape_wobble mix 0.45 + chorus 0.15 Hz/8 ms + vibrato 20 cents/4.4 Hz on 50 s hum notes
- id: X12
  title: loud bright isolated calls over a quiet bed read as screams and pump the level
  keywords: [scream, harsh, peacock, screech, pumping, ambient_bed, loud call, quiet bed, spike]
  symptom: 'user / reviewer: human-scream-like shrieks, jarring spikes into the red; gate: ambient_bed pumping 10-18 dB jumps, dropouts to silence between bouts'
  cause: a bright call (peacock harmonics to 3-4 kHz, parakeet screech near 3 kHz) at -14 to -18 dB over a bed whose median block is 12-20 dB lower; between bouts the sparse stem falls to the air layer alone, which can be 30 dB down. The ear hears a dry scream, then nothing.
  check: 0.5 s block RMS of the stem: call peaks against the median block, and the longest run under median-25 dB; a call peak more than about 10 dB over the bed median, or a gap under median-25 dB inside the note, will read as a spike and a hole
  fix: 'cut the call layer gain 6-10 dB and darken it (rolloff up, harmonics down, top cut near 2.8-3.2 kHz); give every flyby/spot stem a continuous air layer under the whole note at a level near the bed median, with gain_curve tails that cross the call gaps; slow fades in and out (8 s cosine is already the fade law); keep call peaks within about 6 dB of the stem median block'
  avoid: 'raising the whole stem to pass dropout (the spikes get louder); removing the bird (the brief asks for real birds): soften, fill, and place it, do not delete it'
  evidence: kurinji_dawn 2026-12-15 renders: hillside pumping 13.1 dB at 29 s, clearing dropout at 133.5 s, peacock 17.9 dB at 103 s, parakeet swell dip 33.4 dB; user review of the same draft called the calls screams
- id: X13
  title: a collage is not a scene: one continuous tone, one ground, phrases every few bars
  keywords: [collage, continuous, hook, phrase, gap, reverb tail, harmonic ground, pedal, ethereal reference]
  symptom: 'reviewer: unrelated clips with silence and sudden cuts; no key centre carries the listener; changes arrive as outbursts after pauses'
  cause: the flute plays isolated notes with 7-19 s of nothing between them, longer than its 3.4 s reverb tail, so each note starts dry and alone; the hum pedal ends at 180 s while the master fade and the tail run past it; section velocities differ by 2 MIDI units because every bed note is written at one velocity
  check: 'gap between successive lead note end and next start against the reverb decay; a gap longer than the tail is a cold start. Section means from section_stats: spread and density ratio per section'
  fix: 'chain the lead phrases so each new note starts inside the previous tail (gap under 2 s) with long legato durations; keep the hum pedal sounding under the whole piece to the true end; write real section contrast in the lead and hum velocities and note counts (quiet opening, fuller middle, settle at the end); start times irregular, not on one grid, in a piece with no pulse'
  avoid: 'a louder reverb alone (still a cold start after the tail dies); more bird layers (more collage); snapping every event to the bar grid in a pulseless piece (the grid reads as a machine)'
  evidence: kurinji_dawn lead gaps 7-19 s vs 3.4 s tail; shape.contrast FAIL (spread 2 of 12, density 1.1x of 1.6x); silence FAIL at 190 s in the 193.7 s draft tail
- id: X14
  title: the gate can demand binaural for a bed and point placement at the same time: resolve the route, do not flip the flag
  keywords: [imm_height_rules, binaural false, kind bed, field, point source, HRTF, effective_elevations]
  symptom: 'imm_height_rules FAIL on four bed tracks while the mixer correctly refuses to run a whole bed stem through one point head filter'
  cause: the row reads the score flag (spatial.binaural is False) and fails it for every track; the mixer routes kind=bed stems as a field (their layers already carry per-layer 3D placement) and binaural=False is the correct field signal there
  fix: 'engine: the row judges the requested place the mixer will apply: a kind=bed track with immersive on is a field part and passes with its elevation from the mix height_by_role; a spot part with binaural False still fails. Never set binaural True on a bed stem to please the row: that folds the whole place into one point at 2 m (X08)'
  avoid: 'silencing the row in the profile without fixing the route; the first new bed in the next project hits the same wall'
  evidence: kurinji_dawn 2026-12-15, breath_winds/stream_path/hillside_dawn/clearing_dawn; placement.py kind=bed branch already exists
- id: X15
  title: gust noise damages the ambience - wind must be a quiet, smooth air cushion, not gusts
  keywords: [wind, gust, resonant_gust, granular, halo, noise, degrade, ambient, ethereal, subtle, cushion]
  symptom: 'user: "remove that wind or make it fully subtle while natural instead gust noise degrading ambience and ethereal" - the wind layers cover the birds and the tone, so the whole piece loses its calm'
  cause: wind movement itself is the problem, not only its level: resonant gusts ring at fixed centre notes (336 Hz, 624 Hz), a granular halo hisses from 1.8-9 kHz, and a wide swinging gain curve (12 dB range, points every 10 s) pushes low swells up and down under everything. All three sit over the place beds, so every swell changes the birds too.
  fix: 'on a quiet ethereal ambience piece: remove resonant_gust and granular layers outright; keep one pink noise bed per wind track, about 120-1100 Hz, gain low; move the gain curve only 2-3 dB over many tens of seconds with no fast swings; high-pass about 120 Hz stays; cut the wind track about 6 dB in its own preset. Natural means slow and quiet, not gusty'
  avoid: 'adding more wind layers for movement; a slow curve that still swings 10 dB; resonant filters that ring like notes; keeping the gust layers because a gate column likes them'
  evidence: kurinji_dawn 2026-12-15, user listening note; breath_winds preset had wind_low, wind_mid, two resonant gusts and a granular halo on top of three place beds, all with wind inside
- id: X16
  title: a bird layer that is silent 90 percent of the time reads as a scream jumping out of nothing
  keywords: [scream, abrupt, jump, sparse, silent gap, peak normalized, bout, level, identical, repeat, peacock, koel, barbet]
  symptom: 'user, on the new render: "still has the abrupt cuts and the identical loud human screams and shrieks jumping out at 0:12, 0:17, 0:33, 1:06, 1:42" - each named time matches one bird part that was silent before and after'
  cause: 'three faults in synth_animal_call (scripts/env_engine/calls.py), not in the score: (1) the whole layer is peak-normalized to 0.5 (out * 0.5 / peak) AFTER level jitter is applied, so the one loudest bout in 65 s sets the scale and every other bout is pulled up to it - level_jitter_db then does nothing; (2) bouts are sparse (0.4-1.6 per minute) with attack 0.06-0.2 s, so a call rises 30-100 dB out of silence in under a tenth of a second; (3) one_call also peak-normalizes each bout, so every bout of one bird has the identical peak - "identical screams". Place gain staging then lifts the whole quiet stem 18-24 dB, which lifts the peaks with it'
  check: '50 ms block RMS of each place component wav: silent share (below -85 dBFS), median block, and the size of each onset jump over the previous 0.5 s. A part silent over 75 percent of the time, or a jump over 20 dB, will read as a scream from nothing'
  fix: 'engine: normalize by a fixed reference (the RMS of call-less noise is not needed - divide once by a robust percentile of block peaks, or peak-normalize BEFORE bout level is applied and apply level jitter after). Project, in the call presets: attack 0.25-0.4 s, release at least 0.5 s, bouts_per_min and level_jitter_db up so no single bout can dominate; cut animal_call layer gains 8-12 dB in the place presets (the wind/air fix already cut the beds, so birds need less, not more). Keep the air cushion under every call so no onset starts from silence'
  avoid: 'raising the whole stem to pass dropout (lifts the screams); more level_jitter_db while the layer is peak-normalized after (does nothing, measured); deleting the bird (the brief asks for real birds - soften attack and level, spread it in distance and time)'
  evidence: kurinji_dawn 2026-12-15 user times 0:12/0:17/0:33/1:06/1:42; component scan: hillside barbet_near 96 percent silent with 108-118 dB jumps, bulbul_near 76 percent silent, chorus_far 53 percent silent, clearing koel_left 89 percent silent, thrush_mid 57 percent silent - all with jumps over 100 dB from the silent floor
- id: X17
  title: preflight warnings must be fixed at the root - distance twice, a lying room, a false tick, and reports that need no fix
  keywords: [preflight, warning, distance twice, room rt60, eyring, absorbers, stem.tick, environment, staging, choir_layers, legato, roughness, intent.avoid]
  symptom: 'user: "fix all preflight warning also" - the log carried 8 double-distance WARNs, 10 staging WARNs, 1 room WARN, 5 feel WARNs, legato, choir_layers, plan (no sketch), roughness_partials (38 frames), intent.avoid, plus 1 stem.tick FAIL on hillside_dawn'
  cause: 'five different causes under one word "warning": (1) double distance is real: env tracks carry spatial.distance 2.0 m while every layer also sets a distance, so the mixer filters the highs twice (project_gate.double_distance_warnings threshold is >1.5 m, so 2.0 warns but 1.5 does not); (2) the shared room declares rt60 1.6 s but its box (60x40x12 m, wood/plaster defaults) measures 7.55 s mid-band by Eyring - a forest edge is not a plaster box, so the materials must be earth/foliage, which measures about 1.0 s, inside the 30 percent agreement band; (3) staging lines are an inventory report the pipeline prints as WARN (project_gate.staging_report) - they state where each track sits and never block; silence on them means no spatial block at all, which is worse; (4) stem.tick fired on hillside_dawn, an environment stem: 17 strong bird onsets, 8 on a 116 ms grid by chance, IOI CV 0.986 (not a train), peak rise 4.66 dB - the row needs the dominant share of strong onsets on the grid, not 47 percent; (5) feel rows (contour, entropy, tension correlation) and roughness frames are forecasts that pass inside their corridor - WARN means "look if it matters", and roughness here is hum/flute overtones 36-49 Hz apart on long tones, which the soft dark presets already soften'
  fix: 'score: remove distance from every env track spatial (keep azimuth/elevation/kind/binaural; layers keep their distances). Room: set geometry materials floor=earth, ceiling=foliage, walls=foliage so Eyring agrees with the declared 1.6 s. Engine, gate_checks.check_tick: a tick is the DOMINANT event - require matched onsets to be at least 60 percent of strong onsets (was 30 percent) and at least min_events of them; a real tick train still fires. Legato: chain the lead notes so each starts inside the previous note (no gap over 0.1 beat). Choir: give the hum preset ensemble.layers (air/women/men/tutti by vel band). Intent: drop the two unmeasurable avoid words from the declaration. Sketch and feel/roughness WARNs: render the piano sketch and record the verdict; voice the rest - do not bend the piece to silence a corridor report'
  avoid: 'setting track distance to 1.5 m to dodge the double-distance line (still filters twice); deleting the room geometry to dodge Eyring (the box is the design); treating the staging inventory as an error and deleting spatial blocks (that puts beds back to plain pan); relaxing stem.tick in the gate profile (the row is right to look - fix the evidence rule so bird onsets do not count as a train)'
  evidence: kurinji_dawn 2026-12-15 log lines 13-52 and stem.tick FAIL line 113; hillside strong onsets at 0.03/4.57/10.01/11.81/12.21/16.65 s (bird calls, CV 0.986); Eyring plain box mid 7.55 s vs earth/foliage materials 1.02 s against declared 1.6 s

- id: X18
  title: a peacock call built from a remembered "pia-ow" is not research: use the dawn trumpet, measured
  keywords: [peacock, peafowl, Pavo cristatus, eow, keow, ka, trumpet call, dawn roost, F0 512, measured, scream]
  symptom: 'user: "that peacock cry is not research and make full update of peacock" - the preset invented a rising "pia" (380->700 Hz) into a long falling "ow" (700->430 Hz) with 6-7 harmonics and near-zero noise, at 0.7 bouts/min, and three place layers plus a flyby all played the same invented scream'
  cause: 'the real male dawn call is the kee-OW / may-AWE trumpet: Takahashi & Hasegawa 2008, via Beauchamp 2014 and NZ Birds Online: a series of "ka" and shrill "eow" notes given up to 8 times in a row; at dawn roost the eow predominates, 1-2 notes per sequence (mean 1.73), from first light until the bird descends. The loud call lasts 1-2 s with F0 near 512 Hz and harmonics to 4-8 kHz (PeaDetect dataset, Yorzinski et al. 2014). The two-note shape rises then falls. A female or alarm bird gives the short two-element bu-girk: bu ~180 ms with F0 ~214 Hz (male) sweeping mean frequency 2.0->4.5 kHz, girk ~380-400 ms with F0 ~510-553 Hz, mean frequency falling 3.3->1.6 kHz, harmonicity 0.7-0.8, peak frequency ~1.1 kHz, total ~570 ms (Yorzinski & Platt 2014, Table I). Peafowl call most at dawn and dusk in the Western Ghats (Anaikatty study) and fly from the roost at dawn. A peafowl glide call mid-morning over a clearing is the wrong place and time'
  check: 'every number in a call preset must trace to a paper or a dataset spectrogram annotation: element durations, F0 start/peak/end, harmonic reach, noise (1 - harmonicity), and the bout rate. If a number cannot be cited, mark it ESTIMATE and keep it soft'
  fix: 'build the dawn trumpet from the measured shape: a short rising kee then a long falling OW, F0 near 512 Hz at the turn, harmonics to about 6-8 kHz with a steep rolloff, noise low (harmonic, not hissy) but with a rough onset, bout = 2-4 calls 2-5 s apart then silence for minutes (rest_every), not 0.7 even bouts/min forever. Keep bu-girk out of the dawn scene (it is alarm, daytime). Place: far roost bird at first light (hillside, high, far), one mid bird in the clearing, one near bird by the stream only late, and the glide at first light descending from the roost tree, not mid-piece. Darken with distance (air absorption is the engine job; do not add brightness in the preset)'
  avoid: 'copying a recording (analyse only); a single invented two-syllable scream repeated; calling at midday rates at dawn; bright harmonics over a quiet bed (lesson X12); peak-normalizing bouts (lesson X16)'
  evidence: kurinji_dawn 2026-12-15; sources: Takahashi & Hasegawa 2008 (J Ethology 10.1007/s10164-007-0078-4); Beauchamp 2014 (Notornis 61, birdsnz.org.nz); Yorzinski & Platt 2014 JASA 135:947 (yorzinskilab.org PDF, Table I); PeaDetect, PMC13382432 (F0 ~512 Hz, harmonics 4-8 kHz, call 1-2 s, repeats 2-5 s); Rajeshkumar & Balasubramanian 2012, Anaikatty Hills (indianbirds.in IB7.5): dawn/dusk calling, fly from roost at dawn, call 1-4 syllables to 7
- id: X19
  title: place changes in the middle must walk in - overlap the beds, long crossfades, one level line
  keywords: [place change, transition, crossfade, continuity, abrupt cut, middle, hillside, clearing, stream, overlap, automation, gain_db, bar, beat]
  symptom: 'user: "there is no continuity at middle abrupt cut and no smooth blend of dynamic role transitions" - the scene changes place in the middle of the piece and the ear hears a cut, not a walk'
  cause: 'the place beds changed over one bar (the last beat of a 5-beat bar, about 4 s): the old place faded to -60 dB while the new place rose from -60 dB. The notes barely overlapped (hillside ended 65 s, clearing started 66 s). Worse, the three places did not sit on one level line: measured raw stem levels, hillside faded early, clearing entered about 6 dB louder, and the stream entered about 10 dB louder than the clearing. Even a long fade cannot hide a 10 dB level jump. The same fault sat at the second change (clearing to stream at about 135 s): the stream stem started at 130.9 s at full level while the clearing was still sounding, so the level jumped about 7 dB in one second at 130 s in the draft mix'
  check: 'measure 1-second levels of the draft mix and of each raw place stem across every place change; a smooth walk changes level by at most about 2 dB in the first seconds of the new place and shows no step over 3 dB in any 50 ms block. Read the per-track fade_in_s and the automation points: a fade under 8 s or an automation move under 10 s at a place change will read as a cut'
  fix: 'all three together: (1) overlap the place notes by 15-25 s so both places sound together through the change; (2) crossfade over 18-22 s with shape s (equal power), never the last beat of a bar; (3) bring the places to one level line first - set each new place gain_db lane to hold its entry level at or below the old place exit level, and cut the loudest place preset headroom so its stem median matches the others; (4) keep one continuous bed sounding through every change (the wind bed in this piece) at an unchanged level, so the ground never breaks'
  avoid: 'a longer fade alone over a 10 dB level jump (still a jump); starting the new place at full level under the old place (the sum jumps); ending the old place before the new one starts (a hole); trimming only the master (the cut stays)'
  evidence: kurinji_dawn 2026-12-15 draft_ measurement: 1 s levels 63:-20.9 64:-24.7 65:-25.3 66:-25.6 67:-26.5 then 70:-21.6 73:-15.1 (clearing entry); 130:-13.3 131:-11.7 vs 129:-20.9 (stream entry, about 7 dB in 1 s); raw stem medians hillside -43.7, clearing -51, stream about -40 in the first seconds. Score: notes t0/d65 hillside, t66/d74 clearing, t131/d49 stream; automation moved 60 dB in one beat (bar 13 beat 1 to beat 5, about 4 s) at both changes; per-track fade_in_s 4.0

