// shell.js - the frame of the page: the panel grid built from the current layout (workspace.js), the bar that never
// scrolls (its least needed controls move into the ⋯ menu when it does not fit), the splitters, and the bar's menus.
// Every panel fits inside the viewport and scrolls inside itself, whatever the screen.
import { h } from './strip.js';
import { $ } from './ui.js';

export function createShell(ws, onLayout) {
  const view = ws.view;
  // The Layout menu (workspace.js) says which panels show and their sizes as fractions of the window; the grid is built
  // here from that, so whatever the screen, every panel fits inside the viewport and scrolls inside itself.
  const clampF = (x, lo, hi) => Math.max(lo, Math.min(hi, Number(x) || 0));
  function layout() {
    const m = document.querySelector('main'), top = [view.stage && 'stage', view.film && 'film', view.issues && 'issues'].filter(Boolean);
    $('stagewrap').hidden = !view.stage; $('filmwrap').hidden = !view.film; $('issues').hidden = !view.issues; $('strip').hidden = !view.strip; $('dock').hidden = !view.dock;
    const vw = window.innerWidth || 1400;
    const issW = Math.round(Math.max(200, Math.min(view.issuesW || 260, vw * 0.26)));
    const shpW = Math.round(Math.max(240, Math.min(view.stripW || 320, vw * 0.32)));
    // the top row's panels side by side: the problems list at its own width, the stage and the picture sharing the rest
    const left = top.length ? top.map((k) => (k === 'issues' && top.length > 1 ? `${issW}px` : 'minmax(0, 1fr)')) : ['minmax(0, 1fr)'];
    const cols = [...left, ...(view.strip ? [`${shpW}px`] : [])];
    const span = (a) => [...left.map(() => a), ...(view.strip ? ['strip'] : [])].join(' ');
    const topF = top.length ? clampF(view.topF, 0.2, 0.7) : 0, dockF = view.dock ? clampF(view.dockF, 0.2, 0.65) : 0;
    const timeF = Math.max(0.25, 1 - topF - dockF), areas = [], rows = [];
    if (top.length) { areas.push([...top, ...(view.strip ? ['strip'] : [])].join(' ')); rows.push(`minmax(0, ${topF}fr)`); }
    areas.push(span('time')); rows.push(`minmax(0, ${timeF}fr)`);
    if (view.dock) { areas.push(span('dock')); rows.push(`minmax(0, ${dockF}fr)`); }
    m.style.gridTemplateColumns = cols.join(' '); m.style.gridTemplateRows = rows.join(' ');
    m.style.gridTemplateAreas = areas.map((a) => `"${a}"`).join(' ');
    hsplit.hidden = !top.length;
    requestAnimationFrame(() => { onLayout(); fitBar(); });
  }

  // The bar never scrolls: when it does not fit, the least needed controls move, in this order, into the ⋯ menu (the
  // same elements, so their handlers and state go with them) and come back when there is room again.
  const OVERFLOW = ['meterbox', 'mode', 'metro', 'ab', 'route', 'redo', 'undo', 'banksbtn', 'gatebtn', 'viewbtns', 'master', 'score', 'brand', 'stop', 'project', 'render', 'designmenu', 'layoutmenu'];
  const ovfHome = new Map();
  function fitBar() {
    const bar = $('bar'), box = $('ovf');
    if (!bar || !box) return;
    const el = (k) => (k === 'meterbox' ? bar.querySelector('.meterbox') || box.querySelector('.meterbox') : k === 'brand' ? document.querySelector('.brand') : $(k));
    for (const s of bar.querySelectorAll('.sep')) s.hidden = false;
    for (const k of [...OVERFLOW].reverse()) {                      // everything home first, in reverse order
      const e = el(k), home = ovfHome.get(k);
      if (e && home && e.parentNode === box) home.parentNode.insertBefore(e, home);
    }
    for (const k of OVERFLOW) {
      if (bar.scrollWidth <= bar.clientWidth + 1) break;
      const e = el(k); if (!e || e.hidden) continue;
      if (!ovfHome.has(k)) { const mark = document.createComment(k); e.parentNode.insertBefore(mark, e); ovfHome.set(k, mark); }
      box.appendChild(e);
    }
    // hide any separator that has no visible control before it in its group
    let sawCtl = false;
    for (const c of bar.children) {
      if (c.hidden || c.classList.contains('grow')) continue;
      if (c.classList.contains('sep')) { c.hidden = !sawCtl; sawCtl = false; }
      else sawCtl = true;
    }
    bar.scrollLeft = 0;
    // in the menu they keep the bar's left-to-right order
    const moved = [...box.children].sort((a, b) => {
      const ka = OVERFLOW.find((k) => el(k) === a), kb = OVERFLOW.find((k) => el(k) === b);
      const ha = ovfHome.get(ka), hb = ovfHome.get(kb);
      if (!ha || !hb) return 0;                                      // not one of the bar's own controls, or not yet marked: keep its place
      return ha.compareDocumentPosition(hb) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1;
    });
    box.replaceChildren(...moved);
    box.hidden = !moved.some((e) => !e.classList.contains('meterbox'));
  }

  // splitters: the inspector's and the problems panel's left edges, the timeline's top edge (against the stage row) and
  // the bottom panel's top edge. A drag changes the current layout (shown with * in the Layout menu).
  function splitter(host, cls, css, onDrag) {
    const el = h('div', { class: `splitter ${cls}`, style: `position:absolute;z-index:9;touch-action:none;${css}` });
    host.style.position = 'relative'; host.prepend(el);
    el.addEventListener('pointerdown', (e) => {
      e.preventDefault(); el.classList.add('dragging'); el.setPointerCapture(e.pointerId);
      const mv = (ev) => onDrag(ev), up = () => { el.classList.remove('dragging'); el.removeEventListener('pointermove', mv); el.removeEventListener('pointerup', up); };
      el.addEventListener('pointermove', mv); el.addEventListener('pointerup', up);
    });
    return el;
  }
  const mainBox = () => document.querySelector('main').getBoundingClientRect();
  splitter($('strip'), 'splitter-v', 'left:0;top:0;bottom:0;width:6px;height:auto', (ev) => ws.change({ stripW: Math.round(mainBox().right - ev.clientX) }));
  splitter($('issues'), 'splitter-v', 'left:0;top:0;bottom:0;width:6px;height:auto', (ev) => ws.change({ issuesW: Math.round($('issues').getBoundingClientRect().right - ev.clientX) }));
  const hsplit = splitter($('timelinewrap'), 'splitter-h', 'left:0;right:0;top:0;height:6px;width:auto', (ev) => { const b = mainBox(); ws.change({ topF: (ev.clientY - b.top) / b.height }); });
  splitter($('dock'), 'splitter-h', 'left:0;right:0;top:0;height:6px;width:auto', (ev) => { const b = mainBox(); ws.change({ dockF: (b.bottom - ev.clientY) / b.height }); });
  window.addEventListener('resize', () => layout());

  // menus: one open at a time, closed by a click outside or Esc, and kept inside the window
  const menus = () => [...document.querySelectorAll('#bar details.menu')];
  document.addEventListener('click', (e) => { for (const d of menus()) if (d.open && !d.contains(e.target)) d.open = false; });
  for (const d of menus()) d.addEventListener('toggle', () => {
    if (!d.open) return;
    for (const o of menus()) if (o !== d && !o.contains(d)) o.open = false;
    const b = d.querySelector('.menubody'), s = d.querySelector('summary').getBoundingClientRect();
    b.style.top = `${s.bottom + 4}px`; b.style.left = '0px'; b.style.maxHeight = `${window.innerHeight - s.bottom - 12}px`;
    const w = b.offsetWidth; b.style.left = `${Math.max(6, Math.min(s.left, window.innerWidth - w - 6))}px`;
  });
  // Esc closes an open menu; true when it did, so the page's own Esc does nothing else
  const closeMenus = () => { const open = menus().filter((d) => d.open); open.forEach((d) => { d.open = false; }); return open.length > 0; };
  return { layout, fitBar, closeMenus };
}
