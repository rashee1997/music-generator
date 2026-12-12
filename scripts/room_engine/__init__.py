# Copyright (C) 2026 rasheedh <rasheedhmech03@gmail.com>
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

"""room_engine - rooms from real to surreal, built from physics.

    materials.py   absorption (angle-dependent) and scattering from how a surface is built
    geometry.py    convex rooms of any shape, a material per face
    tracer.py      stochastic rays + diffuse rain (Rust hot path): energy per band, time and direction
    ism.py         image sources for any convex room, angle-dependent absorption per bounce (Rust hot path)
    late.py        the late field shaped by the traced decay; coupled volumes; surreal physics layers
    outdoor.py     ground impedance, refraction, turbulence and distant reflectors: outdoor.apply(x, sr, cfg)

spatial_hrtf/room.py hands any geometry with `engine: "physical"` (or a non-box shape, `physics`, `coupled`) here;
see references/spatial/room-engine.md.
"""
