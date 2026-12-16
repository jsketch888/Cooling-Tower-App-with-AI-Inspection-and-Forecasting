(function () {
  "use strict";
  const D = window.TOWER_DATA, PJ = window.TOWER_PROJ, GAP = window.TOWER_GAP, BB = window.TOWER_BBOX;
  const MODE = window.TOWER_MODE || "full";
  const REDUCED = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const $ = (id) => document.getElementById(id);
  const svg = $("fig"), stage = $("stage"), tip = $("tip"), tagsEl = $("tags");
  const NS = "http://www.w3.org/2000/svg";
  const f1 = (v) => Number(v).toFixed(1), f2 = (v) => Number(v).toFixed(2), f0 = (v) => Number(v).toFixed(0);

  // ------------------------------------------------------------------ projection (same math as the kit)
  const UNIT = Math.sqrt(1.6), RAD = Math.PI / 180;
  const sA = Math.sin(PJ.azimuth * RAD), cA = Math.cos(PJ.azimuth * RAD), sE = Math.sin(PJ.elevation * RAD), cE = Math.cos(PJ.elevation * RAD), K = PJ.scale * UNIT;
  const proj = (x, y, z) => [PJ.origin[0] + (x * sA - y * cA) * K, PJ.origin[1] + ((x * cA + y * sA) * sE - z * cE) * K];
  const state = { explode: MODE === "hero" ? 0.3 : 0.62, hover: null, sel: null, view: { structure: false, water: MODE === "hero", air: MODE === "hero", heat: false, mass: false } };
  const off = (i) => -(i * GAP * state.explode) * cE * K;                 // screen dy of assembly i
  const P3 = (x, y, z, i) => { const p = proj(x, y, z); return [p[0], p[1] + off(i)]; };

  // ------------------------------------------------------------------ colour helpers
  const hex = (h) => [parseInt(h.slice(1, 3), 16), parseInt(h.slice(3, 5), 16), parseInt(h.slice(5, 7), 16)];
  const mix = (a, b, t) => { t = Math.max(0, Math.min(1, t)); const A = hex(a), B = hex(b); return "rgb(" + [0, 1, 2].map((k) => Math.round(A[k] + (B[k] - A[k]) * t)).join(",") + ")"; };
  const HOT = "#E5484D", COLD = "#2B6CB0", AIR0 = "#2FB5C9", AIR1 = "#F59E0B", TEAL = "#14B8A6";
  const tNorm = (T) => (T - D.Tout) / Math.max(D.Thot - D.Tout, 0.5);
  const waterColor = (T) => mix(COLD, HOT, tNorm(T));
  const airColor = (t) => mix(AIR0, AIR1, t);
  const profT = (h) => interp(D.profile.h, D.profile.T, h);
  function interp(xs, ys, x) {
    if (x <= xs[0]) return ys[0];
    if (x >= xs[xs.length - 1]) return ys[ys.length - 1];
    let i = 1; while (xs[i] < x) i++;
    const t = (x - xs[i - 1]) / (xs[i] - xs[i - 1]);
    return ys[i - 1] + (ys[i] - ys[i - 1]) * t;
  }

  // ------------------------------------------------------------------ component knowledge
  const ORDER = ["fan", "motor", "eliminators", "fill", "distribution", "nozzles", "louvers", "basin", "structure", "collection"];
  const NAMES = { fan: "Fan assembly", motor: "Fan motor", eliminators: "Drift eliminators", fill: "Fill media", distribution: "Hot-water distribution", nozzles: "Spray nozzles", louvers: "Air inlet louvers", basin: "Cold-water basin", structure: "Structural supports", collection: "Water collection area" };
  const INFO = {
    fan: { intro: "Six pitched blades on a hub draw ambient air up through the tower (induced draft).",
      fn: "Moves the air that carries heat away. Airflow G sets the water-to-air ratio L/G, so it is the main operating knob after the water flow itself.",
      heat: "More air lowers the cold-water temperature, but with diminishing returns because fan power grows with the cube of airflow.",
      mass: "The air leaving the fan carries the evaporated water out of the tower: evaporation = G x (humidity out - humidity in).",
      issues: ["Blade pitch or tip-clearance drift reduces airflow", "Imbalance from fouling or damage causes vibration", "Warm exhaust recirculating into the inlet raises the entering wet bulb"],
      live: () => [["Dry air flow G", f0(D.G) + " kg/s"], ["Fan power", f0(D.P_fan) + " kW"], ["L/G", f2(D.L / D.G)], ["Air out", f1(D.Tao) + " C"]] },
    motor: { intro: "Electric motor on the bridge above the stack; it turns the fan through the shaft.",
      fn: "Converts electrical power to shaft torque. Required power follows the fan law, roughly proportional to airflow cubed.",
      heat: "No direct heat transfer, but its electrical input is the running cost of the cooling. Its own heat must be shed to the air stream.",
      mass: "None directly; it sets the airflow that limits how much water can evaporate.",
      issues: ["Overheating from poor ventilation or high ambient temperature", "Moisture ingress and winding insulation breakdown", "Bearing wear caused by vibration"],
      live: () => [["Fan power", f0(D.P_fan) + " kW"], ["Pump power", f0(D.P_pump) + " kW"]] },
    eliminators: { intro: "Rows of chevron blades above the water distribution.",
      fn: "Force the air to change direction so entrained droplets hit the blades and drain back into the fill instead of leaving with the exhaust.",
      heat: "Not a heat-transfer surface; they add airflow resistance, which costs fan power.",
      mass: "Limit drift, the liquid water carried out of the tower, which would otherwise add to makeup demand and carry treatment chemicals.",
      issues: ["Scale or algae raises pressure drop", "Damaged blades increase drift", "Poor seal at the edges lets droplets bypass"],
      live: () => [["Makeup", f2(D.m_mu) + " kg/s"], ["Evaporation", f2(D.m_evap) + " kg/s"]] },
    fill: { intro: "Corrugated sheets spread the water into thin films with a very large surface area.",
      fn: "The contact zone where water and air meet. Its fill characteristic KaV/L (the Merkel number) measures how much cooling the packing can deliver.",
      heat: "Water gives up heat to the air, mostly as the latent heat of evaporation; the sensible part is small.",
      mass: "The evaporation zone: vapor moves from the water film into the air, driven by the difference between saturated-air enthalpy at the water temperature and the enthalpy of the bulk air.",
      issues: ["Scale and biological fouling shrink the wetted area", "Clogging channels the flow and leaves dry spots", "Ice formation in winter can collapse the packing"],
      live: () => [["KaV/L", f2(D.KaVL)], ["Range", f1(D.range) + " K"], ["Approach", f1(D.approach) + " K"], ["Latent share", f0(100 * D.latent) + " %"]] },
    distribution: { intro: "A header and lateral pipes carry hot process water across the top of the fill.",
      fn: "Delivers the hot water evenly over the whole fill face so every channel carries the same loading.",
      heat: "Carries the heat load into the tower: the water arrives hot and the tower removes that heat.",
      mass: "Sets the water loading per unit area, which controls film thickness and pressure drop in the fill.",
      issues: ["Blocked or damaged laterals unbalance the flow", "Corrosion and leaks at joints", "Poor balancing between laterals"],
      live: () => [["Water flow L", f0(D.L) + " kg/s"], ["Hot water in", f1(D.Thot) + " C"], ["Heat duty", f1(D.Q_MW) + " MW"]] },
    nozzles: { intro: "Small spray nozzles on the laterals break the water into droplets.",
      fn: "Spread the water as a spray over the fill face with overlapping patterns.",
      heat: "Droplets start exchanging heat with the rising air before they reach the fill.",
      mass: "The droplet surface area gives an early share of the evaporation.",
      issues: ["Clogging by debris or scale", "Wear enlarges the orifice and changes the pattern", "Misaligned nozzles leave dry strips"],
      live: () => [["Water flow L", f0(D.L) + " kg/s"]] },
    louvers: { intro: "Slatted panels on the air inlet faces.",
      fn: "Admit air from all sides while keeping water splash in and debris, sun and ice out.",
      heat: "They let in the cool air that is the heat sink: its wet-bulb temperature sets the lowest water temperature the tower can reach.",
      mass: "The entering air carries the ambient humidity; its capacity to absorb more vapor drives the evaporation.",
      issues: ["Debris or ice blocks the inlet", "Splash-out at high water loading", "Uneven air distribution across the inlet"],
      live: () => [["Dry bulb", f1(D.Tdb) + " C"], ["Wet bulb", f1(D.Twb) + " C"], ["Inlet RH", f0(100 * D.RH_in) + " %"]] },
    basin: { intro: "A large tank under the tower that holds the cooled water.",
      fn: "Collects the cooled water, buffers the pump suction, and carries the makeup, blowdown and overflow connections.",
      heat: "Its water mass gives thermal inertia: it delays temperature changes. This is the transient part of the model.",
      mass: "Receives makeup to replace evaporation and blowdown; level control keeps the water inventory steady.",
      issues: ["Sediment and algae build-up", "Level-control failure causes overflow or pump cavitation", "Freezing in cold weather"],
      live: () => [["Basin water", f0(D.M_basin / 1000) + " t"], ["Basin T", f1(D.Tb) + " C"], ["Makeup", f2(D.m_mu) + " kg/s"], ["Blowdown", f2(D.m_bd) + " kg/s"]] },
    structure: { intro: "Columns, ring beams, the fan deck, shroud and stack.",
      fn: "Carry the weight of the fill, water, fan and motor and resist wind and vibration loads.",
      heat: "No heat-transfer role, but the shroud and stack shape the air path to the fan.",
      mass: "The casing and shroud keep the humid exhaust air separate from the fresh inlet air.",
      issues: ["Corrosion of steel and fasteners", "Loosening from vibration", "Overload from scale accumulation or wet fill"],
      live: () => [] },
    collection: { intro: "A deck with a sump and strainer under the fill.",
      fn: "Gathers the water falling from the fill and routes it through a strainer into the basin.",
      heat: "The water leaves at the tower outlet temperature, set by the fill and airflow.",
      mass: "Collects the liquid that survived evaporation: flow = L - evaporation.",
      issues: ["Strainer clogging restricts the flow", "Overflow when the sump is blocked", "Leaks and algae growth"],
      live: () => [["Cold water out", f1(D.Tout) + " C"], ["Liquid flow", f0(D.L - D.m_evap) + " kg/s"]] }
  };

  // ------------------------------------------------------------------ DOM caches
  const asms = Array.prototype.slice.call(svg.querySelectorAll("g.asm"));
  const compEls = {}; ORDER.forEach((c) => { compEls[c] = Array.prototype.slice.call(svg.querySelectorAll('[data-comp="' + c + '"]')); });
  const ovWater = $("ov-water"), ovAir = $("ov-air"), ovHeat = $("ov-heat"), ovMass = $("ov-mass");

  // ------------------------------------------------------------------ flows (3-D polylines [x,y,z,assembly])
  const flows = [];
  function el(tag, attrs, parent) { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (parent) parent.appendChild(e); return e; }
  function addFlow(group, pts, colors, opts) {
    opts = opts || {};
    const f = { pts: pts, colors: colors, segs: [], dots: [], proj: [], len: [], total: 0, speed: opts.speed || 0.12, group: group, base: null, dotR: opts.dotR || 2.6 };
    f.base = el("path", { class: "seg-flow base", stroke: opts.baseColor || "#9fb3c8" }, group);
    for (let j = 0; j < pts.length - 1; j++) f.segs.push(el("path", { class: "seg-flow", stroke: colors[j] }, group));
    const n = opts.dots === undefined ? 4 : opts.dots;
    for (let d = 0; d < n; d++) f.dots.push({ phase: d / n, el: el("circle", { r: f.dotR, fill: opts.dotColor || colors[Math.floor(colors.length / 2)], stroke: "#fff", "stroke-width": 0.8 }, group) });
    flows.push(f); return f;
  }
  function build() {
    const xs = [-70, -35, 0, 35, 70];
    // hot water: inlet, header, laterals
    let hotPts = [[150, 0, 162, 4], [110, 0, 162, 4], [40, 0, 162, 4], [-70, 0, 162, 4]];
    addFlow(ovWater, hotPts, hotPts.map(() => HOT), { dots: 5, speed: 0.1 });
    xs.forEach((x) => [-1, 1].forEach((s) => {
      const p = [[x, 0, 162, 4], [x, 0, 152, 4], [x, s * 40, 152, 4], [x, s * 78, 152, 4]];
      addFlow(ovWater, p, p.map(() => HOT), { dots: 2, speed: 0.14 });
    }));
    // spray and film down through the fill, rain through the louver zone, deck, sump, basin, outlet
    [[-60, -45], [0, -45], [60, -45], [-60, 45], [0, 45], [60, 45]].forEach((c, n) => {
      const x = c[0], y = c[1];
      const pts = [[x, y, 147, 4], [x, y, 146, 3], [x, y, 130, 3], [x, y, 112, 3], [x, y, 98, 3], [x, y, 96, 3], [x, y, 70, 2], [x, y, 48, 2], [x * 0.4, y * 0.4, 44, 1], [0, 0, 40, 1], [0, 0, 28, 1], [0, 0, 26, 0], [40, -40, 14, 0], [128, -40, 14, 0]];
      const T = [D.Thot, D.Thot, profT(0.88 * D.fillH), profT(0.45 * D.fillH), D.Tout, D.Tout, D.Tout, D.Tout, D.Tout, D.Tout, D.Tout, D.Tb, D.Tb, D.Tb];
      addFlow(ovWater, pts, T.slice(0, -1).map(waterColor), { dots: 3, speed: 0.13 + 0.01 * n, dotColor: waterColor(profT(0.5 * D.fillH)) });
    });
    // makeup and blowdown
    const mk = [[60, 160, 44, 0], [60, 138, 44, 0], [60, 94, 44, 0], [60, 66, 32, 0]];
    addFlow(ovWater, mk, mk.map(() => TEAL), { dots: 2, speed: 0.12, baseColor: "#9be3da" });
    const bd = [[40, 70, 12, 0], [40, 124, 12, 0], [40, 150, 12, 0]];
    addFlow(ovWater, bd, bd.map(() => COLD), { dots: 2, speed: 0.12 });
    // air: six streamlines from the louver faces, up through fill, eliminators, stack and out
    [[34, 0], [-34, 0], [0, 34], [0, -34], [24, 24], [-24, -24]].forEach((e, n) => {
      const ex = e[0], ey = e[1], len = Math.hypot(ex, ey) || 1, ux = ex / len, uy = ey / len;
      const pts = [[ux * 150, uy * 150, 68, 2], [ux * 100, uy * 100, 70, 2], [ux * 62, uy * 62, 82, 2], [ex, ey, 96, 3], [ex, ey, 120, 3], [ex, ey, 146, 3], [ex, ey, 178, 5], [ex, ey, 190, 5], [ex, ey, 214, 7], [ex, ey, 248, 7], [ex, ey, 290, 9], [ex, ey, 330, 9]];
      const cols = pts.slice(0, -1).map((p, j) => airColor(j < 3 ? 0 : (j - 2) / (pts.length - 4)));
      addFlow(ovAir, pts, cols, { dots: 3, speed: 0.1 + 0.008 * n, dotColor: airColor(0.5) });
    });
    // heat: arrows from the fill into the air, and the shaft power
    [-40, 0, 40].forEach((y) => [112, 136].forEach((h) => {
      const p = [[20, y, h, 3], [70, y, h + 3, 3], [118, y, h + 6, 3]];
      addFlow(ovHeat, p, p.map(() => "#F97316"), { dots: 2, speed: 0.15, baseColor: "#f9b98a", dotColor: "#F97316" });
    }));
    const shaft = [[0, 0, 252, 8], [0, 0, 280, 8], [0, 0, 296, 9]];
    addFlow(ovHeat, shaft, shaft.map(() => "#7C3AED"), { dots: 3, speed: 0.2, baseColor: "#c4b5fd", dotColor: "#7C3AED" });
    // heat bands on the fill faces (water temperature by height)
    window.__bands = [];
    for (let b = 0; b < 10; b++) {
      const h0 = D.fillH * b / 10, h1 = D.fillH * (b + 1) / 10, col = waterColor(profT((h0 + h1) / 2));
      ["x", "y"].forEach((face) => window.__bands.push({ face: face, h0: h0, h1: h1, el: el("path", { fill: col, opacity: 0.42, stroke: "none" }, ovHeat) }));
    }
    // mass: vapour rising in the fill and above, drift droplets at the eliminators
    window.__vap = []; window.__drift = [];
    for (let i = 0; i < 46; i++) window.__vap.push({ x: -80 + ((i * 53) % 160), y: -80 + ((i * 89) % 160), ph: (i * 0.137) % 1, el: el("circle", { r: 2.2, fill: TEAL, opacity: 0.8 }, ovMass) });
    for (let i = 0; i < 14; i++) window.__drift.push({ x: -80 + ((i * 71) % 160), y: -80 + ((i * 37) % 160), ph: (i * 0.211) % 1, el: el("circle", { r: 1.6, fill: COLD, opacity: 0.9 }, ovMass) });
  }

  // ------------------------------------------------------------------ tags (educational overlay)
  const TAGS = [
    { k: "hot", at: [128, 0, 176, 4], views: ["water", "heat"], txt: () => "Hot water in <b>" + f1(D.Thot) + " C</b>" },
    { k: "cold", at: [128, -40, 24, 0], views: ["water", "heat"], txt: () => "Cold water out <b>" + f1(D.Tout) + " C</b>" },
    { k: "airin", at: [118, 60, 70, 2], views: ["air", "mass", "heat"], txt: () => "Air in <b>" + f1(D.Tdb) + " C</b>, RH <b>" + f0(100 * D.RH_in) + " %</b>" },
    { k: "airout", at: [0, 0, 340, 9], views: ["air", "mass", "heat"], txt: () => "Air out <b>" + f1(D.Tao) + " C</b>, RH <b>" + f0(100 * D.RH_out) + " %</b>" },
    { k: "evap", at: [90, 90, 121, 3], views: ["mass"], txt: () => "Evaporation <b>" + f2(D.m_evap) + " kg/s</b>" },
    { k: "makeup", at: [60, 160, 52, 0], views: ["mass", "water"], txt: () => "Makeup <b>" + f2(D.m_mu) + " kg/s</b>" },
    { k: "blow", at: [40, 150, 20, 0], views: ["mass", "water"], txt: () => "Blowdown <b>" + f2(D.m_bd) + " kg/s</b>" },
    { k: "qrej", at: [-90, -90, 121, 3], views: ["heat"], txt: () => "Heat rejected <b>" + f1(D.Q_MW) + " MW</b> (latent " + f0(100 * D.latent) + " %)" },
    { k: "shaft", at: [34, 0, 296, 9], views: ["heat"], txt: () => "Shaft power <b>" + f0(D.P_fan) + " kW</b>" }
  ];
  TAGS.forEach((t) => { t.node = document.createElement("div"); t.node.className = "tag"; t.node.dataset.k = t.k; t.node.innerHTML = t.txt(); tagsEl.appendChild(t.node); });

  // ------------------------------------------------------------------ layout
  const asmBox = (i) => { const b = BB[i], dy = off(i); return [b[0], b[1] + dy, b[2], b[3] + dy]; };
  let vb = [0, 0, 760, 900];
  function viewBox() {
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    for (let i = 0; i < BB.length; i++) { const b = asmBox(i); x0 = Math.min(x0, b[0]); y0 = Math.min(y0, b[1]); x1 = Math.max(x1, b[2]); y1 = Math.max(y1, b[3]); }
    const padX = MODE === "hero" ? 30 : 90, padT = MODE === "hero" ? 30 : 50, padB = MODE === "hero" ? 30 : 40;
    vb = [x0 - padX, y0 - padT, (x1 - x0) + 2 * padX, (y1 - y0) + padT + padB];
    svg.setAttribute("viewBox", vb.map((v) => v.toFixed(1)).join(" "));
  }
  const pathOf = (pts) => "M" + pts.map((p) => p[0].toFixed(1) + " " + p[1].toFixed(1)).join("L");
  function layout() {
    asms.forEach((g, i) => g.setAttribute("transform", "translate(0 " + off(i).toFixed(2) + ")"));
    viewBox();
    flows.forEach((f) => {
      f.proj = f.pts.map((p) => P3(p[0], p[1], p[2], p[3]));
      f.base.setAttribute("d", pathOf(f.proj));
      f.segs.forEach((s, j) => s.setAttribute("d", pathOf([f.proj[j], f.proj[j + 1]])));
      f.len = [0]; for (let j = 1; j < f.proj.length; j++) f.len.push(f.len[j - 1] + Math.hypot(f.proj[j][0] - f.proj[j - 1][0], f.proj[j][1] - f.proj[j - 1][1]));
      f.total = f.len[f.len.length - 1];
    });
    window.__bands.forEach((b) => {
      const a = b.face === "x" ? [[88, -88], [88, 88]] : [[-88, 88], [88, 88]];
      const q = [P3(a[0][0], a[0][1], 96 + b.h0, 3), P3(a[1][0], a[1][1], 96 + b.h0, 3), P3(a[1][0], a[1][1], 96 + b.h1, 3), P3(a[0][0], a[0][1], 96 + b.h1, 3)];
      b.el.setAttribute("d", pathOf(q) + "Z");
    });
    placeTags();
  }
  function toCss(p) {
    const r = stage.getBoundingClientRect(), s = Math.min(r.width / vb[2], r.height / vb[3]);
    return [(p[0] - vb[0]) * s + (r.width - vb[2] * s) / 2, (p[1] - vb[1]) * s + (r.height - vb[3] * s) / 2];
  }
  function placeTags() {
    TAGS.forEach((t) => {
      const c = toCss(P3(t.at[0], t.at[1], t.at[2], t.at[3]));
      t.node.style.left = c[0].toFixed(0) + "px"; t.node.style.top = c[1].toFixed(0) + "px";
      t.node.classList.toggle("on", t.views.some((v) => state.view[v]));
    });
  }
  function applyViews() {
    svg.classList.toggle("v-structure", state.view.structure);
    svg.classList.toggle("v-flow", state.view.water || state.view.air || state.view.heat || state.view.mass);
    [[ovWater, "water"], [ovAir, "air"], [ovHeat, "heat"], [ovMass, "mass"]].forEach((p) => { if (state.view[p[1]]) p[0].removeAttribute("data-off"); else p[0].setAttribute("data-off", ""); });
    document.querySelectorAll("[data-view]").forEach((b) => b.setAttribute("aria-pressed", state.view[b.dataset.view] ? "true" : "false"));
    placeTags();
  }

  // ------------------------------------------------------------------ interaction
  function setHover(c) {
    if (state.hover === c) return;
    state.hover = c;
    ORDER.forEach((k) => compEls[k].forEach((e) => e.classList.toggle("hov", k === c)));
    svg.classList.toggle("has-hover", !!c);
  }
  function select(c) {
    state.sel = c;
    ORDER.forEach((k) => compEls[k].forEach((e) => e.classList.toggle("sel", k === c)));
    svg.classList.toggle("has-sel", !!c);
    renderPanel(); chipState();
  }
  if (MODE !== "hero") {
    svg.addEventListener("pointermove", (e) => {
      const g = e.target.closest ? e.target.closest("[data-comp]") : null, c = g ? g.dataset.comp : null;
      setHover(c);
      if (c) { const r = stage.getBoundingClientRect(); tip.textContent = NAMES[c]; tip.style.left = (e.clientX - r.left) + "px"; tip.style.top = (e.clientY - r.top) + "px"; tip.classList.add("on"); } else tip.classList.remove("on");
    });
    svg.addEventListener("pointerleave", () => { setHover(null); tip.classList.remove("on"); });
    svg.addEventListener("click", (e) => { const g = e.target.closest ? e.target.closest("[data-comp]") : null; select(g ? (g.dataset.comp === state.sel ? null : g.dataset.comp) : null); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") select(null); });
    document.querySelectorAll("[data-view]").forEach((b) => b.addEventListener("click", () => { state.view[b.dataset.view] = !state.view[b.dataset.view]; applyViews(); }));
    const sl = $("explode"); sl.addEventListener("input", () => { state.explode = sl.value / 100; layout(); });
    $("btn-assemble").addEventListener("click", () => tween(0));
    $("btn-explode").addEventListener("click", () => tween(1));
    $("btn-reset").addEventListener("click", () => { Object.keys(state.view).forEach((k) => (state.view[k] = false)); select(null); applyViews(); tween(0.62); });
  }
  function tween(to) {
    const from = state.explode, t0 = performance.now(), dur = REDUCED ? 1 : 900;
    function step(now) {
      const t = Math.max(0, Math.min(1, (now - t0) / dur)), e = t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
      state.explode = from + (to - from) * e; if ($("explode")) $("explode").value = Math.round(state.explode * 100);
      layout(); if (t < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }

  // ------------------------------------------------------------------ panel
  function renderPanel() {
    const c = state.sel, body = $("pbody");
    if (!c) {
      $("pname").textContent = "Cooling tower anatomy"; $("pintro").textContent = "Hover a part to identify it and click it for engineering notes. Use the view toggles to follow the water, air, heat and mass paths, and drag Explode to separate the assemblies.";
      body.innerHTML = '<div class="sec"><h3>Operating point</h3><div class="live">' + [["Hot water in", f1(D.Thot) + " C"], ["Cold water out", f1(D.Tout) + " C"], ["Air in", f1(D.Tdb) + " C, " + f0(100 * D.RH_in) + " % RH"], ["Air out", f1(D.Tao) + " C, saturated"], ["Evaporation", f2(D.m_evap) + " kg/s"], ["Effectiveness", f0(100 * D.eff) + " %"]].map((r) => "<div><small>" + r[0] + "</small><strong>" + r[1] + "</strong></div>").join("") + "</div></div>" + chipsHtml();
    } else {
      const i = INFO[c];
      $("pname").textContent = NAMES[c]; $("pintro").textContent = i.intro;
      const live = i.live().map((r) => "<div><small>" + r[0] + "</small><strong>" + r[1] + "</strong></div>").join("");
      body.innerHTML = '<div class="sec"><h3>Engineering function</h3><p>' + i.fn + '</p></div><div class="sec heat"><h3>Role in heat transfer</h3><p>' + i.heat + '</p></div><div class="sec mass"><h3>Role in mass transfer</h3><p>' + i.mass + '</p></div><div class="sec issue"><h3>Common operating issues</h3><ul>' + i.issues.map((s) => "<li>" + s + "</li>").join("") + "</ul></div>" + (live ? '<div class="sec"><h3>At this operating point</h3><div class="live">' + live + "</div></div>" : "") + chipsHtml();
    }
    body.querySelectorAll("[data-chip]").forEach((b) => b.addEventListener("click", () => select(b.dataset.chip === state.sel ? null : b.dataset.chip)));
    chipState();
  }
  const chipsHtml = () => '<div class="sec"><h3>Components</h3><div class="chips">' + ORDER.map((c) => '<button class="btn" data-chip="' + c + '" aria-pressed="false">' + NAMES[c] + "</button>").join("") + "</div></div>";
  function chipState() { document.querySelectorAll("[data-chip]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.chip === state.sel ? "true" : "false")); }

  // ------------------------------------------------------------------ animation loop
  const at = (f, s) => {
    const d = s * f.total; let j = 1; while (j < f.len.length - 1 && f.len[j] < d) j++;
    const seg = f.len[j] - f.len[j - 1] || 1, t = (d - f.len[j - 1]) / seg, a = f.proj[j - 1], b = f.proj[j];
    return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
  };
  let last = performance.now();
  function frame(now) {
    const dt = Math.max(0, Math.min(0.05, (now - last) / 1000)); last = now;
    const clock = now / 1000;
    if (MODE === "hero" && !REDUCED) { state.explode = 0.22 + 0.3 * (0.5 + 0.5 * Math.sin(clock * 0.42)); layout(); }
    if (!REDUCED) {
      flows.forEach((f) => { if (!f.group.hasAttribute("data-off")) f.dots.forEach((d) => { d.phase = (d.phase + f.speed * dt) % 1; const p = at(f, d.phase); d.el.setAttribute("cx", p[0].toFixed(1)); d.el.setAttribute("cy", p[1].toFixed(1)); }); });
      if (!ovMass.hasAttribute("data-off")) {
        window.__vap.forEach((v) => { v.ph = (v.ph + 0.09 * dt) % 1; const z = 96 + v.ph * 150, p = P3(v.x * (1 - 0.35 * Math.max(0, v.ph - 0.35)), v.y * (1 - 0.35 * Math.max(0, v.ph - 0.35)), z, z < 146 ? 3 : 4); v.el.setAttribute("cx", p[0].toFixed(1)); v.el.setAttribute("cy", p[1].toFixed(1)); v.el.setAttribute("opacity", (0.25 + 0.65 * Math.sin(Math.PI * Math.min(1, v.ph))).toFixed(2)); });
        window.__drift.forEach((v) => { v.ph = (v.ph + 0.35 * dt) % 1; const p = P3(v.x, v.y, 188 - v.ph * 16, 5); v.el.setAttribute("cx", p[0].toFixed(1)); v.el.setAttribute("cy", p[1].toFixed(1)); });
      }
    } else if (!window.__still) { window.__still = true; flows.forEach((f) => f.dots.forEach((d) => { const p = at(f, d.phase); d.el.setAttribute("cx", p[0].toFixed(1)); d.el.setAttribute("cy", p[1].toFixed(1)); })); }
    requestAnimationFrame(frame);
  }

  // ------------------------------------------------------------------ start
  D.fillH = D.profile.h[D.profile.h.length - 1];
  build(); applyViews(); layout(); if (MODE !== "hero") { renderPanel(); $("explode").value = Math.round(state.explode * 100); }
  if (window.ResizeObserver) new ResizeObserver(() => placeTags()).observe(stage); else window.addEventListener("resize", placeTags);
  requestAnimationFrame(frame);
})();
