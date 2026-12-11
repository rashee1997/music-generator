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
  cause: moderate elevation (20-35 deg) under HRTF decoding is smooth and uncolored and reads as ear-level when dense
  fix: push overhead layers toward zenith (50-75 deg) and give distinct timbral contrast from front/ear-level leads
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
---
