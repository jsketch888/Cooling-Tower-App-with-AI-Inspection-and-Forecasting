// Build assets/tower3d.html: bundles main.js with Three.js (esbuild) and inlines the CSS and default data.
// Usage:  cd tower3d && npm install && npm run build
import { build } from "esbuild";
import fs from "node:fs";
import path from "node:path";

const root = path.resolve(process.argv[2] || path.join(path.dirname(new URL(import.meta.url).pathname), ".."));
const src = path.join(root, "tower3d");
const out = await build({ entryPoints: [path.join(src, "main.js")], bundle: true, minify: true, format: "iife", write: false,
                          target: "es2020", legalComments: "eof" });
const js = out.outputFiles[0].text.replace(/<\/script/gi, "<\\/script");
const data = fs.readFileSync(path.join(src, "default_data.json"), "utf8").trim();
let html = fs.readFileSync(path.join(src, "template.html"), "utf8");
html = html.replace("/*CSS*/", () => fs.readFileSync(path.join(src, "page.css"), "utf8"))
           .replace("/*T3D_START*/null/*T3D_END*/", () => `/*T3D_START*/${data}/*T3D_END*/`)
           .replace("/*JS*/", () => js);
fs.writeFileSync(path.join(root, "assets", "tower3d.html"), html);
console.log("wrote assets/tower3d.html", (html.length / 1024).toFixed(0), "KB");
