// scrollhint.js - a panel that holds more than it shows says so: its bottom edge fades (.sh-below, style.css) while
// there is more below, on top of the always-drawn scrollbar. Watches every scrolling panel of the page and the studio,
// re-checking on scroll, when a panel is resized and when content is added, removed, opened or hidden (once per
// frame at most; style changes such as the moving playhead are not watched).
const SEL = '#issue-list, #stripbody, .tl-mid, .pz-list, .rd-left, .rd-mid, .rd-right, .ad-mid, .ad-parts, .ds-col, .fxp-col, .menubody, .pr-velbody, .tx-form, .st-view';

function mark(el) {
  const oy = getComputedStyle(el).overflowY;
  const more = (oy === 'auto' || oy === 'scroll') && el.clientHeight > 0 && el.scrollHeight - el.clientHeight - el.scrollTop > 2;
  if (el.classList.contains('sh-below') !== more) el.classList.toggle('sh-below', more);
}

export function installScrollHints(root = document.body) {
  let queued = false;
  const seen = new WeakSet();
  const ro = new ResizeObserver((es) => es.forEach((e) => mark(e.target)));     // a split dragged, a dock resized
  // Only the nodes the mutations name are looked at: a panel that was added, or an element that opened or hid. The
  // whole page was searched with querySelectorAll on every frame that touched the DOM (the meters and the playhead do,
  // while playing), 4 to 13% of the main thread, and each `mark` read a computed style.
  const pending = new Set();
  const watch = (el) => { if (!seen.has(el)) { seen.add(el); ro.observe(el); } mark(el); };
  const all = () => {
    queued = false;
    const nodes = [...pending]; pending.clear();
    for (const n of nodes) {
      if (!n.isConnected) continue;
      if (n.matches(SEL)) watch(n);
      const up = n.closest && n.closest(SEL);
      if (up && up !== n) mark(up);                                             // content changed inside a panel: its edge may too
      if (n.firstElementChild) n.querySelectorAll(SEL).forEach(watch);
    }
  };
  const soon = (n) => { if (n instanceof Element) pending.add(n); if (!queued) { queued = true; requestAnimationFrame(all); } };
  root.addEventListener('scroll', (e) => { if (e.target instanceof Element && e.target.matches(SEL)) mark(e.target); }, true);
  window.addEventListener('resize', () => soon(root));
  new MutationObserver((ms) => {
    for (const m of ms) {
      if (m.type === 'attributes') { soon(m.target); continue; }
      for (const n of m.addedNodes) if (n.nodeType === 1) soon(n);
      if (m.removedNodes.length) soon(m.target);
    }
  }).observe(root, { childList: true, subtree: true, attributes: true, attributeFilter: ['open', 'hidden'] });
  soon(root);
  return { refresh: () => soon(root) };
}
