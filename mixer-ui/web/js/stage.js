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
    return threeStage(THREE, el, cb);
  } catch (e) {
    console.warn('three.js unavailable, using the flat stage', e);
    return flatStage(el, cb);
  }
}

// ------------------------------------------------------------------------------------------------ 3D
function threeStage(THREE, el, cb) {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  el.appendChild(renderer.domElement);
  const scene = new THREE.Scene();
  const cam = new THREE.PerspectiveCamera(50, 1, 0.1, 2000);
  const orbit = { yaw: 0, pitch: 0.75, dist: 13, target: new THREE.Vector3(0, 0, -1) };
  const place = () => {
    cam.position.set(orbit.target.x + orbit.dist * Math.sin(orbit.yaw) * Math.cos(orbit.pitch),
      orbit.target.y + orbit.dist * Math.sin(orbit.pitch), orbit.target.z + orbit.dist * Math.cos(orbit.yaw) * Math.cos(orbit.pitch));
    cam.lookAt(orbit.target);
  };
  scene.add(new THREE.HemisphereLight(0xdde6ff, 0x202030, 1.2));
  const dl = new THREE.DirectionalLight(0xffffff, 0.8); dl.position.set(3, 8, 4); scene.add(dl);
  for (const r of RINGS) {
    const g = new THREE.RingGeometry(r - 0.015, r + 0.015, 96); g.rotateX(-Math.PI / 2);
    const m = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: 0x55607a, transparent: true, opacity: 0.55, side: THREE.DoubleSide }));
    scene.add(m);
    const lab = label(THREE, `${r} m`, '#8790a8'); lab.position.set(r + 0.15, 0.02, 0); lab.scale.multiplyScalar(0.6); scene.add(lab);
  }
  for (const [txt, az] of [['front', 0], ['right', 90], ['back', 180], ['left', -90]]) {
    const l = label(THREE, txt, '#aab3cc'); const [x, , z] = toXYZ(az, 0, 9); l.position.set(x, 0.05, z); scene.add(l);
  }
  // the listener: a head and a nose that points to the front
  const head = new THREE.Mesh(new THREE.SphereGeometry(0.22, 24, 16), new THREE.MeshStandardMaterial({ color: 0xc9d1e6 }));
  const nose = new THREE.Mesh(new THREE.ConeGeometry(0.07, 0.2, 12), new THREE.MeshStandardMaterial({ color: 0xc9d1e6 }));
  nose.rotation.x = -Math.PI / 2; nose.position.set(0, 0, -0.27); head.add(nose); head.position.y = 0.1; scene.add(head);
  const room = new THREE.Mesh(new THREE.SphereGeometry(1, 32, 16), new THREE.MeshBasicMaterial({ color: 0x6f7cff, wireframe: true, transparent: true, opacity: 0.025 }));
  scene.add(room);
  const box = new THREE.Group(); scene.add(box);
  const paths = new THREE.Group(); scene.add(paths);
  let roomKey = null;
  const crowdLines = new THREE.Group(); scene.add(crowdLines);
  const items = new Map();
  let selected = null, drag = null;
  const ray = new THREE.Raycaster(), mouse = new THREE.Vector2();

  function setRoom(sc) {
    const g = sc && sc.geometry, k = g ? JSON.stringify([g, sc.label]) : null;
    if (k === roomKey) return;
    roomKey = k; box.clear(); room.visible = !g;
    if (!g) return;
    const L = g.listener, x0 = -L.x, x1 = g.width_m - L.x, y0 = -L.z, y1 = g.height_m - L.z, z0 = L.y, z1 = -(g.depth_m - L.y);
    const geo = new THREE.BoxGeometry(x1 - x0, y1 - y0, Math.abs(z1 - z0));
    const edges = new THREE.LineSegments(new THREE.EdgesGeometry(geo), new THREE.LineBasicMaterial({ color: 0xb4bcff, transparent: true, opacity: 0.85 }));
    edges.position.set((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2);
    const floor = new THREE.Mesh(new THREE.PlaneGeometry(x1 - x0, Math.abs(z1 - z0)).rotateX(-Math.PI / 2),
      new THREE.MeshBasicMaterial({ color: 0x6f7cff, transparent: true, opacity: 0.08, side: THREE.DoubleSide }));
    floor.position.set((x0 + x1) / 2, y0 + 0.01, (z0 + z1) / 2);
    const lab = label(THREE, `${sc.label} · ${g.width_m}×${g.depth_m}×${g.height_m} m · ${sc.rt60 ?? '?'} s`, '#aab3ff');
    lab.scale.multiplyScalar(2.2); lab.position.set(0, Math.min(y1, 4) + 0.6, Math.max(z1, -9));
    box.add(edges, floor, lab);
  }

  function setPaths(list) {
    paths.clear();
    for (const p of list || []) {
      const pts = p.points.map(([az, el, d]) => new THREE.Vector3(...toXYZ(az, el, d)));
      paths.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts),
        new THREE.LineBasicMaterial({ color: new THREE.Color(p.color), transparent: true, opacity: p.selected ? 0.9 : 0.35 })));
      for (const k of p.keys) {
        const m = new THREE.Mesh(new THREE.OctahedronGeometry(p.selected ? 0.14 : 0.09), new THREE.MeshBasicMaterial({ color: new THREE.Color(p.color) }));
        m.position.set(...toXYZ(k.azimuth, k.elevation, k.distance)); paths.add(m);
      }
    }
  }

  function setData(tracks, valuesOf, colorOf, space) {
    for (const it of items.values()) scene.remove(it.group);
    items.clear();
    room.scale.setScalar(Math.max(2, Math.min(9, (space && space.rt60 ? space.rt60 * 3 : 4))));
    for (const t of tracks) {
      const group = new THREE.Group();
      const color = new THREE.Color(colorOf(t));
      const ball = new THREE.Mesh(new THREE.SphereGeometry(0.25, 20, 14), new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 0.15 }));
      ball.userData.track = t;
      const stem = new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3()]),
        new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.5 }));
      const shadow = new THREE.Mesh(new THREE.CircleGeometry(0.2, 20).rotateX(-Math.PI / 2), new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.25 }));
      const lab = label(THREE, t.name, '#e8ecf7'); lab.scale.multiplyScalar(0.7);
      group.add(ball, stem, shadow, lab); scene.add(group);
      items.set(t.name, { t, group, ball, stem, shadow, lab });
    }
    update(valuesOf);
  }

  function update(valuesOf) {
    for (const it of items.values()) {
      const s = valuesOf(it.t) || {};
      const [x, y, z] = toXYZ(s.azimuth ?? 0, s.elevation ?? 0, s.distance ?? 1.5);
      it.ball.position.set(x, y, z); it.shadow.position.set(x, 0.01, z); it.lab.position.set(x, y + 0.5, z);
      it.stem.geometry.setFromPoints([new THREE.Vector3(x, 0, z), new THREE.Vector3(x, y, z)]);
      it.ball.material.opacity = it.t._mute ? 0.25 : 1; it.ball.material.transparent = !!it.t._mute;
      it.ball.material.emissiveIntensity = it.t.name === selected ? 0.9 : 0.15;
    }
  }

  function setCrowd(pairs) {
    crowdLines.clear();
    for (const [a, b] of pairs) {
      const A = items.get(a), B = items.get(b);
      if (!A || !B) continue;
      crowdLines.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([A.ball.position.clone(), B.ball.position.clone()]),
        new THREE.LineDashedMaterial({ color: 0xff5a5a, dashSize: 0.15, gapSize: 0.1 })).computeLineDistances());
    }
  }

  function meters(levelOf) {
    for (const it of items.values()) {
      const db = levelOf(it.t.name);
      const s = 0.6 + Math.max(0, Math.min(1.4, (db + 60) / 40));
      it.ball.scale.setScalar(it.ball.scale.x * 0.7 + s * 0.3);
    }
  }

  function pick(ev) {
    const r = renderer.domElement.getBoundingClientRect();
    mouse.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
    ray.setFromCamera(mouse, cam);
  }
  const dom = renderer.domElement;
  dom.addEventListener('contextmenu', (e) => e.preventDefault());
  dom.addEventListener('pointerdown', (ev) => {
    pick(ev);
    if (ev.button === 2) { drag = { orbit: true, x: ev.clientX, y: ev.clientY }; dom.setPointerCapture(ev.pointerId); return; }
    const hit = ray.intersectObjects([...items.values()].map((i) => i.ball))[0];
    if (!hit) { cb.onSelect && cb.onSelect(null); return; }
    const t = hit.object.userData.track;
    cb.onSelect && cb.onSelect(t);
    drag = { t, y: ev.clientY, plane: new THREE.Plane(new THREE.Vector3(0, 1, 0), -hit.object.position.y), h: hit.object.position.y };
    dom.setPointerCapture(ev.pointerId);
  });
  dom.addEventListener('pointermove', (ev) => {
    if (!drag) return;
    if (drag.orbit) {
      orbit.yaw -= (ev.clientX - drag.x) * 0.006; orbit.pitch = Math.max(0.05, Math.min(1.5, orbit.pitch + (ev.clientY - drag.y) * 0.006));
      drag.x = ev.clientX; drag.y = ev.clientY; place(); return;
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
      if (r > 12) p.multiplyScalar(12 / r);
      cb.onMove && cb.onMove(drag.t, fromXYZ(p.x, it.ball.position.y, p.z));
    }
  });
  dom.addEventListener('pointerup', () => { if (drag && drag.t) cb.onCommit && cb.onCommit(drag.t); drag = null; });
  dom.addEventListener('wheel', (e) => { e.preventDefault(); orbit.dist = Math.max(4, Math.min(40, orbit.dist * (1 + Math.sign(e.deltaY) * 0.1))); place(); }, { passive: false });

  function resize() {
    const w = el.clientWidth || 300, h = el.clientHeight || 300;
    renderer.setSize(w, h); cam.aspect = w / h; cam.updateProjectionMatrix();
  }
  new ResizeObserver(resize).observe(el); resize(); place();
  (function loop() { renderer.render(scene, cam); requestAnimationFrame(loop); })();
  return { kind: '3d', setData, update, setCrowd, meters, setRoom, setPaths, setSelected: (n) => { selected = n; }, resize };
}

function label(THREE, text, color) {
  const c = document.createElement('canvas'); c.width = 256; c.height = 64;
  const g = c.getContext('2d'); g.font = '28px system-ui, sans-serif'; g.fillStyle = color; g.textAlign = 'center';
  g.fillText(text.length > 18 ? text.slice(0, 17) + '…' : text, 128, 40);
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), transparent: true, depthWrite: false }));
  s.scale.set(2, 0.5, 1);
  return s;
}

// ------------------------------------------------------------------------------------------------ flat fallback
function flatStage(el, cb) {
  const c = document.createElement('canvas'); el.appendChild(c);
  const g = c.getContext('2d');
  let tracks = [], valuesOf = null, colorOf = null, selected = null, crowd = [], levels = new Map(), drag = null, paths = [], roomSc = null;
  const scale = () => Math.min(c.width, c.height) / 2 / 9;
  const xy = (s) => { const [x, , z] = toXYZ(s.azimuth ?? 0, 0, (s.distance ?? 1.5) * Math.cos((s.elevation ?? 0) * R)); return [c.width / 2 + x * scale(), c.height / 2 + z * scale()]; };
  function draw() {
    const dpr = window.devicePixelRatio || 1;
    g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, c.width, c.height);
    g.strokeStyle = '#3a4258'; g.fillStyle = '#7d88a6'; g.font = `${11 * dpr}px system-ui`;
    for (const r of RINGS) { g.beginPath(); g.arc(c.width / 2, c.height / 2, r * scale(), 0, 7); g.stroke(); g.fillText(`${r} m`, c.width / 2 + r * scale() + 3, c.height / 2 - 3); }
    g.fillText('front', c.width / 2 - 12, 14 * dpr);
    g.fillStyle = '#c9d1e6'; g.beginPath(); g.arc(c.width / 2, c.height / 2, 6 * dpr, 0, 7); g.fill();
    if (!valuesOf) return;
    const G = roomSc && roomSc.geometry;
    if (G) {
      const L = G.listener, k = scale();
      g.strokeStyle = '#8f9bff'; g.strokeRect(c.width / 2 - L.x * k, c.height / 2 - (G.depth_m - L.y) * k, G.width_m * k, G.depth_m * k);
      g.fillStyle = '#aab3ff'; g.fillText(`${roomSc.label} · ${G.width_m}×${G.depth_m} m`, c.width / 2 - L.x * k + 4, Math.max(14 * dpr, c.height / 2 - (G.depth_m - L.y) * k + 14 * dpr));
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
      const lv = levels.get(t.name) ?? -60, rad = (6 + Math.max(0, (lv + 60) / 4) + (s.elevation ?? 0) / 10) * dpr;
      g.globalAlpha = t._mute ? 0.3 : 1; g.fillStyle = colorOf(t); g.beginPath(); g.arc(x, y, rad, 0, 7); g.fill();
      if (t.name === selected) { g.strokeStyle = '#fff'; g.lineWidth = 2; g.stroke(); g.lineWidth = 1; }
      g.fillStyle = '#e8ecf7'; g.fillText(t.name + ((s.elevation ?? 0) ? ` ↑${s.elevation}°` : ''), x + rad + 2, y + 4);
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
  (function loop() { draw(); requestAnimationFrame(loop); })();
  return {
    kind: 'flat',
    setData: (tr, v, col) => { tracks = tr; valuesOf = v; colorOf = col; },
    update: (v) => { if (v) valuesOf = v; }, setCrowd: (p) => { crowd = p; }, setSelected: (n) => { selected = n; },
    setRoom: (sc) => { roomSc = sc; }, setPaths: (p) => { paths = p || []; },
    meters: (lv) => { for (const t of tracks) levels.set(t.name, lv(t.name)); }, resize,
  };
}
