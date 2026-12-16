// Exploded cooling tower (induced-draft, counterflow) drawn with the anatomy iso kit.
// Everything is built once at its assembled position; assemblies are moved along +z by the page.
import * as k from "/mnt/skills/plugins/anatomy/kit/iso-kit.mjs";
import * as G from "/mnt/skills/plugins/anatomy/kit/lathe.mjs";

export const WIDTH = 760, HEIGHT = 900;
export const GAP = 36;                                  // explode gap per level (world units)
export const AZ = 40, EL = 28;

// ---- assemblies, bottom to top: [id, assembled z0, z1, title]
export const ASM = [
  ["basin", 0, 36, "Cold-water basin"],
  ["collect", 36, 46, "Water collection deck"],
  ["louvers", 46, 96, "Air inlet louver zone"],
  ["fill", 96, 146, "Fill media pack"],
  ["distribution", 146, 170, "Hot-water distribution"],
  ["eliminators", 170, 190, "Drift eliminators"],
  ["shroud", 190, 216, "Fan deck and shroud"],
  ["stack", 216, 250, "Fan stack and motor bridge"],
  ["motor", 250, 282, "Fan motor"],
  ["fan", 282, 300, "Fan assembly"],
];
const TOP = 300 + (ASM.length - 1) * GAP;

export const P = k.fitProjection(
  [...k.boxCorners({ x: -100, y: -100, w: 200, d: 200 }, 0, 0), ...k.boxCorners({ x: -100, y: -100, w: 200, d: 200 }, TOP, TOP),
   [150, 0, 170], [-100, -100, 0], [140, 40, 20]],
  WIDTH, HEIGHT, { pad: 34, azimuth: AZ, elevation: EL });

const S = (paths, style) => k.solidSvg(paths, style);
const L = (d, style) => k.lineSvg(d, style);
const D = (pts, style) => k.dotsSvg(pts, style);
const at = (p) => k.iso(p, P);
const depth = (x, y, z = 0) => k.depthOf([x, y, z], P);

const parts = ASM.map(() => []);
const add = (a, comp, key, svg) => parts[a].push({ comp, key, svg });

const slab = (x, y, w, d, z, h, tone = "mid", o = {}) =>
  S(k.slabOf({ x, y, w, d, r: o.r ?? 1 }, z, h, P, o.steps ?? 3, o.bevel ?? 0.4), { tone, crease: o.crease, lit: o.lit });
const cyl = (cx, cy, r, z, h, tone = "mid", steps = 28, bevel = 0, o = {}) =>
  S(k.cylinder(cx, cy, r, z, h, P, steps, bevel), { tone, crease: o.crease, lit: o.lit });
const pipeX = (x0, x1, y, z, r, tone = "mid") => S(G.solidOf([[0, r], [x1 - x0, r]], G.frameAlong([x0, y, z], [1, 0, 0]), P), { tone, crease: "none" });
const pipeY = (y0, y1, x, z, r, tone = "mid") => S(G.solidOf([[0, r], [y1 - y0, r]], G.frameAlong([x, y0, z], [0, 1, 0]), P), { tone, crease: "none" });
const flangeX = (x, y, z, r, t = 2.4) => S(G.disc(0, t, r, G.frameAlong([x, y, z], [1, 0, 0]), P), { tone: "hi" });
const flangeY = (y, x, z, r, t = 2.4) => S(G.disc(0, t, r, G.frameAlong([x, y, z], [0, 1, 0]), P), { tone: "hi" });
const dots = (pts, size = 0.5, tone = "mid") => D(pts.map(at), { size, tone });
const wheel = (x, y, z, r, tone = "hi") => cyl(x, y, r, z, 2, tone, 24);

// ============================================================ 0 BASIN
{
  const a = 0, B = 100, t = 8;
  add(a, "basin", depth(0, 0, 0), slab(-B, -B, 2 * B, 2 * B, 0, 6, "lo", { r: 2, steps: 4 }));
  add(a, "basin", depth(-96, 0, 20), slab(-B, -B, t, 2 * B, 6, 30, "mid", { r: 1.5 }));              // far wall (-x)
  add(a, "basin", depth(0, -96, 20), slab(-B + t, -B, 2 * B - 2 * t, t, 6, 30, "mid", { r: 1.5 }));     // far wall (-y)
  // water, with surface ripples
  const wz = 28;
  add(a, "basin", depth(0, 0, wz), S(k.slabOf({ x: -B + t, y: -B + t, w: 2 * B - 2 * t, d: 2 * B - 2 * t, r: 1 }, 6, wz - 6, P, 3, 0), { tone: "hi", crease: "faint" }) +
    [-60, -30, 0, 30, 60].map((y) => L(k.onTop(Array.from({ length: 19 }, (_, i) => [-84 + i * 9, y + Math.sin(i * 0.9 + y) * 2.4]), wz, P), { tone: "faint" })).join(""));
  add(a, "basin", depth(96, 0, 20), slab(B - t, -B, t, 2 * B, 6, 30, "mid", { r: 1.5 }));              // near wall (+x)
  add(a, "basin", depth(0, 96, 20), slab(-B + t, B - t, 2 * B - 2 * t, t, 6, 30, "mid", { r: 1.5 }));   // near wall (+y)
  // rim bolts and anchor lugs
  add(a, "basin", depth(97, 0, 36), dots(Array.from({ length: 9 }, (_, i) => [B - 4, -80 + i * 20, 36]), 0.5) + dots(Array.from({ length: 9 }, (_, i) => [-80 + i * 20, B - 4, 36]), 0.5));
  // level gauge on the +x wall
  add(a, "basin", depth(100, -40, 20), (() => {
    const out = [L(k.rise([B, -52, 8], 8, 33, P), { tone: "mid" }), L(k.rise([B, -28, 8], 8, 33, P), { tone: "mid" })];
    for (let z = 10; z <= 32; z += 3) out.push(L(k.segment([B, -50, z], [B, z % 6 === 4 ? -40 : -44, z], P), { tone: z % 6 === 4 ? "hi" : "lo" }));
    return out.join("");
  })());
  // cold-water outlet pipe with a gate valve and flange (+x side)
  add(a, "basin", depth(118, -40, 14), pipeX(B - 4, 128, -40, 14, 7, "mid") + flangeX(124, -40, 14, 11) +
    cyl(112, -40, 7, 18, 13, "hi") + cyl(112, -40, 2, 31, 12, "mid", 14) + wheel(112, -40, 43, 8, "hi") +
    L(k.ring(112, -40, 5, 20, P, 20), { tone: "lo" }));
  // blowdown pipe (+y side) with small valve
  add(a, "basin", depth(40, 118, 12), pipeY(B - 4, 124, 40, 12, 3.6, "mid") + flangeY(120, 40, 12, 6, 2) + cyl(40, 110, 4.6, 14, 9, "hi", 20) + wheel(40, 110, 23, 4.4, "hi"));
  // makeup line, float valve and float
  add(a, "basin", depth(60, 112, 44), pipeY(94, 138, 60, 44, 3, "mid") + flangeY(134, 60, 44, 5, 2) + cyl(60, 94, 5, 38, 13, "hi", 20) +
    S(k.slabOf({ x: 58.2, y: 70, w: 3.6, d: 26, r: 1 }, 38, 2.4, P, 2, 0.2), { tone: "mid" }) +
    S(G.sphereOf([60, 66, 29], 6.5, P), { tone: "hi" }));
  // overflow standpipe in the corner
  add(a, "basin", depth(-70, 70, 20), cyl(-70, 70, 5, 6, 26, "mid", 20) + cyl(-70, 70, 6.6, 30, 2, "hi", 20) + L(k.ring(-70, 70, 5, 32, P, 20), { tone: "lo" }));
}

// ============================================================ 1 COLLECTION DECK
{
  const a = 1, z0 = 36;
  add(a, "collection", depth(-90, 0, 40), slab(-92, -92, 6, 184, z0, 10, "mid", { r: 1 }));
  add(a, "collection", depth(0, -90, 40), slab(-86, -92, 178, 6, z0, 10, "mid", { r: 1 }));
  add(a, "collection", depth(0, 0, z0 + 4), (() => {
    const out = [S(k.slabOf({ x: -86, y: -86, w: 172, d: 172, r: 1 }, z0, 4, P, 3, 0), { tone: "lo", crease: "faint" })];
    const c = [0, 0];
    for (const [x, y] of [[-84, -84], [84, -84], [-84, 84], [84, 84]]) out.push(L(k.lineOnTop([x, y], [Math.sign(x) * 24, Math.sign(y) * 24], z0 + 4, P), { tone: "faint" }));   // slope lines to the sump
    out.push(L(k.planOutline({ x: -78, y: -78, w: 156, d: 156, r: 3 }, z0 + 4, P), { tone: "faint" }));
    // sump pit and strainer
    out.push(S(k.slabOf({ x: -22, y: -22, w: 44, d: 44, r: 2 }, z0 + 1.2, 2.8, P, 3, 0), { tone: "hi", crease: "lo" }));
    out.push(L(k.planOutline({ x: -18, y: -18, w: 36, d: 36, r: 2 }, z0 + 4, P), { tone: "mid" }));
    for (let i = -14; i <= 14; i += 4) out.push(L(k.lineOnTop([i, -17], [i, 17], z0 + 4, P), { tone: "lo" }));
    return out.join("");
  })());
  add(a, "collection", depth(90, 0, 40), slab(86, -92, 6, 184, z0, 10, "mid", { r: 1 }));
  add(a, "collection", depth(0, 90, 40), slab(-86, 86, 178, 6, z0, 10, "mid", { r: 1 }));
  add(a, "collection", depth(0, 0, 30), cyl(0, 0, 7, 26, 11, "mid", 24) + flangeX(0, 0, 0, 0.01) .slice(0, 0) + S(G.disc(0, 2.4, 11, G.frameAlong([0, 0, 33.5], [0, 0, 1]), P), { tone: "hi" }));
  add(a, "collection", depth(88, 88, 46), dots([[88, -80, 46], [88, -40, 46], [88, 0, 46], [88, 40, 46], [88, 80, 46], [-80, 88, 46], [-40, 88, 46], [0, 88, 46], [40, 88, 46]].map(([x, y, z]) => [x, y, z]), 0.5));
}

// ============================================================ 2 LOUVER ZONE
{
  const a = 2, z0 = 46, z1 = 96, P8 = 88;
  const post = (x, y) => add(a, "structure", depth(x, y, 70), slab(x - 4, y - 4, 8, 8, z0 + 2, z1 - z0 - 2, "mid", { r: 0.6 }) + slab(x - 7, y - 7, 14, 14, z0, 2, "lo", { r: 1 }) + dots([[x - 4.2, y - 4.2, z0 + 2], [x + 4.2, y + 4.2, z0 + 2]], 0.45) + dots([[x, y, z1]], 0.5));
  const slats = (face, sign) => {
    const out = [];
    for (let i = 0; i < 7; i++) {
      const z = z0 + 8 + i * 6.2;
      if (face === "x") out.push(slab(sign * 86 - 3.5, -78, 7, 156, z, 2.2, "hi", { r: 0.5, steps: 2, bevel: 0.2 }));
      else out.push(slab(-78, sign * 86 - 3.5, 156, 7, z, 2.2, "hi", { r: 0.5, steps: 2, bevel: 0.2 }));
    }
    return out.join("");
  };
  // far posts, far louver faces, side posts, near faces, near post
  post(-P8, -P8);
  add(a, "louvers", depth(-86, 0, 70), slats("x", -1));
  add(a, "louvers", depth(0, -86, 70), slats("y", -1));
  post(-P8, P8); post(P8, -P8);
  // bottom and top ring beams
  for (const [x, y, w, d] of [[-92, -92, 184, 5], [-92, -92, 5, 184]]) add(a, "structure", depth(x + w / 2, y + d / 2, 48), slab(x, y, w, d, z0 + 2, 4, "mid", { r: 0.5 }));
  for (const [x, y, w, d] of [[-92, -92, 184, 5], [-92, -92, 5, 184]]) add(a, "structure", depth(x + w / 2, y + d / 2, 94), slab(x, y, w, d, z1 - 4, 4, "mid", { r: 0.5 }));
  add(a, "louvers", depth(86, 0, 70), slats("x", 1) + L(k.rise([86, -78, z0 + 6], z0 + 6, z0 + 52, P), { tone: "lo" }) + L(k.rise([86, 78, z0 + 6], z0 + 6, z0 + 52, P), { tone: "lo" }));
  add(a, "louvers", depth(0, 86, 70), slats("y", 1));
  for (const [x, y, w, d] of [[-92, 87, 184, 5], [87, -92, 5, 184]]) {
    add(a, "structure", depth(x + w / 2, y + d / 2, 48), slab(x, y, w, d, z0 + 2, 4, "mid", { r: 0.5 }));
    add(a, "structure", depth(x + w / 2, y + d / 2, 94), slab(x, y, w, d, z1 - 4, 4, "mid", { r: 0.5 }));
  }
  post(P8, P8);
}

// ============================================================ 3 FILL MEDIA
{
  const a = 3, z0 = 96, z1 = 146;
  const post = (x, y) => add(a, "structure", depth(x, y, 120), slab(x - 4, y - 4, 8, 8, z0, z1 - z0, "mid", { r: 0.6 }) + dots([[x, y, z1]], 0.5));
  post(-88, -88);
  add(a, "structure", depth(0, 0, 98), slab(-86, -4, 172, 8, z0, 4, "mid", { r: 0.5 }) + slab(-4, -86, 8, 172, z0, 4, "mid", { r: 0.5 }));   // support grid
  post(-88, 88); post(88, -88);
  // corrugated sheets: zig-zag in plan, stacked along x
  const sheet = (x0) => {
    const pts = [];
    const n = 24, per = 14, amp = 4.5, len = 168, t = 1.8;
    for (let i = 0; i <= n; i++) { const y = -len / 2 + (i * len) / n; pts.push([x0 + (i % 2 ? amp : -amp), y]); }
    const left = pts.map(([x, y]) => [x - t / 2, y]), right = pts.map(([x, y]) => [x + t / 2, y]).reverse();
    return S(k.extrude([...left, ...right], z0 + 4, z1 - z0 - 4, P, { convex: false }), { tone: "mid", crease: "faint" });
  };
  for (let i = 0; i < 11; i++) { const x = -77 + i * 15.4; add(a, "fill", depth(x, 0, 122), sheet(x)); }
  for (const [x, y, w, d] of [[-90, -90, 180, 4], [-90, -90, 4, 180], [-90, 86, 180, 4], [86, -90, 4, 180]]) add(a, "structure", depth(x + w / 2, y + d / 2, 144), slab(x, y, w, d, z1 - 4, 4, "mid", { r: 0.5 }));
  post(88, 88);
}

// ============================================================ 4 DISTRIBUTION + NOZZLES
{
  const a = 4, z0 = 146, z1 = 170;
  const post = (x, y) => add(a, "structure", depth(x, y, 158), slab(x - 4, y - 4, 8, 8, z0, z1 - z0, "mid", { r: 0.6 }) + dots([[x, y, z1]], 0.5));
  post(-88, -88); post(-88, 88); post(88, -88);
  for (const x of [-60, 60]) add(a, "distribution", depth(x, 0, 150), slab(x - 3, -90, 6, 180, z0, 5, "mid", { r: 0.5 }));   // lateral support rails
  const HZ = 162, LZ = 152;
  const xs = [-70, -35, 0, 35, 70];
  // laterals and nozzles, depth sorted with the header
  const items = [];
  for (const x of xs) {
    items.push({ key: depth(x, 0, LZ), svg: pipeY(-82, 82, x, LZ, 4.2, "mid") + cyl(x, 0, 3, LZ, HZ - LZ, "mid", 16) });
    for (const y of [-66, -40, -14, 14, 40, 66]) items.push({ key: depth(x, y, 149), svg: cyl(x, y, 2.6, 147.6, 4.4, "hi", 14) + cyl(x, y, 1.4, 146.4, 1.2, "lo", 10) });
  }
  items.sort((p, q) => p.key - q.key).forEach((it) => add(a, "nozzles", it.key, it.svg));
  // laterals (without nozzles) belong to the distribution system; drawn first so nozzles sit under them
  // header, end cap, inlet flange and valve
  add(a, "distribution", depth(10, 0, HZ), pipeX(-84, 126, 0, HZ, 8, "hi") + S(G.disc(0, 2.4, 11, G.frameAlong([-84, 0, HZ], [1, 0, 0]), P), { tone: "hi" }) +
    flangeX(120, 0, HZ, 12, 2.6) + cyl(104, 0, 9, HZ + 4, 14, "hi", 24) + cyl(104, 0, 2.2, HZ + 18, 10, "mid", 14) + wheel(104, 0, HZ + 28, 9, "hi") +
    dots(Array.from({ length: 6 }, (_, i) => [120 + 1.3, Math.sin((i * Math.PI) / 3) * 9, HZ + Math.cos((i * Math.PI) / 3) * 9]), 0.4));
  post(88, 88);
}

// ============================================================ 5 DRIFT ELIMINATORS
{
  const a = 5, z0 = 170, z1 = 190;
  const post = (x, y) => add(a, "structure", depth(x, y, 180), slab(x - 4, y - 4, 8, 8, z0, z1 - z0, "mid", { r: 0.6 }) + dots([[x, y, z1]], 0.5));
  post(-88, -88);
  for (const [x, y, w, d] of [[-86, -86, 172, 4], [-86, -86, 4, 172]]) add(a, "eliminators", depth(x + w / 2, y + d / 2, 172), slab(x, y, w, d, z0, 3, "lo", { r: 0.4 }));
  post(-88, 88); post(88, -88);
  const blade = (x0) => {
    const n = 14, len = 168, amp = 6.5, t = 2;
    const pts = Array.from({ length: n + 1 }, (_, i) => [x0 + (i % 2 ? amp : -amp) * 0.8, -len / 2 + (i * len) / n]);
    return S(k.extrude([...pts.map(([x, y]) => [x - t / 2, y]), ...pts.map(([x, y]) => [x + t / 2, y]).reverse()], z0 + 3, z1 - z0 - 3, P, { convex: false }), { tone: "hi", crease: "faint" });
  };
  for (let i = 0; i < 15; i++) { const x = -77 + i * 11; add(a, "eliminators", depth(x, 0, 180), blade(x)); }
  for (const [x, y, w, d] of [[-86, 82, 172, 4], [82, -86, 4, 172]]) add(a, "eliminators", depth(x + w / 2, y + d / 2, 172), slab(x, y, w, d, z0, 3, "lo", { r: 0.4 }));
  add(a, "eliminators", depth(0, 0, 187), slab(-84, -3, 168, 5, z1 - 3, 3, "mid", { r: 0.4 }) + slab(-3, -84, 5, 168, z1 - 3, 3, "mid", { r: 0.4 }));
  post(88, 88);
}

// ============================================================ 6 FAN DECK / SHROUD
{
  const a = 6, z0 = 190, z1 = 216;
  const post = (x, y) => add(a, "structure", depth(x, y, 200), slab(x - 4, y - 4, 8, 8, z0, 14, "mid", { r: 0.6 }));
  const frame = (h, z, tone, tag) => [[-h, -h, 2 * h, 6], [-h, -h, 6, 2 * h], [-h, h - 6, 2 * h, 6], [h - 6, -h, 6, 2 * h]];
  const steps = [[92, 190, 7], [80, 197, 6], [70, 203, 6], [62, 209, 7]];
  post(-88, -88);
  // far sides of every step, then near sides (so the interior shows from above)
  for (const [h, z, t] of steps) for (const [x, y, w, d] of [[-h, -h, 2 * h, 6], [-h, -h, 6, 2 * h]]) add(a, "structure", depth(x + w / 2, y + d / 2, z + 3), slab(x, y, w, d, z, t, "mid", { r: 0.5, bevel: 0.3 }));
  post(-88, 88); post(88, -88);
  for (const [h, z, t] of steps) for (const [x, y, w, d] of [[-h, h - 6, 2 * h, 6], [h - 6, -h, 6, 2 * h]]) add(a, "structure", depth(x + w / 2, y + d / 2, z + 3), slab(x, y, w, d, z, t, "mid", { r: 0.5, bevel: 0.3 }));
  add(a, "structure", depth(0, 0, 215), dots(Array.from({ length: 8 }, (_, i) => [-52 + i * 15, 60, 216]), 0.45) + dots(Array.from({ length: 8 }, (_, i) => [60, -52 + i * 15, 216]), 0.45));
  post(88, 88);
}

// ============================================================ 7 FAN STACK + MOTOR BRIDGE
{
  const a = 7, z0 = 216, z1 = 250;
  add(a, "structure", depth(0, 0, 232), cyl(0, 0, 56, z0, z1 - z0 - 3, "mid", 72, 0.5) +
    L([226, 238].map((z) => k.sideArc(0, 0, 56, z, P, 40)).join(""), { tone: "faint" }) +
    S(k.cylinder(0, 0, 59, z1 - 3, 3, P, 72, 0.4), { tone: "hi" }) +
    S(k.cylinder(0, 0, 52.5, z1 - 3.2, 0.6, P, 72), { tone: "lo", crease: "none" }) +
    dots(Array.from({ length: 16 }, (_, i) => [Math.cos((i * Math.PI) / 8) * 56.4, Math.sin((i * Math.PI) / 8) * 56.4, z1]), 0.5));
  add(a, "structure", depth(0, 0, 248), slab(-56, -5, 112, 10, z1 - 6, 6, "mid", { r: 0.6 }) + slab(-5, -56, 10, 112, z1 - 5.6, 5.6, "mid", { r: 0.6 }) +
    S(k.slabOf({ x: -18, y: -18, w: 36, d: 36, r: 3 }, z1 - 0.4, 2, P, 3, 0.4), { tone: "hi" }) +
    dots([[-12, -12, z1 + 1.6], [12, -12, z1 + 1.6], [-12, 12, z1 + 1.6], [12, 12, z1 + 1.6]], 0.55));
}

// ============================================================ 8 FAN MOTOR
{
  const a = 8, z0 = 250;
  add(a, "motor", depth(0, 0, 262), S(G.disc(0, 4, 24, G.frameAlong([0, 0, z0 + 2], [0, 0, 1]), P), { tone: "mid" }) +
    dots(Array.from({ length: 6 }, (_, i) => [Math.cos((i * Math.PI) / 3 + 0.3) * 20, Math.sin((i * Math.PI) / 3 + 0.3) * 20, z0 + 6]), 0.5) +
    cyl(0, 0, 17, z0 + 6, 22, "hi", 48, 0.4) + L(k.knurl(0, 0, 17, z0 + 8, z0 + 26, 40, P, 0.4), { tone: "lo" }) +
    L([z0 + 9, z0 + 27].map((z) => k.sideArc(0, 0, 17, z, P, 30)).join(""), { tone: "faint" }) +
    cyl(0, 0, 14.5, z0 + 28, 3, "mid", 40, 0.3) + cyl(0, 0, 7.5, z0 + 31, 4, "hi", 28) + cyl(0, 0, 3.5, z0 + 35, 18, "mid", 18) +
    L(k.ring(0, 0, 3.5, z0 + 53, P, 14), { tone: "lo" }));
  add(a, "motor", depth(24, 0, 262), slab(15, -9, 17, 18, z0 + 12, 12, "mid", { r: 1.5 }) + L(k.lineOnTop([20, -5], [28, -5], z0 + 24, P) + k.lineOnTop([20, 0], [28, 0], z0 + 24, P) + k.lineOnTop([20, 5], [28, 5], z0 + 24, P), { tone: "lo" }) +
    dots([[17, -7, z0 + 24], [30, 7, z0 + 24]], 0.45) + pipeX(32, 44, 0, z0 + 18, 2.4, "mid") + cyl(44.4, 0, 3, z0 + 12, 2, "lo", 14));
}

// ============================================================ 9 FAN
{
  const a = 9, z0 = 282;
  const items = [];
  const blade = (ang) => {
    const c = Math.cos(ang), s = Math.sin(ang), rot = ([x, y]) => [x * c - y * s, x * s + y * c];
    const poly = [[11, -6.5], [30, -9.5], [50, -5], [50.5, 2.5], [30, 5.5], [11, 6.5]].map(rot);
    const zb = z0 + 3;
    return S(k.extrude(poly, zb, 2.6, P, { convex: true, bevel: 0.3 }), { tone: "hi", crease: "faint" }) +
      L(k.onTop([[18, -1.5], [44, -1]].map(rot), zb + 2.6, P), { tone: "faint" }) + dots([rot([14, 0])].map(([x, y]) => [x, y, zb + 2.6]), 0.5);
  };
  for (let i = 0; i < 6; i++) { const ang = (i * Math.PI) / 3 + 0.35; items.push({ key: depth(Math.cos(ang) * 30, Math.sin(ang) * 30, z0 + 4), svg: blade(ang) }); }
  items.sort((p, q) => p.key - q.key).forEach((it) => add(a, "fan", it.key, it.svg));
  add(a, "fan", depth(0, 0, 292), cyl(0, 0, 13, z0, 11, "hi", 36, 0.4) + L(k.knurl(0, 0, 13, z0 + 1, z0 + 10, 28, P, 0.4), { tone: "lo" }) +
    cyl(0, 0, 8, z0 + 11, 3.5, "mid", 28, 0.3) + L(k.ring(0, 0, 3.2, z0 + 14.5, P, 14), { tone: "lit" }) + dots([[0, 0, z0 + 14.5]], 0.6, "hi"));
}

// ============================================================ output
const comps = ["basin", "collection", "louvers", "structure", "fill", "distribution", "nozzles", "eliminators", "motor", "fan"];
export function assemblies() {
  return parts.map((list, i) => {
    const sorted = [...list].sort((p, q) => p.key - q.key);
    const runs = [];
    for (const it of sorted) {
      const last = runs[runs.length - 1];
      if (last && last.comp === it.comp) last.svg += it.svg; else runs.push({ comp: it.comp, svg: it.svg });
    }
    return runs.map((r) => `<g data-comp="${r.comp}">${r.svg}</g>`).join("");
  });
}
export const halo = `<path class="iso-halo" d="${k.haloOf({ x: -102, y: -102, w: 204, d: 204, r: 6 }, -1, 2, P)}"/>`;
export function staticFigure(explode = 0, standalone = "light") {
  const body = [halo, ...assemblies().map((svg, i) => `<g data-asm="${i}" transform="${k.translateAlong(P, [0, 0, i * GAP * explode])}">${svg}</g>`)];
  return k.figureSvg({ width: WIDTH, height: HEIGHT, label: "Exploded induced-draft counterflow cooling tower", body, standalone });
}
export { comps, k, G };
