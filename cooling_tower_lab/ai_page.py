"""Streamlit page for the AI module: inspection, forecasting, predictive maintenance and the Three.js twin.

Kept out of app.py on purpose: app.py only registers the page and calls render(). Everything AI lives in ai_lab/.
PyTorch is optional for the rest of the site; without it this page explains how to install it.
"""
from __future__ import annotations

import json
import pathlib
import urllib.error
import urllib.request

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components

import plots
import ui
from ai_lab import config as C

S_ = st.session_state
TWIN = pathlib.Path(__file__).parent / "ai_lab" / "twin.html"
FAULTS = {
    "Healthy tower": dict(fan=1.0, fill=1.0, drift=1.0, basin=1.0),
    "Worn fan": dict(fan=0.45, fill=0.95, drift=0.95, basin=0.95),
    "Fouled fill": dict(fan=0.95, fill=0.4, drift=0.95, basin=0.9),
    "Damaged drift eliminator": dict(fan=0.95, fill=0.9, drift=0.35, basin=0.95),
    "Scaled basin and strainer": dict(fan=0.95, fill=0.85, drift=0.95, basin=0.4),
    "Several faults": dict(fan=0.6, fill=0.55, drift=0.7, basin=0.6),
}
RATES = {"No further wear": 0.0, "Slow wear (0.5 %/day)": 0.005, "Fast wear (2 %/day)": 0.02}
DEFAULTS = dict(ai_fault="Fouled fill", ai_rate="Slow wear (0.5 %/day)", ai_model="hybrid_gru", ai_src="In-process",
                ai_url="http://127.0.0.1:8000", ai_dTdb=0.0, ai_dRH=0.0, ai_dThot=0.0, ai_fan=0, ai_seed=1,
                **{f"ai_h_{c}": FAULTS["Fouled fill"][c] for c in C.COMPONENTS})
SRC_LOCAL, SRC_API = "In-process", "FastAPI service"
TERM_TEXT = {
    "energy": "Energy conservation: Q = L cp (T_hot - T_out)  [MW]",
    "approach": "Approach = T_out - T_wb  [K]",
    "effectiveness": "Effectiveness = range / (T_hot - T_wb)  [x10]",
    "second_law": "T_wb <= T_out <= T_hot  [K]",
    "air_capacity": "Heat and mass transfer limit: Q <= G (h_sat(T_hot) - h_air,in)  [MW]",
    "psychrometric": "Wet-bulb equation of the inputs  [g/kg]",
    "fan_law": "Fan law P ~ s^3 plus pump power bounds energy  [10 kW]",
    "degradation": "Forecast degradation matches the health head  [x10]",
}


def _init():
    for k, v in DEFAULTS.items():
        S_[k] = S_.get(k, v)


def _apply_fault():
    for c, v in FAULTS.get(S_["ai_fault"], {}).items():
        S_[f"ai_h_{c}"] = v


_cache_res = getattr(st, "cache_resource", st.cache_data)


@_cache_res(show_spinner=False)
def _service():
    from ai_lab.inference import TowerAI
    return TowerAI()


def torch_ready():
    try:
        import torch  # noqa: F401
    except Exception:
        return False, "PyTorch is not installed."
    if not any(C.CKPT_DIR.glob("*.pt")):
        return False, "No trained model in ai_lab/checkpoints."
    return True, ""


@st.cache_data(show_spinner=False)
def _local(kw_json: str, model: str):
    from ai_lab.inference import json_safe, png_data_url
    kw = json.loads(kw_json)
    s = _service()
    obs, pred, state = s.run(model=model, **kw)
    out = json_safe(pred)
    out.update(image_png=png_data_url(obs["image"]), truth=obs["truth"].tolist(),
               health_true=obs["health_true"].tolist(), tower_state=state,
               hist=obs["hist"].tolist(), image_raw=obs["image"].tolist())
    return out


def _post(url, path, body, timeout=20):
    req = urllib.request.Request(url.rstrip("/") + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def _remote(url, kw, model):
    body = dict(kw, model=model)
    body["health"], body["rates"] = kw["health"], kw["rates"]
    return _post(url, "/simulate", body)


# ----------------------------------------------------------------------------- figures
def _band(fig, x, lo, hi, color, name):
    fig.add_trace(go.Scatter(x=x, y=hi, mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=x, y=lo, mode="lines", line=dict(width=0), fill="tonexty", fillcolor=color,
                             name=name, hoverinfo="skip"))


def forecast_fig(res, key, hist_series=None):
    f = res["forecast"][key]
    x = res["hours"]
    k = C.TARGETS.index(key)
    truth = [r[k] for r in res["truth"]] if res.get("truth") else None
    scale = 100.0 if key in ("effectiveness", "degradation") else 1.0
    sc = lambda v: [scale * a for a in v]  # noqa: E731
    fig = go.Figure()
    if hist_series is not None:
        fig.add_trace(go.Scatter(x=list(range(-len(hist_series) + 1, 1)), y=sc(hist_series), mode="lines",
                                 name="measured (history)", line=dict(color="#94A3B8", width=1.5)))
    _band(fig, x, sc(f["lo"]), sc(f["hi"]), "rgba(43,108,176,.18)", "95 % interval")
    fig.add_trace(go.Scatter(x=x, y=sc(f["mean"]), mode="lines+markers", name="AI forecast",
                             line=dict(color="#2B6CB0", width=2.5), marker=dict(size=5)))
    if truth:
        fig.add_trace(go.Scatter(x=x, y=sc(truth), mode="lines", name="synthetic plant (hidden from model)",
                                 line=dict(color="#E5484D", width=1.5, dash="dot")))
    label = C.TARGET_LABELS[key].replace("[-]", "[%]")
    fig.add_vline(x=0.5, line=dict(color="#CBD5E1", dash="dash"))
    return plots._base(fig, label, "hours from now", "", height=280)


def health_fig(res):
    comps = res["components"]
    names = [comps[c]["label"] for c in C.COMPONENTS]
    vals = [100 * comps[c]["health"] for c in C.COMPONENTS]
    cols = ["#E5484D" if comps[c]["status"] == "critical" else "#F59E0B" if comps[c]["status"] == "watch"
            else "#14B8A6" for c in C.COMPONENTS]
    fig = go.Figure(go.Bar(x=vals, y=names, orientation="h", marker=dict(color=cols), name="AI health",
                           text=[f"{v:.0f} %" for v in vals], textposition="outside"))
    if res.get("health_true"):
        fig.add_trace(go.Scatter(x=[100 * v for v in res["health_true"]], y=names, mode="markers",
                                 name="true (synthetic)", marker=dict(symbol="line-ns-open", size=22, color="#0B1F3A")))
    fig.add_vline(x=100 * C.ANOMALY_HEALTH, line=dict(color="#F59E0B", dash="dash"))
    fig.add_vline(x=100 * C.RUL_THRESHOLD, line=dict(color="#E5484D", dash="dash"))
    fig.update_layout(xaxis=dict(range=[0, 110]))
    return plots._base(fig, "Component health (dashed: watch 75 %, maintenance 50 %)", "health [%]", "", height=300)


def curves_fig(metrics):
    fig = go.Figure()
    for name, m in metrics.items():
        h = m["history"]
        fig.add_trace(go.Scatter(x=[e["epoch"] for e in h], y=[e["val"]["mse"] for e in h], mode="lines",
                                 name=m["label"]))
    fig.update_layout(yaxis_type="log")
    return plots._base(fig, "Validation forecast error during training (normalised MSE)", "epoch", "", height=300)


def _img(src, caption, w=220):
    return (f'<figure style="margin:0;text-align:center"><img src="{src}" width="{w}" '
            f'style="image-rendering:pixelated;border-radius:10px;border:1px solid #E2E8F0"/>'
            f'<figcaption style="font-size:12px;color:#64748B;margin-top:4px">{caption}</figcaption></figure>')


def _attention_overlay(res):
    from ai_lab.inference import png_data_url
    if "image_raw" not in res:
        return None
    img = np.asarray(res["image_raw"], np.float32)
    a = np.kron(np.asarray(res["attention"], np.float32), np.ones((C.IMG // C.GRID, C.IMG // C.GRID)))
    heat = np.stack([a, 0.3 * a, 1 - a], -1) * 255
    return png_data_url((0.55 * img + 0.45 * heat).clip(0, 255).astype(np.uint8))


# ----------------------------------------------------------------------------- page
def render(u, P, plot):
    """u: engine.Inputs of the sidebar design point, P: engine.Params, plot: the app's plotly renderer."""
    _init()
    ok, why = torch_ready()
    st.markdown(ui.note("All AI models on this page are trained on <b>synthetic data</b>: 48 h sensor histories "
                        "generated with this site's Merkel engine plus simulated component wear, and procedurally "
                        "drawn inspection images. No real plant images or sensor logs were used, so treat the "
                        "numbers as a demonstration of the method, not as validated plant predictions.", "warn"),
                unsafe_allow_html=True)
    if not ok:
        st.markdown(ui.note(f"{why} Install the AI extras and train once:<br><code>pip install -r requirements-ai.txt</code>"
                            "<br><code>python -m ai_lab.train --temporal gru</code>", "bad"), unsafe_allow_html=True)
        return
    from ai_lab.inference import MODEL_LABELS, fan_speed_from

    with st.expander("Scenario and model", expanded=True):
        c1, c2, c3 = st.columns(3)
        with c1:
            st.selectbox("Equipment condition", list(FAULTS), key="ai_fault", on_change=_apply_fault)
            for c in C.COMPONENTS:
                st.slider(f"{C.COMPONENT_LABELS[c]} health", 0.15, 1.0, step=0.05, key=f"ai_h_{c}")
        with c2:
            st.selectbox("Wear trend (degraded parts)", list(RATES), key="ai_rate")
            st.markdown('<div class="navlabel">Next 12 hours (future scenario)</div>', unsafe_allow_html=True)
            st.slider("Dry-bulb change [K]", -6.0, 8.0, step=0.5, key="ai_dTdb")
            st.slider("Relative humidity change [%-points]", -20.0, 25.0, step=1.0, key="ai_dRH")
            st.slider("Hot-water change [K]", -3.0, 4.0, step=0.5, key="ai_dThot")
            st.slider("Fan speed over the horizon [%] (0 = keep current)", 0, 100, step=5, key="ai_fan")
        with c3:
            models = sorted(p.stem for p in C.CKPT_DIR.glob("*.pt"))
            if S_["ai_model"] not in models:
                S_["ai_model"] = models[0]
            st.selectbox("Model", models, key="ai_model", format_func=lambda m: MODEL_LABELS.get(m, m))
            st.radio("Prediction source", [SRC_LOCAL, SRC_API], key="ai_src")
            if S_["ai_src"] == SRC_API:
                st.text_input("FastAPI URL", key="ai_url")
                st.caption("Start it with  uvicorn ai_lab.api:app --port 8000  from the cooling_tower_lab folder.")
            st.slider("Random seed of the synthetic plant", 1, 50, key="ai_seed")
            st.caption("Operating point (dry bulb, RH, hot water, flow, L/G) comes from the sidebar.")

    rate = RATES[S_["ai_rate"]]
    health = {c: float(S_[f"ai_h_{c}"]) for c in C.COMPONENTS}
    future = dict(dTdb=float(S_["ai_dTdb"]), dRH=float(S_["ai_dRH"]) / 100.0, dThot=float(S_["ai_dThot"]))
    if S_["ai_fan"] > 0:
        future["fan_speed"] = max(0.3, S_["ai_fan"] / 100.0)
    Thot = u.Thot if u.mode == "fixed_T" else u.Tdb + 10.0
    kw = dict(Tdb=float(u.Tdb), RH=float(u.RH(P)), Thot=float(Thot), L=float(u.L), fan_speed=fan_speed_from(u.L, u.LG),
              health=health, rates={c: (rate if health[c] < 1.0 else 0.0) for c in C.COMPONENTS}, future=future,
              seed=int(S_["ai_seed"]))
    api_url = ""
    try:
        if S_["ai_src"] == SRC_API:
            res = _remote(S_["ai_url"], kw, S_["ai_model"])
            api_url = S_["ai_url"]
        else:
            with st.spinner("Running the hybrid model ..."):
                res = _local(json.dumps(kw, sort_keys=True), S_["ai_model"])
    except (urllib.error.URLError, OSError, ValueError) as e:
        st.markdown(ui.note(f"Could not reach the FastAPI service at {S_['ai_url']} ({e}). Using the in-process model.",
                            "warn"), unsafe_allow_html=True)
        res = _local(json.dumps(kw, sort_keys=True), S_["ai_model"])

    f = res["forecast"]
    an = res["anomaly"]
    lo_hi = lambda k, s=1.0, d=1: f"{s * f[k]['lo'][0]:.{d}f} to {s * f[k]['hi'][0]:.{d}f}"  # noqa: E731
    st.markdown(ui.kgrid([
        ui.kpi("Cold water, next hour", f"{f['Tout']['mean'][0]:.1f}", f"C  ({lo_hi('Tout')})", "good"),
        ui.kpi("Effectiveness", f"{100 * f['effectiveness']['mean'][0]:.0f}", f"%  ({lo_hi('effectiveness', 100, 0)})"),
        ui.kpi("Approach", f"{f['approach']['mean'][0]:.1f}", f"K  ({lo_hi('approach')})"),
        ui.kpi("Heat rejection", f"{f['Q_reject']['mean'][0]:.1f}", f"MW  ({lo_hi('Q_reject')})"),
        ui.kpi("Energy use", f"{f['energy']['mean'][0]:.0f}", f"kW  ({lo_hi('energy', 1, 0)})"),
        ui.kpi("Degradation", f"{100 * f['degradation']['mean'][0]:.0f}", "%",
               "warn" if f["degradation"]["mean"][0] > 0.2 else ""),
        ui.kpi("Anomaly", an["level"], f"  score {an['score']:.2f}",
               "warn" if an["level"] != "normal" else "good"),
        ui.kpi("Model", res["model"].replace("hybrid_", ""), ""),
    ]), unsafe_allow_html=True)

    t_twin, t_fc, t_vis, t_pm, t_phys, t_eval, t_arch = st.tabs(
        ["3D digital twin", "Forecast", "Visual inspection", "Predictive maintenance", "Physics check",
         "Model evaluation", "Architecture"])

    with t_twin:
        html = TWIN.read_text(encoding="utf-8")
        html = html.replace('/*AI_STATE*/null/*AI_STATE_END*/', json.dumps(res["tower_state"]))
        html = html.replace('/*AI_API*/""/*AI_API_END*/', json.dumps(api_url))
        components.html(html, height=640)
        st.caption("Drag to rotate, scroll to zoom, click the fan, fill, drift eliminator or basin to inspect it. "
                   "Colours of water and air follow the forecast temperatures; components turn amber or red when the "
                   "AI rates them watch or critical. Use the time bar to step through the 12 h forecast.")
        if S_["ai_src"] == SRC_API and api_url:
            a, b, c = st.columns(3)
            if a.button("Start live stream", key="ai_live_start", use_container_width=True):
                _post(api_url, "/live/start", dict(kw, model=S_["ai_model"]))
            if b.button("Advance plant 1 hour", key="ai_live_step", use_container_width=True):
                _post(api_url, "/live/step", {})
            if c.button("Stop live stream", key="ai_live_stop", use_container_width=True):
                _post(api_url, "/live/stop", {})
            st.caption("The 3D view polls GET /tower-state every 2 s, so it follows the service in real time.")

    with t_fc:
        hist = np.asarray(res["hist"]) if "hist" in res else None
        cols = st.columns(2)
        for n, key in enumerate(C.TARGETS):
            hs = None
            if hist is not None and key == "Tout":
                hs = hist[-24:, C.SENSORS.index("Tout")].tolist()
            if hist is not None and key == "energy":
                hs = (hist[-24:, C.SENSORS.index("P_fan")] + hist[-24:, C.SENSORS.index("P_pump")]).tolist()
            with cols[n % 2]:
                plot(forecast_fig(res, key, hs), key=f"ai_fc_{key}")
        st.caption("Bands are 95 % intervals: the network predicts a mean and a variance for each hour, and the "
                   "variance is rescaled on the validation split (split conformal) so 95 % of errors fall inside.")

    with t_vis:
        a, b, c = st.columns(3)
        with a:
            st.markdown(_img(res["image_png"], "Inspection frame (synthetic)"), unsafe_allow_html=True)
        with b:
            st.markdown(_img(res["segmentation_png"], "CNN segmentation: fan, fill, eliminator, basin, defects (red)"),
                        unsafe_allow_html=True)
        with c:
            ov = _attention_overlay(res)
            if ov:
                st.markdown(_img(ov, "Cross-attention: image patches the sensor tokens looked at"),
                            unsafe_allow_html=True)
        if res["defects"]:
            df = pd.DataFrame(res["defects"])
            df["component"] = df["component"].map(C.COMPONENT_LABELS)
            st.markdown("#### Defects found by the YOLO-style grid head")
            st.dataframe(df.rename(columns={"row": "grid row", "col": "grid column"}).round(2),
                         use_container_width=True, hide_index=True)
        else:
            st.markdown(ui.note("No defect cells above 50 % confidence."), unsafe_allow_html=True)

    with t_pm:
        plot(health_fig(res), key="ai_health")
        comps = res["components"]
        rows = [dict(Component=comps[c]["label"], Health=f"{100 * comps[c]['health']:.0f} %",
                     Status=comps[c]["status"], **{"Wear rate": f"{100 * comps[c]['rate_per_day']:.2f} %/day",
                                                   "Remaining useful life": ("> 1 year" if comps[c]["rul_days"] >= 365
                                                                             else f"{comps[c]['rul_days']:.0f} days"),
                                                   "Recommended action": comps[c]["action"] or "-"})
                for c in C.COMPONENTS]
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        st.markdown(ui.note(f"Anomaly score {an['score']:.2f} ({an['level']}). It is the larger of the AI health loss "
                            f"and the gap between measured cold water and a healthy tower from the engine "
                            f"({an['baseline_residual_K']:+.2f} K, scaled by 8 K). Remaining life is health above "
                            f"{100 * C.RUL_THRESHOLD:.0f} % divided by the predicted wear rate."),
                    unsafe_allow_html=True)

    with t_phys:
        truth_ok = "physics_residual_rms_ground_truth"
        met = _service().metrics()
        rows = []
        for k, v in res["physics"].items():
            r = dict(Constraint=TERM_TEXT.get(k, k), **{"This forecast (mean abs residual)": round(v, 4)})
            for name in ("hybrid_gru", "hybrid_gru_nophys"):
                if name in met:
                    r[f"Test set RMS, {name.replace('hybrid_', '')}"] = round(met[name]["metrics"]["physics_residual_rms"][k], 4)
            rows.append(r)
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
        st.caption("These are the terms of the physics-informed training loss, evaluated on the predictions. Ground "
                   f"truth from the engine gives zero for every term (see '{truth_ok}' in the metrics JSON). The "
                   "no-physics column is the ablation trained without these terms. Psychrometric is a check on the "
                   "inputs only (weight 0 in training).")

    with t_eval:
        met = _service().metrics()
        rows = []
        for name, m in met.items():
            for k, t in m["metrics"]["targets"].items():
                rows.append({"Model": m["label"], "Target": C.TARGET_LABELS[k], "MAE": t["MAE"], "RMSE": t["RMSE"],
                             "R2": t["R2"], "MAE +1 h": t["MAE_h1"], "MAE +12 h": t["MAE_h12"],
                             "95 % coverage": t["CI95_coverage"]})
        st.markdown("#### Forecast accuracy on the held-out test split")
        st.dataframe(pd.DataFrame(rows).round(3), use_container_width=True, hide_index=True)
        rows = []
        for name, m in met.items():
            mm = m["metrics"]
            rows.append({"Model": m["label"], "Segmentation mIoU": mm["segmentation"]["mIoU"],
                         "Defect IoU": mm["segmentation"]["IoU"]["defect"], "Grid F1": mm["grid_detection"]["F1"],
                         "Health MAE": float(np.mean(list(mm["health"].values()))),
                         "RUL MAE [days]": mm["RUL_MAE_days"], "Anomaly AUROC": mm["anomaly"]["AUROC_combined"],
                         "Test episodes": mm["n_test"]})
        st.markdown("#### Inspection, maintenance and anomaly detection")
        st.dataframe(pd.DataFrame(rows).round(3), use_container_width=True, hide_index=True)
        plot(curves_fig(met), key="ai_curves")

    with t_arch:
        st.markdown(ARCH_MD)


ARCH_MD = """
**Data (synthetic).** `ai_lab/synth.py` builds 3,000 episodes of 60 hours. Each hour is solved with the Merkel tower
in `engine.py`; a worn fan loses airflow and draws more power per unit air, fouled fill and basin scale lower the
Merkel number, a scaled basin also restricts water flow and adds pump head, and a damaged drift eliminator adds drift
loss. Sensor noise is added to 12 channels. An inspection frame with a pixel mask is drawn for the current hour.

**Vision.** A U-Net style CNN segments fan, fill, drift eliminator, basin and defects. A YOLO-style grid head on the
8x8 bottleneck predicts per cell whether a defect is there, which component it sits on and how severe it is. A hybrid
Vision Transformer takes the same 64 CNN patches plus a class token.

**Time series.** 48 hours of sensors go through a 2-layer GRU or a 3-layer Temporal Transformer.

**Fusion.** Two layers of bidirectional cross attention (sensor tokens to image tokens and back). A transformer decoder
is queried with the assumed next 12 hours (weather, hot water, flow, fan speed) and returns a mean and a variance per
hour for cold-water temperature, effectiveness, approach, heat rejection, energy and degradation. Health and wear-rate
heads read the pooled tokens.

**Physics-informed loss.** Energy balance, approach and effectiveness definitions, the wet-bulb limit, the air-side
heat and mass transfer limit from psychrometric enthalpies, fan and pump power bounds, and agreement between the
degradation forecast and the health head (`ai_lab/physics.py`). The weight ramps in over the first 30 % of training.

**Serving.** `uvicorn ai_lab.api:app --port 8000` serves `/predict`, `/simulate`, `/inspect`, `/tower-state`,
a WebSocket and a live stream. Pick "FastAPI service" above and the 3D twin polls the service every 2 seconds.

**Retrain.**
`python -m ai_lab.synth --n 3000` (data), `python -m ai_lab.train --temporal gru` (also `transformer`, or `--phys 0`
for the ablation), `python -m ai_lab.evaluate --ckpt ai_lab/checkpoints/hybrid_gru.pt`.
"""
