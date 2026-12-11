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
  const all = () => {
    queued = false;
    root.querySelectorAll(SEL).forEach((el) => { if (!seen.has(el)) { seen.add(el); ro.observe(el); } mark(el); });
  };
  const soon = () => { if (!queued) { queued = true; requestAnimationFrame(all); } };
  root.addEventListener('scroll', (e) => { if (e.target instanceof Element && e.target.matches(SEL)) mark(e.target); }, true);
  window.addEventListener('resize', soon);
  new MutationObserver(soon).observe(root, { childList: true, subtree: true, attributes: true, attributeFilter: ['open', 'hidden'] });
  soon();
  return { refresh: soon };
}
