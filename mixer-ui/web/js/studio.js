// studio.js - the designers as full-screen views over the mixer: the Room (a space's physics), the Ambience (an
// environment or a biome) and the Instrument (a hybrid or a physical model). One view at a time, with its own header:
// ← Back to the mix, the view tabs, what is being edited, whether it is saved, Revert and Save.
//
// A view is an object the studio drives (roomdesigner.js, ambdesigner.js, designer.js):
//   el            its body element (the studio mounts it)
//   show(arg)     about to be shown; `arg` may name a preset to open ({from: name})
//   hide()        no longer shown (stop its sound)
//   dirty()       true while it holds changes that are not saved
//   isNew()       true for a design that is not in the project yet (a copy, a blank) and has no changes
//   title()       what it edits now ("hall_copy", "new room"), '' when nothing is open
//   status()      {problems, warnings} counts for the header
//   save()        Promise<boolean>: write the design (the view asks for anything it needs first)
//   revert()      back to the last saved (or opened) state
//   reset()       a new project was opened: forget everything
//   design        optional {get(), set(doc), problems()}: the design open now as JSON, for the control API
// Leaving a view that holds unsaved changes (Back, another tab, the browser's Back, another project, closing the
// window) asks first: Save, Discard or Stay. Nothing is ever written without the Save button or that question.
import { h } from './strip.js';
import { choose, toast } from './ui.js';

export function createStudio(views, opts = {}) {
  const root = h('section', { id: 'studio', hidden: true });
  const tabs = h('div', { class: 'st-tabs' });
  const what = h('span', { class: 'st-what' });
  const state = h('span', { class: 'st-state' });
  const revertBtn = h('button', { title: 'Back to the last saved state of this design' }, 'Revert');
  const saveBtn = h('button', { class: 'primary', title: 'Write this design into the project (Ctrl+S)' }, 'Save');
  const back = h('button', { class: 'st-back', title: 'Back to the mix (Esc)' }, '← Back to mix');
  const body = h('div', { class: 'st-body' });
  // the co-pilot works on the designers too (Alt+I): this page covers the mixer's header, so it carries its own button
  const copilotBtn = h('button', { class: 'copilot-toggle', title: 'AI co-pilot: ask it to design or fix this preset (Alt+I)',
    onclick: () => window.dispatchEvent(new Event('copilot-toggle')) }, 'Co-pilot');
  root.append(h('header', { class: 'st-head' }, back, tabs, h('span', { class: 'st-sep' }), what, state, h('span', { class: 'grow' }), revertBtn, saveBtn, copilotBtn), body);
  document.body.append(root);

  let cur = null, open = false, saving = false;
  for (const [id, v] of Object.entries(views)) {
    v.el.classList.add('st-view'); v.el.hidden = true; body.append(v.el);
    tabs.append(h('button', { 'data-id': id, title: v.hint || '', onclick: () => go(id) }, v.label));
  }

  function update() {
    if (!cur) return;
    const v = views[cur], d = v.dirty(), s = v.status ? v.status() : {}, t = v.title(), fresh = v.isNew && v.isNew();
    tabs.querySelectorAll('button').forEach((b) => b.classList.toggle('on', b.dataset.id === cur));
    what.textContent = t ? `${v.noun}: ${t}` : `No ${v.noun.toLowerCase()} open`;
    state.className = `st-state ${d ? 'dirty' : fresh ? 'fresh' : t ? 'clean' : ''}`;
    state.textContent = !t ? '' : d ? '● Unsaved changes' : fresh ? '○ Not in the project yet' : '✓ Saved';
    if (s.problems) state.textContent += ` · ${s.problems} problem${s.problems > 1 ? 's' : ''}`;
    else if (s.warnings) state.textContent += ` · ${s.warnings} warning${s.warnings > 1 ? 's' : ''}`;
    saveBtn.disabled = saving || !t || !(d || fresh) || (s.problems > 0);
    saveBtn.textContent = saving ? 'Saving…' : 'Save';
    revertBtn.disabled = !d;
    document.title = `${d ? '● ' : ''}${v.label} — Mixer`;
  }

  // the one question before unsaved work is left behind; true when it is fine to go on
  async function guard(why) {
    if (!cur || !views[cur].dirty()) return true;
    const v = views[cur];
    const r = await choose('Unsaved changes', h('p', {}, `${v.noun} "${v.title()}" has changes that are not saved. ${why || ''}`), [
      { label: 'Stay', value: 'stay' }, { label: 'Discard changes', value: 'discard', danger: true }, { label: 'Save', value: 'save', primary: true }]);
    if (r === 'save') return doSave();
    if (r === 'discard') { v.revert(); update(); return true; }
    return false;
  }

  async function doSave() {
    if (!cur || saving) return false;
    saving = true; update();
    let ok = false;
    try { ok = await views[cur].save(); } catch (e) { toast(e.message, true); }
    saving = false; update();
    if (ok && opts.onSaved) opts.onSaved(cur);     // the mixer keeps its idea of the files on disk current
    return ok;
  }

  async function go(id, arg) {
    if (!views[id]) return;
    if ((id !== cur || arg) && !(await guard('Leave it anyway?'))) return;
    if (cur && cur !== id) { views[cur].hide(); views[cur].el.hidden = true; }
    if (!open) {
      open = true; root.hidden = false; document.body.classList.add('studio-open');
      history.pushState({ studio: id }, '', location.href);
      if (opts.onOpen) opts.onOpen();
    }
    cur = id; views[id].el.hidden = false;
    try { await views[id].show(arg); } catch (e) { toast(e.message, true); }
    update();
  }

  async function close(fromHistory) {
    if (!open) return true;
    if (!(await guard('Go back to the mix anyway?'))) { if (fromHistory) history.pushState({ studio: cur }, '', location.href); return false; }
    views[cur].hide(); views[cur].el.hidden = true; cur = null;
    open = false; root.hidden = true; document.body.classList.remove('studio-open'); document.title = 'Mixer — music-generator';
    if (!fromHistory && history.state && history.state.studio) history.back();
    if (opts.onClose) opts.onClose();
    return true;
  }

  back.addEventListener('click', () => close(false));
  saveBtn.addEventListener('click', doSave);
  revertBtn.addEventListener('click', async () => {
    const r = await choose('Revert', `Throw away the changes to "${views[cur].title()}" since it was last saved?`, [
      { label: 'Keep editing', value: false }, { label: 'Revert', value: true, danger: true }]);
    if (r) { views[cur].revert(); update(); }
  });
  window.addEventListener('popstate', () => { if (open) close(true); });
  window.addEventListener('keydown', (e) => {
    if (!open || document.querySelector('dialog[open]')) return;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') { e.preventDefault(); e.stopImmediatePropagation(); if (!saveBtn.disabled) doSave(); return; }
    const typing = ['INPUT', 'SELECT', 'TEXTAREA'].includes(e.target.tagName);
    // the view hears a key first: Esc that ends something of its own (a macro being assigned) does not leave the view
    if (!typing && views[cur].onKey) views[cur].onKey(e);
    if (e.key === 'Escape' && !typing && !e.defaultPrevented) { e.preventDefault(); close(false); }
  }, true);

  return {
    open: go, close: () => close(false), isOpen: () => open, update, guard,
    // for the control API (wiring/studiocmds.js): the view shown now, its header facts and its design hooks
    current: () => (open ? cur : null),
    views: () => Object.keys(views),
    view: (id) => views[id || cur] || null,
    describe(id) {
      const k = id || cur, v = views[k];
      if (!v) return null;
      return { view: k, open: open && cur === k, noun: v.noun, editing: v.title() || null, dirty: v.dirty(), new: !!(v.isNew && v.isNew()), status: v.status ? v.status() : {} };
    },
    save: () => doSave(),
    revert() { if (cur) { views[cur].revert(); update(); } },
    dirty: () => Object.values(views).some((v) => v.dirty()),
    // a new project: unsaved designs of the old one are asked about first (false: stay on the old project)
    async beforeProject() {
      const dirty = Object.entries(views).filter(([, v]) => v.dirty());
      if (!dirty.length) return true;
      const names = dirty.map(([, v]) => `${v.noun.toLowerCase()} "${v.title()}"`).join(', ');
      const r = await choose('Unsaved designs', `The ${names} ${dirty.length > 1 ? 'have' : 'has'} unsaved changes. Opening another project drops them.`, [
        { label: 'Stay', value: false }, { label: 'Discard and open', value: true, danger: true }]);
      return !!r;
    },
    reset() { for (const v of Object.values(views)) v.reset(); update(); },
  };
}
