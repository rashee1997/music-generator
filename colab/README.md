# Render any project on any device, from one file

```
python scripts/export_colab.py <project> [--score <file>] [--format ipynb|py|both] [--out-dir DIR]
```

writes `<project>_colab.ipynb` (Colab: upload it, Run all) and `<project>_colab.py` (anywhere: `python <project>_colab.py`),
plus `<project>_bundle.json` (every file carried, with its hash). Each file holds the whole engine, every preset, the
project's scores, direction sheet and research notes, and `colab/run_all.py`, compressed inside it (about 3.6 MB). No GitHub
clone, no token, no second upload.

One run does: unpack, install `requirements.txt` into a private environment (Colab: its own Python; the pins are relaxed to
`>=` if they fail), install `tinysoundfont`, fetch the SoundFont once, fetch the measured head data (about 150 MB, once) only
when the project is immersive, render with the repository's own `scripts/pipeline.py`, and write `setup.json` next to the
master (machine, package versions, SoundFont hash, step timings, the gate's verdict).

Extra arguments go to `run_all.py`: `--skip-render`, `--attempts N`, `--copy-to <Drive folder>`, `--out-dir`.

What was tested (Linux, Python 3.13 and 3.12, empty folder, no repository):
- `tenkasi_monsoon_canopy`: certified, 101 PASS / 16 WARN / 0 FAIL, about 5 minutes, master within 2e-5 FS of the repo's.
- `western_ghats_sunrise`, `indo_afro_sunrise`: they fail their own preflight and stem gate in the repository too (a bank
  without the round-robin, key-off and microphone sets they declare); the bundle gives the same rows as the repository.
- `ringtone_confluence`: blocked by the project gate (no research note, no gate profile) in the repository too.

Not tested: inside Colab itself, macOS, Windows. CPU only (a GPU result is not bit-identical, so torch is not installed).
Colab's disk is lost when the runtime ends: pass `--copy-to /content/drive/MyDrive/<folder>` after mounting Drive. A bundle
is a snapshot: re-export after any change to the engine or the project. Nothing is auditioned.
