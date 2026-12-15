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
