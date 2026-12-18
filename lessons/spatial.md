---
section: spatial
title: Spatial & expressive scoring (HOA + HRTF)
lessons:
- id: SP01
  title: sustained layers bleed across a grand pause
  keywords: [grand pause, stop-time, pad bleed, ducking, sustained layer, rest]
  symptom: a planned pause or stop-time hit loses impact because pads, drones, held strings/synths and ambient tails keep sounding across the gap
  cause: continuous layers are not gated or ducked during the gap
  fix: gate or sharply duck sustained layers during the pause so the next entrance hits hard
  avoid: letting a continuous pad or drone bleed across a planned pause
- id: SP02
  title: moderate elevation blends into ear-level in dense passages
  keywords: [elevation, overhead, HRTF, HOA, zenith, timbral separation]
  symptom: a texture meant to be unmistakably overhead subtly blends into ear-level instruments during dense passages
  cause: height is heard through high-frequency pinna cues; a dark or masked layer has none to give, whatever its angle
  fix: keep overhead layers modest (about 30-45 deg, as height speakers sit in a 7.1.4 room) and give them bright, sparse content that contrasts with ear-level leads; never lift low end or a lead up high, and do not push toward zenith (it collapses to mono on speakers and is the least reliable cue on headphones)
- id: SP03
  title: low-end and impacts feel ungrounded at peaks
  keywords: [low-end, bass, impact, elevation zero, sub, headroom, HOA]
  symptom: bass foundations or percussive impacts feel weak or ungrounded, especially at structural peaks
  cause: HOA binaural decoding avoids low-mid coloration; low-end not anchored at 0 deg or lacking sub/low-mid weight
  fix: keep bass and primary impacts at 0 deg elevation; ensure sub/low-mid weight and headroom at peaks
- id: SP04
  title: expressive velocity flattens the energy arc
  keywords: [velocity, expression, dynamics, headroom, climax, energy arc]
  symptom: smooth expressive phrasing flattens the overall energy arc; quiet sections and climaxes lack contrast
  cause: velocity layering smooths articulation but removes macro-dynamic headroom
  fix: keep expressive velocity but maintain clear headroom between intimate sections, builds and full climaxes
- id: SP05
  title: ambient beds stay static across the cue
  keywords: [ambient, room bed, ducking, spatial placement, upper hemisphere, breathe]
  symptom: ambient or room beds sound static and unchanging across the whole cue
  cause: beds left static instead of spatially placed and dynamically ducked
  fix: place beds in 3D including upper hemisphere and duck them under dense sections so they bloom in quiet moments, pauses and outros
- id: SP06
  title: every part at the same distance is one depth plane, not 3D
  keywords: [distance, depth plane, staging, wall of sound, localization, direct-to-reverberant, dry/wet, radius]
  symptom: 'a cue reads as epic and enveloping (strong scale and immersion) but instruments cannot be pointed at: localization and separation score only moderate'
  cause: every stem sits within a few centimetres of radius (e.g. 15 parts at 3.30 m, 5 at 3.52 m), so they all receive the same air damping, the same pre-delay and the same wet/dry; distance is the strongest localization cue and it is constant
  check: 'python - <<''PY'' over presets/instruments/*.json prints spatial.distance; if the spread is under ~1 m the image has one plane. Cross-check cues: DRR per stem, predelay spread, air cutoff'
  fix: 'stage in ranks: lead/solo 1.2-2 m, section front 2.5-3.5 m, back ranks 5-8 m, bed 10-20 m, and let the space preset''s distance law (falloff, air_damping) do the work; a far part must also send more to the room, so radius and wetness move together'
  avoid: setting azimuth and elevation widely but leaving radius uniform; calling that 3D because azimuths reach +-120 deg
  evidence: jaguar_vsco 2026-12-11
- id: SP07
  title: an environment bed's track distance stacks on its layers' distances
  keywords: [environment bed, ambience, distance, attenuation, layers, double staging, level_by_role, forest]
  symptom: an ambience or forest bed that was audible becomes almost silent after a staging pass, its brightest band (insects, canopy) dullest first
  cause: 'the env preset''s layers already carry spatial.distance (6-20 m) and render there; a track-level spatial.distance (16 m) is then applied to the summed stem: -18.6 dB against -1.9 dB at 1.5 m, and the distance low-pass at ~7.6 kHz sits over a 3.3-6.2 kHz insect wall'
  check: if any layer has a spatial.distance, the track-level distance must stay near the listener; compare net gain (role dB + _direct_gain(d, falloff) in dB) with the previous build before trusting a 'louder' role change
  fix: let the layers carry distance and keep the bed's track-level distance <= 2 m; make it wide/overhead with elevation, half_width_deg and kind=bed, not a second distance; then set level_by_role.environment to match the reference build
  avoid: raising a role level to fix an ambience a stacking distance buried (+8 dB role against -16.7 dB nets -8.7), or staging a bed at 10-20 m at track level because it sounds far
  evidence: 'jaguar_vsco 2026-12-11: 16 m -> -28.7 dB net vs v1 -20; 2.0 m + role -16.5 -> -20.0 dB, LP 14.7 kHz'
- id: SP08
  title: hoa.py _late crashes when late.level_db is auto
  keywords: [hoa, late, level_db, auto, valueerror, scenes]
  symptom: 'Stage 5 hoa.py:_late raises ValueError: could not convert string to float: ''auto'' after 30 min of HOA encoding'
  cause: room.late_cfg() resolves rt60_s and pre_delay_ms from geometry, but leaves level_db='auto' unresolved while hoa.py line 831 calls float(cfg.get('level_db', -18.0))
  fix: Set numeric late.level_db (e.g. -16.0) in the base space preset and every scene space_overrides.late block
- id: SP09
  title: binaural without measured head data, and a lone singer that is mono
  keywords: [binaural, HRTF, FABIAN, SADIE, imm_cues, head data, vocal.spatial, solo voice, mono, stereo correlation]
  rows: [imm_cues, vocal.spatial]
  symptom: imm_cues fails on the analytic head; vocal.spatial reads L/R correlation 1.0 on a solo voice
  cause: the measured head sets were not installed (scripts/spatial_hrtf/data/HRIRs, libs/hrtf); the vocal engine places a one-voice part at pan 0 with no room, mono by construction
  fix: install a measured head set before a binaural render and name it in the mix preset; a lone singer's vocal.spatial is a mismatch to relax with the measurement after a render (relax refuses a row the last render did not fail)
  evidence: last_carriage 2026-12-18
---
