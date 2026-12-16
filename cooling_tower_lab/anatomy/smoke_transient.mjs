import vm from "node:vm";
import { readFileSync } from "node:fs";
const html = readFileSync(new URL("../assets/transient.html", import.meta.url), "utf8");
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map((m) => m[1]);
const calls = {};
const mkCtx = () => new Proxy({}, { get: (_, k) => (k === "createLinearGradient" || k === "createRadialGradient") ? () => ({ addColorStop() {} }) : k === "measureText" ? () => ({ width: 60 }) : (...a) => { calls[k] = (calls[k] || 0) + 1; }, set: () => true });
class El {
  constructor(tag) { this.tag = tag; this.attrs = {}; this._kids = []; this.style = {}; this.handlers = {}; this.textContent = ""; this.value = "0"; this.clientWidth = 640; this.clientHeight = 400; this.className = ""; this._html = ""; this.ctx = mkCtx(); }
  setAttribute(k, v) { this.attrs[k] = String(v); } appendChild(c) { this._kids.push(c); return c; } addEventListener(t, f) { (this.handlers[t] = this.handlers[t] || []).push(f); }
  getContext() { return this.ctx; } set innerHTML(v) { this._html = v; } get innerHTML() { return this._html; }
  get children() { if (this.tag === "tr") { this._c = this._c || [0, 1, 2, 3].map(() => new El("td")); return this._c; } return this._kids; }
  querySelector() { this._q = this._q || new El("q"); return this._q; } querySelectorAll() { return this._kids; }
}
const byId = {}; for (const id of ["cv", "hm", "tiles", "cmp", "play", "reset", "pos", "clock", "speeds"]) byId[id] = new El(id === "cmp" ? "tbody" : "div");
const raf = [];
const doc = { getElementById: (i) => byId[i], createElement: (t) => new El(t), body: new El("body") };
const win = { matchMedia: () => ({ matches: false }), addEventListener() {}, devicePixelRatio: 1 };
const ctx = { window: win, document: doc, performance: { now: () => 0 }, requestAnimationFrame: (f) => raf.push(f), Math, JSON, Number, Object, Array, String, parseInt, console, ResizeObserver: class { observe() {} } };
win.ResizeObserver = ctx.ResizeObserver; ctx.window = Object.assign(win, { TRANS: undefined });
vm.createContext(ctx);
let ok = true;
try {
  vm.runInContext(scripts[0], ctx); ctx.window.TRANS = ctx.window.TRANS;
  vm.runInContext(scripts[1], ctx);
  const run = (n, t0 = 0) => { for (let i = 0; i < n && raf.length; i++) raf.shift()(t0 + i * 33); };
  run(3);
  byId.play.handlers.click.forEach((f) => f());           // play
  run(120, 100);
  byId.pos.value = "500"; byId.pos.handlers.input.forEach((f) => f()); run(3, 5000);
  byId.reset.handlers.click.forEach((f) => f()); run(3, 6000);
  byId.pos.value = "1000"; byId.pos.handlers.input.forEach((f) => f()); run(3, 7000);
  console.log("clock:", byId.clock.textContent, "| draw calls:", Object.keys(calls).length, "kinds, e.g. arc", calls.arc, "fillRect", calls.fillRect);
} catch (e) { ok = false; console.error("FAIL:", e.stack || e); }
console.log(ok ? "TRANSIENT SMOKE OK" : "TRANSIENT SMOKE FAILED");
