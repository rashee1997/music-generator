// dom_shim.mjs - a small DOM and Web Audio stand-in so the mixer page can boot under Node for smoke tests.
//
// It is not a browser: there is no layout, no painting and no sound. It is enough for the page's modules to run
// their wiring code (build elements, query them, add listeners, dispatch events, draw on canvases that ignore the
// drawing), so a test can catch a module that throws on boot, a command that throws when run, and a button that
// throws when clicked. Usage:
//   node --import ./tests/js/dom_shim.mjs script.mjs   with MIXER_SHIM_HTML=<index.html> MIXER_SHIM_BASE=<http://...>

import fs from 'node:fs';

const VOID = new Set(['area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr']);

// ---------------------------------------------------------------------------------------------------- the "anything"
// A callable proxy that answers every property with another proxy: canvas contexts and audio nodes use it, so code
// that sets `ctx.fillStyle` or calls `node.connect(x)` runs without a real implementation behind it.
function anything(name = 'stub') {
  const store = {};
  const fn = function () { return anything(name + '()'); };
  return new Proxy(fn, {
    get(t, k) {
      if (k in store) return store[k];
      if (k === Symbol.toPrimitive) return (hint) => (hint === 'number' ? 0 : '');
      if (k === 'then') return undefined;                  // never a thenable
      if (k === Symbol.iterator) return function* () {};
      if (k === 'length') return 0;
      if (k === 'value' || k === 'defaultValue' || k === 'minValue' || k === 'maxValue') return 0;
      if (k === 'measureText') return () => ({ width: 6, actualBoundingBoxAscent: 8, actualBoundingBoxDescent: 2 });
      if (k === 'getImageData' || k === 'createImageData') return (x, y, w = 1, h = 1) => ({ data: new Uint8ClampedArray(Math.max(1, (w | 0) * (h | 0) * 4)), width: w, height: h });
      if (k === 'getFloatFrequencyData' || k === 'getByteFrequencyData' || k === 'getFloatTimeDomainData' || k === 'getByteTimeDomainData') return () => {};
      if (k === 'frequencyBinCount' || k === 'fftSize') return 1024;
      return anything(name + '.' + String(k));
    },
    set(t, k, v) { store[k] = v; return true; },
    apply() { return anything(name + '()'); },
    construct() { return anything('new ' + name); },
  });
}

// ---------------------------------------------------------------------------------------------------- events
class Event {
  constructor(type, init = {}) {
    this.type = type; this.bubbles = !!init.bubbles; this.cancelable = !!init.cancelable;
    this.defaultPrevented = false; this._stop = false; this.target = null; this.currentTarget = null;
    Object.assign(this, init);
  }
  preventDefault() { this.defaultPrevented = true; }
  stopPropagation() { this._stop = true; }
  stopImmediatePropagation() { this._stop = true; this._stopNow = true; }
}
class CustomEvent extends Event { constructor(t, i = {}) { super(t, i); this.detail = i.detail; } }
class KeyboardEvent extends Event {}
class MouseEvent extends Event {
  constructor(t, i = {}) { super(t, Object.assign({ clientX: 0, clientY: 0, button: 0, buttons: 0, offsetX: 0, offsetY: 0 }, i)); }
}
class PointerEvent extends MouseEvent { constructor(t, i = {}) { super(t, Object.assign({ pointerId: 1 }, i)); } }
class WheelEvent extends MouseEvent {}

const ERRORS = [];
function report(where, e) { ERRORS.push({ where, message: String(e && e.stack || e) }); }

class Target {
  constructor() { this._ls = new Map(); }
  addEventListener(type, fn, opts) {
    if (!fn) return;
    if (!this._ls.has(type)) this._ls.set(type, []);
    this._ls.get(type).push({ fn, once: !!(opts && opts.once), capture: !!(opts === true || (opts && opts.capture)) });
  }
  removeEventListener(type, fn) {
    const a = this._ls.get(type); if (!a) return;
    const i = a.findIndex((x) => x.fn === fn); if (i >= 0) a.splice(i, 1);
  }
  _fire(ev) {
    const a = this._ls.get(ev.type); if (!a) return;
    ev.currentTarget = this;
    for (const l of [...a]) {
      if (l.once) this.removeEventListener(ev.type, l.fn);
      try { typeof l.fn === 'function' ? l.fn.call(this, ev) : l.fn.handleEvent(ev); } catch (e) { report(`${ev.type} on ${describe(this)}`, e); }
      if (ev._stopNow) break;
    }
    const prop = this['on' + ev.type];
    if (typeof prop === 'function') { try { prop.call(this, ev); } catch (e) { report(`on${ev.type} on ${describe(this)}`, e); } }
  }
  dispatchEvent(ev) {
    ev.target = ev.target || this;
    const path = [];
    for (let n = this; n; n = n.parentNode || (n === globalThis.document ? globalThis.window : null)) path.push(n);
    for (const n of path) { n._fire(ev); if (ev._stop || !ev.bubbles) break; }
    return !ev.defaultPrevented;
  }
}

function describe(n) {
  if (!n || !n.tagName) return n === globalThis.window ? 'window' : n === globalThis.document ? 'document' : String(n);
  return n.tagName.toLowerCase() + (n.id ? '#' + n.id : '') + (n.className ? '.' + String(n.className).trim().split(/\s+/).join('.') : '');
}

// ---------------------------------------------------------------------------------------------------- nodes
class Node extends Target {
  constructor() { super(); this.childNodes = []; this.parentNode = null; }
  get children() { return this.childNodes.filter((c) => c.nodeType === 1); }
  get firstChild() { return this.childNodes[0] || null; }
  get lastChild() { return this.childNodes[this.childNodes.length - 1] || null; }
  get firstElementChild() { return this.children[0] || null; }
  get lastElementChild() { const c = this.children; return c[c.length - 1] || null; }
  get childElementCount() { return this.children.length; }
  get parentElement() { return this.parentNode && this.parentNode.nodeType === 1 ? this.parentNode : null; }
  get nextSibling() { const p = this.parentNode; if (!p) return null; return p.childNodes[p.childNodes.indexOf(this) + 1] || null; }
  get previousSibling() { const p = this.parentNode; if (!p) return null; return p.childNodes[p.childNodes.indexOf(this) - 1] || null; }
  get nextElementSibling() { let n = this.nextSibling; while (n && n.nodeType !== 1) n = n.nextSibling; return n; }
  get previousElementSibling() { let n = this.previousSibling; while (n && n.nodeType !== 1) n = n.previousSibling; return n; }
  get isConnected() { let n = this; while (n.parentNode) n = n.parentNode; return n === globalThis.document; }
  _adopt(c) {
    if (c == null) return [];
    if (typeof c === 'string' || typeof c === 'number') c = new Text(String(c));
    if (c.nodeType === 11) { const kids = [...c.childNodes]; c.childNodes = []; kids.forEach((k) => { k.parentNode = null; }); return kids; }
    if (c.parentNode) c.parentNode.removeChild(c);
    return [c];
  }
  appendChild(c) { for (const k of this._adopt(c)) { k.parentNode = this; this.childNodes.push(k); } return c; }
  append(...cs) { cs.forEach((c) => this.appendChild(c)); }
  prepend(...cs) { [...cs].reverse().forEach((c) => this.insertBefore(c, this.firstChild)); }
  insertBefore(c, ref) {
    const kids = this._adopt(c);
    let i = ref ? this.childNodes.indexOf(ref) : -1; if (i < 0) i = this.childNodes.length;
    kids.forEach((k) => { k.parentNode = this; });
    this.childNodes.splice(i, 0, ...kids);
    return c;
  }
  removeChild(c) { const i = this.childNodes.indexOf(c); if (i >= 0) { this.childNodes.splice(i, 1); c.parentNode = null; } return c; }
  replaceChild(n, o) { this.insertBefore(n, o); this.removeChild(o); return o; }
  replaceChildren(...cs) { this.childNodes.forEach((c) => { c.parentNode = null; }); this.childNodes = []; this.append(...cs); }
  remove() { if (this.parentNode) this.parentNode.removeChild(this); }
  before(...cs) { const p = this.parentNode; if (p) cs.forEach((c) => p.insertBefore(c, this)); }
  after(...cs) { const p = this.parentNode; if (!p) return; const nx = this.nextSibling; cs.forEach((c) => p.insertBefore(c, nx)); }
  replaceWith(...cs) { this.before(...cs); this.remove(); }
  contains(n) { for (; n; n = n.parentNode) if (n === this) return true; return false; }
  get textContent() { return this.childNodes.map((c) => c.textContent).join(''); }
  set textContent(v) { this.replaceChildren(); if (v != null && v !== '') this.appendChild(new Text(String(v))); }
  hasChildNodes() { return this.childNodes.length > 0; }
  getRootNode() { let n = this; while (n.parentNode) n = n.parentNode; return n; }
}
class Text extends Node {
  constructor(t) { super(); this.nodeType = 3; this.data = t; this.nodeName = '#text'; }
  get textContent() { return this.data; }
  set textContent(v) { this.data = String(v); }
  get nodeValue() { return this.data; }
  set nodeValue(v) { this.data = String(v); }
  cloneNode() { return new Text(this.data); }
}
class Comment extends Node { constructor(t) { super(); this.nodeType = 8; this.data = t; } get textContent() { return ''; } cloneNode() { return new Comment(this.data); } }
class Fragment extends Node {
  constructor() { super(); this.nodeType = 11; }
  querySelector(s) { return qsa(this, s)[0] || null; }
  querySelectorAll(s) { return qsa(this, s); }
  getElementById(id) { return qsa(this, '#' + id)[0] || null; }
  cloneNode(deep) { const f = new Fragment(); if (deep) this.childNodes.forEach((c) => f.appendChild(c.cloneNode(true))); return f; }
}

class ClassList {
  constructor(el) { this.el = el; }
  _get() { return String(this.el.getAttribute('class') || '').split(/\s+/).filter(Boolean); }
  _set(a) { this.el.setAttribute('class', a.join(' ')); }
  add(...c) { const a = this._get(); c.forEach((x) => { if (!a.includes(x)) a.push(x); }); this._set(a); }
  remove(...c) { this._set(this._get().filter((x) => !c.includes(x))); }
  contains(c) { return this._get().includes(c); }
  toggle(c, force) { const has = this.contains(c); const want = force === undefined ? !has : !!force; if (want && !has) this.add(c); if (!want && has) this.remove(c); return want; }
  replace(a, b) { if (!this.contains(a)) return false; this.remove(a); this.add(b); return true; }
  get length() { return this._get().length; }
  item(i) { return this._get()[i] || null; }
  forEach(f) { this._get().forEach(f); }
  [Symbol.iterator]() { return this._get()[Symbol.iterator](); }
  toString() { return this._get().join(' '); }
}

function styleObject(el) {
  const s = {
    setProperty(k, v) { s[k] = String(v); },
    getPropertyValue(k) { return s[k] || ''; },
    removeProperty(k) { const v = s[k]; delete s[k]; return v || ''; },
  };
  Object.defineProperty(s, 'cssText', {
    get() { return Object.entries(s).filter(([, v]) => typeof v === 'string').map(([k, v]) => `${k}: ${v}`).join('; '); },
    set(v) { for (const part of String(v).split(';')) { const i = part.indexOf(':'); if (i > 0) s[part.slice(0, i).trim()] = part.slice(i + 1).trim(); } },
    enumerable: false,
  });
  return s;
}

const camel = (k) => k.replace(/-([a-z])/g, (_, c) => c.toUpperCase());
const kebab = (k) => k.replace(/[A-Z]/g, (c) => '-' + c.toLowerCase());

const BOOL_ATTRS = ['hidden', 'disabled', 'checked', 'open', 'selected', 'multiple', 'readonly', 'required', 'autofocus', 'draggable'];

class Element extends Node {
  constructor(tag) {
    super(); this.nodeType = 1; this.tagName = tag.toUpperCase(); this.nodeName = this.tagName; this.localName = tag.toLowerCase();
    this._attrs = new Map(); this.style = styleObject(this); this.classList = new ClassList(this);
    this.dataset = new Proxy({}, {
      get: (t, k) => (typeof k === 'string' ? this.getAttribute('data-' + kebab(k)) ?? undefined : undefined),
      set: (t, k, v) => { this.setAttribute('data-' + kebab(k), String(v)); return true; },
      deleteProperty: (t, k) => { this.removeAttribute('data-' + kebab(k)); return true; },
      has: (t, k) => this.hasAttribute('data-' + kebab(k)),
      ownKeys: () => [...this._attrs.keys()].filter((a) => a.startsWith('data-')).map((a) => camel(a.slice(5))),
      getOwnPropertyDescriptor: () => ({ enumerable: true, configurable: true }),
    });
    this.scrollTop = 0; this.scrollLeft = 0; this._value = undefined;
    if (this.localName === 'select') this.selectedIndex = -1;
  }
  get id() { return this.getAttribute('id') || ''; }
  set id(v) { this.setAttribute('id', v); }
  get className() { return this.getAttribute('class') || ''; }
  set className(v) { this.setAttribute('class', v); }
  get title() { return this.getAttribute('title') || ''; }
  set title(v) { this.setAttribute('title', v); }
  get name() { return this.getAttribute('name') || ''; }
  set name(v) { this.setAttribute('name', v); }
  get type() { return this.getAttribute('type') || (this.localName === 'button' ? 'submit' : this.localName === 'input' ? 'text' : ''); }
  set type(v) { this.setAttribute('type', v); }
  get href() { return this.getAttribute('href') || ''; }
  set href(v) { this.setAttribute('href', v); }
  get src() { return this.getAttribute('src') || ''; }
  set src(v) { this.setAttribute('src', v); }
  get placeholder() { return this.getAttribute('placeholder') || ''; }
  set placeholder(v) { this.setAttribute('placeholder', v); }
  get min() { return this.getAttribute('min') || ''; } set min(v) { this.setAttribute('min', v); }
  get max() { return this.getAttribute('max') || ''; } set max(v) { this.setAttribute('max', v); }
  get step() { return this.getAttribute('step') || ''; } set step(v) { this.setAttribute('step', v); }
  get tabIndex() { return Number(this.getAttribute('tabindex') ?? -1); } set tabIndex(v) { this.setAttribute('tabindex', v); }
  get valueAsNumber() { return Number(this.value); }
  get value() {
    if (this.localName === 'select') { const o = this.options[this.selectedIndex]; return o ? o.value : ''; }
    if (this.localName === 'option') return this.getAttribute('value') ?? this.textContent;
    if (this.localName === 'textarea') return this._value ?? this.textContent;
    return this._value ?? this.getAttribute('value') ?? (this.type === 'range' ? '50' : '');
  }
  set value(v) {
    if (this.localName === 'select') { this.selectedIndex = this.options.findIndex((o) => o.value === String(v)); return; }
    if (this.localName === 'option') { this.setAttribute('value', v); return; }
    this._value = String(v);
  }
  get options() { return qsa(this, 'option'); }
  get selectedOptions() { const o = this.options[this.selectedIndex]; return o ? [o] : []; }
  get files() { return this._files || []; }
  get labels() { return []; }
  getAttribute(k) { k = k.toLowerCase(); return this._attrs.has(k) ? this._attrs.get(k) : null; }
  setAttribute(k, v) {
    k = k.toLowerCase(); this._attrs.set(k, String(v));
    if (k === 'selected' && this.localName === 'option') { const s = this.closest('select'); if (s) s.selectedIndex = s.options.indexOf(this); }
  }
  hasAttribute(k) { return this._attrs.has(k.toLowerCase()); }
  removeAttribute(k) { this._attrs.delete(k.toLowerCase()); }
  toggleAttribute(k, f) { const want = f === undefined ? !this.hasAttribute(k) : !!f; if (want) this.setAttribute(k, ''); else this.removeAttribute(k); return want; }
  get attributes() { return [...this._attrs].map(([name, value]) => ({ name, value })); }
  querySelector(s) { return qsa(this, s)[0] || null; }
  querySelectorAll(s) { return qsa(this, s); }
  getElementsByTagName(t) { return qsa(this, t); }
  getElementsByClassName(c) { return qsa(this, '.' + c.trim().split(/\s+/).join('.')); }
  matches(s) { return parseList(s).some((sel) => matchComplex(this, sel)); }
  closest(s) { for (let n = this; n && n.nodeType === 1; n = n.parentNode) if (n.matches(s)) return n; return null; }
  cloneNode(deep) {
    const e = globalThis.document.createElement(this.localName);
    this._attrs.forEach((v, k) => e._attrs.set(k, v));
    if (deep) this.childNodes.forEach((c) => e.appendChild(c.cloneNode(true)));
    return e;
  }
  get innerHTML() { return this.childNodes.map(serialize).join(''); }
  set innerHTML(html) { this.replaceChildren(); parseInto(this, String(html)); }
  get outerHTML() { return serialize(this); }
  insertAdjacentHTML(pos, html) {
    const f = new Fragment(); parseInto(f, html);
    if (pos === 'beforeend') this.append(f); else if (pos === 'afterbegin') this.prepend(f);
    else if (pos === 'beforebegin') this.before(f); else this.after(f);
  }
  insertAdjacentElement(pos, el) { if (pos === 'beforeend') this.append(el); else if (pos === 'afterbegin') this.prepend(el); else if (pos === 'beforebegin') this.before(el); else this.after(el); return el; }
  get innerText() { return this.textContent; } set innerText(v) { this.textContent = v; }
  getBoundingClientRect() {
    const w = this.localName === 'canvas' ? this.width || 300 : 800, h = this.localName === 'canvas' ? this.height || 150 : 400;
    return { left: 0, top: 0, right: w, bottom: h, width: w, height: h, x: 0, y: 0 };
  }
  getClientRects() { return [this.getBoundingClientRect()]; }
  get clientWidth() { return 800; } get clientHeight() { return 400; }
  get offsetWidth() { return 800; } get offsetHeight() { return 400; }
  get offsetLeft() { return 0; } get offsetTop() { return 0; }
  get scrollWidth() { return 800; } get scrollHeight() { return 400; }
  get offsetParent() { return this.parentNode; }
  focus() { globalThis.document.activeElement = this; }
  blur() { if (globalThis.document.activeElement === this) globalThis.document.activeElement = globalThis.document.body; }
  click() {
    if (this.disabled) return;
    if (this.localName === 'input' && (this.type === 'checkbox' || this.type === 'radio')) this.checked = !this.checked;
    const ok = this.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
    if (ok && this.localName === 'summary' && this.parentNode && this.parentNode.localName === 'details') {
      this.parentNode.open = !this.parentNode.open; this.parentNode.dispatchEvent(new Event('toggle'));
    }
    if (ok && this.localName === 'button' && this.type === 'submit') { const f = this.closest('form'); if (f) f.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true })); }
    if (this.localName === 'input' && (this.type === 'checkbox' || this.type === 'radio')) this.dispatchEvent(new Event('change', { bubbles: true }));
  }
  setPointerCapture() {} releasePointerCapture() {} hasPointerCapture() { return false; }
  scrollIntoView() {} scrollTo() {} scrollBy() {} select() {} setSelectionRange() {}
  requestFullscreen() { return Promise.resolve(); }
  animate() { return { finished: Promise.resolve(), cancel() {}, onfinish: null }; }
  showModal() { this.open = true; } show() { this.open = true; }
  close(v) { this.open = false; this.returnValue = v; this.dispatchEvent(new Event('close')); }
  submit() { this.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true })); }
  reset() {}
  checkValidity() { return true; } reportValidity() { return true; }
  getContext() { if (!this._ctx) { this._ctx = anything('ctx2d'); this._ctx.canvas = this; } return this._ctx; }
  toDataURL() { return 'data:,'; }
  toBlob(cb) { cb && cb(new Blob([])); }
  play() { return Promise.resolve(); } pause() {} load() {}
  get width() { return Number(this.getAttribute('width') ?? (this.localName === 'canvas' ? 300 : 0)); }
  set width(v) { this.setAttribute('width', v); }
  get height() { return Number(this.getAttribute('height') ?? (this.localName === 'canvas' ? 150 : 0)); }
  set height(v) { this.setAttribute('height', v); }
  get form() { return this.closest('form'); }
  get elements() { return qsa(this, 'input, select, textarea, button'); }
  get content() { if (!this._content) { this._content = new Fragment(); } return this._content; }
}
for (const a of BOOL_ATTRS) {
  Object.defineProperty(Element.prototype, a === 'readonly' ? 'readOnly' : a, {
    get() { return this.hasAttribute(a); },
    set(v) { if (v) this.setAttribute(a, ''); else this.removeAttribute(a); },
  });
}

// ---------------------------------------------------------------------------------------------------- selectors
// Supported: tag, #id, .class, [attr], [attr=v], [attr^=v], [attr*=v], :not(simple), :checked, :first-child, *,
// descendant ( ) and child (>) combinators, and comma lists. Enough for this page.
function parseList(s) { return splitTop(s, ',').map((x) => parseComplex(x.trim())).filter(Boolean); }
function splitTop(s, ch) {
  const out = []; let depth = 0, cur = '', q = null;
  for (const c of s) {
    if (q) { cur += c; if (c === q) q = null; continue; }
    if (c === '"' || c === "'") { q = c; cur += c; continue; }
    if (c === '[' || c === '(') depth++;
    if (c === ']' || c === ')') depth--;
    if (c === ch && depth === 0) { out.push(cur); cur = ''; continue; }
    cur += c;
  }
  out.push(cur); return out;
}
function parseComplex(s) {
  const parts = []; let comb = ' ';
  const toks = s.replace(/\s*>\s*/g, ' > ').match(/(?:[^\s"'[\]()]+|"[^"]*"|'[^']*'|\[[^\]]*\]|\([^)]*\))+|>/g) || [];
  for (const t of toks) { if (t === '>') { comb = '>'; continue; } parts.push({ comb, simple: parseCompound(t) }); comb = ' '; }
  return parts;
}
function parseCompound(t) {
  const out = { tag: null, id: null, cls: [], attrs: [], pseudo: [] };
  const re = /([a-zA-Z][\w-]*|\*)|#([\w-]+)|\.([\w-]+)|\[\s*([\w-]+)\s*(?:([~^$*|]?=)\s*("[^"]*"|'[^']*'|[^\]]*))?\s*\]|:([\w-]+)(?:\(([^)]*)\))?/g;
  let m;
  while ((m = re.exec(t))) {
    if (m[1]) out.tag = m[1] === '*' ? null : m[1].toLowerCase();
    else if (m[2]) out.id = m[2];
    else if (m[3]) out.cls.push(m[3]);
    else if (m[4]) out.attrs.push({ name: m[4].toLowerCase(), op: m[5], val: m[6] != null ? m[6].replace(/^["']|["']$/g, '') : null });
    else if (m[7]) out.pseudo.push({ name: m[7], arg: m[8] });
  }
  return out;
}
function matchSimple(el, s) {
  if (el.nodeType !== 1) return false;
  if (s.tag && el.localName !== s.tag) return false;
  if (s.id && el.id !== s.id) return false;
  if (s.cls.length) { const c = el.classList; if (!s.cls.every((x) => c.contains(x))) return false; }
  for (const a of s.attrs) {
    const v = el.getAttribute(a.name);
    if (v == null) return false;
    if (a.op === '=' && v !== a.val) return false;
    if (a.op === '^=' && !v.startsWith(a.val)) return false;
    if (a.op === '$=' && !v.endsWith(a.val)) return false;
    if (a.op === '*=' && !v.includes(a.val)) return false;
    if (a.op === '~=' && !v.split(/\s+/).includes(a.val)) return false;
  }
  for (const p of s.pseudo) {
    if (p.name === 'not' && parseList(p.arg).some((c) => matchComplex(el, c))) return false;
    if (p.name === 'checked' && !el.checked) return false;
    if (p.name === 'first-child' && el.parentNode && el.parentNode.children[0] !== el) return false;
    if (p.name === 'last-child' && el.parentNode) { const k = el.parentNode.children; if (k[k.length - 1] !== el) return false; }
    if (p.name === 'disabled' && !el.disabled) return false;
    if (p.name === 'focus' && globalThis.document.activeElement !== el) return false;
  }
  return true;
}
function matchComplex(el, parts, i = parts.length - 1) {
  if (!matchSimple(el, parts[i].simple)) return false;
  if (i === 0) return true;
  const comb = parts[i].comb;
  if (comb === '>') return !!el.parentNode && el.parentNode.nodeType === 1 && matchComplex(el.parentNode, parts, i - 1);
  for (let p = el.parentNode; p && p.nodeType === 1; p = p.parentNode) if (matchComplex(p, parts, i - 1)) return true;
  return false;
}
function qsa(root, s) {
  const list = parseList(s), out = [];
  const walk = (n) => { for (const c of n.childNodes) { if (c.nodeType === 1) { if (list.some((sel) => matchComplex(c, sel))) out.push(c); walk(c); } } };
  walk(root);
  return out;
}

// ---------------------------------------------------------------------------------------------------- HTML in/out
const ENT = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ', middot: '·', times: '×', hellip: '…', mdash: '—', ndash: '–', larr: '←', rarr: '→', uarr: '↑', darr: '↓' };
const decode = (s) => s.replace(/&(#x?[0-9a-fA-F]+|\w+);/g, (m, e) => (e[0] === '#' ? String.fromCodePoint(e[1] === 'x' ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10)) : ENT[e] ?? m));
function parseInto(root, html) {
  const stack = [root];
  const re = /<!--([\s\S]*?)-->|<!DOCTYPE[^>]*>|<\/([a-zA-Z][\w-]*)\s*>|<([a-zA-Z][\w-]*)((?:\s+[^\s"'>\/=]+(?:\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+))?)*)\s*(\/?)>|([^<]+|<)/g;
  let m;
  while ((m = re.exec(html))) {
    const top = stack[stack.length - 1];
    if (m[1] != null) { top.appendChild(new Comment(m[1])); continue; }
    if (m[2]) { const tag = m[2].toLowerCase(); for (let i = stack.length - 1; i > 0; i--) if (stack[i].localName === tag) { stack.length = i; break; } continue; }
    if (m[3]) {
      const tag = m[3].toLowerCase(), el = globalThis.document.createElement(tag);
      const ar = /([^\s"'>\/=]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+)))?/g; let a;
      while ((a = ar.exec(m[4] || ''))) el.setAttribute(a[1], decode(a[2] ?? a[3] ?? a[4] ?? ''));
      top.appendChild(el);
      if (tag === 'option' && el.hasAttribute('selected')) { const s = el.closest('select'); if (s) s.selectedIndex = s.options.indexOf(el); }
      if (tag === 'script' || tag === 'style' || tag === 'textarea') {
        const end = html.toLowerCase().indexOf(`</${tag}`, re.lastIndex);
        const body = html.slice(re.lastIndex, end < 0 ? html.length : end);
        if (body) el.appendChild(new Text(tag === 'textarea' ? decode(body) : body));
        re.lastIndex = end < 0 ? html.length : html.indexOf('>', end) + 1;
        continue;
      }
      if (!VOID.has(tag) && !m[5]) stack.push(el);
      continue;
    }
    if (m[6]) top.appendChild(new Text(decode(m[6])));
  }
  for (const s of qsa(root, 'select')) if (s.selectedIndex < 0 && s.options.length) s.selectedIndex = 0;
}
const esc = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
function serialize(n) {
  if (n.nodeType === 3) return esc(n.data);
  if (n.nodeType === 8) return `<!--${n.data}-->`;
  if (n.nodeType === 11) return n.childNodes.map(serialize).join('');
  const attrs = [...n._attrs].map(([k, v]) => ` ${k}="${esc(v).replace(/"/g, '&quot;')}"`).join('');
  if (VOID.has(n.localName)) return `<${n.localName}${attrs}>`;
  return `<${n.localName}${attrs}>${n.childNodes.map(serialize).join('')}</${n.localName}>`;
}

// ---------------------------------------------------------------------------------------------------- document
class Document extends Node {
  constructor() { super(); this.nodeType = 9; this.readyState = 'complete'; this.visibilityState = 'visible'; this.hidden = false; this.fonts = { ready: Promise.resolve() }; }
  createElement(t) { return new Element(String(t)); }
  createElementNS(ns, t) { return new Element(String(t)); }
  createTextNode(t) { return new Text(String(t)); }
  createComment(t) { return new Comment(String(t)); }
  createDocumentFragment() { return new Fragment(); }
  createEvent() { return new Event(''); }
  getElementById(id) { return qsa(this, '#' + CSS_escape(id))[0] || null; }
  querySelector(s) { return qsa(this, s)[0] || null; }
  querySelectorAll(s) { return qsa(this, s); }
  getElementsByTagName(t) { return qsa(this, t); }
  getElementsByClassName(c) { return qsa(this, '.' + c); }
  get documentElement() { return this.children[0]; }
  get body() { return qsa(this, 'body')[0]; }
  get head() { return qsa(this, 'head')[0]; }
  elementFromPoint() { return this.body; }
  exitFullscreen() { return Promise.resolve(); }
  get fullscreenElement() { return null; }
  hasFocus() { return true; }
  execCommand() { return false; }
}
function CSS_escape(id) { return String(id).replace(/([^\w-])/g, '\\$1'); }

// ---------------------------------------------------------------------------------------------------- audio
class AudioBufferStub {
  constructor({ length = 44100, sampleRate = 44100, numberOfChannels = 2 } = {}) {
    this.length = length; this.sampleRate = sampleRate; this.numberOfChannels = numberOfChannels; this.duration = length / sampleRate;
    this._ch = Array.from({ length: numberOfChannels }, () => new Float32Array(length));
  }
  getChannelData(c) { return this._ch[c]; }
  copyToChannel(src, c) { this._ch[c].set(src.subarray(0, this.length)); }
  copyFromChannel(dst, c, off = 0) { dst.set(this._ch[c].subarray(off, off + dst.length)); }
}
class AudioContextStub extends Target {
  constructor(o = {}) {
    super(); this.sampleRate = o.sampleRate || 44100; this.state = 'running'; this.baseLatency = 0.01; this.outputLatency = 0.02;
    this._t0 = Date.now(); this.destination = anything('destination'); this.listener = anything('listener');
    this.audioWorklet = { addModule: () => Promise.resolve() };
  }
  get currentTime() { return (Date.now() - this._t0) / 1000; }
  resume() { this.state = 'running'; return Promise.resolve(); }
  suspend() { this.state = 'suspended'; return Promise.resolve(); }
  close() { this.state = 'closed'; return Promise.resolve(); }
  getOutputTimestamp() { return { contextTime: this.currentTime, performanceTime: performance.now() }; }
  createBuffer(ch, len, sr) { return new AudioBufferStub({ numberOfChannels: ch, length: len, sampleRate: sr }); }
  decodeAudioData(ab) {
    // a WAV header gives the real length; anything else decodes as one second of silence
    let len = 44100, ch = 2, sr = 44100;
    try {
      const v = new DataView(ab);
      if (v.getUint32(0) === 0x52494646) { ch = v.getUint16(22, true); sr = v.getUint32(24, true); const bits = v.getUint16(34, true); len = Math.floor((ab.byteLength - 44) / (ch * bits / 8)); }
    } catch { /* */ }
    return Promise.resolve(new AudioBufferStub({ length: Math.max(1, len), sampleRate: sr, numberOfChannels: Math.max(1, ch) }));
  }
}
for (const m of ['createGain', 'createBiquadFilter', 'createDynamicsCompressor', 'createConvolver', 'createDelay', 'createPanner',
  'createStereoPanner', 'createChannelSplitter', 'createChannelMerger', 'createAnalyser', 'createOscillator', 'createWaveShaper',
  'createConstantSource', 'createBufferSource', 'createMediaElementSource', 'createScriptProcessor', 'createIIRFilter', 'createPeriodicWave']) {
  AudioContextStub.prototype[m] = function () { const n = anything(m); n.context = this; return n; };
}
class OfflineAudioContextStub extends AudioContextStub {
  constructor(ch, len, sr) { super({ sampleRate: typeof ch === 'object' ? ch.sampleRate : sr }); this.length = typeof ch === 'object' ? ch.length : len; this._ch = typeof ch === 'object' ? ch.numberOfChannels : ch; }
  startRendering() { return Promise.resolve(new AudioBufferStub({ length: this.length, sampleRate: this.sampleRate, numberOfChannels: this._ch || 2 })); }
}

// ---------------------------------------------------------------------------------------------------- window
const base = (process.env.MIXER_SHIM_BASE || 'http://127.0.0.1:8765').replace(/\/$/, '');
const store = new Map();
const localStorage = {
  getItem: (k) => (store.has(k) ? store.get(k) : null), setItem: (k, v) => store.set(k, String(v)), removeItem: (k) => store.delete(k),
  clear: () => store.clear(), key: (i) => [...store.keys()][i] ?? null, get length() { return store.size; },
};
const document = new Document();
const window = new Target();
Object.assign(window, {
  document, localStorage, sessionStorage: localStorage, devicePixelRatio: 1, innerWidth: 1440, innerHeight: 900,
  location: new URL(base + '/' + (process.env.MIXER_SHIM_QUERY || '')),
  navigator: { userAgent: 'node-shim', platform: 'Linux', clipboard: { writeText: () => Promise.resolve() }, mediaDevices: undefined, maxTouchPoints: 0 },
  matchMedia: (q) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} }),
  getComputedStyle: (el) => Object.assign(styleObject(el), { getPropertyValue: (k) => (el && el.style && el.style[k]) || '' }),
  requestAnimationFrame: (f) => setTimeout(() => { try { f(performance.now()); } catch (e) { report('requestAnimationFrame', e); } }, 16),
  cancelAnimationFrame: (id) => clearTimeout(id),
  requestIdleCallback: (f) => setTimeout(() => f({ timeRemaining: () => 10, didTimeout: false }), 1),
  cancelIdleCallback: (id) => clearTimeout(id),
  ResizeObserver: class { observe() {} unobserve() {} disconnect() {} },
  MutationObserver: class { observe() {} disconnect() {} takeRecords() { return []; } },
  IntersectionObserver: class { observe() {} unobserve() {} disconnect() {} },
  AudioContext: AudioContextStub, webkitAudioContext: AudioContextStub, OfflineAudioContext: OfflineAudioContextStub,
  AudioWorkletNode: class extends Target { constructor() { super(); this.port = { postMessage() {}, onmessage: null }; this.parameters = { get: (k) => anything(`param ${k}`), has: () => true, forEach() {} }; } connect() {} disconnect() {} },   // parameters: an AudioParamMap
  AudioBuffer: AudioBufferStub,
  Event, CustomEvent, KeyboardEvent, MouseEvent, PointerEvent, WheelEvent, FocusEvent: Event, InputEvent: Event, DragEvent: MouseEvent,
  Node, Element, HTMLElement: Element, HTMLCanvasElement: Element, HTMLInputElement: Element, HTMLSelectElement: Element, Text, DocumentFragment: Fragment,
  DOMParser: class { parseFromString(s) { const d = new Document(); parseInto(d, s); return d; } },
  CSS: { escape: CSS_escape, supports: () => false },
  scrollTo() {}, alert() {}, confirm: () => true, prompt: () => null, open: () => null, print() {}, focus() {},
  getSelection: () => ({ removeAllRanges() {}, addRange() {}, toString: () => '' }),
  Image: class extends Target { constructor() { super(); setTimeout(() => this.onload && this.onload(), 1); } },
  Audio: class extends Target { play() { return Promise.resolve(); } pause() {} },
  Path2D: class { moveTo() {} lineTo() {} rect() {} arc() {} closePath() {} bezierCurveTo() {} quadraticCurveTo() {} },
  __apiBase: '',
  history: { state: null, length: 1, pushState() {}, replaceState() {}, back() {}, forward() {} },
});
window.window = window; window.self = window; window.globalThis = window;
const realFetch = globalThis.fetch;
window.fetch = (u, o) => {
  const url = typeof u === 'string' ? u : u.url;
  if (/^https?:/.test(url) && !url.startsWith(base)) return Promise.reject(new TypeError('offline in the node shim: ' + url));
  return realFetch(/^https?:/.test(url) ? url : base + (url.startsWith('/') ? '' : '/') + url, o);
};
window.ERRORS = ERRORS;
window.onerror = null;

for (const [k, v] of Object.entries(window)) { if (!(k in globalThis) || ['location', 'navigator', 'fetch', 'localStorage', 'Event', 'CustomEvent', 'KeyboardEvent', 'MouseEvent', 'PointerEvent', 'WheelEvent', 'FocusEvent', 'InputEvent', 'DragEvent', 'history'].includes(k)) { try { globalThis[k] = v; } catch { Object.defineProperty(globalThis, k, { value: v, configurable: true, writable: true }); } } }
for (const k of ['addEventListener', 'removeEventListener', 'dispatchEvent', '_fire', '_ls']) globalThis[k] = typeof window[k] === 'function' ? window[k].bind(window) : window[k];
globalThis.window = window; globalThis.document = document;
try { Object.defineProperty(globalThis, 'navigator', { value: window.navigator, configurable: true }); } catch { /* */ }
document.defaultView = window; document.activeElement = null;

// the page itself
const html = process.env.MIXER_SHIM_HTML ? fs.readFileSync(process.env.MIXER_SHIM_HTML, 'utf8') : '<!DOCTYPE html><html><head></head><body></body></html>';
parseInto(document, html.replace(/<script[\s\S]*?<\/script>/gi, ''));
document.activeElement = document.body;

process.on('unhandledRejection', (e) => report('unhandled rejection', e));
process.on('uncaughtException', (e) => report('uncaught exception', e));

export { ERRORS, report, anything };
