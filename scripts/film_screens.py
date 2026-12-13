#!/usr/bin/env python3
"""film_screens.py - Playwright screenshots of the mixer's Film workspace (picture, Picture tab, Spotting tab,
program strip) at a desktop, a laptop and a phone size.

Without --film it builds a small demo film first, in a temp folder: setup_project.py --new-film with two cues, a
20 s test picture with a voice-like guide sound (ffmpeg testsrc2 and tone bursts), the picture added and analysed
through the mixer's own API, and the two cues spotted on the reel. With --film it uses that film folder as it is.

It starts mixer-ui/api/server.py on a free port (and stops it), opens the page in headless Chromium, switches to
the Film workspace (Alt+5) and saves:

  <out>/<size>_film.png       the whole page in the Film workspace
  <out>/<size>_picture.png    the Picture tab (lanes, cut review, hit review)
  <out>/<size>_spotting.png   the Spotting tab (reel strip and cue sheet)
  <out>/<size>_program.png    the program strip after "Listen as the program"
  <out>/report.json           what was captured, and any page errors

Needs ffmpeg and ffprobe on the PATH, and Playwright with Chromium in the venv:
  .venv/Scripts/python.exe -m pip install playwright
  .venv/Scripts/python.exe -m playwright install chromium
  .venv/Scripts/python.exe scripts/film_screens.py --out reports/film_screens

--no-browser builds the demo and leaves the server running until Ctrl+C, so the page can be opened by hand.
"""
import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SIZES = {'desktop': (1920, 1080), 'laptop': (1280, 800), 'phone': (390, 844)}


def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


def call(port, method, path, body=None, timeout=60):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', data=data, method=method,
                                 headers={'Content-Type': 'application/json'} if data else {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read() or b'null')


def wait_up(port, timeout=60.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            call(port, 'GET', '/api/projects', timeout=2)
            return True
        except Exception:
            time.sleep(0.5)
    return False


def wait_job(port, job, timeout=900):
    deadline = time.time() + timeout
    while job.get('state') == 'running' and time.time() < deadline:
        time.sleep(1)
        job = call(port, 'GET', f'/api/jobs/{job["id"]}')
    if job.get('state') != 'done':
        raise SystemExit('the picture analysis did not finish:\n' + '\n'.join((job.get('log') or [])[-20:]))
    return job


def demo_film(tmp):
    """A two-cue film and a 20 s test picture with a voice-like guide (1 s tone bursts)."""
    fdir = os.path.join(tmp, 'demo_film')
    subprocess.run([sys.executable, os.path.join(ROOT, 'scripts', 'setup_project.py'), '--new-film', fdir,
                    '--title', 'Demo Film', '--fps', '24', '--cues', '1m1,1m2'], check=True, cwd=ROOT)
    video = os.path.join(tmp, 'demo_picture.mp4')
    voice = "0.2*sin(2*PI*220*t)*lt(mod(t,2),1)+0.1*sin(2*PI*660*t)*lt(mod(t,2),1)"
    subprocess.run(['ffmpeg', '-y', '-hide_banner', '-v', 'error', '-nostdin',
                    '-f', 'lavfi', '-i', 'testsrc2=s=640x360:r=24:d=20',
                    '-f', 'lavfi', '-i', f"aevalsrc='{voice}':s=48000:d=20",
                    '-c:v', 'libx264', '-g', '48', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest',
                    '-timecode', '01:00:00:00', video], check=True)
    return fdir, video


def pid_of(port, cue_dir):
    want = os.path.abspath(cue_dir)
    for p in call(port, 'GET', '/api/projects'):
        if os.path.abspath(p.get('path') or '') == want:
            return p['id']
    raise SystemExit(f'the mixer does not list {cue_dir}')


def shoot(port, pid, out, sizes):
    from playwright.sync_api import sync_playwright
    report = dict(pid=pid, shots=[], errors=[])
    url = f'http://127.0.0.1:{port}/?project={pid}'
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=['--autoplay-policy=no-user-gesture-required'])
        for name in sizes:
            w, h = SIZES[name]
            page = browser.new_page(viewport=dict(width=w, height=h), device_scale_factor=2 if name == 'phone' else 1)
            page.on('pageerror', lambda e, n=name: report['errors'].append(f'{n}: {e}'))
            page.goto(url)
            page.wait_for_function('() => window.__mixer && document.querySelector("#title")?.textContent', timeout=60000)
            page.keyboard.press('Alt+5')
            page.wait_for_selector('#filmwrap:not([hidden])', timeout=30000)
            page.wait_for_timeout(1500)

            def save(tag):
                path = os.path.join(out, f'{name}_{tag}.png')
                page.screenshot(path=path, full_page=True)
                report['shots'].append(path)

            save('film')
            for tab in ('picture', 'spotting'):
                b = page.locator(f'.dock-tabs button[data-tab="{tab}"]')
                if b.count() and b.first.is_visible():
                    b.first.click()
                    page.wait_for_timeout(1000)
                    save(tab)
            listen = page.get_by_role('button', name='Listen as the program')
            if listen.count() and listen.first.is_visible():
                listen.first.click()
                page.wait_for_timeout(4000)
                page.keyboard.press('Space')            # play a few seconds so the meters move
                page.wait_for_timeout(4000)
                page.keyboard.press('Space')
                save('program')
            page.close()
        browser.close()
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--film', help='a film folder to show (default: build a demo film in a temp folder)')
    ap.add_argument('--cue', default=None, help='which cue to open (default: the first)')
    ap.add_argument('--out', default=os.path.join(ROOT, 'reports', 'film_screens'), help='where the PNGs go')
    ap.add_argument('--sizes', default='desktop,laptop,phone', help=f'any of {",".join(SIZES)}')
    ap.add_argument('--no-browser', action='store_true', help='build and serve only, until Ctrl+C')
    a = ap.parse_args()
    for tool in ('ffmpeg', 'ffprobe'):
        if not shutil.which(tool):
            raise SystemExit(f'{tool} is not on the PATH')
    sizes = [s.strip() for s in a.sizes.split(',') if s.strip()]
    bad = [s for s in sizes if s not in SIZES]
    if bad:
        raise SystemExit(f'unknown size {bad}; choose from {list(SIZES)}')

    tmp = tempfile.mkdtemp(prefix='film_screens_')
    if a.film:
        fdir, video = os.path.abspath(a.film), None
    else:
        fdir, video = demo_film(tmp)
    sys.path.insert(0, os.path.join(ROOT, 'scripts'))
    import film_layout
    cues = film_layout.cue_dirs(fdir)
    if not cues:
        raise SystemExit(f'{fdir} has no cues')
    cue = next((c for c in cues if os.path.basename(c) == a.cue), cues[0]) if a.cue else cues[0]

    port = free_port()
    srv = subprocess.Popen([sys.executable, os.path.join(ROOT, 'mixer-ui', 'api', 'server.py'), '--port', str(port),
                            '--projects', os.path.dirname(fdir), '--open', fdir, '--no-state'], cwd=ROOT)
    try:
        if not wait_up(port):
            raise SystemExit('the mixer server did not start')
        pid = pid_of(port, cue)
        if video:
            print('analysing the demo picture (a minute or two)...')
            wait_job(port, call(port, 'POST', f'/api/project/{pid}/picture/add', dict(path=video)))
            call(port, 'POST', f'/api/project/{pid}/spotting', dict(cues=[
                dict(id='1m1', title='Opening', in_s=0, out_s=9, no_music=[[6, 7]]),
                dict(id='1m2', title='The chase', in_s=10, out_s=20)]))
            wait_job(port, call(port, 'POST', f'/api/project/{pid}/picture/analyse'))
        if a.no_browser:
            print(f'open http://127.0.0.1:{port}/?project={pid} and press Alt+5; Ctrl+C to stop')
            srv.wait()
            return
        os.makedirs(a.out, exist_ok=True)
        report = shoot(port, pid, a.out, sizes)
        report.update(film=fdir, cue=os.path.basename(cue))
        with open(os.path.join(a.out, 'report.json'), 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2)
        print(f'{len(report["shots"])} screenshots in {a.out}')
        for e in report['errors']:
            print('page error:', e)
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=10)
        except subprocess.TimeoutExpired:
            srv.kill()
        if not a.film:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    main()
