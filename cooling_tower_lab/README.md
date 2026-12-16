# Cooling Tower Lab (Python / Streamlit)

An engineering simulation platform for a wet counterflow cooling tower (steady-flow fill) with a transient cold-water basin.
A Python thermodynamic engine drives a dashboard with six modules and two interactive browser visualisations.

## Run
    python -m venv .venv
    .venv\Scripts\activate          (macOS/Linux: source .venv/bin/activate)
    pip install -r requirements.txt
    streamlit run app.py

Needs Streamlit 1.40 or newer (module cards use keyed containers; older versions fall back to a visible Open button).

## Modules
1. **Cooling Tower Design** - operating point, design KPIs, interactive Three.js tower (rotate, zoom, click the fan, drift eliminator, water distribution, fill, air inlet or basin for its temperatures; animated airflow and water flow), estimated size, STL download.
2. **Performance Simulation** - profiles inside the fill, L/G trade-off, two-case comparison.
3. **Tower Anatomy** - interactive exploded view: hover/click components, water/air/heat/mass views, explode slider.
4. **Mission Scenarios** - three classic challenges; *Performance optimization* (balance effectiveness, energy, water and cost; cut fan energy while holding the cold water; Expert Engineer design for a day of changing weather); *Failure modes* (read the instruments, diagnose one of ten faults such as a fan trip, blocked fill, low flow, pump malfunction or scaling, and choose the repair).
5. **Transient Analysis** - startup from ambient (fan spin-up, process warm-up), play/pause/scrub, initial/current/final states.
6. **Validation Tools** - conservation and trend checks, an external cross-check, modeling assumptions.

## Files
- `engine.py` thermodynamics (psychrometrics, Merkel tower, basin ODE, steady solver, balances, startup ramps); no UI code
- `viz_data.py` numbers handed to the browser visualisations
- `tower_cad.py` 3D geometry (also exported as STL) / `plots.py` Plotly figures and theme / `ui.py` design system / `missions.py` / `ops_missions.py` optimization and failure-mode models / `mission_tabs.py` their subtabs / `validation.py`
- `app.py` the Streamlit application
- `assets/` ready-to-use pages: `anatomy.html`, `hero.html`, `transient.html`, `tower3d.html`
- `tower3d/` source of the interactive 3D tower (`main.js`, `page.css`, `template.html`); rebuild with `cd tower3d && npm install && npm run build` (bundles Three.js into `assets/tower3d.html`)
- `anatomy/` source of the anatomy figure (`geometry.mjs`, `page.js`, `page.css`, `build.mjs`); rebuilding needs the anatomy kit and Node, the built pages in `assets/` are what the app uses
- `tests/` `python tests/run_tests.py` (engine checks) and `python tests/run_smoke.py` (runs app.py against stand-in modules)

## Inputs
Sidebar sliders: ambient air temperature, relative humidity (wet bulb follows), inlet water temperature (or process heat load), water flow rate,
airflow rate at rated fan speed, fan speed (rpm), cycles of concentration and fill capability. Actual airflow = rated airflow x speed / rated speed.

## Assumed values (flagged in the app)
Fan-law reference 120 kW at 187.5 kg/s air, rated fan speed 150 rpm, pump 20 m head / 70 %, fill depth 1.5 m, all 3D dimensions, presets, mission limits, the
design-window rule of thumb, and the prices, process limits, fill costs and instrument readings in `ops_missions.py`.

## AI Inspection & Forecasting (Module 7)
A hybrid AI module in `ai_lab/` (page code in `ai_page.py`). **Trained on synthetic data only**: 3,000 episodes of
48 h sensor history + 12 h forecast generated with `engine.py` plus simulated wear of fan, fill, drift eliminator and
basin, and procedurally drawn inspection images. No real plant data is used; treat outputs as a method demonstration.

- Vision: U-Net CNN segmentation (fan, fill, eliminator, basin, defect), YOLO-style 8x8 grid defect head, hybrid ViT
- Time series: GRU or Temporal Transformer over 12 sensor channels
- Fusion: bidirectional cross attention + transformer decoder queried with the future scenario; outputs cold-water
  temperature, effectiveness, approach, heat rejection, energy and degradation with conformal 95 % intervals, plus
  component health, wear rate, remaining useful life and an anomaly score
- Physics-informed loss (`ai_lab/physics.py`): energy balance, approach/effectiveness definitions, wet-bulb limit,
  psychrometric air-side heat and mass transfer limit, fan/pump power bounds, degradation consistency
- Three.js digital twin (`ai_lab/twin.html`, Three.js from cdn.jsdelivr.net) coloured by the predictions

Setup and commands (from this folder):

    pip install -r requirements-ai.txt
    python -m ai_lab.synth --n 3000                 # synthetic dataset (about 30 s), cached in ai_lab/data/
    python -m ai_lab.train --temporal gru           # also: --temporal transformer, --phys 0 (ablation)
    python -m ai_lab.evaluate --ckpt ai_lab/checkpoints/hybrid_gru.pt
    uvicorn ai_lab.api:app --port 8000              # FastAPI: /docs, /predict, /simulate, /inspect, /tower-state, /ws/tower-state, /live/*
    python tests/run_ai_tests.py

Trained checkpoints are included in `ai_lab/checkpoints/` (with metrics JSON), so the page works after the pip install.
On the page choose "FastAPI service" to have the 3D twin follow the running service (it polls `/tower-state`).
The twin also posts every state to its parent window as `{type: "ct-ai-state", state}`.

## Deploying to Streamlit Community Cloud (GitHub)

- Push everything except `ai_lab/data/` (see `.gitignore`). `ai_lab/data/synthetic.npz` is only the training
  cache; the website uses the trained models in `ai_lab/checkpoints/*.pt` (about 6 MB each, under GitHub's limit).
- `requirements.txt` already installs CPU-only PyTorch, so the AI Inspection page works on the cloud app.
  After changing `requirements.txt`, reboot the app from its menu (Manage app > Reboot) so it reinstalls.
- Main file path: `app.py`.

