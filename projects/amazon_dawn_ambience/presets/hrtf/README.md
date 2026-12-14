# This listener's measured head set (optional, recommended for a binaural deliverable)

Put a SOFA or MAT file here (hrir_l / hrir_r / azi / zen for .mat) and name it in the mix preset:

    "immersive": {"hrtf": {"dataset": "<the file name without extension>"}}

A bare name resolves to presets/hrtf/<name>.sofa or .mat in any project, then to the skill's shared
store `<skill>/libs/hrtf/<name>.sofa` (gitignored — no dataset binary is committed); a path is used as given.
Measured-human sets are fetched on demand, md5/sha256-locked, with `python scripts/hrtf_libs.py get h11`
(SADIE II, University of York, Zenodo 12092466; nothing downloads until you run `get`).

This project uses `sadie_h11` (see presets/mix/amazon_dawn_ambience_mix.json, `immersive.hrtf.dataset`):
2114 directions at 44100 Hz, measured 2026-12-13 — centre balance +0.31 dB (the bundled FABIAN dummy
head measured +1.63 dB), ITD at 60 deg 612 us, ILD at 60 deg +15.9 dB, diffuse tilt -0.6 dB.
`symmetrise` stays on, which puts its centre at exactly 0.00 dB.
Measure a set before trusting it: `python scripts/headsets.py measure <name>` reports its centre
balance, the ITD/ILD at 60 deg and its diffuse tilt, and `python scripts/headsets.py list` shows what
is on this machine. The set a render used is recorded in the delivery report.
Without a set of your own the primary set is used: SADIE II subject H11, a measured human head
(University of York, Apache License 2.0), fetched once with `python scripts/hrtf_libs.py get h11`.
When it is not installed, the bundled FABIAN dummy head is used (its centre sits 1.6 dB off-axis,
which is why `immersive.hrtf.symmetrise` exists); `"dataset": "fabian"` pins FABIAN.
