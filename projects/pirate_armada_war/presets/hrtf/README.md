# This listener's measured head set (optional, recommended for a binaural deliverable)

Put a SOFA or MAT file here (hrir_l / hrir_r / azi / zen for .mat) and name it in the mix preset:

    "immersive": {"hrtf": {"dataset": "<the file name without extension>"}}

A bare name resolves to presets/hrtf/<name>.sofa or .mat in any project; a path is used as given.
Measure a set before trusting it: `python scripts/headsets.py measure <name>` reports its centre
balance, the ITD/ILD at 60 deg and its diffuse tilt, and `python scripts/headsets.py list` shows what
is on this machine. The set a render used is recorded in the delivery report.
Without a set of your own the bundled FABIAN set is used (a dummy head: its centre sits 1.6 dB
off-axis, which is why `immersive.hrtf.symmetrise` exists).
