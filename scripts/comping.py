"""comping.py - Take-lane swipe-comping across recorded/rendered takes."""


def compile_comp(takes, comp_regions):
    """Assemble one composite note list from `takes` (`[[note, ...], ...]`) and `comp_regions` (`[[start_b, end_b, take_idx], ...]`)."""
    if not takes or not comp_regions:
        return []
    out = []
    for reg in sorted(comp_regions, key=lambda r: float(r[0])):
        s_b, e_b, tidx = float(reg[0]), float(reg[1]), int(reg[2])
        if tidx < 0 or tidx >= len(takes) or e_b <= s_b:
            continue
        for n in takes[tidx]:
            nt = float(n['t'])
            nd = float(n.get('d', 0.5))
            if nt >= s_b - 1e-6 and nt < e_b - 1e-6:
                clipped_d = min(nd, e_b - nt)
                if clipped_d > 1e-4:
                    out.append(dict(n, t=round(nt, 4), d=round(clipped_d, 4)))
    out.sort(key=lambda x: float(x['t']))
    return out
