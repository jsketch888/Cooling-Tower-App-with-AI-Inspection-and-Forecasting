import vm from "node:vm";
import { readFileSync, writeFileSync } from "node:fs";
const file = process.argv[2] || "../assets/anatomy.html", mode = process.argv[3] || "full";
const html = readFileSync(new URL(file, import.meta.url), "utf8");
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]);

class El {
  constructor(tag) { this.tag = tag; this.attrs = {}; this.children = []; this.cls = new Set(); this.dataset = {}; this.style = {}; this.handlers = {}; this._html = ""; this.value = "62"; this.textContent = "";
    this.classList = { add: (c) => this.cls.add(c), remove: (c) => this.cls.delete(c), contains: (c) => this.cls.has(c), toggle: (c, f) => { const on = f === undefined ? !this.cls.has(c) : f; on ? this.cls.add(c) : this.cls.delete(c); return on; } }; }
  setAttribute(k, v) { this.attrs[k] = String(v); } getAttribute(k) { return this.attrs[k]; } removeAttribute(k) { delete this.attrs[k]; } hasAttribute(k) { return k in this.attrs; }
  appendChild(c) { this.children.push(c); return c; } addEventListener(t, f) { (this.handlers[t] = this.handlers[t] || []).push(f); }
  getBoundingClientRect() { return { left: 0, top: 0, width: 900, height: 700 }; }
  set innerHTML(v) { this._html = v; } get innerHTML() { return this._html; }
  querySelectorAll(sel) { const m = sel.match(/data-comp="(\w+)"/); if (sel === "g.asm") return Array.from({ length: 10 }, (_, i) => { const e = new El("g"); e.dataset.asm = i; return e; }); if (m) { const e = new El("g"); e.dataset.comp = m[1]; return [e]; } return []; }
}
const byId = {}; for (const id of ["fig", "stage", "tip", "tags", "explode", "pname", "pintro", "pbody", "ov-water", "ov-air", "ov-heat", "ov-mass", "btn-assemble", "btn-explode", "btn-reset"]) byId[id] = new El("x");
for (const id of ["ov-water", "ov-air", "ov-heat", "ov-mass"]) byId[id].setAttribute("data-off", "");
const views = ["structure", "water", "air", "heat", "mass"].map((v) => { const e = new El("button"); e.dataset.view = v; return e; });
const raf = [];
const doc = { getElementById: (id) => byId[id], createElementNS: (_, t) => new El(t), createElement: (t) => new El(t), querySelectorAll: (s) => (s === "[data-view]" ? views : []), addEventListener: (t, f) => { (doc.h = doc.h || {})[t] = f; } };
const ctx = { window: null, document: doc, performance: { now: () => Date.now() }, requestAnimationFrame: (f) => raf.push(f), Math, JSON, Number, Object, Array, String, parseInt, console,
  ResizeObserver: class { observe() {} } };
ctx.window = { matchMedia: () => ({ matches: false }), addEventListener() {}, ResizeObserver: ctx.ResizeObserver };
vm.createContext(ctx);
let ok = true;
try {
  for (const s of scripts) vm.runInContext(s, ctx);
  const run = (n) => { for (let i = 0; i < n && raf.length; i++) raf.shift()(1000 + i * 33); };
  run(5);
  const svg = byId.fig, fire = (el, t, ev) => (el.handlers[t] || []).forEach((f) => f(ev));
  if (mode === "full") {
    for (const c of ["fill", "fan", "structure", "basin"]) {
      fire(svg, "pointermove", { target: { closest: () => ({ dataset: { comp: c } }) }, clientX: 300, clientY: 200 });
      fire(svg, "click", { target: { closest: () => ({ dataset: { comp: c } }) } });
      if (!byId.pbody.innerHTML.includes("Engineering function")) throw new Error("panel did not render for " + c);
    }
    fire(svg, "click", { target: { closest: () => null } });
    if (!byId.pbody.innerHTML.includes("Operating point")) throw new Error("panel did not reset");
    views.forEach((v) => fire(v, "click", {}));
    byId.explode.value = "100"; fire(byId.explode, "input", {});
    fire(byId["btn-assemble"], "click", {}); fire(byId["btn-explode"], "click", {}); fire(byId["btn-reset"], "click", {});
    run(60);
    console.log("viewBox:", byId.fig.getAttribute("viewBox"));
  } else run(60);
  const flows = byId["ov-water"].children.length + byId["ov-air"].children.length + byId["ov-heat"].children.length + byId["ov-mass"].children.length;
  console.log("overlay elements:", flows, "| tags:", byId.tags.children.length, "| tags on:", byId.tags.children.filter((t) => t.cls.has("on")).length);
} catch (e) { ok = false; console.error("FAIL:", e.stack || e); }
console.log(ok ? "SMOKE OK (" + mode + ")" : "SMOKE FAILED");
