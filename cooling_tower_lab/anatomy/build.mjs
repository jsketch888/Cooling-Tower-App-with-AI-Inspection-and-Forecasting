import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { assemblies, halo, P, GAP, ASM, WIDTH, HEIGHT, k } from "./geometry.mjs";

const isoCss = readFileSync("/mnt/skills/plugins/anatomy/kit/iso.css", "utf8");
const pageCss = readFileSync(new URL("./page.css", import.meta.url), "utf8");
const pageJs = readFileSync(new URL("./page.js", import.meta.url), "utf8");
const data = readFileSync(new URL("./default_data.json", import.meta.url), "utf8").trim();

// per-assembly 2-D bounding boxes at explode = 0 (generous extents include pipes, valves and the shaft)
const EXT = [[-102, 132, -102, 142, 0, 48], [-94, 94, -94, 94, 26, 48], [-96, 96, -96, 96, 46, 98], [-96, 96, -96, 96, 96, 148],
  [-96, 128, -96, 96, 146, 194], [-96, 96, -96, 96, 170, 192], [-96, 96, -96, 96, 190, 218], [-62, 62, -62, 62, 216, 252],
  [-26, 48, -26, 26, 250, 306], [-54, 54, -54, 54, 280, 304]];
const BBOX = EXT.map(([x0, x1, y0, y1, z0, z1]) => {
  const pts = [];
  for (const x of [x0, x1]) for (const y of [y0, y1]) for (const z of [z0, z1]) pts.push(k.iso([x, y, z], P));
  return [Math.min(...pts.map((p) => p[0])), Math.min(...pts.map((p) => p[1])), Math.max(...pts.map((p) => p[0])), Math.max(...pts.map((p) => p[1]))];
});

const asm = assemblies();
const svg = `<svg id="fig" class="iso-svg" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${WIDTH} ${HEIGHT}" role="img" aria-label="Exploded induced-draft counterflow cooling tower">` +
  `<g id="halo">${halo}</g>` + asm.map((s, i) => `<g class="asm" data-asm="${i}">${s}</g>`).join("") +
  `<g id="ov-water" class="ov" data-off></g><g id="ov-heat" class="ov" data-off></g><g id="ov-air" class="ov" data-off></g><g id="ov-mass" class="ov" data-off></g></svg>`;

const dot = (c) => `<i style="background:${c}"></i>`;
function page(mode) {
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Cooling tower anatomy</title>
<style>${isoCss}</style><style>${pageCss}</style></head>
<body class="iso" data-theme="light">
<div class="app" data-mode="${mode}">
 <div class="stage-card">
  <div class="toolbar">
   <div class="seg" role="group" aria-label="Views">
    <button class="btn" data-view="structure" aria-pressed="false">Structural</button>
    <button class="btn" data-view="water" aria-pressed="false">${dot("#E5484D")}Water flow</button>
    <button class="btn" data-view="air" aria-pressed="false">${dot("#2FB5C9")}Air flow</button>
    <button class="btn" data-view="heat" aria-pressed="false">${dot("#F97316")}Heat transfer</button>
    <button class="btn" data-view="mass" aria-pressed="false">${dot("#14B8A6")}Mass transfer</button>
   </div>
   <div class="seg"><button class="btn" id="btn-assemble">Assemble</button><button class="btn" id="btn-explode">Explode</button><button class="btn" id="btn-reset">Reset</button></div>
   <label class="slider">Explode <input id="explode" type="range" min="0" max="100" value="62" aria-label="Explode amount"></label>
  </div>
  <div class="stage" id="stage">${svg}<div class="tags" id="tags"></div><div class="tip" id="tip"></div><div class="hintbar">Hover to identify, click for details, Esc to clear</div></div>
 </div>
 <aside class="panel">
  <div class="panel-head"><div class="eyebrow">Interactive anatomy</div><h2 id="pname"></h2><p id="pintro"></p></div>
  <div class="panel-body" id="pbody"></div>
  <div class="legend"><span>${"<i style='background:#E5484D'></i>"}Hot water</span><span><i style="background:#2B6CB0"></i>Cooled water</span><span><i style="background:#2FB5C9"></i>Cool air</span><span><i style="background:#F59E0B"></i>Warm humid air</span><span><i style="background:#14B8A6"></i>Vapor</span></div>
 </aside>
</div>
<script>window.TOWER_DATA=/*DATA_START*/${data}/*DATA_END*/;window.TOWER_PROJ=${JSON.stringify(P)};window.TOWER_GAP=${GAP};window.TOWER_BBOX=${JSON.stringify(BBOX)};window.TOWER_MODE="${mode}";</script>
<script>${pageJs}</script>
</body></html>`;
}
mkdirSync(new URL("../assets/", import.meta.url), { recursive: true });
writeFileSync(new URL("../assets/anatomy.html", import.meta.url), page("full"));
writeFileSync(new URL("../assets/hero.html", import.meta.url), page("hero"));
console.log("anatomy.html", (page("full").length / 1024).toFixed(0), "KB;", "hero.html", (page("hero").length / 1024).toFixed(0), "KB");
