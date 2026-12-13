# v06 research — invented organic instruments + hum fix (2026-12-13, REVISED)

User: rerender Amazon dawn ambience as v6, **stereo only**; remove synth-sounding parts;
use **invented instruments, made organic — do not use SFZ**; smooth flowing ethereal blend
with field recording; haunting humming vocals fixed; piano ok.

> Revision note: an earlier draft of this note planned VSCO SFZ sampled parts. That plan is
> **superseded by the user** ("use invented instruments but make it organic dont use sfz").
> No SFZ/sampled part is used in v06. VSCO findings below are retained only as rejected
> alternative evidence (piano .sfz absent on disk, see §3).

Not heard in this step: no listening, no render. Every acoustic value copied from a shipped
file cited here; design choices marked STARTING VALUE in presets.

## Assumptions
1. Stereo-only = `output_targets: ["stereo"]`; mix `immersive` retained for stereo staging.
2. Invented = `instrument/2` modelled presets marked **INVENTED** in summary+notes, physics
   of each layer cited, numbers = starting values (AGENTS invented-instrument rule).
3. Piano retained: `synth:woody_felt_piano` (itself an invented modelled piano, user: piano ok).
4. Hum = vocal-engine formant **model** of a hum (disclosed, never a recording).
5. Env preset unchanged (soft water from 859941dd); 60s/BPM60/seed711/fade_out 8s/−16 LUFS unchanged.
6. Prior outputs untouched. MD5 pre-render: v01 `2ba9e06f…`, v02 `40771730…`, v03 `dd6097e2…`, v04/v05 `cbd1a549…`.

## 1. Shortlist — invented organic parts (no SFZ)

All copied from shipped `references/data/presets/instruments/*.json` physics, retuned organic.
Organic = slow attacks, in-buffer swell/release control curves (v04 flute lesson: engine's 30ms
sustain gate must cut only near-silence), breath/bow noise layers louder at soft velocities,
low brightness, late shallow vibrato, no doppler.

| v06 part | Invented from (cited physics) | Blend rationale | Organic retune |
|---|---|---|---|
| `dawn_breath_flute` | Shipped `flute.json`: Wolfe jet/labium + CCRMA jet deflection; breath layer louder when soft (`soft_gain_db`) | Breath-led line inside dawn bird band reads as calm air over stream; long phrases follow water flow | noise_mix 0.3, jet attack 0.35s, breath −22dB attack 0.25s, vibrato 4.6Hz/9c delay 0.55s (v02 dawn_flute values, gate-passing), swell/release control curve inside buffer; range capped 62-79. INVENTED breath-flute voicing — not a real bamboo flute recording |
| `dawn_bow_thread` | Shipped `violin.json`: Helmholtz stick-slip sawtooth source, body formants A0 290Hz + bridge hill 3kHz (Fletcher & Rossing) | Low bowed thread under hum supplies slow river-like swell; below birds, through chorus | Register lowered to 43-62 (cello-like body, same cited formants), bow noise −36dB pink 1.8-9k, vibrato 4.8Hz/12c delay 0.5s, long legato bowls entering chorus_rises. INVENTED low bow thread |
| `dawn_pluck_drops` | Plucked/droplet string: modal string law + long decay from shipped `piano.json` aftersound concept; bar-mode decay ratios cf. shipped `marimba.json` (Rossing 2004 tuned modes) | Single plucks decay like drips into water/room; sparse, never washes | Impact/pluck modal string, long t60, soft tau, low gain, sparse notes ≥2s apart dorian. INVENTED droplet-pluck — not a harp recording |
| `dawn_hum_voices` | Vocal engine hum: Fujimura/Dang nasal murmur poles 270/1000/2200Hz + antiformant 1000Hz (`defaults.json` humming block, copied) | Haunting low-mid hum under flute/bow = human presence in forest, no lyrics | expression `intimate` (see §2), hum register, small ensemble |
| piano (retained) | `woody_felt_piano.json` (unchanged file) | Sparse woody strikes already blend; user approved | unchanged notes + glue fx key kept |

Rejected for v06: VSCO SFZ (user veto; also piano .sfz absent — §3), GM fallbacks, solo-violin
lead (crowds 1.4-6.8kHz chorus, X02), handpan (steel read), theremin/glass synth pads,
literal 2-player hocket panpipe (single flowing breath line instead), charango (no honest
physics path). Marimba modelled considered; pluck-drops chosen as the one sparkling voice.

## 2. Vocal audit + fix spec (preset data only)
Current `ethereal_choir`: static vowel `o`, cinematic expression, 12 voices, pad-role phrasing,
no breath/syl data → synth-pad cue. Fix `dawn_hum_voices`:
- `hum:true`, vowel `m` (code: render_natural hum flag; vocals.py hum=(vowel=='m')).
- ONE profile `intimate` (`expression/intimate.json`): attack 200/release 300ms, scoop 12c,
  vibrato 8c delay 0.7s, breathiness 0.07, breath_level_coupling 0.9, breath_phrase_end 0.4,
  presence dip 2.5dB@0.6, wander 6.0ms, final_lengthen 0.12, consonants softness **−7.0dB**
  (cap −10, not exceeded), burst 0.55, aspiration 0.7, fricative 0.7.
- Per-note `syl`/`breath` code-verified consumed (performance.py expand_syllable:122, breath:803).
- Small ensemble ≤6, phrases 8-12s, gaps ≥1.5s, velocities 30-55 arc.

## 3. Piano / SFZ disk evidence (why no SFZ)
`find libs/sfz/vsco2_ce -iname "*.sfz"` = 48 root patches; **no piano .sfz** (VSUpright1/UprightPiano
absent; Keys/ holds WAVs only). User then forbade SFZ entirely. Piano = retained invented
`woody_felt_piano`. Old preset files kept untouched for v01-v05 reproducibility.

## 4. Fx retarget (mix preset, preset step)
Dead keys `synth:dawn_flute`, `synth:dawn_strings` (room chains) removed/retargeted to
`synth:dawn_breath_flute`, `synth:dawn_bow_thread`, `synth:dawn_pluck_drops` with authored
glue chains (copy-rename-retime project room chains, never verbatim; one corrective law/part;
env stem stays dry already-spatialised; hum one law). `woody_felt_piano` glue key kept.
Invented models take shared forest room send (no recorded_wet rule — no samples).

## 5. Stereo + versioning
New `scores/main_score_v06.json`, output stereo only → copy certified master to
`out/amazon_dawn_ambience_v06.wav` on 0 FAIL only. composer_brief bold #3 rewritten in score
step (hook amazon_dawn unchanged). sadie_h11 wiring stays, unused in v06.

## 6. Not checked
Nothing heard, no listen.py, no render this step.
