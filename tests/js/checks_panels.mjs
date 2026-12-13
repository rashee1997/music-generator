// checks_panels.mjs - the view toggles, close buttons, panel keys and the bottom panel closing on its open tab (panels.js).
export default async function ({ window, document, wait }) {
  const out = {};
  const btns = [...document.querySelectorAll('#viewbtns button')].map((b) => [b.dataset.view, b.classList.contains('on')]);
  out.toggles = btns;
  out.closes = document.querySelectorAll('.pclose').length;
  document.querySelector('#viewbtns button[data-view="dock:mixer"]').click(); await wait(50);
  out.afterMixer = { dock: window.mixer.state('layout').layout.panels.dock, tab: window.mixer.state('layout').layout.dock_tab };
  document.querySelector('#dock .dock-tabs button[data-tab="mixer"]').click(); await wait(50);
  out.afterSameTab = window.mixer.state('layout').layout.panels.dock;
  window.dispatchEvent(Object.assign(new KeyboardEvent('keydown', { key: 'i', bubbles: true })));
  out.afterI = window.mixer.state('layout').layout.panels.strip;
  document.querySelector('#strip > .panelhead .pclose') ; 
  window.dispatchEvent(new KeyboardEvent('keydown', { key: 'i', bubbles: true }));
  document.querySelector('#strip > .panelhead .pclose').click(); await wait(20);
  out.afterClose = window.mixer.state('layout').layout.panels.strip;
  out.layout = window.mixer.state('layout').layout.name;
  return out;
}
