p='projects/amazon_dawn_ambience/STATUS.md'
try:
    txt=open(p,encoding='utf-8').read()
except Exception:
    txt=''
add="""

## v04 CERTIFIED — flute envelope + ending fade + vocals louder/organic (2026-12-12, render_v02z)

- User reports fixed: (1) airy flute abrupt cut-offs, (2) abrupt ending/no fade, (3) vocals little loud + more organic.
- Root cause flute: sustained modelled notes gated at written dur with 30ms release (`instrument_engine/render.py _gate`) + 3ms/20ms ramps - measured 50-75dB drops in 100ms at every flute note end, full-level starts. Fix in PRESETS only: `dawn_flute` voice control curve (swell 1.8s, hold, release 5.6-6.9s to -60dB INSIDE buffer) + exciter attacks slowed (jet 0.35s, breath 0.25s); last flute note retimed 52+6.6s (was 54+5, then 52+7 failing stem.edge 375ms trailing). Stem test with project registered: 0 drops >10dB above -45dBFS, stem.edge PASS (trailing -45ms), stem.dropout PASS.
- Ending: score `master.fade_out = 8.0` (engine `fades()` squared ramp over last 8s of delivered file). Measured master tail now: 52.5s -15.6, 55 -21.6, 57 -29.5, 59 -46.2, 60 -88.3 dBFS (old v02 tail sat -15dB to 59s then fell off a cliff). No gate row failed; duration still 60.69s.
- Vocals: mix `gain_staging.ref_by_role` pad -27->-24.5, vocal -21->-19 (adaptive staging lifts choir ~2.5dB vs bed); preset `ethereal_choir` gain -11->-8.5dB, cohesion 0.45->0.32, voices 10->12, breathiness up (air 0.45->0.58, women 0.18->0.28, men 0.22->0.32), vibrato depth/delay/rate varied per layer (air 9c/1.4s/4.4Hz, women 16c/0.9s/5.1Hz, men 12c/1.1s/4.7Hz) so phrases breathe instead of static pad.
- Render `reports/render_v02z_2026-12-12.log`: stem gate 0 FAIL; scoreboard 102 PASS, 9 WARN, 0 FAIL; `PIPELINE COMPLETE -> CERTIFIED PASS` (444.5s) - stereo AND binaural both PASS delivery.true_peak (-1.5dBTP at ceiling, write guard 0.15 works). `imm_kinematics` PASS (3 movers).
- Files: `out/amazon_dawn_ambience_v04.wav` = v05 copy (60.69s, -16.9 LUFS listen.py, -2.5 dBTP) + `out/amazon_dawn_ambience_binaural_v04.wav`. v01/v02 preserved untouched. `listen.py --no-ears` ran (measurements only; ears/earshot NOT run - nothing heard by agent).
- Self-check: pipeline 0 FAIL yes; listen.py measurements yes / ears no (stated); emotion arc advisory WARNs unchanged; director second review still pending (user ears are the review for flute/vocal feel).
"""
open(p,'w',encoding='utf-8').write(txt+add)
print('STATUS appended, len', len(txt+add))
