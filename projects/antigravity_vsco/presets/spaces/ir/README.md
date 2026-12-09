# Measured room impulse response

`detmold_konzerthaus_seat163_symphonic.wav` is derived from the **Open Database of Spatial Room Impulse Responses at
Detmold University of Music** (DetmoldSRIR v01), Zenodo record 4116247, https://zenodo.org/records/4116247,
licensed **CC BY 4.0** (https://creativecommons.org/licenses/by/4.0/).

Source file: `SetA_SingleSources/Data/KonzertHaus/OpenArray/ArtificialReverb/C1S1R2_RevC3.wav`
- Detmold Konzerthaus (about 600 seats), source S1 on stage (Neumann KH120 A, flat), receiver R2 at seat 163
  (19 m from the front), no music stand.
- Condition RevC3 "Sinfonieorchester (2 s)": the hall's own electronic reverberation enhancement (SIAP) at its
  symphony-orchestra preset. Measured here: T30 2.10 s broadband; octave bands 125 Hz 1.09 s, 250 Hz 2.15 s,
  500 Hz 2.07 s, 1 kHz 2.19 s, 2 kHz 1.99 s, 4 kHz 1.52 s.

Changes made (scripts/helpers/ir_convert.py): the six omni capsules (10 cm open array) were decoded to a first-order
virtual cardioid pair (W +/- Y, Y the integrated left-right gradient, width 1.0), high-passed at 30 Hz, peak-normalised
to -6 dBFS, cut to 4.0 s with a 50 ms fade, and written as 24-bit PCM at 48 kHz. L/R tail correlation 0.58 (the
gradient estimate loses level above about 1.7 kHz, so the top of the tail is narrower than a real spaced pair's).
The renderer removes the direct sound and the measurement's noise floor at load time (scripts/mix_engine/measured_ir.py).

Attribution: "Detmold SRIR database, Detmold University of Music / Erich Thienhaus Institute, CC BY 4.0", changes
as listed above.
