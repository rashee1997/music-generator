// pitch_mpe_demo.mjs - a Playwright run of the mixer page on a demo project, for the two features in PR #99 and #100.
//
//   node tests/ui/pitch_mpe_demo.mjs             (MIXER_URL to point at another server, default http://127.0.0.1:8799)
//
// What it does, in the page a person uses:
//   1. opens the demo project and waits for the session
//   2. FX tab: adds `pitch_correct` from the effect list, sets mode to robotic, names the chain, saves it.
//      Checks the file the save wrote on disk (type, mode, time range inside the piece).
//   3. imports the demo MPE take through the MIDI import dialog (the file input the button opens), then checks
//      that the notes of the imported part carry their `mpe` curves, in the page and in the score on disk.
// Screenshots and a JSON report go to tests/artifacts/pitch_mpe/.
//
// The render is the truth for audio: this run proves the page offers the controls and that the project files
// receive what was asked. It cannot hear the correction or play the bends.
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { chromium } from 'playwright';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '..', '..');
const OUT = path.join(ROOT, 'tests', 'artifacts', 'pitch_mpe');
const BASE = process.env.MIXER_URL || 'http://127.0.0.1:8799';
const DEMO = 'pitch_mpe_demo';
const PROJECT_DIR = path.join(ROOT, 'projects', DEMO);
const MIDI = path.join(OUT, 'mpe_demo.mid');

const steps = [];
const knownLimit = {};
const ok = (name, pass, detail) => { steps.push({ name, pass: !!pass, detail }); return !!pass; };
const py = fs.existsSync(path.join(ROOT, '.venv', 'Scripts', 'python.exe'))
  ? path.join(ROOT, '.venv', 'Scripts', 'python.exe')
  : 'python';

const report = async (page, extra) => {
  const out = { base: BASE, when: new Date().toISOString(), passed: steps.every((s) => s.pass), steps, ...extra };
  fs.writeFileSync(path.join(OUT, 'report.json'), JSON.stringify(out, null, 2));
  return out;
};

async function main() {
  fs.mkdirSync(OUT, { recursive: true });

  // MIXER_FRESH=1 scatters a new demo project first, so a run that writes chains and imports a part can be repeated
  if (process.env.MIXER_FRESH === '1') {
    fs.rmSync(PROJECT_DIR, { recursive: true, force: true });
    const mk = spawnSync(py, [path.join(ROOT, 'scripts', 'setup_project.py'), '--new-project', PROJECT_DIR,
      '--title', 'Pitch and MPE demo', '--genre', 'cinematic'], { cwd: ROOT, encoding: 'utf8' });
    ok('fresh demo project scaffolded', fs.existsSync(path.join(PROJECT_DIR, 'project.mgproj.json')),
      (mk.stderr || '').trim().slice(-200));
  }

  // the demo MPE take, written by the engine's own exporter
  const gen = spawnSync(py, [path.join(HERE, 'make_mpe_demo_midi.py'), MIDI], { cwd: ROOT, encoding: 'utf8' });
  ok('demo MPE file written', gen.status === 0 && fs.existsSync(MIDI), (gen.stdout || gen.stderr || '').trim());

  const browser = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required'] });
  const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
  const consoleErrors = [];
  const badResponses = [];
  page.on('console', (m) => { if (m.type() === 'error') consoleErrors.push(m.text().slice(0, 300)); });
  page.on('pageerror', (e) => consoleErrors.push(`pageerror: ${String(e.message).slice(0, 300)} @ ${String(e.stack || '').split('\n').slice(1, 3).join(' ').slice(0, 200)}`));
  page.on('response', (r) => { if (r.status() >= 400) badResponses.push(`${r.status()} ${r.url().replace(BASE, '')}`); });

  try {
    // ---------------------------------------------------------------- 1. the page, the demo project
    await page.goto(BASE, { waitUntil: 'load' });
    await page.waitForFunction(() => document.querySelectorAll('#project option').length > 0, null, { timeout: 60000 });
    const pid = await page.evaluate((demo) => {
      const sel = document.getElementById('project');
      const o = [...sel.options].find((x) => /pitch_mpe_demo/i.test(x.textContent || '') || x.value.includes('pitch_mpe_demo'));
      return o ? o.value : null;
    }, DEMO);
    ok('demo project listed', !!pid, String(pid));
    if (!pid) throw new Error(`no ${DEMO} project in the project list`);
    await page.selectOption('#project', pid).catch(() => {});
    await page.evaluate((p) => {                    // the select's own change handler, in case the option was already chosen
      const sel = document.getElementById('project');
      if (sel.value !== p) { sel.value = p; sel.dispatchEvent(new Event('change', { bubbles: true })); }
    }, pid);
    await page.waitForFunction(() => window.__mixer && window.__mixer.st && window.__mixer.st.S, null, { timeout: 90000 });
    const session = await page.evaluate(() => {
      const S = window.__mixer.st.S;
      return { pid: window.__mixer.st.pid, tracks: S.tracks.map((t) => t.name), duration_s: S.duration_s, bpm: S.bpm };
    });
    ok('session opened', session.tracks.length > 0, `${session.pid}: ${session.tracks.join(', ')} · ${session.duration_s}s`);
    await page.screenshot({ path: path.join(OUT, '01-boot.png') });

    // ---------------------------------------------------------------- 2. pitch_correct through the FX panel
    // the dock tab bar can be scrolled out of view: the page's own command opens the tab, as the menu does
    await page.evaluate(() => window.mixer.run('panel.open', { panel: 'fx' }));
    await page.waitForSelector('#dock-fx .fxp-part', { timeout: 30000 });
    await page.click('#dock-fx .fxp-part');
    const effectNames = await page.$$eval('#dock-fx select.fxp-add option', (els) => els.map((e) => e.value).filter(Boolean));
    ok('pitch_correct is in the effect list', effectNames.includes('pitch_correct'),
      `${effectNames.length} effects; robotic presets grouped with it`);
    await page.selectOption('#dock-fx select.fxp-add', 'pitch_correct');
    await page.waitForSelector('#dock-fx .fxp-rack .rk-pick', { timeout: 20000 });

    const card = page.locator('#dock-fx .fxp-rack > *').filter({ hasText: 'pitch correct' }).first();
    ok('the effect shows its controls', await card.count() > 0, 'pitch correct card in the rack');
    const modePick = page.locator('#dock-fx .fxp-rack .rk-pick').filter({ hasText: 'Mode' }).first().locator('select');
    const modes = await modePick.locator('option').allTextContents();
    ok('natural and robotic are offered', modes.map((m) => m.trim()).join(',').includes('robotic'), modes.join(' | '));
    await modePick.selectOption('robotic');

    const chainName = 'demo_pitch_robotic';
    const nameInput = page.locator('#dock-fx .ds-f.wide input').first();
    await nameInput.fill(chainName);
    // the project's fx rule: a chain must say in one sentence what it does to this part
    await page.locator('#dock-fx .ds-f.wide textarea').first().fill('Hard pitch fix on the demo lead: snaps each note to the scale, keeps the room.');
    await page.screenshot({ path: path.join(OUT, '02-fx-pitch-correct.png') });
    await page.click('#dock-fx button.primary:has-text("Save chain")');
    const chainPath = path.join(PROJECT_DIR, 'presets', 'fx', `${chainName}.json`);
    for (let i = 0; i < 100 && !fs.existsSync(chainPath); i++) await page.waitForTimeout(100);
    let saved = null;
    if (fs.existsSync(chainPath)) saved = JSON.parse(fs.readFileSync(chainPath, 'utf8'));
    const first = saved && Array.isArray(saved.chain) ? saved.chain[0] : null;
    ok('the chain file was written', !!first && first.type === 'pitch_correct', chainPath);
    ok('it saved the robotic mode', first && first.mode === 'robotic', first && JSON.stringify(first));
    ok('its time range sits in the piece', first && first.start_s >= 0 && first.end_s <= session.duration_s + 0.01,
      first && `${first.start_s}–${first.end_s} s of ${session.duration_s} s`);
    await page.screenshot({ path: path.join(OUT, '03-fx-saved.png') });

    // ---------------------------------------------------------------- 3. the MPE take through the import dialog
    await page.setInputFiles('#midifile', MIDI);
    await page.waitForSelector('#modal[open]', { timeout: 60000 });
    const modalText = (await page.locator('#modal').innerText()).replace(/\s+/g, ' ').trim();
    const dialogSane = /mpe_demo\.mid/i.test(modalText) && /track/i.test(modalText) && /4 beats|beats/.test(modalText);
    ok('the import dialog reads the MPE take', dialogSane, modalText.slice(0, 220));
    await page.screenshot({ path: path.join(OUT, '04-midi-import-dialog.png') });
    await page.click('#modal button.primary');
    await page.waitForFunction(() => !document.querySelector('#modal[open]'), null, { timeout: 120000 });
    const importedToast = await page.waitForFunction(() => {
      const t = /Imported[^\n]*/i.exec(document.body.innerText);
      return t ? t[0] : false;
    }, null, { timeout: 180000 }).then((h) => h.jsonValue()).catch(() => '');
    ok('the page reports the import', /Imported/i.test(String(importedToast)), String(importedToast).slice(0, 200));
    // the import reloads the session: wait for the part to be in the page's own state
    await page.waitForFunction(() => (window.__mixer.st.S.tracks || []).some((t) => /mpe_lead/.test(t.name)), null, { timeout: 60000 })
      .catch(() => {});

    const after = await page.evaluate(() => {
      const S = window.__mixer.st.S;
      return S.tracks.map((t) => ({ name: t.name, notes: (t.notes || []).length,
        bends: (t.notes || []).filter((n) => n.mpe && (n.mpe.bend || []).length).length,
        curves: (t.notes || []).filter((n) => n.mpe).length }));
    });
    const imported = after.find((t) => /mpe_lead/.test(t.name)) || after[after.length - 1];
    ok('the MPE take became one part', after.length > session.tracks.length, `parts now: ${after.map((t) => t.name).join(', ')}`);
    ok('the page shows its four notes', imported && imported.notes === 4, imported && `${imported.name}: ${imported.notes} notes`);
    // The page's note rows carry only the expression keys session.py projects (cc11, bend_cents, gl, fades,
    // pattern, layers). A note's `mpe` curves live in the score and have no lane or field in the page yet: the
    // piano-roll bend lane is declared out of scope in the PR. The disk check below is what proves the import.
    const curvesInSession = await page.evaluate(() => {
      const t = (window.__mixer.st.S.tracks || []).find((x) => /mpe_lead/.test(x.name));
      return t ? (t.notes || []).filter((n) => (n.kw && n.kw.mpe) || n.mpe).length : -1;
    });
    knownLimit.curves_in_page = curvesInSession > 0 ? null
      : 'a note carries its `mpe` curves in the score, not in the note row the page holds (no bend lane yet, as the PR says)';

    const scorePath = path.join(PROJECT_DIR, 'scores', 'main_score.json');
    const score = JSON.parse(fs.readFileSync(scorePath, 'utf8'));
    const tr = (score.tracks || []).find((t) => /mpe_lead/.test(t.name));
    const noted = (tr && tr.notes || []).filter((n) => n.mpe);
    const bendCents = noted.flatMap((n) => (n.mpe.bend || []).map((b) => b[1]));
    ok('the score on disk holds the curves', noted.length >= 2, tr ? `${tr.name}: ${noted.length} notes with mpe` : 'no part');
    ok('the bend values survive as cents', bendCents.some((c) => c > 20) && bendCents.some((c) => c < -50), JSON.stringify(bendCents));
    // channel pressure and timbre (CC 74) travel as their own curves: this is the path where a wrong mido attribute
    // name raises or reads nothing, so the import must show both
    const pressureNotes = noted.filter((n) => (n.mpe.pressure || []).length);
    const timbreNotes = noted.filter((n) => (n.mpe.timbre || []).length);
    ok('pressure and timbre curves survive the import', pressureNotes.length >= 1 && timbreNotes.length >= 1,
      `${pressureNotes.length} note(s) with pressure ${JSON.stringify(pressureNotes[0]?.mpe.pressure || [])}, ${timbreNotes.length} with timbre`);
    await page.screenshot({ path: path.join(OUT, '05-after-import.png') });

    // A known, older defect that this run is not about: the overflow bar (shell.js fitBar) sorts its menu with a
    // key that has no element at this window size, so compareDocumentPosition gets undefined. It is on master and
    // touches neither feature. The page also asks every project for a film cue sheet; a music-only project answers
    // 400 by design (spotting.py). Both are kept in the report, apart from this run's verdict.
    const knownIssues = {};
    const known = consoleErrors.filter((e) => /compareDocumentPosition/.test(e));
    if (known.length) knownIssues.overflow_bar_order = 'shell.js fitBar sorts with a key that has no element at this window size (on master, not from these features)';
    if (badResponses.length) knownIssues.unrelated_responses = badResponses.join(', ');
    const interesting = consoleErrors.filter((e) => !known.includes(e) && !/Failed to load resource/.test(e)
      && !/AudioContext|play\(\) failed|wasm|WebAssembly|401|favicon/i.test(e));
    ok('no page errors from these features', interesting.length === 0,
      interesting.slice(0, 4).join(' | ') || `(${consoleErrors.length - known.length} routine audio/wasm messages)`);
    const out = await report(page, { pid, session, imported, saved_chain: saved,
      known_issues: { ...knownIssues, ...knownLimit },
      console_errors: consoleErrors.slice(0, 20), bad_responses: badResponses.slice(0, 20) });
    process.stdout.write(JSON.stringify(out, null, 2) + '\n');
  } catch (e) {
    await page.screenshot({ path: path.join(OUT, 'error.png') }).catch(() => {});
    const out = await report(page, { error: String(e && e.stack || e), console_errors: consoleErrors.slice(0, 20), bad_responses: badResponses.slice(0, 20) });
    process.stdout.write(JSON.stringify(out, null, 2) + '\n');
    process.exitCode = 1;
  } finally {
    await browser.close();
  }
  if (steps.some((s) => !s.pass)) process.exitCode = 1;
}

await main();
