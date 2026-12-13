// stage.js - where each part sits around the listener. Three.js when it loads (from the CDN in index.html's import map),
// a flat top view otherwise; both speak the same interface and the same engine convention:
//   azimuth  degrees, 0 = front, + = right (the engine pans by sin(az));  elevation degrees, + = up;  distance metres >= 0.5
// Drag a part to move it on the floor; Shift+drag (or the right column's Height) to raise it. Right-drag orbits, wheel zooms.
// placeOf(track) is where a part is NOW (a moving part follows its path with the playhead); setPaths draws each moving
// part's whole path with its keys; setRoom draws the room heard now as its box around the listener (the space
// preset's geometry: x = width, -z = length ahead, y = height, the listener at geometry.listener).

const RINGS = [1, 2, 3, 5, 8];
const R = Math.PI / 180;

export function toXYZ(az, el, d) {
  const ce = Math.cos(el * R);
  return [d * ce * Math.sin(az * R), d * Math.sin(el * R), -d * ce * Math.cos(az * R)];
}

export function fromXYZ(x, y, z) {
  const r = Math.hypot(x, z), d = Math.max(0.5, Math.hypot(r, y));
  return { azimuth: Math.round(Math.atan2(x, -z) / R), elevation: Math.round(Math.atan2(y, r) / R), distance: +d.toFixed(2) };
}

export async function createStage(el, cb) {
  try {
    const THREE = await import('three');
    const extras = {};
    try { extras.RoomEnvironment = (await import('three/addons/environments/RoomEnvironment.js')).RoomEnvironment; } catch { /* plain lights */ }
    return threeStage(THREE, el, cb, extras);
  } catch (e) {
    console.warn('three.js unavailable, using the flat stage', e);
    return flatStage(el, cb);
  }
}

// ------------------------------------------------------------------------------------------------ 3D
// Lit like a stage (image-based reflections, a key and a rim light, contact shadows, fog into the distance). While
// playing, every part glows and swells with the level heard now, sends out a wave when a note starts and leaves a
// fading trail as it moves; the app feeds positions and levels at the HEARD song position, so picture and sound stay
// locked. Views: 3D, Top, Front and Ear (from the listener's head). The Look menu switches the effects; Sync shows the
// measured output delay and a trim.
// Kept readable on purpose: names are HTML labels at one size that step aside instead of piling up (the selected and
// hovered part always win), only the selected or focused part's path is drawn unless "Paths: all" is on, clash lines
// show for the part in focus, the room is a faint outline with its name in the corner, and the camera frames the parts
// (Fit), not the room. Views: 3D, Top (azimuth reads as a clock) and Front (height reads directly).
function threeStage(THREE, el, cb, extras = {}) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' });
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.05;
  if ('outputColorSpace' in renderer) renderer.outputColorSpace = THREE.SRGBColorSpace;
  el.appendChild(renderer.domElement);
  const scene = new THREE.Scene();
  scene.fog = new THREE.FogExp2(0x0b0e17, 0.03);
  // image-based lighting: a soft studio room reflected in the parts' glossy coats (when the addon loads)
  if (extras.RoomEnvironment) {
    try {
      const pm = new THREE.PMREMGenerator(renderer);
      scene.environment = pm.fromScene(new extras.RoomEnvironment(), 0.04).texture; pm.dispose();
    } catch (e) { console.warn('stage environment', e); }
  }
  const cam = new THREE.PerspectiveCamera(45, 1, 0.05, 2000);
  const VIEWS = { '3d': { yaw: 0, pitch: 0.95 }, top: { yaw: 0, pitch: 1.5 }, front: { yaw: 0, pitch: 0.12 }, ear: { yaw: 0, pitch: 0 } };
  // the camera eases toward `orbit` (the goal); `cur` is where it is this frame
  const orbit = { yaw: 0, pitch: 0.95, dist: 12, target: new THREE.Vector3(0, 0, 0) };
  const cur = { yaw: 0, pitch: 0.95, dist: 12, target: new THREE.Vector3(0, 0, 0) };
  let dirty = true, easing = false;
  const markDirty = () => { dirty = true; };
  const shared = new Set();
  const disposeGroup = (grp) => {
    grp.traverse((o) => {
      if (o.geometry && !shared.has(o.geometry)) o.geometry.dispose();
      if (o.material) for (const m of [].concat(o.material)) if (!shared.has(m)) m.dispose();
    });
    grp.clear();
  };
  const place = (now) => {
    if (now) { cur.yaw = orbit.yaw; cur.pitch = orbit.pitch; cur.dist = orbit.dist; cur.target.copy(orbit.target); }
    easing = true; dirty = true;
  };
  function applyCam() {
    if (view === 'ear') {                               // the listener's own view: from the head, looking where you turn
      const hp = head.position;
      cam.position.set(hp.x, hp.y + 0.04, hp.z);
      cam.up.set(0, 1, 0);
      cam.lookAt(hp.x + Math.sin(cur.yaw) * Math.cos(cur.pitch) * -1, hp.y + 0.04 + Math.sin(cur.pitch), hp.z - Math.cos(cur.yaw) * Math.cos(cur.pitch));
      return;
    }
    cam.position.set(cur.target.x + cur.dist * Math.sin(cur.yaw) * Math.cos(cur.pitch),
      cur.target.y + cur.dist * Math.sin(cur.pitch), cur.target.z + cur.dist * Math.cos(cur.yaw) * Math.cos(cur.pitch));
    cam.up.set(0, 1, 0); if (cur.pitch > 1.45) cam.up.set(0, 0, -1);      // top view: the front is up on screen
    cam.lookAt(cur.target);
  }
  function stepCam(dt) {
    if (!easing) return false;
    const k = 1 - Math.exp(-dt * 10);
    let dy = orbit.yaw - cur.yaw;
    cur.yaw += dy * k; cur.pitch += (orbit.pitch - cur.pitch) * k; cur.dist += (orbit.dist - cur.dist) * k; cur.target.lerp(orbit.target, k);
    dy = orbit.yaw - cur.yaw;
    if (Math.abs(dy) < 1e-4 && Math.abs(orbit.pitch - cur.pitch) < 1e-4 && Math.abs(orbit.dist - cur.dist) < 1e-3 && cur.target.distanceTo(orbit.target) < 1e-3) {
      place(true); easing = false;
    }
    return true;
  }

  // ---- light: a cool sky over a dark floor, a warm key and a rim from behind, as a stage is lit
  scene.add(new THREE.HemisphereLight(0xc8d4ff, 0x141826, scene.environment ? 0.55 : 1.2));
  const key = new THREE.DirectionalLight(0xfff1e0, 1.1); key.position.set(3, 8, 4); scene.add(key);
  const rim = new THREE.DirectionalLight(0x8fa8ff, 0.6); rim.position.set(-4, 3, -6); scene.add(rim);

  // ---- textures drawn once: a soft glow, a contact shadow and the floor's fade to the edge
  const radial = (stops, size = 128) => {
    const c = document.createElement('canvas'); c.width = c.height = size;
    const g = c.getContext('2d'), gr = g.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
    for (const [o, col] of stops) gr.addColorStop(o, col);
    g.fillStyle = gr; g.fillRect(0, 0, size, size);
    const t = new THREE.CanvasTexture(c); if ('colorSpace' in t) t.colorSpace = THREE.SRGBColorSpace; return t;
  };
  const glowTex = radial([[0, 'rgba(255,255,255,1)'], [0.18, 'rgba(255,255,255,0.55)'], [0.45, 'rgba(255,255,255,0.12)'], [1, 'rgba(255,255,255,0)']]);
  const shadowTex = radial([[0, 'rgba(0,0,0,0.75)'], [0.5, 'rgba(0,0,0,0.3)'], [1, 'rgba(0,0,0,0)']]);
  const floorTex = radial([[0, 'rgba(255,255,255,1)'], [0.6, 'rgba(255,255,255,0.75)'], [1, 'rgba(255,255,255,0)']], 256);
  const waveGeo = new THREE.RingGeometry(0.94, 1, 64); shared.add(waveGeo);
  const plane = new THREE.PlaneGeometry(1, 1).rotateX(-Math.PI / 2); shared.add(plane);

  // ---- HTML overlay: labels, the room's name, the view buttons and a key
  el.classList.add('st3d');
  const layer = document.createElement('div'); layer.className = 'st-layer'; el.appendChild(layer);
  const leaders = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); leaders.setAttribute('class', 'st-leaders'); layer.appendChild(leaders);
  const hud = document.createElement('div'); hud.className = 'st-hud'; el.appendChild(hud);
  const roomTag = document.createElement('div'); roomTag.className = 'st-room'; roomTag.hidden = true; el.appendChild(roomTag);
  const legend = document.createElement('div'); legend.className = 'st-legend';
  legend.innerHTML = '<span><i class="lg-you"></i>you, facing front</span><span><i class="lg-dot"></i>part (size and glow = level heard now)</span>' +
    '<span><i class="lg-wave"></i>wave = a sudden rise in level (an attack)</span><span><i class="lg-trail"></i>trail = where it just was</span><span><i class="lg-key"></i>movement key</span>' +
    '<span><i class="lg-clash"></i>clash with the part in focus</span><span><i class="lg-ring"></i>metres from you</span>';
  el.appendChild(legend);
  const pref = (k, d) => localStorage.getItem(`stage.${k}`) || d;
  let pathMode = pref('paths', 'focus'), labelMode = pref('labels', 'auto');
  let fx = { waves: pref('waves', '1') === '1', rays: pref('rays', '0') === '1', trails: pref('trails', '1') === '1', tour: pref('tour', '0') === '1' };
  const btn = (txt, title, on, cls) => { const b = document.createElement('button'); b.textContent = txt; b.title = title; b.onclick = on; if (cls) b.className = cls; hud.appendChild(b); return b; };
  const viewBtns = {};
  for (const [k, txt, title] of [['3d', '3D', 'Tilted view'], ['top', 'Top', 'From above: the front is up, azimuth reads as a clock'],
    ['front', 'Front', 'From behind the listener: height reads directly'], ['ear', 'Ear', 'From the listener\'s head: drag to turn your head, wheel to zoom']])
    viewBtns[k] = btn(txt, title, () => setView(k));
  btn('Fit', 'Frame every part', () => fit());
  const sep = document.createElement('span'); sep.className = 'st-sep'; hud.appendChild(sep);
  const pathBtn = btn('', 'Movement paths: only the selected or focused part, or every moving part', () => { pathMode = pathMode === 'all' ? 'focus' : 'all'; localStorage.setItem('stage.paths', pathMode); syncHud(); applyVis(); }, 'st-opt');
  const labBtn = btn('', 'Names: step aside when they would overlap, or every name', () => { labelMode = labelMode === 'all' ? 'auto' : 'all'; localStorage.setItem('stage.labels', labelMode); syncHud(); markDirty(); }, 'st-opt');
  // the look menu: what the stage animates
  const fxBtn = btn('Look ▾', 'What the stage shows while playing', () => { fxMenu.hidden = !fxMenu.hidden; syncMenu.hidden = true; }, 'st-opt');
  const fxMenu = document.createElement('div'); fxMenu.className = 'st-menu'; fxMenu.hidden = true; el.appendChild(fxMenu);
  const fxItems = [['waves', 'Sound waves', 'A ring leaves a part on each attack (a jump of 5 dB or more in its level)'], ['trails', 'Motion trails', 'A moving part leaves a fading trail of the last seconds'],
    ['rays', 'Direct-sound rays', 'A line from each sounding part to your head, as bright as it is loud'], ['tour', 'Auto orbit', 'The camera circles slowly while playing']];
  for (const [k, txt, title] of fxItems) {
    const lab = document.createElement('label'); lab.title = title;
    const cbx = document.createElement('input'); cbx.type = 'checkbox'; cbx.checked = fx[k];
    cbx.onchange = () => { fx[k] = cbx.checked; localStorage.setItem(`stage.${k}`, cbx.checked ? '1' : '0'); applyFx(); };
    lab.append(cbx, ` ${txt}`); fxMenu.appendChild(lab);
  }
  // audio / picture sync: the measured output latency, and a hand trim for devices that misreport it (Bluetooth)
  const syncBtn = btn('Sync', 'Picture and sound: the measured output delay and a trim', () => { syncMenu.hidden = !syncMenu.hidden; fxMenu.hidden = true; readSync(); }, 'st-opt');
  const syncMenu = document.createElement('div'); syncMenu.className = 'st-menu st-sync'; syncMenu.hidden = true; el.appendChild(syncMenu);
  const syncInfo = document.createElement('div'); syncInfo.className = 'sub';
  const trim = document.createElement('input'); trim.type = 'range'; trim.min = -150; trim.max = 300; trim.step = 5;
  trim.value = cb.avOffset ? cb.avOffset() : 0;
  const trimVal = document.createElement('span'); trimVal.className = 'mono';
  const trimRow = document.createElement('div'); trimRow.className = 'st-row'; trimRow.append('Trim ', trim, trimVal);
  const trimReset = document.createElement('button'); trimReset.textContent = 'Reset'; trimReset.onclick = () => { trim.value = 0; trim.oninput(); };
  trimRow.appendChild(trimReset);
  const trimHelp = document.createElement('div'); trimHelp.className = 'sub';
  trimHelp.textContent = 'Positive: the picture waits longer (sound arrives late, e.g. Bluetooth headphones).';
  syncMenu.append(syncInfo, trimRow, trimHelp);
  trim.oninput = () => { trimVal.textContent = `${trim.value > 0 ? '+' : ''}${trim.value} ms`; cb.setAvOffset && cb.setAvOffset(Number(trim.value)); readSync(); };
  trim.oninput();
  function readSync() {
    const l = cb.latencyMs ? cb.latencyMs() : 0;
    syncInfo.textContent = `Locked to the audio clock. Output delay measured: ${Math.round(l)} ms (trim included), compensated.`;
  }
  const keyBtn = btn('?', 'Show or hide the key', () => { legend.hidden = !legend.hidden; localStorage.setItem('stage.legend', legend.hidden ? '0' : '1'); syncHud(); });
  legend.hidden = localStorage.getItem('stage.legend') === '0';
  let view = '3d';
  function syncHud() {
    for (const [k, b] of Object.entries(viewBtns)) b.classList.toggle('on', k === view);
    pathBtn.textContent = pathMode === 'all' ? 'Paths: all' : 'Paths: focus'; labBtn.textContent = labelMode === 'all' ? 'Names: all' : 'Names: tidy';
    keyBtn.classList.toggle('on', !legend.hidden);
    fxBtn.classList.toggle('on', !fxMenu.hidden); syncBtn.classList.toggle('on', !syncMenu.hidden);
  }
  hud.addEventListener('click', () => syncHud());
  function setView(k) {
    const was = view; view = k;
    cam.fov = k === 'ear' ? 70 : 45; cam.updateProjectionMatrix();
    head.visible = k !== 'ear';
    Object.assign(orbit, VIEWS[k]);
    if (k === 'ear' || was === 'ear') place(true); else place();
    syncHud();
  }

  const labels = [];                     // {el, obj (Object3D or Vector3), prio(), show(), cls}
  function addLabel(text, cls, obj, prio, show) {
    const d = document.createElement('div'); d.className = `st-lab ${cls || ''}`; d.textContent = text; layer.appendChild(d);
    const L = { el: d, obj, prio: prio || (() => 0), show: show || (() => true) }; labels.push(L); return L;
  }
  function dropLabels(pred) { for (let i = labels.length - 1; i >= 0; i--) if (pred(labels[i])) { labels[i].el.remove(); labels.splice(i, 1); } }

  // ---- the floor: a dark disc that fades out, distance rings (only as far as the parts go), spokes and direction ticks
  const floorDisc = new THREE.Mesh(new THREE.CircleGeometry(1, 96).rotateX(-Math.PI / 2),
    new THREE.MeshStandardMaterial({ color: 0x0e1220, roughness: 0.95, metalness: 0, envMapIntensity: 0.25, transparent: true, opacity: 0.9, alphaMap: floorTex, depthWrite: false }));
  floorDisc.position.y = -0.004; floorDisc.renderOrder = -2; scene.add(floorDisc);
  const floor = new THREE.Group(); scene.add(floor);
  const RING_SET = [1, 2, 3, 5, 8, 13, 20, 30];
  function buildFloor(maxR) {
    disposeGroup(floor); dropLabels((l) => l.floor); markDirty();
    const rings = RING_SET.filter((r) => r <= Math.max(2, maxR * 1.15));
    for (const r of rings) {
      const g = new THREE.RingGeometry(r - 0.012, r + 0.012, 160); g.rotateX(-Math.PI / 2);
      floor.add(new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: 0x56618a, transparent: true, opacity: 0.55, side: THREE.DoubleSide, depthWrite: false })));
      const l = addLabel(`${r} m`, 'lab-ring', new THREE.Vector3(...toXYZ(135, 0, r)), () => -5); l.floor = true;
    }
    const R0 = rings[rings.length - 1] * 1.08;
    floorDisc.scale.setScalar(R0 * 1.5);
    for (let a = 0; a < 360; a += 30) {                   // faint spokes every 30°: a clock face to read azimuth by
      if (a % 90 === 0) continue;
      const [x, , z] = toXYZ(a, 0, R0);
      floor.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(...toXYZ(a, 0, 0.5)), new THREE.Vector3(x, 0, z)]),
        new THREE.LineBasicMaterial({ color: 0x3a4258, transparent: true, opacity: 0.22 })));
    }
    for (const [txt, az] of [['front', 0], ['right', 90], ['back', 180], ['left', -90]]) {
      const [x, , z] = toXYZ(az, 0, R0);
      floor.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(0, 0, 0), new THREE.Vector3(x, 0, z)]),
        new THREE.LineBasicMaterial({ color: 0x3a4258, transparent: true, opacity: az === 0 ? 0.9 : 0.45 })));
      const l = addLabel(txt, az === 0 ? 'lab-dir lab-front' : 'lab-dir', new THREE.Vector3(...toXYZ(az, 0, R0 * 1.06)), () => -4); l.floor = true;
    }
    scene.fog.density = 0.09 / Math.max(3, maxR);
  }

  // the listener: a head with ears and a nose that points to the front, on a hint of shoulders
  const skin = new THREE.MeshPhysicalMaterial({ color: 0xd7dceb, roughness: 0.55, metalness: 0, clearcoat: 0.25, sheen: 0.4 });
  const head = new THREE.Group();
  const skull = new THREE.Mesh(new THREE.SphereGeometry(0.2, 32, 24), skin); skull.scale.set(0.92, 1.05, 1); head.add(skull);
  const nose = new THREE.Mesh(new THREE.ConeGeometry(0.05, 0.14, 16), skin);
  nose.rotation.x = -Math.PI / 2; nose.position.set(0, -0.02, -0.21); head.add(nose);
  for (const s of [-1, 1]) {
    const ear = new THREE.Mesh(new THREE.SphereGeometry(0.06, 16, 12), skin); ear.scale.set(0.45, 1, 0.75); ear.position.set(s * 0.19, 0, 0.01); head.add(ear);
  }
  const shoulders = new THREE.Mesh(new THREE.CapsuleGeometry ? new THREE.CapsuleGeometry(0.11, 0.42, 6, 16) : new THREE.CylinderGeometry(0.11, 0.11, 0.6, 16),
    new THREE.MeshPhysicalMaterial({ color: 0x3b4466, roughness: 0.7 }));
  shoulders.rotation.z = Math.PI / 2; shoulders.position.set(0, -0.36, 0.02); head.add(shoulders);
  head.position.y = 0; scene.add(head);
  const headShadow = new THREE.Mesh(plane, new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false, opacity: 0.6 }));
  headShadow.scale.setScalar(0.9); headShadow.position.y = 0.002; scene.add(headShadow);

  const box = new THREE.Group(); scene.add(box);
  const paths = new THREE.Group(); scene.add(paths);
  const crowdLines = new THREE.Group(); scene.add(crowdLines);
  const fxGroup = new THREE.Group(); scene.add(fxGroup);
  const items = new Map();
  let selected = null, drag = null, hover = null, maxR = 3;
  const ray = new THREE.Raycaster(), mouse = new THREE.Vector2();

  // the room heard now: translucent walls and floor with their edges (it morphs with the scene crossfade); its name
  // and size sit in the corner
  const boxEdges = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(1, 1, 1)),
    new THREE.LineBasicMaterial({ color: 0x8f9bff, transparent: true, opacity: 0.35 }));
  const boxWalls = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1),
    new THREE.MeshStandardMaterial({ color: 0x5d6aa8, roughness: 0.9, transparent: true, opacity: 0.06, side: THREE.BackSide, depthWrite: false }));
  const boxFloor = new THREE.Mesh(plane, new THREE.MeshStandardMaterial({ color: 0x6f7cff, roughness: 0.8, transparent: true, opacity: 0.07, side: THREE.DoubleSide, depthWrite: false }));
  box.add(boxWalls, boxEdges, boxFloor);
  let roomSig = '';
  function setRoom(sc) {
    const g = sc && sc.geometry;
    const sig = g ? `${sc.label}|${g.width_m}|${g.depth_m}|${g.height_m}|${g.listener.x}|${g.listener.y}|${g.listener.z}|${(sc.rt60 ?? 0).toFixed(2)}` : '';
    if (sig === roomSig) return;
    roomSig = sig;
    box.visible = !!g; roomTag.hidden = !g; markDirty();
    if (!g) return;
    const L = g.listener, x0 = -L.x, x1 = g.width_m - L.x, y0 = -L.z, y1 = g.height_m - L.z, z0 = L.y, z1 = -(g.depth_m - L.y);
    for (const m of [boxEdges, boxWalls]) { m.scale.set(x1 - x0, y1 - y0, Math.abs(z1 - z0)); m.position.set((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2); }
    boxFloor.scale.set(x1 - x0, 1, Math.abs(z1 - z0)); boxFloor.position.set((x0 + x1) / 2, y0 + 0.005, (z0 + z1) / 2);
    boxWalls.material.opacity = 0.03 + Math.min(0.08, (sc.rt60 ?? 0) * 0.03);   // a livelier room reads a little denser
    const big = Math.max(g.width_m, g.depth_m) > maxR * 4;
    roomTag.textContent = `Room: ${sc.label} · ${g.width_m.toFixed(0)} × ${g.depth_m.toFixed(0)} × ${g.height_m.toFixed(1)} m · RT60 ${(sc.rt60 ?? 0).toFixed(1)} s${big ? ' · walls beyond the view' : ''}`;
  }

  // the virtual loudspeakers of a layout, where they stand in the room as installed
  const rig = new THREE.Group(); scene.add(rig);
  let rigItems = new Map();
  const GROUP_COLOR = { front: 0x7aa2ff, surround: 0x3ee0a1, height: 0xffb84d, lfe: 0xff6b6b };
  function setSpeakers(list, listener) {
    disposeGroup(rig); rigItems = new Map(); dropLabels((l) => l.speaker); markDirty();
    head.position.set(listener ? listener.x : 0, listener ? listener.z : 0, listener ? -listener.y : 0);
    headShadow.position.set(head.position.x, 0.002, head.position.z);
    for (const sp of list || []) {
      const col = sp.mute ? 0x555c70 : GROUP_COLOR[sp.group] || 0xc9d1e6;
      const size = sp.lfe ? 0.36 : 0.24;
      const cab = new THREE.Mesh(new THREE.BoxGeometry(size, size * 1.3, size),
        new THREE.MeshStandardMaterial({ color: 0x1c2030, roughness: 0.6, metalness: 0.1, transparent: true, opacity: sp.mute ? 0.35 : 0.95 }));
      const cone = new THREE.Mesh(new THREE.CircleGeometry(size * 0.34, 24),
        new THREE.MeshStandardMaterial({ color: col, emissive: sp.invert ? 0xff2222 : col, emissiveIntensity: sp.invert ? 0.8 : 0.25, roughness: 0.4 }));
      cone.position.z = size / 2 + 0.001; cab.add(cone);
      const [x, y, z] = sp.lfe ? [0.9, -0.9, -Math.max(1, sp.r * 0.8)] : [sp.pos[0], sp.pos[2], -sp.pos[1]];
      cab.position.set(x, y, z); cab.lookAt(head.position);
      cab.userData.cone = cone;
      rig.add(cab); rigItems.set(sp.name, cab);
      const l = addLabel(`${sp.name}${sp.mute ? ' ✕' : ''}${sp.invert ? ' (−)' : ''}`, `lab-spk${sp.mute || sp.invert ? ' lab-bad' : ''}`, cab, () => (sp.mute || sp.invert ? 2 : -2));
      l.speaker = true;
    }
    fit();
  }
  function speakerMeters(levelOf) {
    for (const [n, m] of rigItems) {
      const lv = Math.max(0, Math.min(1, (levelOf(n) + 60) / 50));
      const s = 0.9 + lv * 0.35;
      m.scale.setScalar(m.scale.x * 0.6 + s * 0.4);
      if (m.userData.cone) m.userData.cone.material.emissiveIntensity = 0.2 + lv * 1.4;
    }
    if (rigItems.size) markDirty();
  }

  // focus: every part not in `names` fades back, so one part's paths and collisions stand out
  let focus = null;
  const inFocus = (n) => n === selected || n === hover || !!(focus && focus.has(n));
  function setFocus(names) { focus = names && names.size ? names : null; applyVis(); }

  let pathList = [];
  function setPaths(list) {
    disposeGroup(paths); pathList = []; markDirty();
    for (const p of list || []) {
      const g = new THREE.Group(); g.userData.name = p.name;
      const pts = p.points.map(([az, el, d]) => new THREE.Vector3(...toXYZ(az, el, d)));
      const line = new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), new THREE.LineBasicMaterial({ color: new THREE.Color(p.color), transparent: true, opacity: 0.8 }));
      g.add(line);
      for (const k of p.keys) {
        const m = new THREE.Mesh(new THREE.OctahedronGeometry(0.1), new THREE.MeshBasicMaterial({ color: new THREE.Color(p.color), transparent: true }));
        m.position.set(...toXYZ(k.azimuth, k.elevation, k.distance)); g.add(m);
      }
      paths.add(g); pathList.push({ g, line, name: p.name });
    }
    applyVis();
  }

  let crowd = [];
  function setCrowd(pairs) { crowd = pairs || []; drawCrowd(); }
  function drawCrowd() {
    disposeGroup(crowdLines); markDirty();
    for (const [a, b] of crowd) {
      if (!inFocus(a) && !inFocus(b)) continue;        // only the clashes of the part being looked at
      const A = items.get(a), B = items.get(b);
      if (!A || !B) continue;
      crowdLines.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([A.ball.position.clone(), B.ball.position.clone()]),
        new THREE.LineDashedMaterial({ color: 0xff5a5a, dashSize: 0.12, gapSize: 0.08 })).computeLineDistances());
    }
  }

  function applyVis() {
    const any = !!(selected || hover || focus);   // nothing in focus: every path faint, without its keys
    for (const p of pathList) {
      const on = inFocus(p.name);
      p.g.visible = pathMode === 'all' || on || !any;
      p.line.material.opacity = on ? 0.9 : any ? 0.15 : 0.22;
      for (const c of p.g.children) if (c !== p.line) { c.visible = on || pathMode === 'all'; c.material.opacity = on ? 1 : 0.4; }
    }
    drawCrowd();
  }
  function applyFx() {
    for (const it of items.values()) {
      it.ray.visible = fx.rays; it.trail.visible = fx.trails;
      if (!fx.waves) for (const w of it.waves) { w.mesh.visible = false; w.age = -1; }
      if (!fx.trails) it.trailN = 0;
    }
    markDirty();
  }

  const TRAIL = 120;                                     // trail points: about 2 s at 60 frames a second
  function setData(tracks, valuesOf, colorOf, space) {
    for (const it of items.values()) { disposeGroup(it.group); scene.remove(it.group); }
    dropLabels((l) => l.part);
    items.clear();
    for (const t of tracks) {
      const group = new THREE.Group();
      const color = new THREE.Color(colorOf(t));
      const ball = new THREE.Mesh(new THREE.SphereGeometry(0.17, 32, 20), new THREE.MeshPhysicalMaterial({ color, emissive: color, emissiveIntensity: 0.15,
        roughness: 0.25, metalness: 0.05, clearcoat: 0.9, clearcoatRoughness: 0.15, transparent: true }));
      ball.userData.track = t;
      const halo = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTex, color, blending: THREE.AdditiveBlending, depthWrite: false, transparent: true, opacity: 0 }));
      halo.scale.setScalar(0.8);
      const stem = new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3()]),
        new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.35 }));
      const shadow = new THREE.Mesh(plane, new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, opacity: 0.55, depthWrite: false }));
      const rayLine = new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3()]),
        new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false }));
      rayLine.visible = fx.rays;
      const tg = new THREE.BufferGeometry();
      tg.setAttribute('position', new THREE.BufferAttribute(new Float32Array(TRAIL * 3), 3));
      tg.setAttribute('color', new THREE.BufferAttribute(new Float32Array(TRAIL * 3), 3));
      tg.setDrawRange(0, 0);
      const trail = new THREE.Line(tg, new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.9, blending: THREE.AdditiveBlending, depthWrite: false }));
      trail.visible = fx.trails; trail.frustumCulled = false;
      const waves = [];
      for (let i = 0; i < 4; i++) {
        const mesh = new THREE.Mesh(waveGeo, new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, depthWrite: false }));
        mesh.visible = false; group.add(mesh); waves.push({ mesh, age: -1 });
      }
      group.add(ball, halo, stem, shadow, rayLine, trail); scene.add(group);
      const it = { t, group, ball, halo, stem, shadow, ray: rayLine, trail, trailPts: tg.attributes.position.array, trailCol: tg.attributes.color.array,
        trailN: 0, waves, color, level: -100, env: -100, lastWave: 0 };
      const prof = t.library_profile === 'recorded_wet' ? ' [wet]' : t.library_profile === 'sf2_dry' ? ' [dry]' : '';
      it.label = addLabel(`${t.name}${prof}`, 'lab-part', ball, () => (t.name === selected ? 100 : t.name === hover ? 90 : focus && focus.has(t.name) ? 50 : 10 + Math.max(-60, it.level) / 10));
      it.label.part = true; it.label.el.style.borderColor = `#${color.getHexString()}`;
      items.set(t.name, it);
    }
    update(valuesOf);
    fit();
    void space;
  }

  function update(valuesOf) {
    for (const it of items.values()) {
      const s = valuesOf(it.t) || {};
      const [x, y, z] = toXYZ(s.azimuth ?? 0, s.elevation ?? 0, s.distance ?? 1.5);
      it.ball.position.set(x, y, z); it.halo.position.set(x, y, z);
      const hgt = Math.max(0, y);                         // a contact shadow: tight and dark on the floor, wide and faint up high
      it.shadow.position.set(x, 0.003, z); it.shadow.scale.setScalar(0.42 + hgt * 0.12);
      const sa = it.stem.geometry.attributes.position.array; sa[0] = x; sa[1] = 0; sa[2] = z; sa[3] = x; sa[4] = y; sa[5] = z;
      it.stem.geometry.attributes.position.needsUpdate = true; it.stem.geometry.computeBoundingSphere();
      it.stem.visible = Math.abs(y) > 0.05;
      const ra = it.ray.geometry.attributes.position.array, hp = head.position;
      ra[0] = x; ra[1] = y; ra[2] = z; ra[3] = hp.x; ra[4] = hp.y; ra[5] = hp.z;
      it.ray.geometry.attributes.position.needsUpdate = true; it.ray.geometry.computeBoundingSphere();
      const dim = focus && !focus.has(it.t.name) && it.t.name !== selected;
      it.dim = !!dim;
      it.ball.material.opacity = it.t._mute ? 0.25 : dim ? 0.15 : 1;   // the material is always transparent: flipping it per frame recompiled the shader
      it.stem.material.opacity = dim ? 0.06 : 0.35; it.shadow.material.opacity = dim ? 0.12 : 0.55 / (1 + hgt * 0.4);
      it.base = it.t.name === selected ? 0.9 : it.t.name === hover ? 0.5 : 0.12;
      it.label.el.classList.toggle('lab-sel', it.t.name === selected);
      it.label.el.classList.toggle('lab-mute', !!it.t._mute);
      it.label.el.classList.toggle('lab-dim', !!dim);
    }
    if (crowd.length) drawCrowd();
  }

  // frame the parts (and the loudspeakers), not the room: a 220 m tunnel must not shrink a mix that lives within 6 m
  function fit() {
    let r = 2;
    for (const it of items.values()) r = Math.max(r, Math.hypot(it.ball.position.x, it.ball.position.z), it.ball.position.y);
    for (const m of rigItems.values()) r = Math.max(r, Math.hypot(m.position.x, m.position.z));
    maxR = r; buildFloor(r);
    if (view !== 'ear') { orbit.dist = Math.max(4, Math.min(60, r * 2.6 + 1.5)); orbit.target.set(0, 0, 0); }
    place();
  }

  // levels are those heard now (the caller delays them by the output latency), so glow and waves land on the sound
  function meters(levelOf) {
    for (const it of items.values()) it.level = levelOf(it.t.name);
    playingUntil = performance.now() + 250;
  }

  // ---- per-frame animation: level -> size and glow, note onsets -> waves, motion -> trails, the camera's easing
  let playingUntil = 0, lastFrame = performance.now();
  const tmpV = new THREE.Vector3();
  function animate(nowMs) {
    const dt = Math.min(0.1, Math.max(0, (nowMs - lastFrame) / 1000)); lastFrame = nowMs;
    const live = nowMs < playingUntil;
    let busy = stepCam(dt);
    if (fx.tour && live && view !== 'ear' && !drag) { orbit.yaw += dt * 0.12; cur.yaw += dt * 0.12; busy = true; }
    for (const it of items.values()) {
      if (!live) it.level = Math.max(-100, it.level - dt * 120);          // stopped: the glow dies away instead of freezing
      const n = it.t._mute ? 0 : Math.max(0, Math.min(1, (it.level + 60) / 54));
      const s = (0.75 + n * 0.9) * (view === 'ear' ? 0.55 : 1);   // seen from the head, life-size reads better
      const prev = it.ball.scale.x, ns = prev + (s - prev) * (1 - Math.exp(-dt * 30));
      if (Math.abs(ns - prev) > 1e-4) { it.ball.scale.setScalar(ns); busy = true; }
      const glow = it.dim ? 0 : n;
      it.ball.material.emissiveIntensity = it.base + glow * 1.6;
      const ho = glow > 0.02 ? 0.12 + glow * 0.75 : 0;
      if (Math.abs(it.halo.material.opacity - ho) > 1e-3) { it.halo.material.opacity = ho; busy = true; }
      it.halo.scale.setScalar(0.55 + glow * 1.5);
      if (fx.rays) it.ray.material.opacity = it.dim ? 0 : glow * glow * 0.7;
      // a note starting: the level jumps above its own recent average
      if (live && fx.waves && !it.dim && it.level > -45 && it.level - it.env > 5 && nowMs - it.lastWave > 110) {
        const w = it.waves.find((q) => q.age < 0) || it.waves.reduce((a, b) => (a.age > b.age ? a : b));
        w.age = 0; w.strength = Math.min(1, (it.level - it.env) / 15 + glow * 0.5); it.lastWave = nowMs;
      }
      it.env += (it.level - it.env) * (1 - Math.exp(-dt * (it.level > it.env ? 6 : 3)));
      for (const w of it.waves) {
        if (w.age < 0) continue;
        w.age += dt;
        const life = 0.7, k = w.age / life;
        if (k >= 1) { w.age = -1; w.mesh.visible = false; continue; }
        w.mesh.visible = true; w.mesh.position.copy(it.ball.position);
        w.mesh.scale.setScalar(0.2 + k * (0.9 + w.strength * 0.9));
        w.mesh.quaternion.copy(cam.quaternion);                          // faces the camera: a ring seen as a sphere front
        w.mesh.material.opacity = (1 - k) * (1 - k) * 0.55 * w.strength;
        busy = true;
      }
      // the trail: where the part was over the last couple of seconds, fading to nothing
      if (fx.trails && live) {
        const P = it.trailPts, p = it.ball.position, N = it.trailN;
        const lx = N ? P[(N - 1) * 3] : 1e9, ly = N ? P[(N - 1) * 3 + 1] : 0, lz = N ? P[(N - 1) * 3 + 2] : 0;
        const d = Math.hypot(p.x - lx, p.y - ly, p.z - lz);
        if (N && d > 1.5) it.trailN = 0;                                  // a jump (a seek): start again
        if (d > 0.004) {
          if (it.trailN === TRAIL) { P.copyWithin(0, 3); it.trailN--; }
          P[it.trailN * 3] = p.x; P[it.trailN * 3 + 1] = p.y; P[it.trailN * 3 + 2] = p.z; it.trailN++;
        }
      }
      if (!live && it.trailN) {                                          // stopped: the trail shrinks away from its tail
        const drop = Math.min(it.trailN, Math.max(1, Math.round(dt * 90)));
        it.trailPts.copyWithin(0, drop * 3, it.trailN * 3); it.trailN -= drop;
        if (!it.trailN) it.trail.geometry.setDrawRange(0, 0);
        busy = true;
      }
      if (fx.trails && it.trailN) {
        const C = it.trailCol, N = it.trailN;
        for (let i = 0; i < N; i++) { const a = ((i + 1) / N) ** 1.6 * (it.dim ? 0.15 : 0.9); C[i * 3] = it.color.r * a; C[i * 3 + 1] = it.color.g * a; C[i * 3 + 2] = it.color.b * a; }
        const g = it.trail.geometry; g.setDrawRange(0, N); g.attributes.position.needsUpdate = true; g.attributes.color.needsUpdate = true;
      }
    }
    if (live) busy = true;
    void tmpV;
    return busy;
  }

  // ---- labels: project, then place by priority; a label that would overlap a placed one steps up, then hides
  const v = new THREE.Vector3();
  let lastSig = '';
  function placeLabels() {
    const W = el.clientWidth, H = el.clientHeight, placed = [], lines = [];
    const list = labels.map((l) => {
      const p = l.obj.isObject3D ? l.obj.getWorldPosition(v) : v.copy(l.obj);
      p.project(cam);
      return { l, x: (p.x + 1) / 2 * W, y: (1 - p.y) / 2 * H, behind: p.z > 1, pr: l.prio() };
    }).sort((a, b) => b.pr - a.pr);
    // nothing moved (to the pixel) and nothing changed: the labels stay where they are, no layout work this frame
    const sig = `${W}x${H}|${labelMode}|` + list.map((o) => `${Math.round(o.x)},${Math.round(o.y)},${o.behind ? 1 : 0},${Math.round(o.pr)},${o.l.show() ? 1 : 0},${o.l.el.textContent},${o.l.el.className}`).join(';');
    if (sig === lastSig) return;
    lastSig = sig;
    for (const o of list) if (o.l.part && !o.behind) placed.push({ x0: o.x - 6, x1: o.x + 6, y0: o.y - 6, y1: o.y + 6 });   // the balls themselves
    for (const o of list) {
      const e = o.l.el;
      if (o.behind || !o.l.show() || o.x < -40 || o.x > W + 40 || o.y < -20 || o.y > H + 20) { e.style.display = 'none'; continue; }
      e.style.display = '';
      if (e.__txt !== e.textContent + e.className || !e.__w) { e.__txt = e.textContent + e.className; e.__w = e.offsetWidth; e.__h = e.offsetHeight; }   // measured once per text
      const w = e.__w || 40, h = e.__h || 14, isPart = o.l.part;
      // try above the part, then stepping up, right and left of it; a part's name that had to move keeps a leader line
      const y0 = o.y + (isPart ? -14 : o.l.speaker ? 14 : 0), tries = isPart ? [[0, 0], [0, -1], [0, -2], [1, 0], [-1, 0], [1, -1], [-1, -1], [1, 1], [-1, 1], [0, -3], [1, -2], [-1, -2]] : [[0, 0]];
      let at = null;
      for (const [dx, dy] of tries) {
        const cx = o.x + dx * (w / 2 + 14), cy = y0 + dy * (h + 2) + (dx && !dy ? 14 : 0);
        const r = { x0: cx - w / 2, x1: cx + w / 2, y0: cy - h / 2, y1: cy + h / 2 };
        if (labelMode === 'all' || !placed.some((q) => r.x0 < q.x1 && r.x1 > q.x0 && r.y0 < q.y1 && r.y1 > q.y0)) { at = [cx, cy, dx || dy]; placed.push(r); break; }
      }
      if (!at && o.pr < 90) { e.style.display = 'none'; continue; }
      const [cx, cy, moved] = at || [o.x, y0, 0];
      e.style.transform = `translate(${Math.round(cx - w / 2)}px, ${Math.round(cy - h / 2)}px)`;
      if (moved && isPart) lines.push(`<line x1="${o.x.toFixed(1)}" y1="${o.y.toFixed(1)}" x2="${cx.toFixed(1)}" y2="${(cy + (cy < o.y ? h / 2 : -h / 2)).toFixed(1)}" stroke="${e.style.borderColor}"/>`);
    }
    const html = lines.join('');
    if (html !== leaders.__h) { leaders.innerHTML = html; leaders.__h = html; }
  }

  function pick(ev) {
    const r = renderer.domElement.getBoundingClientRect();
    mouse.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(mouse, cam);
  }
  const balls = () => [...items.values()].map((i) => i.ball);
  const dom = renderer.domElement;
  dom.addEventListener('contextmenu', (e) => e.preventDefault());
  dom.addEventListener('pointerdown', (ev) => {
    fxMenu.hidden = true; syncMenu.hidden = true; syncHud();
    pick(ev);
    if (ev.button === 2 || ev.button === 1) { drag = { orbit: true, x: ev.clientX, y: ev.clientY }; dom.setPointerCapture(ev.pointerId); return; }
    const hit = ray.intersectObjects(balls())[0];
    if (!hit) { drag = { orbit: true, x: ev.clientX, y: ev.clientY, maybe: true, moved: false }; dom.setPointerCapture(ev.pointerId); return; }
    const t = hit.object.userData.track;
    cb.onSelect && cb.onSelect(t);
    drag = { t, y: ev.clientY, plane: new THREE.Plane(new THREE.Vector3(0, 1, 0), -hit.object.position.y), h: hit.object.position.y };
    dom.setPointerCapture(ev.pointerId);
  });
  dom.addEventListener('pointermove', (ev) => {
    if (!drag) {                                    // hover: the part under the pointer shows its name and its clashes
      pick(ev); const hit = ray.intersectObjects(balls())[0], n = hit ? hit.object.userData.track.name : null;
      if (n !== hover) { hover = n; dom.style.cursor = n ? 'grab' : 'default'; applyVis(); }
      return;
    }
    if (drag.orbit) {
      if (Math.abs(ev.clientX - drag.x) > 2 || Math.abs(ev.clientY - drag.y) > 2) drag.moved = true;
      if (view === 'ear') {                         // turning your head: drag right looks right
        orbit.yaw -= (ev.clientX - drag.x) * 0.005; orbit.pitch = Math.max(-0.9, Math.min(0.9, orbit.pitch - (ev.clientY - drag.y) * 0.005));
      } else {
        orbit.yaw -= (ev.clientX - drag.x) * 0.006; orbit.pitch = Math.max(0.05, Math.min(1.5, orbit.pitch + (ev.clientY - drag.y) * 0.006));
        view = null;
      }
      drag.x = ev.clientX; drag.y = ev.clientY; syncHud(); place(true); return;
    }
    const it = items.get(drag.t.name);
    if (ev.shiftKey) {
      const h = Math.max(-2, Math.min(9, drag.h + (drag.y - ev.clientY) * 0.03));
      const p = it.ball.position;
      cb.onMove && cb.onMove(drag.t, fromXYZ(p.x, h, p.z));
      return;
    }
    pick(ev);
    const p = new THREE.Vector3();
    if (ray.ray.intersectPlane(drag.plane, p)) {
      const r = Math.hypot(p.x, p.z);
      if (r > 30) p.multiplyScalar(30 / r);
      cb.onMove && cb.onMove(drag.t, fromXYZ(p.x, it.ball.position.y, p.z));
    }
  });
  dom.addEventListener('pointerup', () => { if (drag && drag.t) cb.onCommit && cb.onCommit(drag.t); drag = null; });
  dom.addEventListener('pointerleave', () => { if (hover) { hover = null; applyVis(); } });
  dom.addEventListener('dblclick', () => fit());
  dom.addEventListener('wheel', (e) => {
    e.preventDefault();
    if (view === 'ear') { cam.fov = Math.max(30, Math.min(100, cam.fov * (1 + Math.sign(e.deltaY) * 0.08))); cam.updateProjectionMatrix(); markDirty(); return; }
    orbit.dist = Math.max(2.5, Math.min(80, orbit.dist * (1 + Math.sign(e.deltaY) * 0.1))); place();
  }, { passive: false });

  function resize() {
    const w = Math.max(50, el.clientWidth || 300), h = Math.max(50, el.clientHeight || 300);
    renderer.setSize(w, h, false); cam.aspect = w / h; cam.updateProjectionMatrix();
    if (dom.style) { dom.style.width = '100%'; dom.style.height = '100%'; dom.style.display = 'block'; }
    markDirty();
  }
  let rT = null;
  const onResize = () => { clearTimeout(rT); rT = setTimeout(resize, 30); };
  new ResizeObserver(onResize).observe(el); onResize(); buildFloor(3); setView('3d'); place(true); syncHud();
  // drawn every frame while something moves (playing, the camera easing, waves fading), otherwise only on a change
  (function loop(now) {
    if (el.offsetParent !== null && el.clientWidth) {
      if (animate(now || performance.now())) dirty = true;
      if (dirty) { dirty = false; applyCam(); renderer.render(scene, cam); placeLabels(); if (!syncMenu.hidden && Math.random() < 0.05) readSync(); }
    } else lastFrame = now || performance.now();
    requestAnimationFrame(loop);
  })();
  return { kind: '3d', setData: (...a) => { setData(...a); markDirty(); }, update: (...a) => { update(...a); markDirty(); }, setCrowd, meters: (...a) => { meters(...a); markDirty(); }, setRoom, setPaths, setSpeakers, speakerMeters, setFocus,
    setSelected: (n) => { selected = n; applyVis(); markDirty(); }, resize, fit, setView, tick: () => { playingUntil = performance.now() + 250; } };
}

// ------------------------------------------------------------------------------------------------ flat fallback
function flatStage(el, cb) {
  const c = document.createElement('canvas'); el.appendChild(c);
  const g = c.getContext('2d');
  let tracks = [], valuesOf = null, colorOf = null, selected = null, crowd = [], levels = new Map(), drag = null, paths = [], roomSc = null, spk = [], focus = null;
  const scale = () => Math.min(c.width, c.height) / 2 / 9;
  const xy = (s) => { const [x, , z] = toXYZ(s.azimuth ?? 0, 0, (s.distance ?? 1.5) * Math.cos((s.elevation ?? 0) * R)); return [c.width / 2 + x * scale(), c.height / 2 + z * scale()]; };
  function draw() {
    const dpr = window.devicePixelRatio || 1;
    g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, c.width, c.height);
    g.strokeStyle = '#3a3d44'; g.fillStyle = '#7d88a6'; g.font = `${11 * dpr}px system-ui`;
    for (const r of RINGS) { g.beginPath(); g.arc(c.width / 2, c.height / 2, r * scale(), 0, 7); g.stroke(); g.fillText(`${r} m`, c.width / 2 + r * scale() + 3, c.height / 2 - 3); }
    g.fillText('front', c.width / 2 - 12, 14 * dpr);
    g.fillStyle = '#c8cbd2'; g.beginPath(); g.arc(c.width / 2, c.height / 2, 6 * dpr, 0, 7); g.fill();
    if (!valuesOf) return;
    const G = roomSc && roomSc.geometry;
    if (G) {
      const L = G.listener, k = scale();
      g.strokeStyle = '#4f8cff'; g.strokeRect(c.width / 2 - L.x * k, c.height / 2 - (G.depth_m - L.y) * k, G.width_m * k, G.depth_m * k);
      g.fillStyle = '#aab3ff'; g.fillText(`${roomSc.label} · ${G.width_m}×${G.depth_m} m`, c.width / 2 - L.x * k + 4, Math.max(14 * dpr, c.height / 2 - (G.depth_m - L.y) * k + 14 * dpr));
    }
    for (const sp of spk) {
      if (sp.lfe) continue;
      const k = scale(), x = c.width / 2 + sp.pos[0] * k, y = c.height / 2 - sp.pos[1] * k;
      g.fillStyle = sp.mute ? '#555c70' : sp.invert ? '#ff6b6b' : '#7aa2ff'; g.fillRect(x - 5 * dpr, y - 5 * dpr, 10 * dpr, 10 * dpr);
      g.fillStyle = '#e4e6ea'; g.fillText(sp.name, x + 7 * dpr, y + 4 * dpr);
    }
    for (const p of paths) {
      g.strokeStyle = p.color; g.globalAlpha = p.selected ? 0.9 : 0.35; g.beginPath();
      p.points.forEach(([az, el, d], i) => { const [x, y] = xy({ azimuth: az, elevation: el, distance: d }); i ? g.lineTo(x, y) : g.moveTo(x, y); });
      g.stroke(); g.globalAlpha = 1;
    }
    g.strokeStyle = '#ff5a5a'; g.setLineDash([5, 4]);
    for (const [a, b] of crowd) {
      const A = tracks.find((t) => t.name === a), B = tracks.find((t) => t.name === b);
      if (!A || !B) continue;
      const p = xy(valuesOf(A) || {}), q = xy(valuesOf(B) || {});
      g.beginPath(); g.moveTo(...p); g.lineTo(...q); g.stroke();
    }
    g.setLineDash([]);
    for (const t of tracks) {
      const s = valuesOf(t) || {}, [x, y] = xy(s);
      const lv = levels.get(t.name) ?? -60, rad = Math.max(2 * dpr, (6 + Math.max(0, (lv + 60) / 4) + (s.elevation ?? 0) / 10) * dpr);
      g.globalAlpha = t._mute ? 0.3 : focus && !focus.has(t.name) ? 0.15 : 1; g.fillStyle = colorOf(t); g.beginPath(); g.arc(x, y, rad, 0, 7); g.fill();
      if (t.name === selected) { g.strokeStyle = '#fff'; g.lineWidth = 2; g.stroke(); g.lineWidth = 1; }
      g.fillStyle = '#e4e6ea'; g.fillText(t.name + ((s.elevation ?? 0) ? ` ↑${s.elevation}°` : ''), x + rad + 2, y + 4);
      g.globalAlpha = 1;
    }
  }
  const hitAt = (ev) => {
    const r = c.getBoundingClientRect(), dpr = window.devicePixelRatio || 1, px = (ev.clientX - r.left) * dpr, py = (ev.clientY - r.top) * dpr;
    return { px, py, t: tracks.slice().reverse().find((t) => { const [x, y] = xy(valuesOf(t) || {}); return Math.hypot(x - px, y - py) < 14 * dpr; }) };
  };
  c.addEventListener('pointerdown', (ev) => {
    const h = hitAt(ev); cb.onSelect && cb.onSelect(h.t || null);
    if (h.t) { drag = { t: h.t, y: ev.clientY, el: (valuesOf(h.t) || {}).elevation ?? 0 }; c.setPointerCapture(ev.pointerId); }
  });
  c.addEventListener('pointermove', (ev) => {
    if (!drag) return;
    const s = valuesOf(drag.t) || {};
    if (ev.shiftKey) { cb.onMove(drag.t, { azimuth: s.azimuth ?? 0, distance: s.distance ?? 1.5, elevation: Math.max(-30, Math.min(90, Math.round(drag.el + (drag.y - ev.clientY) / 2))) }); return; }
    const h = hitAt(ev), x = (h.px - c.width / 2) / scale(), z = (h.py - c.height / 2) / scale();
    const p = fromXYZ(x, 0, z);
    cb.onMove(drag.t, { azimuth: p.azimuth, distance: Math.min(12, p.distance), elevation: s.elevation ?? 0 });
  });
  c.addEventListener('pointerup', () => { if (drag) cb.onCommit && cb.onCommit(drag.t); drag = null; });
  function resize() { const dpr = window.devicePixelRatio || 1; c.width = el.clientWidth * dpr; c.height = el.clientHeight * dpr; c.style.width = '100%'; c.style.height = '100%'; draw(); }
  new ResizeObserver(resize).observe(el); resize();
  (function loop() { if (el.offsetParent !== null) draw(); requestAnimationFrame(loop); })();
  return {
    kind: 'flat',
    setData: (tr, v, col) => { tracks = tr; valuesOf = v; colorOf = col; },
    update: (v) => { if (v) valuesOf = v; }, setCrowd: (p) => { crowd = p; }, setSelected: (n) => { selected = n; },
    setRoom: (sc) => { roomSc = sc; }, setPaths: (p) => { paths = p || []; },
    setSpeakers: (l) => { spk = l || []; }, speakerMeters: () => {}, setFocus: (n) => { focus = n && n.size ? n : null; },
    meters: (lv) => { for (const t of tracks) levels.set(t.name, lv(t.name)); }, resize, tick: () => {},
  };
}
