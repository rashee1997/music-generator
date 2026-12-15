# Project Status: Kurinji Dawn

## Flow (SKILL.md): tick each step, note decisions below
- [x] 1. Project scaffolded (direction/ presets/ scores/ midi/ stems/ reports/ scripts/ out/)
- [x] 1b. Plan approved by the person in their words ("use two three instruments, update plan and continue"); the piano sketch is still to be played and its verdict recorded
- [x] 2. Research: `reports/research_western_ghats_dawn.md` (knowledge base) and `reports/research_dawn_birds.md` (web sources, 12 "Real-world references" sections with 2 URLs and a licence each)
- [x] 3. Direction sheet filled (direction/direction_sheet.json)
- [x] 4. Presets: hybrid `kurinji_breath`, vocal `dawn_hum`, 11 calls, 6 environments, space, mix, 4 fx chains, each with sources
- [x] 5. Score written (scores/kurinji_dawn_score.json), presets referenced by exact name
- [ ] 6. `pipeline.py scores/kurinji_dawn_score.json --project .` renders out/, midi/, stems/, reports/ci_report.json (rerender with `MUSICGEN_RUST_MIX=1`)
- [ ] 7. Revise one lever at a time until 0 FAIL (max 5 attempts, then report)
- [ ] 8. listen.py on out/kurinji_dawn.wav; deliver

## Rules
1. Never monolithic: sound and space in presets/, notes in scores/, intent in direction/.
2. The mixer applies azimuth (pan), distance (air filter, level, reverb send), width and one shared room.
3. The mix preset owns the strategies; only what this piece changes is written there.

## Craft pass (before the first note)
- **Idea:** at first light in the southern Western Ghats a single invented breath-voice calls across a misty hillside; the forest answers with real dawn birds, and the listener walks through a clearing to a stream as the air itself begins to sing.
- **Hook:** `dawn_lead`, bar 3: D5 held, E5, F#5, leap to A5, answered by B5 falling back through A5 and F#5; long-short-short-long in 5/4, the leap on the weak part of the bar.
- **Form:** hillside (0:00-1:05) states and answers lower; clearing (1:05-2:15) sequences up a step, inverts, the peacock passes, the line climbs; stream (2:15-3:00) returns the hook high and thins; last light (3:00-3:00) a last E5-D5 and one far cuckoo.
- **Density map:** 1-2 parts at 0:00, 4 at 0:20, 6 at 1:05, 8 at 2:15, 3 at 3:00. The birds are the density, not the notes.
- **Ending:** no cadence chord; the lead holds D5, the hum holds D3, the stream and the last cuckoo carry the tail.
- **What a producer would change first:** the lead may sit too far forward against the birds; the fix is the mix preset's send and the environment gain, not a new part.

## fx_plan (mandatory, CHECKLIST.md 4.9g)
Every stem x section, with the chain and its times from the sheet's sections and hits.

- dawn_lead / misty hillside: `kurinji_lead_air` @ 0-70 s; why: a short 1.8 s hillside tail, chorus and tape wobble for a recorded feel.
- dawn_lead / forest clearing: `kurinji_lead_air` @ 60-140 s; why: the 3.2 s clearing tail opens as the room opens.
- dawn_lead / stream bank: `kurinji_lead_air` @ 130-180 s; why: the close 1.4 s stream tail, shimmer opens at the peak.
- dawn_lead / last light: `kurinji_lead_air` @ 130-180 s; why: the same close tail, air shelf keeps the last D soft.
- dawn_hum / misty hillside: `kurinji_hum_veil` @ 0-80 s; why: a thin 2.2 s veil so the hum sits behind the lead.
- dawn_hum / forest clearing: `kurinji_hum_veil` @ 70-150 s; why: the 3.2 s veil widens the answer.
- dawn_hum / stream bank: `kurinji_hum_veil` @ 140-180 s; why: the close 1.8 s veil, shimmer only at the brightest moment.
- dawn_hum / last light: `kurinji_hum_veil` @ 140-180 s; why: the same close veil, fading with the lane.
- breath_winds / all sections: dry; why: the environment preset carries its own 5.0 s open-air FDN space and a written gain curve, so a second room would double it.
- hillside_dawn / misty hillside: dry; why: the preset's own 2.6 s FDN space is the room; the track lane only fades it.
- clearing_dawn / forest clearing: dry; why: the preset's own 3.4 s FDN space is the room; the track lane only fades it.
- stream_dawn / stream bank: dry; why: the preset's own 1.6 s FDN space is the room; the track lane only fades it.
- stream_path / all sections: dry; why: the `stream_along_way` preset carries its own 2.0 s FDN space, a written flow curve and a dynamic gain curve, so a second room would double it.
- rain_leaves / stream bank and last light: dry; why: the `rain_leaves_end` preset carries its own 1.8 s FDN space and per-layer rain curves, so a second room would double it.
- parakeet_flyby / forest clearing: `kurinji_parakeet_pass` @ 70-84 s; why: a true Doppler pass, closest at 7 m and 15 m/s.
- peacock_glide / forest clearing: `kurinji_peacock_pass` @ 100-114 s; why: a true Doppler pass, closest at 9 m and 12 m/s.

## Lessons read
- E16: a recorded library's room rumble sums into a microphone in the wind; the hybrid's sampled layer is low-passed at 5 kHz and the model carries the low end, so no 60-300 Hz floor is added.
- SP05: ambient beds stay static across the cue; the three place beds are placed in 3D and their levels are written to move, and the flybys pass.
- E17: a modelled choir that rests breathes a hiss bed; the hum's `breathing.inhale_floor_hold_s` default keeps the floor only around a phrase.
- E18: the recorded-part tail gate pumped; no recorded_wet library is used here, so the gate does not run.
- E25: hybrid range and stem edge; the lead stays inside the model's range (D4-B5) and the environment notes start at 0 s.

## Decisions / feedback
- The person asked for two or three instruments; the palette is two played instruments (invented hybrid lead, wordless hum) and the rest is place and air.
- The bar is 5/4 grouped 3+2 at 60 BPM: five seconds a bar, phrases across the barline, the birds in the gaps.
- D lydian, no cadence chord; the ending is a held D and a far cuckoo.
- Three rooms: hillside 2.6 s, clearing 3.4 s, stream 1.6 s, plus the shared project space at 1.6 s.
- Two Doppler flybys, each with its own project chain and its own pass time.
- Output licence: CC BY-NC 4.0, chosen by the person in the plan.
- The person asked for a stream along the walk and natural rain on leaves, trees and ground near the end, not repeated synthetic bubbles. Added `stream_path` (`stream_along_way`, 15-180 s, dynamic flow with low bubble level) and `rain_leaves` (`rain_leaves_end`, 152-180 s, rain_physical on leaf and solid surfaces plus impulse_cluster drips).
- Re-render with the Rust mix kernels: `MUSICGEN_RUST_MIX=1`.
