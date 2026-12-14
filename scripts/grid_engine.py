"""grid_engine.py - Modular DSP Grid ("The Grid") compiler and evaluator."""
import math
import os
import sys

import numpy as np

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

import schema_check  # noqa: E402

SCHEMA_PATH = os.path.join(_ROOT, 'references', 'schemas', 'grid.schema.json')

OPCODES = {
    'in': 0, 'const': 1, 'osc_sin': 2, 'osc_saw': 3, 'svf_lp': 4,
    'add': 5, 'mul': 6, 'mix': 7, 'tanh': 8, 'z1_read': 9, 'z1_write': 10, 'out': 11,
}


def compile_graph(graph):
    """Validate and topologically sort a Grid graph into flat VM instruction lists."""
    probs = schema_check.validate(graph, SCHEMA_PATH)
    if probs:
        raise ValueError('; '.join(f'{p}: {m}' if isinstance(x, tuple) else str(x) for x in probs for p, m in ([x] if isinstance(x, tuple) else [('', x)])))
    nodes = {n['id']: n for n in graph['nodes']}
    edges = graph.get('edges') or []
    deps = {nid: set() for nid in nodes}
    in_edge = {}
    for e in edges:
        src, dst = e['from'], e['to']
        if src not in nodes or dst not in nodes:
            raise ValueError(f'edge {src} -> {dst}: unknown node')
        port = int(e.get('port', 0))
        in_edge[(dst, port)] = src
        if nodes[dst]['type'] != 'z1_write':
            deps[dst].add(src)

    # Topological sort (Kahn's algorithm)
    order = []
    ready = [nid for nid, d in deps.items() if not d]
    while ready:
        cur = ready.pop(0)
        order.append(cur)
        for nid, d in deps.items():
            if cur in d:
                d.remove(cur)
                if not d:
                    ready.append(nid)
    if len(order) != len(nodes):
        raise ValueError('grid graph contains a cycle without z1_write/z1_read delay')

    reg_of = {nid: idx for idx, nid in enumerate(order)}
    ops, dsts, arg_a, arg_b, p0, p1 = [], [], [], [], [], []
    for nid in order:
        nd = nodes[nid]
        op = OPCODES[nd['type']]
        ops.append(op)
        dsts.append(reg_of[nid])
        arg_a.append(reg_of.get(in_edge.get((nid, 0)), 0))
        arg_b.append(reg_of.get(in_edge.get((nid, 1)), 0))
        p0.append(float(nd.get('p0', 0.0)))
        p1.append(float(nd.get('p1', 0.0)))
    return dict(ops=ops, dsts=dsts, arg_a=arg_a, arg_b=arg_b, p0=p0, p1=p1, n_regs=len(order))


def render_grid(graph, input_signal=None, n=44100, sr=44100.0):
    """Compile and evaluate a Grid graph on `input_signal` (or `n` zeros) -> float32 (n,)."""
    prog = compile_graph(graph)
    inp = np.zeros(int(n), dtype=np.float64) if input_signal is None else np.asarray(input_signal, dtype=np.float64)
    try:
        import musicgen_dsp_rs as _rs
        if hasattr(_rs, 'grid_eval_f64'):
            y = _rs.grid_eval_f64(prog['ops'], prog['dsts'], prog['arg_a'], prog['arg_b'],
                                  prog['p0'], prog['p1'], prog['n_regs'], np.ascontiguousarray(inp), float(sr))
            return np.asarray(y, dtype=np.float32)
    except Exception:
        pass
    # Pure Python fallback
    m = len(prog['ops'])
    regs = [0.0] * max(1, prog['n_regs'])
    phases = [0.0] * m
    out = np.zeros(len(inp), dtype=np.float32)
    for i, x_in in enumerate(inp):
        ys = 0.0
        for pc in range(m):
            op, d, a, b = prog['ops'][pc], prog['dsts'][pc], prog['arg_a'][pc], prog['arg_b'][pc]
            p0, p1 = prog['p0'][pc], prog['p1'][pc]
            if op == 0:
                regs[d] = float(x_in)
            elif op == 1:
                regs[d] = p0
            elif op == 2:
                freq = max(0.01, min(0.45 * sr, p0 + regs[a] * p1))
                phases[pc] = (phases[pc] + 2.0 * math.pi * freq / sr) % (2.0 * math.pi)
                regs[d] = math.sin(phases[pc])
            elif op == 3:
                freq = max(0.01, min(0.45 * sr, p0 + regs[a] * p1))
                phases[pc] = (phases[pc] + freq / sr) % 1.0
                regs[d] = 2.0 * phases[pc] - 1.0
            elif op == 5:
                regs[d] = regs[a] + regs[b]
            elif op == 6:
                regs[d] = regs[a] * regs[b]
            elif op == 7:
                regs[d] = regs[a] * (1.0 - p0) + regs[b] * p0
            elif op == 8:
                regs[d] = math.tanh(regs[a] * p0)
            elif op == 11:
                ys = regs[a]
        out[i] = ys
    return out
