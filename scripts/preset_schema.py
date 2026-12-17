"""preset_schema.py - the small shared core every engine's preset validator uses.

Each engine keeps its own schema data (its key sets, its number table, its defaults) and its own
messages; this module only holds the checks that were copied engine to engine:

    num(v)                                   a finite number, not a bool
    unknown(where, given, known, out, ...)    keys an engine does not read, as one sentence each
    check_value(where, v, lo, hi, unit, out)  a bounded number, refused (never clamped) by default
    fields(kind)                             a kind's declared fields, for the AI guides (mixer-ui/api/guides.py)

`policy` says how an unknown key is treated, because the engines truly differ: "error" refuses it
(instruments, fx, sfx, biome), "warn" reports it and carries on (vocals, environment layers), "ignore"
leaves it alone (spaces, a voice preset's top level). A guide must state the same policy the check uses.

Nothing here imports an engine, and no engine imports another engine: each imports this.
"""
import math

POLICIES = ('error', 'warn', 'ignore')

# kind -> list of field dicts (path, type, range, default, unit, doc), filled by the engines that opt in
_FIELDS = {}


def num(v):
    """A finite real number (int or float), never a bool."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def unknown(where, given, known, out, policy='error', label='unknown key'):
    """Report the keys of `given` that are not in `known`.

    error  -> "unknown key" (a refusal)
    warn   -> "unknown key ... (ignored)" (a warning)
    ignore -> nothing
    """
    if policy == 'ignore':
        return out
    tail = '' if policy == 'error' else ' (ignored)'
    for k in given:
        if k in known:
            continue
        out.append(f'{where}: {label} "{k}" (known: {", ".join(sorted(known)) or "none"}){tail}')
    return out


def check_value(where, v, lo, hi, unit=None, out=None, policy='error'):
    """Check one number against [lo, hi]; appends one sentence and returns False when it is wrong.

    The message is the same shape the engines already print, so migrating a check keeps its text:
    "where: needs a number (unit), got v" or "where=v: outside lo to hi unit".
    """
    out = [] if out is None else out
    u = f' ({unit})' if unit else ''
    if not num(v):
        out.append(f'{where}: needs a number{u}, got {v!r}')
        return False
    if not lo <= v <= hi:
        out.append(f'{where}={v}: outside {lo:g} to {hi:g}{u}')
        return False
    return True


def register_fields(kind, rows):
    """An engine declares what its kind accepts (called once, at import of its schema module)."""
    _FIELDS[kind] = list(rows)


def fields(kind):
    """The declared fields of a kind, as dictionaries; empty when the engine has not opted in yet."""
    return list(_FIELDS.get(kind, ()))
