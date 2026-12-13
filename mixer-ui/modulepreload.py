"""Keep index.html's <link rel="modulepreload"> list equal to the modules app.js imports (directly or not), so the
browser fetches them all at once instead of discovering them one import level at a time.

    python mixer-ui/modulepreload.py           rewrite the list
    python mixer-ui/modulepreload.py --check   exit 1 when the list is out of date (tests/test_mixer_control.py)
"""
import os
import re
import sys

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'web')
START, END = '<!-- modulepreload: start', '<!-- modulepreload: end -->'
IMPORT = re.compile(r"^\s*import\s[^;]*?from\s+'(\.[^']+)'|^\s*import\s+'(\.[^']+)'", re.M)


def modules(entry='js/app.js'):
    seen, queue = [], [entry]
    while queue:
        f = queue.pop(0)
        if f in seen:
            continue
        seen.append(f)
        with open(os.path.join(WEB, f), encoding='utf-8') as fh:
            src = fh.read()
        for m in IMPORT.finditer(src):
            p = os.path.normpath(os.path.join(os.path.dirname(f), m.group(1) or m.group(2))).replace(os.sep, '/')
            if p not in seen:
                queue.append(p)
    return seen


def block():
    note = ('<!-- modulepreload: start (every module app.js imports, fetched in parallel; '
            'python mixer-ui/modulepreload.py keeps it current) -->')
    return '\n'.join([note, *(f'<link rel="modulepreload" href="{p}">' for p in modules()), END])


def main(argv):
    path = os.path.join(WEB, 'index.html')
    with open(path, encoding='utf-8') as fh:
        html = fh.read()
    a, b = html.find(START), html.find(END)
    if a < 0 or b < 0:
        sys.exit('index.html has no modulepreload block')
    new = html[:a] + block() + html[b + len(END):]
    if '--check' in argv:
        return 0 if new == html else 1
    with open(path, 'w', encoding='utf-8') as fh:
        fh.write(new)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
