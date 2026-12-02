# Rendering in Colab

1. Open `colab/render.ipynb` in Colab (File > Open notebook > GitHub, or upload it).
2. If the repository is private, add a Colab Secret `GITHUB_TOKEN` (a read-only token) and allow notebook access.
3. Run the cells in order. The pipeline is the repo's own `scripts/pipeline.py`; presets, scores and direction sheets come from the clone.

`colab/setup_colab.sh` installs `requirements.txt` (relaxing the `==` pins to `>=` if the pinned install fails on Colab's Python), `tinysoundfont` (`--no-deps`), ffmpeg, and fetches the SoundFont once. It also works on any fresh Linux machine: `bash colab/setup_colab.sh`.

Limits, stated so they are not assumed:
- CPU only. `scripts/compute.py` may use a GPU when torch is installed, but a GPU result is not bit-identical to a CPU one, so the notebook does not install torch.
- Colab's disk is lost when the runtime ends: the last cell copies `out/` to Google Drive.
- Tested on a fresh Python 3.12 environment on Linux; not run inside Colab itself.
- The notebook reports the gate's numbers. Nothing is auditioned.
