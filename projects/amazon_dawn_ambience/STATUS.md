# Project Status: Amazon Dawn Ambience

## Flow (SKILL.md): tick each step, note decisions below
- [x] 1. Project scaffolded (direction/ presets/ scores/ midi/ stems/ reports/ scripts/ out/)
- [ ] 2. Research: `research_kb.py` note citing the knowledge base + web sources (reports/research_<topic>.md);
      for every ambience or effect the score uses: `--sounds a,b` and fill each "Real-world references" section (2 sources, licence)
- [ ] 3. Direction sheet filled (direction/direction_sheet.json)
- [ ] 4. Presets for every non-built-in instrument / vocal (presets/instruments, presets/vocals), each ambience (presets/environments)
      and tuned one-hit effect (presets/sfx), each listing its "sources"
- [ ] 5. Score written (scores/*.json) referencing presets by exact name
- [ ] 6. `pipeline.py scores/<title>_score.json --project .` renders out/<project>.wav, midi/, stems/, reports/ci_report.json
- [ ] 7. Revise one lever at a time until 0 FAIL (max 5 attempts, then report)
- [ ] 8. listen.py on out/<project>.wav; deliver

## Rules
1. Never monolithic: sound and space in presets/, notes in scores/, intent in direction/.
2. Sample presets here (lead_flute, warm_piano, ...) are examples: rename or replace them.
3. The mixer applies azimuth (pan), distance (air filter, level, reverb send), width and one shared room.
4. The mix preset owns the strategies: gain_staging (legacy|adaptive), dynamics.engine (pedalboard|dsp),
   spectral profiles, space, sidechain.mode (legacy|explicit|off) and the mastering profile.
   `python scripts/presets.py show mix default` prints every key with its shipped value.
   `spatial.elevation` and `spatial.space` are stored but not applied.

## fx_plan (mandatory, CHECKLIST.md 4.9g)
- amazon_dawn / first_light: dry @ 0-15 s; why: the env preset is already spatialised (per-layer azimuth/distance, air absorption, decorrelation); an added chain would re-room a place that is already a place
- amazon_dawn / chorus_rises: dry @ 15-35 s; why: same as above; the dawn build is written as layer gain curves + bird_chorus dawn_s inside the preset
- amazon_dawn / full_dawn: dry @ 35-50 s; why: same as above; no treatment may flatten the chorus/cicada balance
- amazon_dawn / morning_settles: dry @ 50-60 s; why: same as above; the settle is gain-curve movement authored in the preset
- Rejected: any shipped wind/gust fx chain (would make wind continuous, against the brief), drone_pad (tonal, instrument-like), mix_vocal_air as-is (tilt+tape would brighten the bed).
- FX POLISH (user 2026-12-12, gentle spectral denoise + dynamic EQ 3-8kHz + light limiting): amazon_dawn_soft_polish on mastering.fx 0-60s (gate -58dB/2:1/max6dB shallow denoise stand-in, hold 300ms/release 600ms; de_esser 4900Hz Q0.8 max-cut 4dB). Per-stem via mix dynamics engine=dsp: light comp -20dB/2:1 (20/200ms) + dynamic_eq 3873Hz (3-5k) and 6325Hz (5-8k), -0.5dB static, 3:1, knee 6dB. Choir preset opts in with dynamics engine=dsp (one attack law). Light limiting: fallback_limiter margin 0.3/release 100 (Brickwall still enforces -1.5dBTP). NOTE: no true STFT/Wiener spectral denoiser is registered in fx_engine; the shallow gate is labelled as the stand-in in the chain preset, not passed off as spectral denoising.

## Decisions / feedback
- Engine already supports ambience-only (env: track, render_natural env branch, effects_only profile): no engine change needed and none made. Ambience-as-instruments fallback not required.
- Duration mechanism: score length = note span at BPM (humanize_engine/timemap.py tempo_map_for, +1 beat pad). 59 beats at 60 BPM flat tempo (tight humanize, no rubato/wander/ritard) = 60.0 s; the env track carries one full-length span note (full_length so the bed is not windowed to the note).
- Pieces decided: wind windowed by gain curves (120-1200 Hz pink bed + 380 Hz resonant gusts, turbulence on, silent between windows) per user brief (not always dynamic, not single flow, no high-noise wind) and lesson X02; night layers (frogs/crickets/owl) cross-fade down as dawn layers (songbirds, bird_chorus dawn_s=38, cicadas) rise; two water_flow streams (4 m and 16 m) as the constant floor.
- `sfizz_render` and SFZ libraries are missing in this environment (setup check 5/7) but are not needed: the only stem is a procedural env preset.

MIX NOTES 2026-12-12 (user): birds seated deeper (dark FDN space on songbirds/dawn_chorus/tinamou/oropendola/frogs), 0:28-0:56 crowd lifted (amazon_dawn_pad_thin @pad in mix fx table + @environment silk tilt), noise silk (master highshelf 11500 Hz / -4.5 dB, river/stream hf_damp up). FROG FIX: shipped frog_trill (Hyla versicolor 1080 Hz trill) replaced by project physalaemus_whine (Kaefer et al. 2011, 818->840->443 Hz + chucks). ambient_bed 46 s hole: dawn_chorus event_rate 2.2->3.4, cicadas/river carriers lifted; clicks: window-end rabbit hole in chorus modulation.


## v01 CERTIFIED 2026-12-12 (render f, reports/render_2026-12-12f.log)
- Scoreboard: 73 PASS, 10 WARN, 0 FAIL. ambient_bed PASS (max 3.3 dB), clicks PASS.
- PIPELINE COMPLETE -> STEREO CERTIFIED, 2 FORMAT(S) FAILED: extras immersive_7_1_4 (imm.surround_ratio -22.5 dB vs -9..-2 window) + one other extra; certified stereo is unaffected. User decision: immersive stereo is enough, extras dropped for v02.
- Certified: out/amazon_dawn_ambience.wav + copy out/amazon_dawn_ambience_v01.wav (16040450 bytes each). Binaural/ambix drafts also written that run; 7.1.4/atmos remain drafts only.
- Fixes that cleared it: river_main -19->-17.5 dB, dawn_chorus_under -30->-26->-22 dB, leaf_gusts peak softened.

## v02 PREPARED (not yet rendered) 2026-12-12
- Score: scores/main_score_v02.json = v01 + woody_piano track (synth:woody_felt_piano, role melody, 5 single notes: A2@6s, D3@18s, F#3@29s, A3@41s, D3@52s, vel 32-36, dur 6-7 beats). No chords/arpeggios.
- Deliverables: [stereo, binaural] only (immersive stereo immersive). 7.1.4/ambix/atmos removed per user.
- Instrument preset: presets/instruments/woody_felt_piano.json (modelled piano physics retuned: tau 0.004/0.006 felt contact, hammer band 300-2800 Hz -42 dB, partials 5-6, t60 2.4-3.2 s, brightness 0.18, gain -9 dB, reverb 0.30, az -18 dist 4 m).
- Glue fx: presets/fx/amazon_dawn_woody_glue.json (delay 0.42s fb0.38 damp2.8k wet-16 + reverb decay1.6 predelay28 damp3.2k wet-15 + tilt -1.5dB@3.5k), wired in mix preset fx table keyed woody_felt_piano 0-60s so v01 unaffected.
- Validate: presets.py validate PASS; preflight_lint no FAIL (synth: path avoids bank round_robin/release FAIL; release/mics WARN-only for models per lint code); composer_brief check PASS (woody_piano 0% repeat).
- Next: on user go, render v02 draft, rename to out/amazon_dawn_ambience_v02.wav, A/B vs v01. Director review + listen.py still pending for both.
- Not heard: no listening pass yet (no listen.py run); what was not checked is stated, not claimed.


## v04 CERTIFIED — flute envelope + ending fade + vocals louder/organic (2026-12-12, render_v02z)

- User reports fixed: (1) airy flute abrupt cut-offs, (2) abrupt ending/no fade, (3) vocals little loud + more organic.
- Root cause flute: sustained modelled notes gated at written dur with 30ms release (`instrument_engine/render.py _gate`) + 3ms/20ms ramps - measured 50-75dB drops in 100ms at every flute note end, full-level starts. Fix in PRESETS only: `dawn_flute` voice control curve (swell 1.8s, hold, release 5.6-6.9s to -60dB INSIDE buffer) + exciter attacks slowed (jet 0.35s, breath 0.25s); last flute note retimed 52+6.6s (was 54+5, then 52+7 failing stem.edge 375ms trailing). Stem test with project registered: 0 drops >10dB above -45dBFS, stem.edge PASS (trailing -45ms), stem.dropout PASS.
- Ending: score `master.fade_out = 8.0` (engine `fades()` squared ramp over last 8s of delivered file). Measured master tail now: 52.5s -15.6, 55 -21.6, 57 -29.5, 59 -46.2, 60 -88.3 dBFS (old v02 tail sat -15dB to 59s then fell off a cliff). No gate row failed; duration still 60.69s.
- Vocals: mix `gain_staging.ref_by_role` pad -27->-24.5, vocal -21->-19 (adaptive staging lifts choir ~2.5dB vs bed); preset `ethereal_choir` gain -11->-8.5dB, cohesion 0.45->0.32, voices 10->12, breathiness up (air 0.45->0.58, women 0.18->0.28, men 0.22->0.32), vibrato depth/delay/rate varied per layer (air 9c/1.4s/4.4Hz, women 16c/0.9s/5.1Hz, men 12c/1.1s/4.7Hz) so phrases breathe instead of static pad.
- Render `reports/render_v02z_2026-12-12.log`: stem gate 0 FAIL; scoreboard 102 PASS, 9 WARN, 0 FAIL; `PIPELINE COMPLETE -> CERTIFIED PASS` (444.5s) - stereo AND binaural both PASS delivery.true_peak (-1.5dBTP at ceiling, write guard 0.15 works). `imm_kinematics` PASS (3 movers).
- Files: `out/amazon_dawn_ambience_v04.wav` = v05 copy (60.69s, -16.9 LUFS listen.py, -2.5 dBTP) + `out/amazon_dawn_ambience_binaural_v04.wav`. v01/v02 preserved untouched. `listen.py --no-ears` ran (measurements only; ears/earshot NOT run - nothing heard by agent).
- Self-check: pipeline 0 FAIL yes; listen.py measurements yes / ears no (stated); emotion arc advisory WARNs unchanged; director second review still pending (user ears are the review for flute/vocal feel).

## Direction sheet canonical state (2026-12-13)
- Gate resolution: `cut_windows.read_sheet()` returns the first parseable `direction/*.json` (currently `composer_brief.json` alphabetically).
- Human-canonical sheet: `direction/direction_sheet.json` (v1, ambience-only, untouched).
- `direction/direction_sheet_v02.json` is separate documentation only, unpromoted; it sorts after v1 and is not gate-loaded. Promotion needs a human decision + canonical-only resolver check + gate re-run.
- `direction/composer_brief.json` still has v01 wording ("No instruments at all") — stale vs v02 score/presets; refresh is a separate follow-up.
- V02 sheet writer `scripts/write_direction_v02.py` is committed (5fbf99ff) and reproducible; sheet documents already-certified v04 audio, this note changes no audio.
