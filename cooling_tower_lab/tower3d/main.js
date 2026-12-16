// Interactive 3D cooling tower (Design module). Three.js scene, bundled into assets/tower3d.html by build.mjs.
// Live numbers come from the Python engine through window.T3D (injected between /*T3D_START*/ and /*T3D_END*/).
// Geometry is illustrative (a cutaway counterflow cell); the sizes table on the page holds the estimated dimensions.
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";

const D = window.T3D;
const $ = (s) => document.querySelector(s);
const f1 = (v) => (v == null || !isFinite(v) ? "-" : Number(v).toFixed(1));
const f0 = (v) => (v == null || !isFinite(v) ? "-" : Number(v).toFixed(0));
const f2 = (v) => (v == null || !isFinite(v) ? "-" : Number(v).toFixed(2));

// ----------------------------------------------------------------------------- layout (scene units, Y up)
const H = 5;                       // half width of the fill / casing interior
const Y = { basin0: 0, water: 1.0, basin1: 1.3, inlet0: 1.3, inlet1: 3.2, fill0: 3.4, fill1: 6.4, nozzle: 6.75,
            header: 7.0, elim0: 7.6, elim1: 8.3, fan: 8.95, deck: 9.6, motor0: 9.75, motor1: 10.9 };
const FAN_R = 2.6;

// ----------------------------------------------------------------------------- colour scales
const lerp = (a, b, t) => a + (b - a) * t;
const clamp01 = (t) => Math.min(1, Math.max(0, t));
function ramp(stops, t) {
  t = clamp01(t);
  for (let i = 1; i < stops.length; i++) {
    if (t <= stops[i][0]) {
      const [t0, c0] = stops[i - 1], [t1, c1] = stops[i], u = (t - t0) / (t1 - t0 || 1);
      return [lerp(c0[0], c1[0], u), lerp(c0[1], c1[1], u), lerp(c0[2], c1[2], u)];
    }
  }
  return stops[stops.length - 1][1];
}
const WATER_STOPS = [[0, [0.16, 0.42, 1.0]], [0.5, [0.62, 0.36, 0.86]], [1, [0.95, 0.2, 0.16]]];
const AIR_STOPS = [[0, [0.3, 0.62, 1.0]], [0.5, [0.98, 0.8, 0.35]], [1, [1.0, 0.45, 0.12]]];
const css = (c) => `rgb(${(c[0] * 255) | 0},${(c[1] * 255) | 0},${(c[2] * 255) | 0})`;

const prof = D && D.profile;
const Tlo = D ? Math.min(D.Tout, D.Tb) : 20, Thi = D ? D.Thot : 40;
const HAlo = prof ? prof.ha[0] : 50, HAhi = prof ? prof.ha[prof.ha.length - 1] : 120;
const wCol = (T) => ramp(WATER_STOPS, (T - Tlo) / (Thi - Tlo || 1));
const aCol = (ha) => ramp(AIR_STOPS, (ha - HAlo) / (HAhi - HAlo || 1));
function aColT(T) {                         // air colour by temperature (wet bulb ... air out)
  if (!D) return AIR_STOPS[0][1];
  const lo = Math.min(D.Twb, D.Tdb, D.Tao), hi = Math.max(D.Tao, D.Tdb);
  return ramp(AIR_STOPS, (T - lo) / (hi - lo || 1));
}
function interpProfile(key, f) {                 // f = 0 at the fill bottom, 1 at the top
  if (!prof) return 0;
  const h = prof.h, v = prof[key], x = clamp01(f) * h[h.length - 1];
  let i = 1;
  while (i < h.length - 1 && h[i] < x) i++;
  const u = (x - h[i - 1]) / (h[i] - h[i - 1] || 1);
  return lerp(v[i - 1], v[i], clamp01(u));
}

// ----------------------------------------------------------------------------- renderer, camera, controls
const host = $("#stage");
const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
renderer.setClearColor(0x000000, 0);
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;
host.appendChild(renderer.domElement);

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(36, 1, 0.1, 200);
const HOME = { pos: new THREE.Vector3(-9.5, 12.5, 26), target: new THREE.Vector3(1.2, 4.9, 0) };
camera.position.copy(HOME.pos);
const controls = new OrbitControls(camera, renderer.domElement);
controls.target.copy(HOME.target);
controls.enableDamping = true;
controls.dampingFactor = 0.08;
controls.minDistance = 6;
controls.maxDistance = 60;
controls.maxPolarAngle = Math.PI * 0.62;
controls.autoRotateSpeed = 0.8;
controls.update();

scene.add(new THREE.HemisphereLight(0xffffff, 0xb9c3cf, 1.35));
const sun = new THREE.DirectionalLight(0xffffff, 2.1);
sun.position.set(12, 22, 16);
sun.castShadow = true;
sun.shadow.mapSize.set(1024, 1024);
Object.assign(sun.shadow.camera, { left: -14, right: 14, top: 16, bottom: -6, near: 1, far: 60 });
sun.shadow.bias = -0.0008;
scene.add(sun);
const fillLight = new THREE.DirectionalLight(0xdfe8ff, 0.7);
fillLight.position.set(-14, 8, -6);
scene.add(fillLight);

const ground = new THREE.Mesh(new THREE.CircleGeometry(26, 64), new THREE.ShadowMaterial({ opacity: 0.12 }));
ground.rotation.x = -Math.PI / 2;
ground.position.y = -0.01;
ground.receiveShadow = true;
scene.add(ground);

// ----------------------------------------------------------------------------- procedural textures
function canvasTex(w, h, draw, repeat) {
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  draw(c.getContext("2d"), w, h);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 4;
  if (repeat) { t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(repeat[0], repeat[1]); }
  return t;
}
const fillTex = canvasTex(512, 512, (g, w, h) => {
  g.fillStyle = "#8d847b"; g.fillRect(0, 0, w, h);
  for (let x = 0; x < w; x += 6) {                 // corrugated film sheets
    g.fillStyle = x % 12 ? "rgba(60,52,46,.30)" : "rgba(255,250,240,.10)";
    g.fillRect(x, 0, 2, h);
  }
  g.strokeStyle = "rgba(40,34,30,.55)"; g.lineWidth = 3;   // block seams
  g.beginPath(); g.moveTo(0, h / 2); g.lineTo(w, h / 2); g.moveTo(w / 2, 0); g.lineTo(w / 2, h); g.stroke();
  g.strokeStyle = "rgba(255,255,255,.18)"; g.lineWidth = 1;
  g.beginPath(); g.moveTo(0, h / 2 + 3); g.lineTo(w, h / 2 + 3); g.stroke();
});
const fillTopTex = canvasTex(256, 256, (g, w, h) => {
  g.fillStyle = "#6f675f"; g.fillRect(0, 0, w, h);
  for (let x = 0; x < w; x += 4) { g.fillStyle = "rgba(30,26,22,.35)"; g.fillRect(x, 0, 1.5, h); }
}, [3, 3]);
const elimTex = canvasTex(512, 128, (g, w, h) => {
  g.fillStyle = "#4b4e53"; g.fillRect(0, 0, w, h);
  for (let x = 0; x < w; x += 5) { g.fillStyle = x % 10 ? "rgba(20,22,26,.55)" : "rgba(200,205,215,.16)"; g.fillRect(x, 0, 2, h); }
  g.fillStyle = "rgba(0,0,0,.25)"; g.fillRect(0, h - 10, w, 10);
}, [2, 1]);
const hexTex = canvasTex(256, 256, (g, w, h) => {
  g.clearRect(0, 0, w, h);
  g.strokeStyle = "rgba(205,210,216,1)"; g.lineWidth = 3.2;
  const r = 16, dx = r * Math.sqrt(3);
  for (let row = -1; row < h / (1.5 * r) + 1; row++) {
    for (let col = -1; col < w / dx + 1; col++) {
      const cx = col * dx + (row % 2 ? dx / 2 : 0), cy = row * 1.5 * r;
      g.beginPath();
      for (let k = 0; k < 6; k++) { const a = Math.PI / 6 + k * Math.PI / 3; g.lineTo(cx + r * Math.cos(a), cy + r * Math.sin(a)); }
      g.closePath(); g.stroke();
    }
  }
}, [5, 1.4]);
const dotTex = canvasTex(64, 64, (g, w) => {
  const gr = g.createRadialGradient(w / 2, w / 2, 0, w / 2, w / 2, w / 2);
  gr.addColorStop(0, "rgba(255,255,255,1)"); gr.addColorStop(0.55, "rgba(255,255,255,.85)"); gr.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = gr; g.fillRect(0, 0, w, w);
});

// ----------------------------------------------------------------------------- materials
const M = {
  steel: new THREE.MeshStandardMaterial({ color: 0xb4b9bf, metalness: 0.35, roughness: 0.55, side: THREE.DoubleSide }),
  steelIn: new THREE.MeshStandardMaterial({ color: 0xd3d7dc, metalness: 0.25, roughness: 0.6, side: THREE.DoubleSide }),
  edge: new THREE.MeshStandardMaterial({ color: 0x9aa0a7, metalness: 0.4, roughness: 0.5 }),
  dark: new THREE.MeshStandardMaterial({ color: 0x3a3d42, metalness: 0.4, roughness: 0.5 }),
  motor: new THREE.MeshStandardMaterial({ color: 0x6f7c88, metalness: 0.55, roughness: 0.38 }),
  blade: new THREE.MeshStandardMaterial({ color: 0xe9edf1, metalness: 0.3, roughness: 0.35, side: THREE.DoubleSide }),
  hot: new THREE.MeshStandardMaterial({ color: 0xd8341f, metalness: 0.2, roughness: 0.42 }),
  cold: new THREE.MeshStandardMaterial({ color: 0x2c6fe0, metalness: 0.2, roughness: 0.42 }),
  nozzle: new THREE.MeshStandardMaterial({ color: 0x24272b, roughness: 0.6 }),
  fillSide: new THREE.MeshStandardMaterial({ map: fillTex, roughness: 0.9, transparent: true }),
  fillTop: new THREE.MeshStandardMaterial({ map: fillTopTex, roughness: 0.95, transparent: true }),
  elim: new THREE.MeshStandardMaterial({ map: elimTex, roughness: 0.8 }),
  hex: new THREE.MeshStandardMaterial({ map: hexTex, transparent: true, alphaTest: 0.4, side: THREE.DoubleSide, metalness: 0.4, roughness: 0.5 }),
  water: new THREE.MeshPhysicalMaterial({ color: 0x9fd3f2, roughness: 0.15, metalness: 0, transmission: 0, transparent: true, opacity: 0.82 }),
  basinIn: new THREE.MeshStandardMaterial({ color: 0xdde3e8, roughness: 0.55, metalness: 0.2, side: THREE.DoubleSide }),
};

// ----------------------------------------------------------------------------- scene graph helpers
const pickables = [];
const partMeshes = {};
function tag(mesh, part, { shadow = true, pick = true } = {}) {
  mesh.userData.part = part;
  if (shadow) { mesh.castShadow = true; mesh.receiveShadow = true; }
  if (pick) pickables.push(mesh);
  (partMeshes[part] = partMeshes[part] || []).push(mesh);
  return mesh;
}
function box(w, h, d, mat, x, y, z) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat);
  m.position.set(x, y, z);
  return m;
}
function cyl(r0, r1, h, mat, seg = 24, open = false) {
  return new THREE.Mesh(new THREE.CylinderGeometry(r0, r1, h, seg, 1, open), mat);
}
function pipe(a, b, r, mat, part, parent) {          // straight pipe between two points
  const A = new THREE.Vector3(...a), B = new THREE.Vector3(...b), len = A.distanceTo(B);
  const m = cyl(r, r, len, mat, 20);
  m.position.copy(A).add(B).multiplyScalar(0.5);
  m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), B.clone().sub(A).normalize());
  parent.add(tag(m, part));
  return m;
}
function arrow(color, len, width, opacity = 0.95) {   // flat-shaded 3D arrow along +Y
  const g = new THREE.Group();
  const mat = new THREE.MeshStandardMaterial({ color, roughness: 0.45, transparent: opacity < 1, opacity, emissive: color, emissiveIntensity: 0.12 });
  const shaft = cyl(width * 0.32, width * 0.32, len * 0.62, mat, 18);
  shaft.position.y = len * 0.31;
  const head = new THREE.Mesh(new THREE.ConeGeometry(width * 0.72, len * 0.38, 22), mat);
  head.position.y = len * 0.81;
  g.add(shaft, head);
  g.userData.mat = mat;
  return g;
}
function orient(obj, dir) {
  obj.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), new THREE.Vector3(...dir).normalize());
}

const tower = new THREE.Group();
scene.add(tower);

// ----------------------------------------------------------------------------- basin
const basin = new THREE.Group();
tower.add(basin);
{
  const B = H + 0.6, t = 0.18;
  basin.add(tag(box(2 * B, t, 2 * B, M.steel, 0, t / 2, 0), "basin"));
  basin.add(tag(box(2 * B, Y.basin1, t, M.steel, 0, Y.basin1 / 2, -B + t / 2), "basin"));
  basin.add(tag(box(t, Y.basin1, 2 * B, M.steel, B - t / 2, Y.basin1 / 2, 0), "basin"));
  basin.add(tag(box(t, Y.basin1, 2 * B, M.steel, -B + t / 2, Y.basin1 / 2, 0), "basin"));
  basin.add(tag(box(2 * B, Y.basin1, t, M.steel, 0, Y.basin1 / 2, B - t / 2), "basin"));
  basin.add(tag(box(2 * B - 2 * t, 0.04, 2 * B - 2 * t, M.basinIn, 0, t + 0.02, 0), "basin"));
  const lip = new THREE.MeshStandardMaterial({ color: 0xc7ccd2, metalness: 0.4, roughness: 0.45 });
  for (const [w, d, x, z] of [[2 * B + 0.16, 0.16, 0, B], [2 * B + 0.16, 0.16, 0, -B], [0.16, 2 * B, B, 0], [0.16, 2 * B, -B, 0]])
    basin.add(tag(box(w, 0.1, d, lip, x, Y.basin1 + 0.05, z), "basin"));
}
const waterGeo = new THREE.PlaneGeometry(2 * H + 0.84, 2 * H + 0.84, 40, 40);
waterGeo.rotateX(-Math.PI / 2);
const water = tag(new THREE.Mesh(waterGeo, M.water), "basin", { shadow: false });
water.position.y = Y.water;
water.receiveShadow = true;
basin.add(water);
const waterBase = waterGeo.attributes.position.array.slice();
// cold-water outlet (+X, front) and arrow
pipe([H + 0.5, 0.55, 3.4], [H + 3.4, 0.55, 3.4], 0.34, M.cold, "basin", basin);
const flangeO = tag(cyl(0.48, 0.48, 0.16, M.cold), "basin");
flangeO.rotation.z = Math.PI / 2; flangeO.position.set(H + 0.75, 0.55, 3.4);
basin.add(flangeO);
const outArrow = arrow(0x2c6fe0, 1.5, 0.55);
orient(outArrow, [1, 0, 0]); outArrow.position.set(H + 3.7, 0.55, 3.4);
basin.add(outArrow);

// ----------------------------------------------------------------------------- casing (walls, posts, deck)
const casing = new THREE.Group();
tower.add(casing);
const wallH = Y.deck - Y.inlet1;
const wallBack = tag(box(2 * H + 0.3, wallH, 0.12, M.steel, 0, Y.inlet1 + wallH / 2, -H - 0.06), "casing");
const wallRight = tag(box(0.12, wallH, 2 * H + 0.3, M.steel, H + 0.06, Y.inlet1 + wallH / 2, 0), "casing");
casing.add(wallBack, wallRight);
// left wall with a curved cutaway edge (like a section drawing)
const leftShape = new THREE.Shape();
leftShape.moveTo(-H, Y.inlet1);
leftShape.lineTo(-H, Y.deck);
leftShape.lineTo(-1.6, Y.deck);
leftShape.quadraticCurveTo(-1.6, 5.2, 3.4, Y.inlet1);
leftShape.lineTo(-H, Y.inlet1);
const leftCut = tag(new THREE.Mesh(new THREE.ExtrudeGeometry(leftShape, { depth: 0.12, bevelEnabled: false }), M.steel), "casing");
leftCut.rotation.y = Math.PI / 2;            // shape x -> world -z, shape y -> world y
leftCut.position.set(-H - 0.12, 0, 0);
casing.add(leftCut);
// closed-casing panels (cutaway off)
const leftFull = tag(box(0.12, wallH, 2 * H + 0.3, M.steel, -H - 0.06, Y.inlet1 + wallH / 2, 0), "casing");
const front = tag(box(2 * H + 0.3, wallH, 0.12, M.steel, 0, Y.inlet1 + wallH / 2, H + 0.06), "casing");
casing.add(leftFull, front);
const frontLip = tag(box(2 * H + 0.3, 0.22, 0.14, M.edge, 0, Y.deck - 0.11, H + 0.07), "casing");
casing.add(frontLip);
for (const [x, z] of [[H, H], [-H, H], [H, -H], [-H, -H]])
  casing.add(tag(box(0.3, Y.deck - Y.basin1 + 0.1, 0.3, M.edge, x, (Y.deck + Y.basin1) / 2, z), "casing"));
// deck with the fan opening
{
  const s = new THREE.Shape();
  s.moveTo(-H - 0.15, -H - 0.15); s.lineTo(H + 0.15, -H - 0.15); s.lineTo(H + 0.15, H + 0.15); s.lineTo(-H - 0.15, H + 0.15); s.lineTo(-H - 0.15, -H - 0.15);
  const hole = new THREE.Path(); hole.absarc(0, 0, FAN_R + 0.05, 0, Math.PI * 2, true); s.holes.push(hole);
  const deck = tag(new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: 0.16, bevelEnabled: false, curveSegments: 48 }), M.steel), "casing");
  deck.rotation.x = -Math.PI / 2; deck.position.y = Y.deck;
  casing.add(deck);
}
// louvred air inlet (hex mesh screen on all four sides)
const louvres = new THREE.Group();
tower.add(louvres);
{
  const h = Y.inlet1 - Y.inlet0, yc = (Y.inlet0 + Y.inlet1) / 2;
  const plane = (w) => new THREE.PlaneGeometry(w, h);
  const specs = [[0, -H - 0.02, 0], [H + 0.02, 0, Math.PI / 2], [-H - 0.02, 0, Math.PI / 2], [0, H + 0.02, 0]];
  for (const [x, z, ry] of specs) {
    const m = tag(new THREE.Mesh(plane(2 * H), M.hex), "louvres", { shadow: false });
    m.position.set(x, yc, z); m.rotation.y = ry;
    louvres.add(m);
  }
  for (const yy of [Y.inlet0 + 0.05, Y.inlet1 - 0.05]) {     // frame rails
    louvres.add(tag(box(2 * H + 0.3, 0.1, 0.1, M.edge, 0, yy, H + 0.05), "louvres"));
    louvres.add(tag(box(0.1, 0.1, 2 * H + 0.3, M.edge, -H - 0.05, yy, 0), "louvres"));
  }
}

// ----------------------------------------------------------------------------- fill pack
const fillH = Y.fill1 - Y.fill0;
const fill = tag(new THREE.Mesh(new THREE.BoxGeometry(2 * H - 0.1, fillH, 2 * H - 0.1),
  [M.fillSide, M.fillSide, M.fillTop, M.fillTop, M.fillSide, M.fillSide]), "fill");
fill.position.y = (Y.fill0 + Y.fill1) / 2;
tower.add(fill);
const fillSupports = new THREE.Group();
for (const x of [-2.5, 0, 2.5]) fillSupports.add(tag(box(0.12, 0.12, 2 * H, M.dark, x, Y.fill0 - 0.06, 0), "fill"));
tower.add(fillSupports);

// ----------------------------------------------------------------------------- hot-water distribution
const dist = new THREE.Group();
tower.add(dist);
const LATS = [-3.6, -1.2, 1.2, 3.6], NOZ_Z = [-3.6, -1.8, 0, 1.8, 3.6];
const nozzles = [];
pipe([-H + 0.3, Y.header + 0.32, 0], [H + 3.2, Y.header + 0.32, 0], 0.3, M.hot, "spray", dist);   // main header (+X inlet)
const flangeI = tag(cyl(0.44, 0.44, 0.16, M.hot), "spray");
flangeI.rotation.z = Math.PI / 2; flangeI.position.set(H + 0.25, Y.header + 0.32, 0);
dist.add(flangeI);
for (const x of LATS) {
  pipe([x, Y.header, -H + 0.35], [x, Y.header, H - 0.35], 0.15, M.hot, "spray", dist);
  pipe([x, Y.header, 0], [x, Y.header + 0.32, 0], 0.15, M.hot, "spray", dist);
  for (const z of NOZ_Z) {
    const n = tag(new THREE.Mesh(new THREE.ConeGeometry(0.13, 0.26, 12), M.nozzle), "spray");
    n.position.set(x, Y.nozzle + 0.06, z);
    dist.add(n);
    nozzles.push([x, z]);
  }
}
const inArrow = arrow(0xd8341f, 1.5, 0.55);
orient(inArrow, [-1, 0, 0]); inArrow.position.set(H + 5.0, Y.header + 0.32, 0);
dist.add(inArrow);

// ----------------------------------------------------------------------------- drift eliminator
const elim = tag(box(2 * H - 0.1, Y.elim1 - Y.elim0, 2 * H - 0.1, M.elim, 0, (Y.elim0 + Y.elim1) / 2, 0), "drift");
tower.add(elim);
for (const x of [-2.5, 0, 2.5]) tower.add(tag(box(0.1, 0.1, 2 * H, M.dark, x, Y.elim0 - 0.05, 0), "drift"));

// ----------------------------------------------------------------------------- fan, cowl, motor
const fanGroup = new THREE.Group();
tower.add(fanGroup);
{
  const cowl = tag(new THREE.Mesh(new THREE.CylinderGeometry(FAN_R + 0.05, FAN_R + 0.55, 0.8, 48, 1, true), M.steelIn), "fan");
  cowl.position.y = Y.deck - 0.4;
  fanGroup.add(cowl);
  const ring = tag(new THREE.Mesh(new THREE.TorusGeometry(FAN_R + 0.06, 0.07, 10, 64), M.edge), "fan");
  ring.rotation.x = Math.PI / 2; ring.position.y = Y.deck + 0.17;
  fanGroup.add(ring);
  for (const a of [0, Math.PI / 2]) {        // support bridge for the drive
    const beam = tag(box(2 * FAN_R + 0.6, 0.18, 0.26, M.edge, 0, Y.deck + 0.25, 0), "fan");
    beam.rotation.y = a;
    fanGroup.add(beam);
  }
  const housing = tag(cyl(0.95, 1.2, Y.motor1 - Y.motor0, M.motor, 32), "fan");
  housing.position.y = (Y.motor0 + Y.motor1) / 2;
  fanGroup.add(housing);
  const cap = tag(new THREE.Mesh(new THREE.SphereGeometry(0.95, 32, 12, 0, Math.PI * 2, 0, Math.PI / 2), M.motor), "fan");
  cap.position.y = Y.motor1; cap.scale.y = 0.45;
  fanGroup.add(cap);
  for (let k = 0; k < 12; k++) {             // cooling fins
    const fin = tag(box(0.06, 0.9, 0.34, M.motor, 0, Y.motor0 + 0.62, 0), "fan");
    const a = (k / 12) * Math.PI * 2;
    fin.position.x = Math.cos(a) * 1.08; fin.position.z = Math.sin(a) * 1.08; fin.rotation.y = -a;
    fanGroup.add(fin);
  }
  const shaft = tag(cyl(0.12, 0.12, Y.motor0 - Y.fan + 0.1, M.dark), "fan");
  shaft.position.y = (Y.fan + Y.motor0) / 2;
  fanGroup.add(shaft);
}
const rotor = new THREE.Group();
rotor.position.y = Y.fan;
fanGroup.add(rotor);
{
  const hub = tag(cyl(0.42, 0.42, 0.34, M.dark, 24), "fan");
  rotor.add(hub);
  const bladeShape = new THREE.Shape();
  bladeShape.moveTo(0.35, -0.2); bladeShape.quadraticCurveTo(1.4, -0.42, FAN_R - 0.12, -0.3);
  bladeShape.quadraticCurveTo(FAN_R - 0.02, 0, FAN_R - 0.12, 0.26); bladeShape.quadraticCurveTo(1.4, 0.36, 0.35, 0.2);
  const bg = new THREE.ShapeGeometry(bladeShape, 12);
  for (let k = 0; k < 6; k++) {
    const b = tag(new THREE.Mesh(bg, M.blade), "fan");
    const holder = new THREE.Group();
    b.rotation.x = -Math.PI / 2 + 0.32;      // blade pitch
    holder.add(b); holder.rotation.y = (k / 6) * Math.PI * 2;
    rotor.add(holder);
  }
}

// ----------------------------------------------------------------------------- big airflow arrows (as in the reference figure)
const airArrows = new THREE.Group();
tower.add(airArrows);
const AIR_IN = [[[-H - 3.0, 2.25, 2.6], [1, 0.05, -0.35]], [[-1.0, 2.25, H + 3.2], [0.25, 0.05, -1]], [[H + 3.0, 2.25, -2.4], [-1, 0.05, 0.25]]];
const AIR_OUT = [[[-1.6, Y.motor1 + 0.4, 0.9], [-0.25, 1, 0.1]], [[1.7, Y.motor1 + 0.4, -0.6], [0.3, 1, -0.1]]];
const airArrowObjs = [];
for (const [p, d] of AIR_IN.concat(AIR_OUT)) {
  const a = arrow(0xffffff, 2.0, 0.75, 0.92);
  orient(a, d); a.position.set(...p);
  a.userData.base = a.position.clone(); a.userData.dir = new THREE.Vector3(...d).normalize();
  airArrows.add(a); airArrowObjs.push(a);
}

// ----------------------------------------------------------------------------- particles: water droplets and air
function makePoints(n, size) {
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.BufferAttribute(new Float32Array(n * 3), 3));
  g.setAttribute("color", new THREE.BufferAttribute(new Float32Array(n * 3), 3));
  const m = new THREE.PointsMaterial({ size, map: dotTex, vertexColors: true, transparent: true, depthWrite: false, sizeAttenuation: true, alphaTest: 0.02 });
  const p = new THREE.Points(g, m);
  p.frustumCulled = false;
  scene.add(p);
  return p;
}
const NW = 1600, NA = 900;
const waterPts = makePoints(NW, 0.2), airPts = makePoints(NA, 0.3);
airPts.renderOrder = 2; waterPts.renderOrder = 3;
const rnd = (a, b) => a + Math.random() * (b - a);
const wp = Array.from({ length: NW }, () => {
  const [nx, nz] = nozzles[(Math.random() * nozzles.length) | 0];
  const a = rnd(0, Math.PI * 2), r = Math.sqrt(Math.random()) * 1.05;
  return { nx, nz, ox: Math.cos(a) * r, oz: Math.sin(a) * r, s: Math.random(), v: rnd(0.85, 1.15) };
});
const ap = Array.from({ length: NA }, () => {
  const side = (Math.random() * 4) | 0, u = rnd(-H + 0.4, H - 0.4);
  const start = [[u, -H - 2.4], [H + 2.4, u], [u, H + 2.4], [-H - 2.4, u]][side];
  const a = rnd(0, Math.PI * 2), rr = Math.sqrt(Math.random());
  return { sx: start[0], sz: start[1], sy: rnd(Y.inlet0 + 0.2, Y.inlet1 - 0.2), ix: rnd(-H + 0.4, H - 0.4), iz: rnd(-H + 0.4, H - 0.4),
           fa: a, fr: rr * (FAN_R - 0.5) + 0.45, s: Math.random(), v: rnd(0.85, 1.15) };
});
const smooth = (t) => t * t * (3 - 2 * t);
function updateWater(dt) {
  const pos = waterPts.geometry.attributes.position.array, col = waterPts.geometry.attributes.color.array;
  const speed = 0.11 * (D ? Math.min(2.2, Math.max(0.35, D.L / 225)) : 1);
  for (let i = 0; i < NW; i++) {
    const p = wp[i];
    p.s = (p.s + dt * speed * p.v) % 1;
    const s = p.s;
    let x, y, z, T;
    if (s < 0.12) {                          // spray cone below the nozzle
      const u = s / 0.12;
      x = p.nx + p.ox * u; z = p.nz + p.oz * u; y = lerp(Y.nozzle, Y.fill1, u); T = D ? D.Thot : 40;
    } else if (s < 0.72) {                   // film flow through the fill
      const u = (s - 0.12) / 0.6;
      x = p.nx + p.ox; z = p.nz + p.oz; y = lerp(Y.fill1, Y.fill0, u); T = interpProfile("T", 1 - u);
    } else {                                 // rain zone into the basin
      const u = (s - 0.72) / 0.28;
      x = p.nx + p.ox; z = p.nz + p.oz; y = lerp(Y.fill0, Y.water, u * u * 0.6 + u * 0.4);
      T = D ? lerp(D.Tout, D.Tb, u) : 28;
    }
    pos[3 * i] = x; pos[3 * i + 1] = y; pos[3 * i + 2] = z;
    const c = wCol(T);
    col[3 * i] = c[0]; col[3 * i + 1] = c[1]; col[3 * i + 2] = c[2];
  }
  waterPts.geometry.attributes.position.needsUpdate = true;
  waterPts.geometry.attributes.color.needsUpdate = true;
}
function updateAir(dt) {
  const pos = airPts.geometry.attributes.position.array, col = airPts.geometry.attributes.color.array;
  const speed = 0.075 * (D ? Math.min(2.2, Math.max(0.2, D.G / 187.5)) : 1);
  const ha_in = prof ? prof.ha[0] : 60, ha_out = prof ? prof.ha[prof.ha.length - 1] : 120;
  for (let i = 0; i < NA; i++) {
    const p = ap[i];
    p.s = (p.s + dt * speed * p.v) % 1;
    const s = p.s;
    let x, y, z, ha = ha_in, fade = 1;
    if (s < 0.25) {                          // drawn in through the louvres, turning upward in the rain zone
      const u = smooth(s / 0.25);
      x = lerp(p.sx, p.ix, u); z = lerp(p.sz, p.iz, u); y = lerp(p.sy, Y.fill0, u * u);
      fade = clamp01(s / 0.04);
    } else if (s < 0.58) {                   // up through the fill, gaining heat and moisture
      const u = (s - 0.25) / 0.33;
      x = p.ix; z = p.iz; y = lerp(Y.fill0, Y.fill1, u); ha = interpProfile("ha", u);
    } else if (s < 0.78) {                   // spray zone, eliminator, plenum: converge on the fan
      const u = (s - 0.58) / 0.2, k = smooth(u);
      const fx = Math.cos(p.fa) * p.fr, fz = Math.sin(p.fa) * p.fr;
      x = lerp(p.ix, fx, k); z = lerp(p.iz, fz, k); y = lerp(Y.fill1, Y.fan, u); ha = ha_out;
    } else {                                 // discharged upward as a plume
      const u = (s - 0.78) / 0.22, spread = 1 + u * 0.7;
      x = Math.cos(p.fa) * p.fr * spread; z = Math.sin(p.fa) * p.fr * spread; y = lerp(Y.fan, Y.motor1 + 4.2, u); ha = ha_out;
      fade = 1 - u;
    }
    pos[3 * i] = x; pos[3 * i + 1] = y; pos[3 * i + 2] = z;
    const c = aCol(ha), k = 0.35 + 0.65 * fade;
    col[3 * i] = lerp(1, c[0], k); col[3 * i + 1] = lerp(1, c[1], k); col[3 * i + 2] = lerp(1, c[2], k);
  }
  airPts.geometry.attributes.position.needsUpdate = true;
  airPts.geometry.attributes.color.needsUpdate = true;
}
function updateWaves(t) {
  const a = waterGeo.attributes.position.array;
  for (let i = 0; i < a.length; i += 3) {
    const x = waterBase[i], z = waterBase[i + 2];
    a[i + 1] = 0.025 * Math.sin(1.6 * x + t * 2.1) * Math.cos(1.3 * z - t * 1.7) + 0.012 * Math.sin(4 * (x + z) + t * 4);
  }
  waterGeo.attributes.position.needsUpdate = true;
  waterGeo.computeVertexNormals();
}

// ----------------------------------------------------------------------------- component information (live numbers)
const PARTS = {
  fan: { name: "Axial fan and drive", focus: [0, Y.fan + 0.6, 0], dist: 23,
    role: "Induced-draft fan. It pulls ambient air up through the fill and discharges the warm, saturated air. Fan power follows the fan law, about the cube of the speed.",
    temps: () => [["Air entering fan", D.Tao, "C"], ["Air discharged", D.Tao, "C"]],
    delta: () => ({ label: "Air across the fan", a: D.Tao, b: D.Tao, kind: "air", note: "Saturated air: the fan adds motion, not cooling" }),
    stats: () => [["Fan speed", `${f0(D.rpm)} rpm (${f0(100 * D.rpm / D.rpm_rated)} % of rated)`], ["Dry air flow G", `${f0(D.G)} kg/s`],
      ["Fan power", `${f0(D.P_fan)} kW`], ["Fan energy per heat rejected", `${f1(D.P_fan / Math.max(D.Q_MW, 1e-6))} kW/MW`]],
    issues: "Vibration, blade pitch drift, gearbox wear. A slower fan saves energy with the cube of speed but raises the cold-water temperature." },
  drift: { name: "Drift eliminator", focus: [0, (Y.elim0 + Y.elim1) / 2, 0], dist: 27,
    role: "Chevron blades turn the air sharply so that droplets carried by the air hit the blades and drain back into the tower.",
    temps: () => [["Air leaving the fill", D.Tao, "C"], ["Relative humidity", 100, "%"]],
    delta: () => ({ label: "Air through the eliminator", a: D.Tao, b: D.Tao, kind: "air", note: "Air is saturated; droplets are captured, not cooled" }),
    stats: () => [["Air enthalpy out", `${f1(prof && prof.ha[prof.ha.length - 1])} kJ/kg`], ["Evaporation carried as vapour", `${f2(D.m_evap)} kg/s`],
      ["Drift loss", "neglected in the model"]],
    issues: "Damaged or misplaced blades raise drift loss and spot the surroundings with treated water." },
  spray: { name: "Hot-water distribution", focus: [0, Y.header, 0], dist: 27,
    role: "The header and laterals spread the hot process water evenly over the fill through spray nozzles.",
    temps: () => [["Hot water in", D.Thot, "C"], ["At the nozzles", D.Thot, "C"]],
    delta: () => ({ label: "Water in the header", a: D.Thot, b: D.Thot, kind: "water", note: "No cooling yet: the water has not met the air" }),
    stats: () => [["Water flow L", `${f0(D.L)} kg/s`], ["Heat to reject", `${f1(D.Q_MW)} MW`], ["Pump power", `${f0(D.P_pump)} kW`],
      ["Nozzles in this cell", `${nozzles.length}`]],
    issues: "Clogged nozzles leave dry patches in the fill, and the tower then cools less than predicted." },
  fill: { name: "Fill (packing)", focus: [0, (Y.fill0 + Y.fill1) / 2, 0], dist: 31,
    role: "Corrugated film sheets spread the water into thin films with a large wetted area. Here most of the heat leaves the water, mainly by evaporation.",
    temps: () => [["Water in (top)", D.Thot, "C"], ["Water out (bottom)", D.Tout, "C"], ["Air in", D.Tdb, "C"], ["Air out", D.Tao, "C"]],
    delta: () => ({ label: "Water through the fill", a: D.Thot, b: D.Tout, kind: "water", note: `Range ${f1(D.range)} K, approach to wet bulb ${f1(D.approach)} K` }),
    delta2: () => ({ label: "Air through the fill", a: D.Tdb, b: D.Tao, kind: "air", note: `Enthalpy ${f0(prof && prof.ha[0])} to ${f0(prof && prof.ha[prof.ha.length - 1])} kJ/kg` }),
    stats: () => [["Fill capability KaV/L", f2(D.KaVL)], ["Water-to-air ratio L/G", f2(D.LG)], ["Latent (evaporation) share", `${f0(100 * D.latent)} %`],
      ["Effectiveness", `${f0(100 * D.eff)} %`]],
    chart: true,
    issues: "Scaling, biofouling and sagging block the passages; less wetted area means warmer cold water." },
  louvres: { name: "Air inlet (louvres and screen)", focus: [0, (Y.inlet0 + Y.inlet1) / 2, 0], dist: 28,
    role: "Ambient air enters around the base. The louvres keep splash water in and sunlight out of the basin.",
    temps: () => [["Ambient dry bulb", D.Tdb, "C"], ["Wet bulb", D.Twb, "C"], ["Relative humidity", 100 * D.RH_in, "%"]],
    delta: () => ({ label: "Ambient air", a: D.Tdb, b: D.Twb, kind: "air", note: "The wet bulb is the lowest temperature the water could reach" }),
    stats: () => [["Dry air flow G", `${f0(D.G)} kg/s`], ["Air enthalpy in", `${f1(prof && prof.ha[0])} kJ/kg`]],
    issues: "Blocked or iced louvres starve the fill of air, especially in winter." },
  basin: { name: "Cold-water basin", focus: [1.5, 0.9, 1.5], dist: 27,
    role: "Collects the cooled water and returns it to the process. Makeup water replaces evaporation and blowdown.",
    temps: () => [["Water falling in", D.Tout, "C"], ["Basin (to process)", D.Tb, "C"], ["Makeup water", 20, "C"]],
    delta: () => ({ label: "Rain zone to basin", a: D.Tout, b: D.Tb, kind: "water", note: "Mixing with cooler makeup water lowers the basin slightly" }),
    stats: () => [["Evaporation", `${f2(D.m_evap)} kg/s`], ["Blowdown", `${f2(D.m_bd)} kg/s`], ["Makeup", `${f2(D.m_mu)} kg/s`],
      ["Basin water", `${f0(D.M_basin / 1000)} m3`]],
    issues: "Sludge, low level (pump cavitation) and scaling from too many cycles of concentration." },
  casing: { name: "Casing", focus: [0, 5, 0], dist: 30,
    role: "The steel shell that directs the air through the fill. Turn on Cutaway to see inside.",
    temps: () => [], stats: () => [], issues: "" },
};
const PART_ORDER = ["fan", "drift", "spray", "fill", "louvres", "basin"];

// ----------------------------------------------------------------------------- UI: info panel
const info = $("#info");
function deltaHTML(d) {
  if (!d) return "";
  const dT = d.b - d.a, cls = Math.abs(dT) < 0.05 ? "flat" : dT < 0 ? "down" : "up";
  const col = (T) => (d.kind === "water" ? wCol(T) : aColT(T)), ca = col(d.a), cb = col(d.b);
  return `<div class="delta ${cls}"><div class="dl">${d.label}</div>
    <div class="dbar" style="background:linear-gradient(90deg,${css(ca)},${css(cb)})"><b>${f1(d.a)} C</b><span>&#8594;</span><b>${f1(d.b)} C</b></div>
    <div class="dv">${Math.abs(dT) < 0.05 ? "no change" : (dT < 0 ? "&#8722;" : "+") + f1(Math.abs(dT)) + " K"} <small>${d.note || ""}</small></div></div>`;
}
function showInfo(part) {
  const P = PARTS[part];
  if (!P || !D) { info.classList.remove("open"); frameView(); return; }
  const temps = P.temps().map(([k, v, u]) => `<div class="trow"><span>${k}</span><b>${u === "%" ? f0(v) : f1(v)} ${u === "C" ? "&deg;C" : u}</b></div>`).join("");
  const stats = P.stats().map(([k, v]) => `<div class="srow"><span>${k}</span><b>${v}</b></div>`).join("");
  info.innerHTML = `<button class="x" aria-label="Close">&times;</button><div class="eyebrow">Component</div><h3>${P.name}</h3>
    <p>${P.role}</p>${P.delta ? deltaHTML(P.delta()) : ""}${P.delta2 ? deltaHTML(P.delta2()) : ""}
    ${temps ? `<div class="sec">Temperatures</div>${temps}` : ""}
    ${P.chart && prof ? `<div class="sec">Inside the fill (model profile)</div><canvas id="chart" width="560" height="250"></canvas>` : ""}
    ${stats ? `<div class="sec">Operating data</div>${stats}` : ""}
    ${P.issues ? `<div class="sec">Watch for</div><p class="iss">${P.issues}</p>` : ""}`;
  info.classList.add("open");
  frameView();
  info.querySelector(".x").onclick = () => select(null);
  if (P.chart && prof) drawChart(info.querySelector("#chart"));
}
function drawChart(cv) {
  const g = cv.getContext("2d"), W = cv.width, Hh = cv.height, pad = { l: 46, r: 46, t: 14, b: 34 };
  const h = prof.h, T = prof.T, ha = prof.ha, hmax = h[h.length - 1];
  const tmin = Math.floor(Math.min(...T, D.Twb) - 1), tmax = Math.ceil(Math.max(...T) + 1);
  const amin = Math.floor(ha[0] - 5), amax = Math.ceil(ha[ha.length - 1] + 5);
  const X = (v, lo, hi) => pad.l + (v - lo) / (hi - lo) * (W - pad.l - pad.r), Yh = (v) => Hh - pad.b - v / hmax * (Hh - pad.t - pad.b);
  g.clearRect(0, 0, W, Hh); g.font = "18px Inter, system-ui, sans-serif";
  g.strokeStyle = "#E2E8F0"; g.lineWidth = 1;
  for (let k = 0; k <= 4; k++) { const y = Yh(hmax * k / 4); g.beginPath(); g.moveTo(pad.l, y); g.lineTo(W - pad.r, y); g.stroke(); }
  const line = (vals, lo, hi, color) => {
    g.strokeStyle = color; g.lineWidth = 4; g.beginPath();
    vals.forEach((v, i) => (i ? g.lineTo(X(v, lo, hi), Yh(h[i])) : g.moveTo(X(v, lo, hi), Yh(h[i])))); g.stroke();
  };
  line(T, tmin, tmax, "#E5484D"); line(ha, amin, amax, "#2B6CB0");
  g.fillStyle = "#64748B";
  g.fillText(`${tmin} C`, pad.l - 8, Hh - 8); g.fillText(`${tmax} C`, W / 2 - 60, Hh - 8);
  g.fillStyle = "#E5484D"; g.fillText("water T", 54, 32);
  g.fillStyle = "#2B6CB0"; g.fillText("air enthalpy", 54, 56);
  g.fillStyle = "#64748B"; g.save(); g.translate(22, Hh - pad.b); g.rotate(-Math.PI / 2); g.fillText("bottom  \u2192  top of fill", 0, 0); g.restore();
  g.fillText(`${amin}`, W - pad.r + 4, Hh - 8 - 14); g.fillText(`${amax} kJ/kg`, W - 120, Hh - 8);
}

// ----------------------------------------------------------------------------- UI: part chips, toolbar, legend, labels
const chips = $("#parts");
chips.innerHTML = PART_ORDER.map((k) => `<button data-part="${k}">${PARTS[k].name.split(" (")[0]}</button>`).join("");
chips.querySelectorAll("button").forEach((b) => (b.onclick = () => select(b.dataset.part === selected ? null : b.dataset.part, true)));

const state = { air: true, water: true, cut: true, labels: true, spin: false, play: true, xray: false };
function setToggle(key, on) {
  state[key] = on;
  const b = document.querySelector(`[data-t="${key}"]`);
  if (b) b.setAttribute("aria-pressed", on ? "true" : "false");
  apply();
}
document.querySelectorAll("[data-t]").forEach((b) => (b.onclick = () => setToggle(b.dataset.t, !state[b.dataset.t])));
$("#reset").onclick = () => { select(null); flyTo(HOME.pos, HOME.target); };
function apply() {
  airPts.visible = state.air; airArrows.visible = state.air;
  waterPts.visible = state.water;
  leftFull.visible = front.visible = !state.cut;
  leftCut.visible = state.cut;
  const op = state.xray ? 0.38 : 1;
  for (const mat of fill.material) { mat.opacity = op; mat.depthWrite = !state.xray; }
  controls.autoRotate = state.spin;
  labelLayer.style.display = state.labels ? "" : "none";
  document.querySelectorAll("[data-t]").forEach((b) => b.setAttribute("aria-pressed", state[b.dataset.t] ? "true" : "false"));
}

const legend = $("#legend");
if (D) {
  const gw = WATER_STOPS.map(([t, c]) => `${css(c)} ${t * 100}%`).join(","), ga = AIR_STOPS.map(([t, c]) => `${css(c)} ${t * 100}%`).join(",");
  legend.innerHTML = `<div class="lg"><span>Water</span><i style="background:linear-gradient(90deg,${gw})"></i><small>${f1(Tlo)}</small><small>${f1(Thi)} &deg;C</small></div>
    <div class="lg"><span>Air</span><i style="background:linear-gradient(90deg,${ga})"></i><small>${f0(HAlo)}</small><small>${f0(HAhi)} kJ/kg</small></div>`;
}

const labelLayer = $("#labels");
const LABELS = D ? [
  { at: [H + 4.0, Y.header + 1.2, 0], cls: "hot", html: () => `Hot water in <b>${f1(D.Thot)} &deg;C</b>` , part: "spray"},
  { at: [H + 3.4, 1.5, 3.4], cls: "cold", html: () => `Cold water out <b>${f1(D.Tb)} &deg;C</b>`, part: "basin" },
  { at: [-H - 2.6, 3.9, 2.4], cls: "air", html: () => `Air in <b>${f1(D.Tdb)} &deg;C</b> &middot; ${f0(100 * D.RH_in)} % RH`, part: "louvres" },
  { at: [2.8, Y.motor1 + 1.6, 0], cls: "air", html: () => `Air out <b>${f1(D.Tao)} &deg;C</b> &middot; saturated`, part: "fan" },
  { at: [-2.4, (Y.fill0 + Y.fill1) / 2, H], cls: "", html: () => `Fill <b>${f1(D.Thot)} &rarr; ${f1(D.Tout)} &deg;C</b>`, part: "fill" },
] : [];
for (const L of LABELS) {
  L.el = document.createElement("div");
  L.el.className = "lbl " + L.cls;
  L.el.innerHTML = L.html();
  L.el.onclick = () => select(L.part, true);
  L.v = new THREE.Vector3(...L.at);
  labelLayer.appendChild(L.el);
}
const tmpV = new THREE.Vector3();
function placeLabels() {
  if (!state.labels) return;
  const w = host.clientWidth, h = host.clientHeight;
  for (const L of LABELS) {
    tmpV.copy(L.v).project(camera);
    const vis = tmpV.z < 1;
    L.el.style.display = vis ? "" : "none";
    L.el.style.transform = `translate(-50%,-50%) translate(${(tmpV.x * 0.5 + 0.5) * w}px,${(-tmpV.y * 0.5 + 0.5) * h}px)`;
    L.el.classList.toggle("on", L.part === selected);
  }
}

// ----------------------------------------------------------------------------- picking, highlight, camera moves
const ray = new THREE.Raycaster(), mouse = new THREE.Vector2();
const tip = $("#tip");
let hovered = null, selected = null;
function pick(ev) {
  const r = renderer.domElement.getBoundingClientRect();
  mouse.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
  ray.setFromCamera(mouse, camera);
  const hits = ray.intersectObjects(pickables.filter((m) => m.visible && isShown(m)), false);
  return hits.length ? hits[0].object.userData.part : null;
}
function isShown(o) { while (o) { if (!o.visible) return false; o = o.parent; } return true; }
function setGlow(part, amount) {
  for (const m of partMeshes[part] || []) {
    if (!m.userData.ownMat) {                 // each mesh gets its own material copy so the glow is per part
      m.material = Array.isArray(m.material) ? m.material.map((x) => x.clone()) : m.material.clone();
      m.userData.ownMat = true;
    }
    (Array.isArray(m.material) ? m.material : [m.material]).forEach((mat) => {
      if (mat.emissive) { mat.emissive.setHex(0x14b8a6); mat.emissiveIntensity = amount; }
    });
  }
}
function refreshGlow() {
  for (const p of Object.keys(partMeshes)) setGlow(p, p === selected ? 0.13 : p === hovered ? 0.07 : 0);
  chips.querySelectorAll("button").forEach((b) => b.classList.toggle("on", b.dataset.part === selected));
}
renderer.domElement.addEventListener("pointermove", (ev) => {
  const p = pick(ev);
  if (p !== hovered) { hovered = p; refreshGlow(); }
  renderer.domElement.style.cursor = p ? "pointer" : "grab";
  if (p && PARTS[p]) {
    tip.textContent = PARTS[p].name + (p === "casing" ? "" : " - click to inspect");
    tip.style.display = "block";
    const r = host.getBoundingClientRect();
    tip.style.left = ev.clientX - r.left + 14 + "px"; tip.style.top = ev.clientY - r.top + 12 + "px";
  } else tip.style.display = "none";
});
renderer.domElement.addEventListener("pointerleave", () => { hovered = null; tip.style.display = "none"; refreshGlow(); });
let down = null;
renderer.domElement.addEventListener("pointerdown", (ev) => (down = [ev.clientX, ev.clientY]));
renderer.domElement.addEventListener("pointerup", (ev) => {
  if (!down || Math.hypot(ev.clientX - down[0], ev.clientY - down[1]) > 5) return;   // a drag, not a click
  const p = pick(ev);
  select(p === selected ? null : p, true);
});
function select(part, fly = false) {
  selected = part;
  refreshGlow();
  showInfo(part);
  if (part && fly && PARTS[part]) {
    const P = PARTS[part], tgt = new THREE.Vector3(...P.focus);
    const dir = camera.position.clone().sub(controls.target).normalize();
    if (dir.y < 0.15) dir.y = 0.35;
    flyTo(tgt.clone().add(dir.normalize().multiplyScalar(P.dist)), tgt);
  }
}
let fly = null;
function flyTo(pos, target) {
  fly = { p0: camera.position.clone(), t0: controls.target.clone(), p1: pos.clone(), t1: target.clone(), k: 0 };
}

// ----------------------------------------------------------------------------- resize and loop
function resize() {
  const w = host.clientWidth, h = host.clientHeight;
  renderer.setSize(w, h, false);
  camera.aspect = w / Math.max(h, 1);
  frameView();
}
function frameView() {                       // keep the model centred in the space left of the open info panel
  const w = host.clientWidth, h = host.clientHeight, open = info.classList.contains("open") && w > 720;
  if (open) camera.setViewOffset(w, h, info.offsetWidth / 2, 0, w, h); else camera.clearViewOffset();
  camera.updateProjectionMatrix();
}
new ResizeObserver(resize).observe(host);
resize();
apply();
updateWater(0); updateAir(0);

const timer = new THREE.Timer();
let simT = 0;
const rpmVis = D ? D.rpm / 60 * Math.PI * 2 * 0.35 : 2;     // shown at about a third of real speed
function frame() {
  timer.update();
  const dt = Math.min(timer.getDelta(), 0.05);
  if (state.play) {
    simT += dt;
    rotor.rotation.y -= rpmVis * dt;
    if (state.water) updateWater(dt);
    if (state.air) updateAir(dt);
    updateWaves(simT);
    for (const a of airArrowObjs) {
      const k = (simT * 0.6 + a.position.x * 0.01) % 1;
      a.position.copy(a.userData.base).addScaledVector(a.userData.dir, 0.6 * Math.sin(k * Math.PI * 2));
    }
    const pulse = 0.5 + 0.5 * Math.sin(simT * 3);
    inArrow.position.x = H + 5.0 - 0.4 * pulse; outArrow.position.x = H + 3.7 + 0.4 * pulse;
  }
  if (fly) {
    fly.k = Math.min(1, fly.k + dt * 1.6);
    const e = smooth(fly.k);
    camera.position.lerpVectors(fly.p0, fly.p1, e); controls.target.lerpVectors(fly.t0, fly.t1, e);
    if (fly.k >= 1) fly = null;
  }
  controls.update();
  renderer.render(scene, camera);
  placeLabels();
  requestAnimationFrame(frame);
}
if (!D) { $("#nodata").style.display = "block"; legend.style.display = "none"; }
requestAnimationFrame(frame);
window.__t3d = { select, setToggle, state, PARTS, camera: () => [camera.position.toArray().map((v) => +v.toFixed(2)), controls.target.toArray().map((v) => +v.toFixed(2))] };   // for checks
