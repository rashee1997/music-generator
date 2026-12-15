"""The UI bridge: lets a program outside the page (an AI panel, a script, a test) drive the open mixer page.

The page registers its commands (web/js/control.js) and asks this module for work; a caller posts a command and,
if it wants, waits for the page's answer. Nothing is stored on disk and nothing here touches a project: the page
runs every command through the same functions its own buttons use.

  page    POST /api/ui/hello   {client, title, commands}     say hello, list what it offers
          GET  /api/ui/next?client=&wait=25                   wait for the next command (null when none came)
          POST /api/ui/done    {client, id, ok, result|error} hand back the answer
  caller  GET  /api/ui/clients                                open pages, newest first
          GET  /api/ui/commands[?client=]                     what a page offers (the newest page by default)
          POST /api/ui/command {name, args, client?, wait?}   queue a command; with wait (seconds, up to 60) the
                                                              answer comes back in the same response
          GET  /api/ui/result/<id>[?wait=]                    the answer of a command queued without waiting
          GET  /api/ui/schema                                 the command schema (web/js/wiring/command-schema.json):
                                                              envelope, parameter paths and the param/automation/fx commands

The server only listens on loopback names and refuses cross-origin requests, so only programs on this machine
reach the bridge, the same as every other route of the API.
"""
import itertools
import json
import os
import threading
import time

STALE_S = 90            # a page that has not asked for work this long is gone
MAX_WAIT_S = 60
MAX_RESULTS = 256

_lock = threading.Condition()
_clients = {}           # client -> {title, commands, seen, queue: [job]}
_results = {}           # id -> {ok, result|error, client, name, at}
_ids = itertools.count(1)
SCHEMA = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'web', 'js', 'wiring', 'command-schema.json')


def schema():
    """The command schema file, read fresh (it is small) so an edit shows without a restart."""
    with open(SCHEMA, encoding='utf-8') as f:
        return json.load(f)


def _now():
    return time.monotonic()


def _prune():
    t = _now()
    for c in [c for c, v in _clients.items() if t - v['seen'] > STALE_S]:
        _clients.pop(c, None)
    if len(_results) > MAX_RESULTS:
        for k in sorted(_results, key=lambda k: _results[k]['at'])[:len(_results) - MAX_RESULTS]:
            _results.pop(k, None)


def _client_id(v):
    v = str(v or '')
    if not v or len(v) > 64 or not all(ch.isalnum() or ch in '-_' for ch in v):
        raise ValueError('client must be a short id of letters, digits, - or _')
    return v


def _wait_s(v, cap):
    try:
        return max(0.0, min(float(v or 0), cap))
    except (TypeError, ValueError):
        raise ValueError('wait must be a number of seconds')


def hello(body):
    c = _client_id(body.get('client'))
    cmds = body.get('commands') or []
    if not isinstance(cmds, list):
        raise ValueError('commands must be a list')
    with _lock:
        cur = _clients.setdefault(c, dict(queue=[], born=_now()))
        cur.update(title=str(body.get('title') or '')[:200], commands=cmds, seen=_now())
        _prune()
        _lock.notify_all()
    return dict(ok=True, client=c)


def clients():
    with _lock:
        _prune()
        rows = sorted(_clients.items(), key=lambda kv: -kv[1]['born'])
        return dict(clients=[dict(client=c, title=v.get('title', ''), commands=len(v.get('commands') or []),
                                  queued=len(v['queue']), idle_s=round(_now() - v['seen'], 1)) for c, v in rows])


def _pick(client):
    if client:
        c = _client_id(client)
        if c not in _clients:
            raise KeyError(f'no open mixer page with client {c}')
        return c
    if not _clients:
        raise KeyError('no mixer page is open (open the mixer in a browser first)')
    return max(_clients, key=lambda k: _clients[k]['born'])


def commands(client=None):
    with _lock:
        _prune()
        c = _pick(client)
        return dict(client=c, commands=_clients[c].get('commands') or [])


def command(body):
    name = body.get('name')
    if not isinstance(name, str) or not name:
        raise ValueError('name is required')
    args = body.get('args') or {}
    if not isinstance(args, dict):
        raise ValueError('args must be an object')
    wait = _wait_s(body.get('wait'), MAX_WAIT_S)
    with _lock:
        _prune()
        c = _pick(body.get('client'))
        known = {x.get('name') for x in _clients[c].get('commands') or [] if isinstance(x, dict)}
        if known and name not in known:
            raise KeyError(f'the page has no command {name} (GET /api/ui/commands lists them)')
        jid = f'j{next(_ids)}'
        _clients[c]['queue'].append(dict(id=jid, name=name, args=args))
        _lock.notify_all()
        if not wait:
            return dict(id=jid, client=c, queued=True)
        end = _now() + wait
        while jid not in _results and _now() < end:
            _lock.wait(end - _now())
        if jid not in _results:
            return dict(id=jid, client=c, queued=True, timed_out=True)
        return dict(id=jid, client=c, **_public(_results[jid]))


def _public(r):
    return {k: r[k] for k in ('ok', 'result', 'error') if k in r}


def next_job(client, wait):
    c = _client_id(client)
    wait = _wait_s(wait, 30)
    with _lock:
        if c not in _clients:                  # the server restarted: the page says hello again
            raise KeyError(f'no open mixer page with client {c}')
        end = _now() + wait
        while True:
            _clients[c]['seen'] = _now()
            if _clients[c]['queue']:
                return _clients[c]['queue'].pop(0)
            left = end - _now()
            if left <= 0:
                return None
            _lock.wait(left)
            if c not in _clients:
                raise KeyError(f'no open mixer page with client {c}')


def done(body):
    c = _client_id(body.get('client'))
    jid = str(body.get('id') or '')
    if not jid:
        raise ValueError('id is required')
    r = dict(ok=bool(body.get('ok')), client=c, at=_now())
    if r['ok']:
        r['result'] = body.get('result')
    else:
        r['error'] = str(body.get('error') or 'the command failed')[:2000]
    with _lock:
        _results[jid] = r
        if c in _clients:
            _clients[c]['seen'] = _now()
        _prune()
        _lock.notify_all()
    return dict(ok=True)


def result(jid, wait):
    wait = _wait_s(wait, MAX_WAIT_S)
    with _lock:
        end = _now() + wait
        while jid not in _results and _now() < end:
            _lock.wait(end - _now())
        if jid not in _results:
            return dict(id=jid, pending=True)
        return dict(id=jid, **_public(_results[jid]))


def get(parts, q):
    """GET /api/ui/...; parts start after 'ui'."""
    first = lambda k: (q.get(k) or [None])[0]
    if parts == ['clients']:
        return clients()
    if parts == ['commands']:
        return commands(first('client'))
    if parts == ['schema']:
        return schema()
    if parts == ['next']:
        return next_job(first('client'), first('wait'))
    if len(parts) == 2 and parts[0] == 'result':
        return result(parts[1], first('wait'))
    raise KeyError('no such UI bridge route')


def post(parts, body):
    if parts == ['hello']:
        return hello(body)
    if parts == ['command']:
        return command(body)
    if parts == ['done']:
        return done(body)
    raise KeyError('no such UI bridge route')
