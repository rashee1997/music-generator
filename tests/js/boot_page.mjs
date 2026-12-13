// boot_page.mjs - boot the mixer page under the DOM shim, open a project, run a script of checks, print a JSON report.
//   node --import ./tests/js/dom_shim.mjs tests/js/boot_page.mjs <web dir> [project id] [checks.mjs]
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const [web, pid, checks] = process.argv.slice(2);
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
async function until(fn, ms = 20000) { const t0 = Date.now(); while (Date.now() - t0 < ms) { try { if (fn()) return true; } catch { /* */ } await wait(50); } return false; }

const out = { booted: false, opened: false, errors: [], results: null };
try {
  if (pid) localStorage.setItem('mixer.pid', pid);
  await import(pathToFileURL(path.join(web, 'js', 'app.js')).href);
  out.booted = await until(() => window.__mixer && window.__mixer.st, 5000);
  if (pid) {
    await until(() => window.__mixer.st.projects && window.__mixer.st.projects.length, 10000);
    const sel = document.getElementById('project');
    if (!(window.__mixer.st.S && window.__mixer.st.pid === pid) && sel) { sel.value = pid; sel.dispatchEvent(new Event('change', { bubbles: true })); }
    out.opened = await until(() => window.__mixer.st.S && window.__mixer.st.pid === pid, 30000);
    await wait(500);
  }
  if (checks) {
    const mod = await import(pathToFileURL(path.resolve(checks)).href);
    out.results = await mod.default({ window, document, wait, until });
  }
} catch (e) { window.ERRORS.push({ where: 'boot', message: String(e && e.stack || e) }); }
await wait(300);
out.errors = window.ERRORS.slice(0, 50);
process.stdout.write('\n@@REPORT@@' + JSON.stringify(out) + '\n');
process.exit(0);
