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


# project extension files: presets/<kind>/_fields.json, one per kind, read from the project roots in order.
# The leading "_" keeps them out of presets.load (whose files are presets, by name). A project may add fields
# (documented, with an AI guide) that the engine already reads; it cannot make an unread key render.
EXTENSION_FILE = '_fields.json'
_EXTENSIONS = {}          # (kind, root) -> (path, mtime_ns, size) signature, so an edit is re-read


def _project_roots():
    try:
        import presets
        return list(getattr(presets, 'PROJECT_ROOTS', []) or [])
    except Exception:
        return []


def _extension_rows(kind, root):
    import json
    import os
    path = os.path.join(root, kind, EXTENSION_FILE)
    try:
        st = os.stat(path)
    except OSError:
        _EXTENSIONS.pop((kind, root), None)
        return []
    sig = (path, st.st_mtime_ns, st.st_size)
    if _EXTENSIONS.get((kind, root)) == sig:
        return _EXTENSIONS[(kind, root, 'rows')]
    try:
        with open(path, encoding='utf-8') as fh:
            data = json.load(fh)
        rows = data.get('fields') if isinstance(data, dict) else data
        rows = [dict(r) for r in rows if isinstance(r, dict) and r.get('path')] if isinstance(rows, list) else []
    except Exception:
        rows = []
    _EXTENSIONS[(kind, root)] = sig
    _EXTENSIONS[(kind, root, 'rows')] = rows
    return rows


_SHIPPED = {}             # kind -> rows read from its shipped presets (they do not change while the process runs)
_JSON_TYPES = ((bool, 'boolean'), ((int, float), 'number'), (str, 'string'), (list, 'array'), (dict, 'object'))


def _json_type(v):
    for t, name in _JSON_TYPES:
        if isinstance(v, t):
            return name
    return 'any'


def _shipped_rows(kind):
    """For a kind no engine has declared yet: its required keys (presets.KINDS), then every top-level key its shipped
    presets carry, each with the JSON type it holds. A list of what the shipped data really uses, never a promise of
    more; an engine's own register_fields replaces it."""
    if kind in _SHIPPED:
        return _SHIPPED[kind]
    rows = []
    try:
        import presets
        spec = presets.KINDS.get(kind)
        if spec is not None:
            required = list(spec.get('required') or [])
            seen = {}
            for preset in presets.load(kind, only=[presets.SKILL_PRESETS]).values():
                for k, v in (preset or {}).items():
                    if not str(k).startswith('_'):
                        seen.setdefault(k, set()).add(_json_type(v))
            for k in required + sorted(k for k in seen if k not in required):
                types = sorted(seen.get(k) or ())
                rows.append(dict(path=k, type=types[0] if len(types) == 1 else 'any', required=k in required,
                                 doc='required' if k in required else 'carried by a shipped preset',
                                 source='shipped presets'))
    except Exception:
        rows = []
    _SHIPPED[kind] = rows
    return rows


def _engine_rows(kind):
    rows = _FIELDS.get(kind)
    return list(rows) if rows else list(_shipped_rows(kind))


def declared(kind):
    """The engine's own declaration for a kind (without any project extension), for a check that compares them.
    A kind no engine has declared answers with the keys its shipped presets carry."""
    return _engine_rows(kind)


def fields(kind):
    """The declared fields of a kind, as dictionaries: the engine's rows (or, until an engine declares them, the keys
    its shipped presets carry), then each project root's extension (presets/<kind>/_fields.json, later roots winning
    a path). Empty when nothing is declared and nothing is shipped."""
    rows = {r.get('path'): r for r in _engine_rows(kind) if isinstance(r, dict) and r.get('path')}
    for root in _project_roots():
        for r in _extension_rows(kind, root):
            rows[r['path']] = r
    return list(rows.values())


def project_guide(kind):
    """The `for_an_ai` lines a project's own presets/<kind>/_fields.json adds (a project teaching its own
    vocabulary), or [] when it adds none. Project roots are read in order, so the latest project's lines win."""
    out = []
    for root in _project_roots():
        import json
        import os
        try:
            with open(os.path.join(root, kind, EXTENSION_FILE), encoding='utf-8') as fh:
                data = json.load(fh)
        except Exception:
            continue
        if isinstance(data, dict) and data.get('for_an_ai'):
            g = data['for_an_ai']
            out = g.splitlines() if isinstance(g, str) else [str(x) for x in g]
    return out
