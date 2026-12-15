# This listener's measured head set (optional, recommended for a binaural deliverable)

Put a SOFA or MAT file here (hrir_l / hrir_r / azi / zen for .mat) and name it in the mix preset:

    "immersive": {"hrtf": {"dataset": "<the file name without extension>"}}

A bare name resolves to presets/hrtf/<name>.sofa or .mat in any project; a path is used as given.
Measure a set before trusting it: `python scripts/headsets.py measure <name>` reports its centre
balance, the ITD/ILD at 60 deg and its diffuse tilt, and `python scripts/headsets.py list` shows what
is on this machine. The set a render used is recorded in the delivery report.
Without a set of your own the primary set is used: SADIE II subject H11, a measured human head
(University of York, Apache License 2.0), fetched once with `python scripts/hrtf_libs.py get h11`.
When it is not installed, the bundled FABIAN dummy head is used (its centre sits 1.6 dB off-axis,
which is why `immersive.hrtf.symmetrise` exists); `"dataset": "fabian"` pins FABIAN.
