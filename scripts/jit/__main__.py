"""python -m jit info | warm   (from scripts/)"""
import sys
import time

from . import info, available
from . import kernels

cmd = sys.argv[1] if len(sys.argv) > 1 else 'info'
if cmd == 'info':
    print(info())
elif cmd == 'warm':
    t = time.perf_counter()
    print('compiled' if kernels.warm() else 'numba not available', f'{time.perf_counter() - t:.1f}s')
else:
    sys.exit('usage: python -m jit info|warm')
