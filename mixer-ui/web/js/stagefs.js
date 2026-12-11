// stagefs.js - fullscreen 3D Stage mode with a Back button and draggable floating overlay cards.
import { h } from './strip.js';
import { fmt } from './ui.js';

export function createStageFullscreen({ wrap, stageEl, cardsEl, backBtn, fsBtn, getState, onPlay, onStop, onSeek, onTrackEdit }) {
  let open = false, placed = false, topZ = 1;

  const makeCard = (id, title, body) => {
    const minBtn = h('button', { title: 'Collapse / expand' }, '−');
    const head = h('div', { class: 'fs-card-head' }, h('span', {}, title), minBtn);
    const card = h('div', { class: 'fs-card', 'data-card': id }, head, h('div', { class: 'fs-card-body' }, body));
    card.addEventListener('pointerdown', () => { card.style.zIndex = String(++topZ); });
    minBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      const m = card.classList.toggle('min');
      minBtn.textContent = m ? '+' : '−';
      clampCard(card);
    });
    head.addEventListener('pointerdown', (e) => {
      if (e.target === minBtn) return;
      e.preventDefault();
      head.setPointerCapture(e.pointerId);
      const sx = e.clientX - card.offsetLeft, sy = e.clientY - card.offsetTop;
      const mv = (ev) => {
        const maxX = Math.max(8, stageEl.clientWidth - card.offsetWidth - 8);
        const maxY = Math.max(8, stageEl.clientHeight - card.offsetHeight - 8);
        card.style.left = `${Math.max(8, Math.min(maxX, ev.clientX - sx))}px`;
        card.style.top = `${Math.max(8, Math.min(maxY, ev.clientY - sy))}px`;
      };
      const up = () => { head.removeEventListener('pointermove', mv); head.removeEventListener('pointerup', up); };
      head.addEventListener('pointermove', mv); head.addEventListener('pointerup', up);
    });
    cardsEl.appendChild(card);
    return card;
  };

  function clampCard(card) {
    const maxX = Math.max(8, stageEl.clientWidth - card.offsetWidth - 8);
    const maxY = Math.max(8, stageEl.clientHeight - card.offsetHeight - 8);
    card.style.left = `${Math.max(8, Math.min(maxX, card.offsetLeft))}px`;
    card.style.top = `${Math.max(8, Math.min(maxY, card.offsetTop))}px`;
  }

  // 1. Transport card
  const playBtn = h('button', { class: 'primary', onclick: onPlay }, '▶');
  const stopBtn = h('button', { onclick: onStop }, '■');
  const timeLbl = h('span', { class: 'mono sub', style: 'margin-left:auto' }, '0:00.0');
  const seekInp = h('input', { type: 'range', min: 0, max: 60, step: 0.05, value: 0 });
  seekInp.addEventListener('input', () => onSeek(Number(seekInp.value) || 0));
  const cTransport = makeCard('transport', 'Transport', h('div', {},
    h('div', { class: 'fs-row' }, stopBtn, playBtn, timeLbl),
    h('div', { class: 'fs-row', style: 'margin-top:4px' }, seekInp)));

  // 2. Selected Part card
  const partTitle = h('div', { class: 'sub' }, 'Click a node on stage to edit');
  const lvlVal = h('span', { class: 'mono sub', style: 'width:46px;text-align:right' }, '0.0 dB');
  const lvlInp = h('input', { type: 'range', min: -24, max: 12, step: 0.2, value: 0 });
  const distVal = h('span', { class: 'mono sub', style: 'width:46px;text-align:right' }, '2.0 m');
  const distInp = h('input', { type: 'range', min: 0.4, max: 14, step: 0.1, value: 2 });
  const partCtls = h('div', { hidden: true },
    h('div', { class: 'fs-row' }, h('span', { class: 'sub', style: 'width:34px' }, 'Gain'), lvlInp, lvlVal),
    h('div', { class: 'fs-row', style: 'margin-top:4px' }, h('span', { class: 'sub', style: 'width:34px' }, 'Dist'), distInp, distVal));
  lvlInp.addEventListener('input', () => {
    const v = Number(lvlInp.value); lvlVal.textContent = `${v.toFixed(1)} dB`;
    onTrackEdit({ gain_db: v });
  });
  distInp.addEventListener('input', () => {
    const v = Number(distInp.value); distVal.textContent = `${v.toFixed(1)} m`;
    onTrackEdit({ distance_m: v });
  });
  const cPart = makeCard('part', 'Selected Part', h('div', {}, partTitle, partCtls));

  // 3. Mix & Room card
  const mixSummary = h('div', { class: 'sub' }, 'No project loaded');
  const cMix = makeCard('mix', 'Mix & Room', mixSummary);

  function defaultPositions() {
    const w = stageEl.clientWidth || 900, hgt = stageEl.clientHeight || 600;
    cTransport.style.left = '12px'; cTransport.style.top = '12px';
    cPart.style.left = `${Math.max(12, w - 242)}px`; cPart.style.top = `${Math.max(12, hgt - 170)}px`;
    cMix.style.left = '12px'; cMix.style.top = `${Math.max(12, Math.min(hgt - 120, 118))}px`;
    [cTransport, cPart, cMix].forEach(clampCard);
    placed = true;
  }

  function sync() {
    if (!open) return;
    const { S, trackInfo, mess, playing, time, rigLabel } = getState();
    playBtn.textContent = playing ? '❚❚' : '▶';
    const dur = Math.max(1, (S && S.duration_s) || 60);
    seekInp.max = String(dur); seekInp.value = String(Math.min(dur, time || 0));
    timeLbl.textContent = `${fmt(time || 0)} / ${fmt(dur)}`;

    if (trackInfo) {
      partTitle.textContent = `${trackInfo.name}${trackInfo.badge}`;
      partCtls.hidden = false;
      const g = Number(trackInfo.gain_db || 0), d = Number(trackInfo.distance_m ?? 2);
      lvlInp.value = String(g); lvlVal.textContent = `${g.toFixed(1)} dB`;
      distInp.value = String(d); distVal.textContent = `${d.toFixed(1)} m`;
    } else {
      partTitle.textContent = 'Click a node on stage to inspect';
      partCtls.hidden = true;
    }

    const c = (mess && mess.counts) || {};
    const rt = S && S.space && S.space.rt60 != null ? `${S.space.rt60}s` : 'dry';
    mixSummary.textContent = `Fight ${c.clash || 0} · Crowd ${c.crowd || 0} · Bleed ${c.bleed || 0} · Busy ${c.clutter || 0} | Room ${rt}${rigLabel ? ` · ${rigLabel}` : ''}`;
  }

  function toggle(force) {
    open = force !== undefined ? !!force : !open;
    wrap.classList.toggle('fs', open);
    backBtn.hidden = !open;
    cardsEl.hidden = !open;
    fsBtn.textContent = open ? 'Exit Fullscreen' : '⛶ Fullscreen';
    window.dispatchEvent(new Event('resize'));
    if (open) {
      requestAnimationFrame(() => { if (!placed) defaultPositions(); else [cTransport, cPart, cMix].forEach(clampCard); sync(); });
    }
  }

  backBtn.addEventListener('click', () => toggle(false));
  fsBtn.addEventListener('click', () => toggle());
  window.addEventListener('resize', () => { if (open) [cTransport, cPart, cMix].forEach(clampCard); });
  return { toggle, sync, isOpen: () => open };
}
