---
title: Setup
summary: One-time environment setup: the venv, the SoundFont and what each install buys.
tags: [setup, install, venv, soundfont, environment]
load_when:
  - a fresh machine
  - a dependency is missing
---

# One-time setup (venv, SoundFont)


## One-time setup

One command, from the skill folder:

```bash
python3 scripts/setup_project.py          # core: .venv, packages, SoundFont, smoke test
```
The script uses uv, which is quick to install (`pip install uv`). Without uv it uses
`python -m venv` and pip. Then use the environment: `source .venv/bin/activate` (Windows: `.venv\Scripts\activate`), or
call `.venv/bin/python` directly.

What gets installed, and where it is pinned:
- `requirements.txt`: the core packages, pinned to the versions tested here. The script installs tinysoundfont with
  `--no-deps` as well.
- The SoundFont (GeneralUser GS, about 32 MB) goes to `~/.cache/music-generator`. Set `MUSICGEN_SF2=/path/bank.sf2` to
  use another bank.

