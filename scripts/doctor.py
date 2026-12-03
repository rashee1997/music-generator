# Copyright (C) 2026 rasheedh
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published
# by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/>.

#!/usr/bin/env python3
"""doctor.py - is this machine able to render? One line per problem, each with the command that fixes it.

    python scripts/doctor.py          # exit 0 when nothing blocks a render, 1 when something does

It looks, it never installs and never downloads. FAIL blocks a render; WARN renders with a lower quality or a missing option.
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

NEEDED = [('numpy', 'numpy', 'pip install -r requirements.txt'),
          ('scipy', 'scipy', 'pip install -r requirements.txt'),
          ('soundfile', 'soundfile', 'pip install -r requirements.txt'),
          ('pedalboard', 'pedalboard', 'pip install -r requirements.txt'),
          ('tinysoundfont', 'tinysoundfont', 'pip install tinysoundfont --no-deps (see requirements.txt for why)'),
          ('pretty_midi', 'pretty_midi', 'pip install pretty_midi --no-deps')]


def problems():
    """[(level, message, fix)] in a stable order; empty when the machine is ready."""
    out = []
    if sys.version_info < (3, 10):
        out.append(('FAIL', f'python {sys.version.split()[0]} is older than 3.10', 'use python 3.10 or newer'))
    for mod, label, fix in NEEDED:
        if importlib.util.find_spec(mod) is None:
            out.append(('FAIL', f'{label} is not installed', fix))
    try:
        import envcheck
        for line in envcheck.mismatches():
            out.append(('WARN', line, 'pip install -r requirements.txt (a different version may render differently)'))
    except Exception as ex:                                   # a broken pin file must not hide the other checks
        out.append(('WARN', f'could not compare the pinned packages: {ex}', 'python scripts/envcheck.py'))
    try:
        import soundbank
        cands = ([os.environ['MUSICGEN_SF2']] if os.environ.get('MUSICGEN_SF2') else []) + [
            os.path.join(soundbank.HERE, '..', 'assets', 'soundfonts', soundbank.SF_NAME),
            os.path.join(soundbank.CACHE_DIR, soundbank.SF_NAME)]
        good = [c for c in cands if os.path.exists(c) and soundbank.verify_digest(c) and soundbank._try_load(c)]
        if not good:
            out.append(('WARN', 'the pinned SoundFont is not installed (it is fetched on the first render; offline it falls back '
                                'to the small TimGM6mb bank, noticeably lower quality)',
                        'set MUSICGEN_SF2=/path/to.sf2 or render once with network access'))
    except Exception as ex:
        out.append(('WARN', f'could not check the SoundFont: {ex}', 'python scripts/soundbank.py'))
    try:
        import sfz_libs
        if not sfz_libs.find_engine(None):
            out.append(('WARN', 'the sfizz engine is not installed: SFZ libraries cannot render (SF2 and modelled parts are unaffected)',
                        'python scripts/sfz_libs.py engine --project <project>'))
    except Exception as ex:
        out.append(('WARN', f'could not look for the sfizz engine: {ex}', 'python scripts/sfz_libs.py engine --project <project>'))
    return out


def main():
    found = problems()
    for level, msg, fix in found:
        print(f'{level}  {msg}\n      fix: {fix}')
    if not found:
        print('OK  python, packages, SoundFont and sfizz are all present (nothing here says the render sounds good)')
    sys.exit(1 if any(level == 'FAIL' for level, _, _ in found) else 0)


if __name__ == '__main__':
    main()
