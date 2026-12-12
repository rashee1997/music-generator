#!/usr/bin/env python3
"""timeline_screenshot.py - Playwright screenshot of the Mixer UI timeline, stems fully loaded.

Starts the mixer-ui server (mixer-ui/api/server.py --open <project>) on a free port, opens the
page in headless Chromium at a large viewport (deviceScaleFactor 2), selects the given score,
forces the "Timeline" workspace (whole window = timeline), waits until every track with a stem
has its AudioBuffer decoded (window.__mixer.audio.buffers) AND the timeline rows are drawn, then
captures:

  <out-dir>/timeline_full.png     whole page, fit to the piece (Fit button)
  <out-dir>/timeline_element.png  the #timelinewrap element only (for embedding in a report)
  <out-dir>/timeline_report.json  what was captured: project, score, tracks, buffers, size, fits

Usage (from the skill root, with the project venv that has playwright installed):
  .venv/Scripts/python.exe projects/amazon_dawn_ambience/scripts/timeline_screenshot.py
  .venv/Scripts/python.exe projects/amazon_dawn_ambience/scripts/timeline_screenshot.py \
      --project projects/amazon_dawn_ambience --score main_score_v02.json \
      --out projects/amazon_dawn_ambience/reports --width 2560 --height 1440 --scale 2

The server is started and stopped by this script; nothing is left running. If a server is
already answering on the chosen port it is used as-is (and not stopped), so the script also
works against a server you started yourself.
"""
import argparse
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request

SKILL_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))


def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


def server_up(port, timeout=60.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/projects', timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--project', default='projects/amazon_dawn_ambience', help='project folder (default: this project)')
    ap.add_argument('--score', default='main_score_v02.json', help='score file to select (default: the v02/v04 score)')
    ap.add_argument('--out', default=None, help='output folder (default: <project>/reports)')
    ap.add_argument('--url', default=None, help='use this already-running Mixer URL instead of starting a server')
    ap.add_argument('--width', type=int, default=2560)
    ap.add_argument('--height', type=int, default=1440)
    ap.add_argument('--scale', type=float, default=2.0, help='deviceScaleFactor (2 = retina-quality pixels)')
    ap.add_argument('--timeout', type=float, default=180.0, help='seconds to wait for stems to finish loading')
    a = ap.parse_args()

    project = a.project if os.path.isabs(a.project) else os.path.abspath(os.path.join(SKILL_ROOT, a.project))
    out = a.out or os.path.join(project, 'reports')
    os.makedirs(out, exist_ok=True)

    proc = None
    url = a.url
    if not url:
        port = free_port()
        api = os.path.join(SKILL_ROOT, 'mixer-ui', 'api', 'server.py')
        log = open(os.path.join(out, 'mixer_server.log'), 'w', encoding='utf-8')
        proc = subprocess.Popen([sys.executable, api, '--open', project, '--port', str(port)],
                                cwd=SKILL_ROOT, stdout=log, stderr=subprocess.STDOUT)
        url = f'http://127.0.0.1:{port}/'
        print(f'[screenshot] started mixer server pid={proc.pid} on {url} (log: {os.path.join(out, "mixer_server.log")})')
        if not server_up(port):
            proc.terminate()
            raise SystemExit(f'[screenshot] server did not come up on {url}; see {os.path.join(out, "mixer_server.log")}')

    from playwright.sync_api import sync_playwright

    report = {'project': project, 'score': a.score, 'url': url, 'viewport': [a.width, a.height], 'deviceScaleFactor': a.scale}
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            ctx = browser.new_context(viewport={'width': a.width, 'height': a.height}, device_scale_factor=a.scale)
            page = ctx.new_page()
            errors = []
            page.on('console', lambda m: errors.append(f'{m.type}: {m.text}') if m.type in ('error', 'warning') else None)
            page.on('pageerror', lambda e: errors.append(f'pageerror: {e}'))
            page.on('requestfailed', lambda r: errors.append(f'requestfailed: {r.url} {r.failure}'))

            print(f'[screenshot] opening {url}')
            page.goto(url, wait_until='domcontentloaded', timeout=60_000)

            # the server was started with --open, so the page auto-opens this project (api/startup);
            # wait for the project <select> to know it and the session to arrive.
            page.wait_for_function(
                "() => { const m = window.__mixer; return !!(m && m.st && m.st.S && m.st.S.tracks && m.st.S.tracks.length); }",
                timeout=120_000)
            state = page.evaluate("""() => {
                const m = window.__mixer;
                return { title: m.st.S.title, score_file: m.st.S.score_file,
                         tracks: m.st.S.tracks.map(t => ({name: t.name, stem: !!t.stem, instrument: t.instrument, role: t.role})),
                         duration_s: m.st.S.duration_s };
            }""")
            print('[screenshot] session:', json.dumps(state))

            # select the requested score if it is not the one already loaded
            if state['score_file'] != a.score:
                opts = page.eval_on_selector_all('#score option', 'els => els.map(e => e.value)')
                print(f'[screenshot] selecting score {a.score} (available: {opts})')
                if a.score not in opts:
                    raise SystemExit(f'score {a.score} not offered by the UI: {opts}')
                page.select_option('#score', a.score)
                page.wait_for_function(
                    f"() => window.__mixer && window.__mixer.st.S && window.__mixer.st.S.score_file === {json.dumps(a.score)}",
                    timeout=120_000)
                state = page.evaluate("""() => ({ score_file: window.__mixer.st.S.score_file,
                    tracks: window.__mixer.st.S.tracks.map(t => ({name: t.name, stem: !!t.stem})) })""")
                print('[screenshot] session after score select:', json.dumps(state))

            expected = [t['name'] for t in state['tracks'] if t.get('stem')]
            print(f'[screenshot] waiting for {len(expected)} stem buffers: {expected}')

            # Alt+4 = built-in "Timeline" workspace (stage/issues/dock/strip hidden, timeline fills the window).
            # Done before waiting on the buffers so the canvas is full-size when it draws.
            page.evaluate("""() => {
                localStorage.setItem('mixer.view', JSON.stringify({name: 'timeline', custom: false, dirty: false,
                    stage: 0, issues: 0, strip: 0, dock: 0, tab: 'editor', topF: 0, dockF: 0}));
            }""")
            page.keyboard.press('Alt+4')
            page.wait_for_timeout(400)

            def stems_ready():
                return page.evaluate("""(names) => {
                    const m = window.__mixer;
                    if (!m || !m.audio || !m.audio.buffers) return {ready: false, have: [], missing: names};
                    const have = names.filter(n => m.audio.buffers.has(n));
                    return {ready: have.length === names.length, have,
                            durations: Object.fromEntries(names.filter(n => m.audio.buffers.has(n))
                                .map(n => [n, Math.round(m.audio.buffers.get(n).duration * 10) / 10]))};
                }""", expected)

            deadline = time.time() + a.timeout
            last = None
            while time.time() < deadline:
                last = stems_ready()
                if last['ready']:
                    break
                page.wait_for_timeout(1000)
            if not last or not last['ready']:
                raise SystemExit(f'stems did not finish loading within {a.timeout}s: last={last}')
            print('[screenshot] all stems decoded:', json.dumps(last))

            # timeline rows drawn for every track, then Fit so the whole piece is in view (already fit on load,
            # but the workspace switch resized the canvas: click Fit to be sure, then let it redraw).
            page.wait_for_function(
                f"() => document.querySelectorAll('.tl-names .tl-name').length >= {len(state['tracks'])}",
                timeout=60_000)
            fit = page.locator('.tl-tools button', has_text='Fit')
            if fit.count():
                fit.first.click()
            page.wait_for_timeout(1200)  # let the canvases redraw at the final size

            names = page.eval_on_selector_all('.tl-names .tl-name .tl-nm', 'els => els.map(e => e.textContent.trim())')
            info = page.evaluate("""() => {
                const tl = document.querySelector('#timelinewrap');
                const r = tl.getBoundingClientRect();
                const busy = document.querySelector('#busy');
                return {timeline_rect: [Math.round(r.width), Math.round(r.height)],
                        busy_hidden: !busy || busy.hidden || busy.offsetParent === null,
                        title: document.querySelector('#title').textContent,
                        meta: document.querySelector('#meta').textContent,
                        mode: document.querySelector('#mode').textContent,
                        score_value: document.querySelector('#score').value};
            }""")
            # two animation frames so the playhead/lane canvases have painted the fitted view
            page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")

            full = os.path.join(out, 'timeline_full.png')
            elem = os.path.join(out, 'timeline_element.png')
            page.screenshot(path=full, full_page=False)
            page.locator('#timelinewrap').screenshot(path=elem)
            for f in (full, elem):
                report[os.path.basename(f)] = {'path': f, 'bytes': os.path.getsize(f)}
            report.update({'session': state, 'buffers': last, 'lane_names': names, 'dom': info, 'console': errors[:20]})
            browser.close()
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
            print('[screenshot] mixer server stopped')

    with open(os.path.join(out, 'timeline_report.json'), 'w', encoding='utf-8') as fh:
        json.dump(report, fh, indent=2)
    print('[screenshot] wrote', report['timeline_full.png']['path'], f"({report['timeline_full.png']['bytes']} B)")
    print('[screenshot] wrote', report['timeline_element.png']['path'], f"({report['timeline_element.png']['bytes']} B)")
    print('[screenshot] report:', os.path.join(out, 'timeline_report.json'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
