"""Cooling Tower Lab - engineering simulation platform (Streamlit).  Run:  streamlit run app.py

Python engine (engine.py) + browser visualisations (assets/*.html) behind one dashboard.
Modules: Cooling Tower Design, Performance Simulation, Tower Anatomy, Mission Scenarios,
Transient Analysis, Validation Tools.
"""
from __future__ import annotations

import dataclasses
import pathlib
from dataclasses import replace

import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

import mission_tabs
import missions as ms
import plots
import ui
import validation as val
import viz_data
from engine import (Inputs, Params, balances, design_window, fan_airflow, rh_from_wetbulb, run_loop, steady_state, sweep_LG,
                    tower_profile, trapz, wet_bulb)
from tower_cad import build_tower, to_stl_ascii, tower_dims

st.set_page_config(page_title="Cooling Tower Lab", page_icon="💧", layout="wide", initial_sidebar_state="expanded")
ui.inject()
P = Params()
ASSETS = pathlib.Path(__file__).parent / "assets"

PAGES = {
    "design": dict(title="Cooling Tower Design", ic="design", mat=":material/architecture:", eyebrow="Module 1",
                   desc="Set the operating point, read the design performance and inspect the 3D tower geometry."),
    "performance": dict(title="Performance Simulation", ic="performance", mat=":material/monitoring:", eyebrow="Module 2",
                        desc="Follow water and air through the fill, explore the L/G trade-off and compare two cases."),
    "anatomy": dict(title="Tower Anatomy", ic="anatomy", mat=":material/deployed_code:", eyebrow="Module 3",
                    desc="An interactive exploded view: hover, click and follow the water, air, heat and mass paths."),
    "missions": dict(title="Mission Scenarios", ic="missions", mat=":material/flag:", eyebrow="Module 4",
                     desc="Engineering challenges, performance optimization and failure troubleshooting."),
    "transient": dict(title="Transient Analysis", ic="transient", mat=":material/timeline:", eyebrow="Module 5",
                      desc="Watch the tower start up and settle: scrub, play and compare initial, current and final states."),
    "validation": dict(title="Validation Tools", ic="validation", mat=":material/verified:", eyebrow="Module 6",
                       desc="Conservation checks, trend tests, an external cross-check and the modeling assumptions."),
    "ai": dict(title="AI Inspection & Forecasting", ic="ai", mat=":material/neurology:", eyebrow="Module 7",
               desc="Hybrid vision and time-series AI: inspect components, forecast performance, plan maintenance."),
}
ORDER = list(PAGES)
MODE_T, MODE_Q = "Fixed inlet temperature", "Fixed process heat load"
DEFAULTS = dict(page="home", preset="-", db=30.0, rh=50.0, th=40.0, q=12000.0, L=225.0, G=187.5, rpm=P.fan_rpm_rated, coc=4.0, kav=2.1,
                pump=True, mk=True, mode=MODE_T, cut=True, anim=True, water=True, t_dur=60, t_fan=300, t_load=300,
                t_amb=True, t_tb0=30.0)


def _preset(db, wb, th, L, lg, coc, kav):
    """Preset given as dry/wet bulb and L/G, stored as the slider values (RH, airflow at rated fan speed)."""
    return dict(db=db, rh=float(round(100 * rh_from_wetbulb(db, wb, P.P_atm))), th=th, L=L, G=L / lg, rpm=P.fan_rpm_rated,
                coc=coc, kav=kav)


PRESETS = {
    "Summer design": _preset(30.0, 22.0, 40.0, 225.0, 1.2, 4.0, 2.1),
    "Dry climate": _preset(38.0, 20.0, 40.0, 225.0, 1.2, 4.0, 2.1),
    "Humid day": _preset(32.0, 29.0, 40.0, 225.0, 1.2, 4.0, 2.1),
    "Undersized fill": _preset(30.0, 22.0, 40.0, 225.0, 1.2, 4.0, 1.0),
    "Winter": _preset(5.0, 3.0, 40.0, 225.0, 1.2, 4.0, 2.1),
}
S_ = st.session_state
for _k, _v in DEFAULTS.items():             # touching every key keeps values alive when a widget is not on the page
    S_[_k] = S_.get(_k, _v)


def go(page):
    S_["page"] = page


def apply_preset():
    for k, v in PRESETS.get(S_["preset"], {}).items():
        S_[k] = v


def reset_defaults():
    for k, v in DEFAULTS.items():
        if k != "page":
            S_[k] = v


# ----------------------------------------------------------------------------- cached computations
@st.cache_data(show_spinner=False)
def asset(name):
    return (ASSETS / name).read_text(encoding="utf-8")


@st.cache_data(show_spinner=False)
def c_steady(ut):
    return steady_state(Inputs(*ut), P)


@st.cache_data(show_spinner=False)
def c_profile(Thot, L, G, Tdb, RH, kav):
    return tower_profile(Thot, L, G, Tdb, RH, kav, P)


@st.cache_data(show_spinner=False)
def c_sweep(ut):
    return sweep_LG(Inputs(*ut), P)


@st.cache_data(show_spinner=False)
def c_mesh(dims_t, M, Tb, cutaway, show_water):
    mesh = build_tower(dict(dims_t), M, Tb, cutaway=cutaway, show_water=show_water)
    return mesh, to_stl_ascii(mesh)


@st.cache_data(show_spinner=False)
def c_checks():
    return val.checks(P), val.website_table(P)


@st.cache_data(show_spinner=False)
def c_tower_data(ut):
    return viz_data.tower_data(Inputs(*ut), P)


@st.cache_data(show_spinner=False)
def c_tower3d(ut, rpm):
    return viz_data.tower3d_data(Inputs(*ut), P, rpm)


@st.cache_data(show_spinner=False)
def c_wetbulb(db, rh):
    if rh >= 99.95:                            # saturated air: wet bulb = dry bulb (avoids a zero-width root bracket)
        return float(db)
    return min(float(wet_bulb(db, rh / 100.0, P.P_atm)), float(db))


@st.cache_data(show_spinner=False)
def c_trans(ut, tb0, dur, fan_s, load_s):
    return viz_data.transient_data(Inputs(*ut), P, tb0, float(dur), float(fan_s), float(load_s))


@st.cache_data(show_spinner=False)
def c_run(ut, tb0, dur, fan_s, load_s):
    u = replace(Inputs(*ut), fan_ramp_s=float(fan_s), load_ramp_s=float(load_s))
    return run_loop(u, P, [P.M_set, tb0], dur * 60.0, n=241, rtol=1e-5)


def plot(fig, key=None):
    st.plotly_chart(fig, use_container_width=True, config=plots.CONFIG, key=key)


# ----------------------------------------------------------------------------- sidebar (always visible)
def controls():
    st.selectbox("Preset (example values)", ["-"] + list(PRESETS), key="preset", on_change=apply_preset)
    st.markdown('<div class="navlabel">Ambient air</div>', unsafe_allow_html=True)
    st.slider("Ambient air temperature (dry bulb) [C]", 0.0, 45.0, step=0.5, key="db")
    st.slider("Relative humidity [%]", 5.0, 100.0, step=1.0, key="rh")
    st.caption(f"Wet bulb {c_wetbulb(S_['db'], S_['rh']):.1f} C (from the psychrometric equation)")
    st.markdown('<div class="navlabel">Water</div>', unsafe_allow_html=True)
    st.radio("Hot-water source", [MODE_T, MODE_Q], key="mode")
    if S_["mode"] == MODE_T:
        st.slider("Inlet water temperature [C]", 25.0, 60.0, step=0.5, key="th")
    else:
        st.slider("Process heat load [kW]", 1000.0, 30000.0, step=500.0, key="q")
    st.slider("Water flow rate, L [kg/s]", 20.0, 500.0, step=5.0, key="L")
    st.markdown('<div class="navlabel">Air and fan</div>', unsafe_allow_html=True)
    st.slider("Airflow rate at rated fan speed [kg/s dry air]", 50.0, 500.0, step=2.5, key="G")
    st.slider("Fan speed [rpm]", 15.0, 165.0, step=5.0, key="rpm",
              help=f"Rated speed {P.fan_rpm_rated:.0f} rpm (assumed). Airflow scales with speed, fan power with its cube.")
    G_act = fan_airflow(S_["G"], S_["rpm"], P)
    st.caption(f"Actual airflow {G_act:.0f} kg/s, L/G = {S_['L'] / G_act:.2f}")
    st.markdown('<div class="navlabel">Treatment and fill</div>', unsafe_allow_html=True)
    st.slider("Cycles of concentration", 1.5, 8.0, step=0.1, key="coc")
    st.slider("Packing capability, KaV/L", 0.5, 4.0, step=0.05, key="kav")
    st.markdown('<div class="navlabel">Equipment (Transient Analysis)</div>', unsafe_allow_html=True)
    st.checkbox("Circulation pump on", key="pump")
    st.checkbox("Automatic makeup valve", key="mk")
    st.button("Reset all inputs", key="reset_inputs", on_click=reset_defaults, use_container_width=True)


def sidebar():
    page = S_["page"]
    with st.sidebar:
        st.markdown(ui.brand(), unsafe_allow_html=True)
        st.button("Home", key="nav_home", on_click=go, args=("home",), use_container_width=True, icon=":material/home:",
                  type="primary" if page == "home" else "secondary")
        st.markdown('<div class="navlabel">Modules</div>', unsafe_allow_html=True)
        for pid in ORDER:
            st.button(PAGES[pid]["title"], key=f"nav_{pid}", on_click=go, args=(pid,), use_container_width=True,
                      icon=PAGES[pid]["mat"], type="primary" if page == pid else "secondary")
        if page != "home":
            st.markdown('<div class="navlabel">Operating conditions</div>', unsafe_allow_html=True)
            with st.expander("Inputs", expanded=True):
                controls()


def current_inputs() -> Inputs:
    G_act = fan_airflow(S_["G"], S_["rpm"], P)
    S_["lg"] = S_["L"] / G_act                 # derived L/G, kept in the session for pages that read it
    return Inputs(Tdb=S_["db"], Twb=min(c_wetbulb(S_["db"], S_["rh"]), S_["db"]), L=S_["L"], LG=S_["lg"], KaVL=S_["kav"], COC=S_["coc"],
                  mode="fixed_T" if S_["mode"] == MODE_T else "fixed_Q", Thot=S_["th"], Q_load=S_["q"],
                  pump_on=S_["pump"], makeup_auto=S_["mk"])


# ----------------------------------------------------------------------------- page furniture
def top(pid):
    c1, c2 = st.columns([0.13, 0.87])
    c1.button("Home", key=f"top_home_{pid}", on_click=go, args=("home",), icon=":material/home:")
    c2.markdown(ui.crumbs("Home", PAGES[pid]["title"]), unsafe_allow_html=True)
    p = PAGES[pid]
    st.markdown(ui.pagehead(p["eyebrow"], p["title"], p["desc"]), unsafe_allow_html=True)


def pager(pid):
    i = ORDER.index(pid)
    st.markdown('<div class="pager"></div>', unsafe_allow_html=True)
    a, b, c = st.columns(3)
    if i > 0:
        a.button(f"Back: {PAGES[ORDER[i - 1]]['title']}", key=f"prev_{pid}", on_click=go, args=(ORDER[i - 1],), use_container_width=True)
    b.button("Dashboard", key=f"dash_{pid}", on_click=go, args=("home",), use_container_width=True, icon=":material/dashboard:")
    if i < len(ORDER) - 1:
        c.button(f"Next: {PAGES[ORDER[i + 1]]['title']}", key=f"next_{pid}", on_click=go, args=(ORDER[i + 1],),
                 use_container_width=True, type="primary")


def kpis(s, u):
    return ui.kgrid([
        ui.kpi("Cold water T", f"{s['Tout']:.1f}", "C", "good"), ui.kpi("Range", f"{s['range']:.1f}", "K"),
        ui.kpi("Approach", f"{s['approach']:.1f}", "K", "good" if s["approach"] >= 2.8 else "warn"),
        ui.kpi("Effectiveness", f"{100 * s['effectiveness']:.0f}", "%"), ui.kpi("Evaporation", f"{s['m_evap']:.2f}", "kg/s"),
        ui.kpi("Blowdown", f"{s['m_bd']:.2f}", "kg/s"), ui.kpi("Makeup", f"{s['m_mu']:.2f}", "kg/s"),
        ui.kpi("Dry air flow G", f"{s['G']:.0f}", "kg/s"), ui.kpi("Inlet RH", f"{100 * s['RH']:.0f}", "%"),
        ui.kpi("Air out, dry bulb", f"{s['Tao']:.1f}", "C"), ui.kpi("Heat duty", f"{s['duty_MW']:.1f}", "MW"),
        ui.kpi("Fan power", f"{s['P_fan']:.0f}", "kW")])


# ----------------------------------------------------------------------------- HOME
def page_home():
    s0 = c_steady(dataclasses.astuple(Inputs()))
    left, right = st.columns([1.02, 1], gap="large")
    with left:
        st.markdown('<div class="hero"><span class="hero-eyebrow"><i></i>Engineering simulation platform</span>'
                    '<h1>Cooling tower performance, <em>made visible.</em></h1>'
                    '<p>Simulate evaporative cooling from first principles, run transient scenarios and take the tower apart '
                    'in an interactive 3D anatomy.</p></div>', unsafe_allow_html=True)
        b1, b2, _ = st.columns([1.1, 1, 0.8])
        b1.button("Open the simulator", key="cta_sim", on_click=go, args=("performance",), type="primary", use_container_width=True)
        b2.button("Explore the anatomy", key="cta_anat", on_click=go, args=("anatomy",), use_container_width=True)
        st.markdown('<div class="stats">'
                    f'<div class="stat"><b>{s0["range"]:.1f} K</b><small>Cooling range</small></div>'
                    f'<div class="stat"><b>{s0["approach"]:.1f} K</b><small>Wet-bulb approach</small></div>'
                    f'<div class="stat"><b>{100 * s0["effectiveness"]:.0f}%</b><small>Effectiveness</small></div></div>'
                    '<p style="margin-top:.6rem;color:#7C8DA3;font-size:12px">Default design point: 225 kg/s water, 40 C hot water, 30 C / 22 C ambient.</p>',
                    unsafe_allow_html=True)
    with right:
        components.html(asset("hero.html"), height=540, scrolling=False)
    st.markdown('<div class="navlabel" style="margin-top:18px">Modules</div>', unsafe_allow_html=True)
    for row in (ORDER[i:i + 3] for i in range(0, len(ORDER), 3)):   # rows of 3, so every module gets a card
        cols = st.columns(3, gap="medium")
        for col, pid in zip(cols, row):
            with col:
                try:
                    box = st.container(key=f"card_{pid}")
                except TypeError:                    # older Streamlit: plain container, visible button below the card
                    box = st.container()
                with box:
                    st.markdown(ui.card(PAGES[pid]["ic"], PAGES[pid]["title"], PAGES[pid]["desc"]), unsafe_allow_html=True)
                    st.button("Open " + PAGES[pid]["title"], key=f"open_{pid}", on_click=go, args=(pid,), use_container_width=True)
        st.write("")


# ----------------------------------------------------------------------------- MODULE 1: DESIGN
def page_design(u, ut):
    top("design")
    s = c_steady(ut)
    if not s["ok"]:
        st.markdown(ui.note(f"No steady operating point: {s['note']}", "bad"), unsafe_allow_html=True)
        pager("design"); return
    msgs = design_window(s, u)
    if msgs:
        st.markdown(ui.note(" ".join(msgs), "warn"), unsafe_allow_html=True)
    else:
        st.markdown(ui.note("Operating point is within a reasonable design window (rule of thumb: approach of at least 2.8 K, L/G between 0.5 and 2.0)."), unsafe_allow_html=True)
    st.markdown(kpis(s, u), unsafe_allow_html=True)
    d = tower_dims(u.G, u.L, P.M_set, P.fill_height)
    st.markdown("#### Interactive 3D tower")
    st.caption("Drag to rotate, scroll to zoom, right-drag to pan. Click the fan, drift eliminator, water distribution, fill, air inlet "
               "or basin to inspect it and read its temperatures. The numbers follow the inputs in the sidebar.")
    data = c_tower3d(ut, float(S_["rpm"]))
    if data is None:
        st.markdown(ui.note(f"At this airflow (L/G = {u.LG:.2f}) the air saturates inside the fill, so no temperature profile can be drawn "
                            "and the 3D view shows the geometry only. Raise the fan speed or the airflow rate.", "warn"), unsafe_allow_html=True)
    components.html(viz_data.inject(asset("tower3d.html"), "/*T3D_START*/", "/*T3D_END*/", data), height=720, scrolling=False)
    st.caption("Droplet colour = water temperature from the Merkel profile; air colour = air enthalpy. Animation speed follows the water "
               "flow, airflow and fan speed. The motion illustrates the profile; it is not a flow simulation, and the drawing is not to scale.")
    left, right = st.columns([1.2, 1], gap="large")
    with left:
        st.markdown("#### Estimated size")
        st.table(pd.DataFrame({"Item": ["Fill plan (square)", "Fill depth (assumed)", "Basin outside (square)", "Fan stack diameter",
                                         "Overall height", "Water pipe diameter"],
                               "Value": [f"{d['W']:.1f} m", f"{P.fill_height:.1f} m", f"{d['B']:.1f} m", f"{d['d_stack']:.1f} m",
                                         f"{d['stack_top']:.1f} m", f"{1000 * d['d_pipe']:.0f} mm"]}))
        st.caption("Sizes are estimates from the operating point (2.5 m/s fill face velocity, 7.5 m/s stack velocity, 2 m/s water velocity); label them as assumed in a report.")
    with right:
        st.markdown("#### CAD model")
        st.write("A to-scale mesh of the estimated tower, for CAD or 3D printing.")
        _, stl = c_mesh(tuple(sorted(d.items())), float(P.M_set), float(s["Tb"]), True, True)
        st.download_button("Download the 3D model (STL)", stl, file_name="cooling_tower.stl", mime="model/stl")
    pager("design")


# ----------------------------------------------------------------------------- MODULE 2: PERFORMANCE
def page_performance(u, ut):
    top("performance")
    s = c_steady(ut)
    t_prof, t_lg, t_cmp = st.tabs(["Inside the fill", "L/G trade-off", "Compare two cases"])
    if not s["ok"]:
        st.markdown(ui.note(f"No steady operating point: {s['note']}", "bad"), unsafe_allow_html=True)
    else:
        pr = c_profile(float(s["Thot"]), float(u.L), float(u.G), u.Tdb, u.RH(P), u.KaVL)
        with t_prof:
            if pr is None:
                st.markdown(ui.note("No cooling inside the tower at this operating point (hot water at the wet bulb).", "warn"), unsafe_allow_html=True)
            else:
                w = pr["tower"]
                a, b = st.columns(2)
                with a: plot(plots.water_profile(pr))
                with b: plot(plots.enthalpy_diagram(pr, P))
                a, b = st.columns(2)
                with a: plot(plots.psychro_path(pr, u.Tdb, P))
                with b: plot(plots.heat_split(pr))
                st.markdown(ui.kgrid([ui.kpi("Merkel number", f"{w['Me']:.3f}", f"need {w['Me_req']:.2f}"), ui.kpi("L/G", f"{w['LG']:.2f}"),
                                      ui.kpi("Air out", f"{w['Tao']:.1f}", "C"), ui.kpi("Latent share", f"{100 * pr['Q_latent'] / w['Q_reject']:.0f}", "%")]), unsafe_allow_html=True)
        with t_lg:
            if pr is None:
                st.markdown(ui.note("No cooling at this operating point.", "warn"), unsafe_allow_html=True)
            else:
                lgs, To = c_sweep(ut)
                plot(plots.lg_sweep(lgs, To, float(s["Thot"]), float(pr["tower"]["Twb"]), u.LG, float(pr["tower"]["Tw_out"]), u.KaVL))
                st.caption("More air (lower L/G) cools the water further, but fan power grows with the cube of airflow, so each step costs more than the last.")
    with t_cmp:
        st.write("Compare two cases over a 2 hour transient run (the basin starts at the dry-bulb temperature).")
        labels = ["Dry bulb [C]", "Wet bulb [C]", "Hot water in [C]", "Water flow L [kg/s]", "L/G [kg/kg]", "Cycles conc.", "KaV/L"]
        defA, defB = [30, 22, 40, 225, 1.2, 4, 2.1], [30, 22, 40, 225, 1.8, 4, 2.1]
        ca, cb = st.columns(2)
        vA, vB = [], []
        for i, lab in enumerate(labels):
            vA.append(ca.number_input("A: " + lab, value=float(defA[i]), key=f"cA{i}"))
            vB.append(cb.number_input("B: " + lab, value=float(defB[i]), key=f"cB{i}"))

        def case(v):
            uc = Inputs(Tdb=v[0], Twb=min(v[1], v[0]), L=v[3], LG=v[4], KaVL=v[6], COC=v[5], mode="fixed_T", Thot=v[2])
            return run_loop(uc, P, [P.M_set, v[0]], 7200.0, n=241, rtol=1e-5)
        if st.button("Run both cases", key="c_go", type="primary"):
            with st.spinner("Simulating both cases ..."):
                S_["cmp"] = dict(A=case(vA), B=case(vB))
        if "cmp" in S_:
            rA, rB = S_["cmp"]["A"], S_["cmp"]["B"]

            def metrics(r):
                t = r["t"]
                e = float(trapz(r["P_fan"] + r["P_pump"], t) / 3600.0)
                q = float(trapz(r["Q_reject"], t) / 3.6e6)
                return {"Basin T end [C]": r["Tb"][-1], "Approach [K]": r["approach"][-1], "Range [K]": r["range"][-1],
                        "Evaporation [kg/s]": r["m_evap"][-1], "Water consumed [kg]": float(trapz(r["m_evap"] + r["m_bd"], t)),
                        "Electricity [kWh]": e, "Heat rejected [MWh]": q, "kWh per MWh": e / q}
            mA, mB = metrics(rA), metrics(rB)
            st.dataframe(pd.DataFrame({"Metric": list(mA), "A": [round(v, 3) for v in mA.values()], "B": [round(v, 3) for v in mB.values()],
                                       "B - A": [round(mB[k] - mA[k], 3) for k in mA]}), use_container_width=True)
            a, b = st.columns(2)
            with a: plot(plots.overlay(rA, rB, "Tb", "Basin temperature", "[C]"))
            with b: plot(plots.overlay(rA, rB, "m_evap", "Evaporation", "[kg/s]"))
            with a: plot(plots.overlay(rA, rB, "P_fan", "Fan + pump power", "[kW]", fn=lambda r: r["P_fan"] + r["P_pump"]))
            with b: plot(plots.overlay(rA, rB, "M", "Basin mass", "[kg]"))
    pager("performance")


# ----------------------------------------------------------------------------- MODULE 3: ANATOMY
def page_anatomy(u, ut):
    top("anatomy")
    data = c_tower_data(ut)
    if data is None:
        st.markdown(ui.note("No steady operating point for these inputs, so the live numbers cannot be shown. Change the inputs in the sidebar.", "warn"), unsafe_allow_html=True)
        pager("anatomy"); return
    st.markdown(ui.note("<b>Hover</b> a part to identify it and <b>click</b> it for its function, role in heat and mass transfer and common operating issues. "
                        "Use the view toggles for water, air, heat and mass paths, and drag <b>Explode</b> to separate the assemblies. "
                        "The numbers shown follow the inputs in the sidebar."), unsafe_allow_html=True)
    html = viz_data.inject(asset("anatomy.html"), "/*DATA_START*/", "/*DATA_END*/", data)
    components.html(html, height=820, scrolling=False)
    pager("anatomy")


# ----------------------------------------------------------------------------- MODULE 4: MISSIONS
def page_missions():
    top("missions")
    t_cls, t_opt, t_fail = st.tabs(["Classic missions", "Performance optimization", "Failure modes"])
    with t_opt:
        mission_tabs.optimization(plot)
    with t_fail:
        mission_tabs.failures(plot)
    with t_cls:
        classic_missions()
    pager("missions")


def classic_missions():
    names = [m_.name for m_ in ms.MISSIONS]
    m = ms.MISSIONS[names.index(st.selectbox("Mission", names, key="mis_name"))]
    st.markdown(ui.note(m.desc), unsafe_allow_html=True)
    st.caption(f"Fixed: dry bulb {m.Tdb} C, wet bulb {m.Twb} C, hot water {m.Thot} C, L {m.L} kg/s, KaV/L {m.KaVL}, "
               f"{m.duration_min:.0f} min, basin starts at {m.Tb0} C. You choose L/G and the cycles of concentration.")
    a, b = st.columns(2)
    lg_m = a.slider("Water-to-air ratio, L/G", 0.4, 3.0, 1.2, 0.05, key="m_lg")
    coc_m = b.slider("Cycles of concentration", 1.5, 8.0, 4.0, 0.1, key="m_coc")
    if st.button("Start mission", key="m_go", type="primary"):
        with st.spinner("Running the mission ..."):
            _, res_m = ms.run_mission(m, lg_m, coc_m, P)
            S_["mission"] = dict(name=m.name, res=res_m, k=ms.evaluate(m, res_m, coc_m, P), lg=lg_m, coc=coc_m)
    r = S_.get("mission")
    if r and r["name"] == m.name:
        k, rm = r["k"], r["res"]
        st.markdown(ui.note("<b>MISSION COMPLETE</b>" if k["complete"] else "<b>Mission not met.</b> Adjust L/G or the cycles and retry.",
                            "" if k["complete"] else "warn"), unsafe_allow_html=True)
        st.caption(f"Result for L/G = {r['lg']:.2f}, cycles = {r['coc']:.1f}")
        st.table(pd.DataFrame([(t_, "PASS" if ok else "FAIL") for t_, ok in k["rules"]], columns=["Criterion", "Result"]))
        st.markdown(ui.kgrid([ui.kpi("Final basin T", f"{k['Tend']:.2f}", "C"), ui.kpi("Mean fan power", f"{k['Pfan_mean']:.0f}", "kW"),
                              ui.kpi("Water consumed", f"{k['water']:.0f}", "kg"), ui.kpi("kWh per MWh rejected", f"{k['specific_kWh_per_MWh']:.2f}")]), unsafe_allow_html=True)
        fig = plots.timeseries(rm, ["Tb"], ["Basin temperature"], "Basin temperature", "[C]")
        fig.add_hline(y=m.target, line_dash="dash", line_color="#E5484D")
        plot(fig)
        st.caption(f"Settling rate over the last 10 min: {k['stab']:.3f} K/min. Mass residual {k['mass_res_kg']:.2e} kg, energy residual {k['energy_res_pct']:.2e} %.")


# ----------------------------------------------------------------------------- MODULE 5: TRANSIENT
def page_transient(u, ut):
    top("transient")
    a, b, c, d = st.columns(4)
    dur = a.slider("Duration [min]", 20, 240, step=10, key="t_dur")
    fan_s = b.slider("Fan spin-up [s]", 0, 900, step=30, key="t_fan", help="Airflow develops from 10 % (natural draft) to full over this time.")
    load_s = c.slider("Process warm-up [s]", 0, 900, step=30, key="t_load", help="The hot-water supply warms from ambient (fixed temperature) or the heat load ramps up (fixed load).")
    amb = d.checkbox("Start from ambient", key="t_amb", help="The basin starts at the dry-bulb temperature.")
    tb0 = u.Tdb if amb else d.slider("Initial basin T [C]", 5.0, 60.0, step=1.0, key="t_tb0")
    with st.spinner("Running the startup simulation ..."):
        data = c_trans(ut, float(tb0), int(dur), int(fan_s), int(load_s))
        res = c_run(ut, float(tb0), int(dur), int(fan_s), int(load_s))
    if data is None:
        st.markdown(ui.note("No steady operating point for these inputs.", "warn"), unsafe_allow_html=True)
        pager("transient"); return
    st.markdown(ui.note("Press <b>Play</b> or drag the progress bar to scrub through the run. The tower starts at ambient conditions; airflow, hot-water temperature, "
                        "evaporation and efficiency develop, and the basin then settles toward the steady state."), unsafe_allow_html=True)
    components.html(viz_data.inject(asset("transient.html"), "/*TRANS_START*/", "/*TRANS_END*/", data), height=900, scrolling=False)
    st.markdown("#### Time histories")
    a, b = st.columns(2)
    with a: plot(plots.timeseries(res, ["Thot", "Tout", "Tb", "Twb"], ["Hot water in", "Tower outlet", "Basin", "Wet bulb"], "Temperatures", "[C]"))
    with b: plot(plots.timeseries(res, ["m_evap", "m_mu", "m_bd"], ["Evaporation", "Makeup", "Blowdown"], "Water flows", "[kg/s]"))
    with a: plot(plots.timeseries(res, ["effectiveness"], ["Effectiveness"], "Tower effectiveness", "[-]"))
    with b: plot(plots.timeseries(res, ["P_fan", "P_pump"], ["Fan", "Pump"], "Electrical power", "[kW]"))
    bal = balances(res, P)
    st.caption(f"Conservation check of this run: mass residual {bal['mass_residual_kg']:.2e} kg, energy residual {100 * bal['energy_residual_rel']:.2e} % of the heat input.")
    pager("transient")


# ----------------------------------------------------------------------------- MODULE 6: VALIDATION
def page_validation():
    top("validation")
    t_chk, t_x, t_ass = st.tabs(["Physical and numerical checks", "External cross-check", "Modeling assumptions"])
    with st.spinner("Running the checks ..."):
        rows, web = c_checks()
    with t_chk:
        npass = sum(1 for r in rows if r[1] == "PASS")
        st.markdown(ui.note(f"<b>{npass} of {len(rows)}</b> checks pass."), unsafe_allow_html=True)
        st.table(pd.DataFrame(rows, columns=["Check", "Result", "Detail"]))
    with t_x:
        st.markdown("Cross-check with the LearnChemE cooling-tower simulation at its default inputs (dry bulb 30 C, wet bulb 22 C, hot water 40 C, L = 225 kg/s, L/G = 1.2, 4 cycles, KaV/L = 2.1).")
        st.table(pd.DataFrame([(a_, f"{b_:.2f}", f"{c_:.2f}", f"{d_:+.2f}", f"{e_:+.1f}") for a_, b_, c_, d_, e_ in web],
                              columns=["Quantity", "LearnChemE", "This model", "Difference", "Diff %"]))
        st.caption("That simulation is another teaching tool, not a measurement, so this is a cross-check and not proof of accuracy. "
                   "The roughly 4.5 % higher evaporation is consistent with the energy balance here including the enthalpy of the evaporated water (a simpler balance gives 4.31 kg/s).")
    with t_ass:
        st.markdown("""
1. Moist air is an ideal-gas mixture of dry air and water vapor (ASHRAE Hyland-Wexler saturation pressure).
2. Counterflow fill modeled with the Merkel method (4-point Chebyshev integral). The fill characteristic KaV/L is a direct input and does not change with L/G.
3. Wet bulb is an input; relative humidity follows from the ASHRAE psychrometric equation.
4. The tower is steady-state, steady-flow (SSSF); exit air is saturated; the energy balance includes the enthalpy of the evaporated water.
5. The hot-water source is either a fixed inlet temperature (heat duty is then an output) or a fixed process heat load (inlet temperature then follows the basin).
6. Liquid water has constant specific heat; kinetic and potential energy changes are negligible; the shell is adiabatic.
7. The cold-water basin (about 100 m3) is the only transient control volume: well mixed, uniform temperature, mass and energy ODEs (RK45).
8. Makeup uses proportional level control; blowdown follows the cycles of concentration; drift losses are neglected.
9. Startup ramps (fan spin-up and process warm-up) are smooth-step functions of time and are optional.
10. Fan power follows the fan law about an **assumed** reference of 120 kW at 187.5 kg/s dry air; pump power uses an **assumed** 20 m head and 70 % efficiency.
11. Fill depth (1.5 m, used only to scale profile plots) and all 3D dimensions are **assumed** sizing estimates.
12. Presets, mission limits and the design-window rule of thumb are example values chosen for this application.
""")
    pager("validation")


# ----------------------------------------------------------------------------- router
sidebar()
page = S_["page"]
inputs = current_inputs()
ut_ = dataclasses.astuple(inputs)
design_in = replace(inputs, pump_on=True, makeup_auto=True)       # design views always show the running design point
ut_d = dataclasses.astuple(design_in)
if page == "home":
    page_home()
elif page == "design":
    page_design(design_in, ut_d)
elif page == "performance":
    page_performance(design_in, ut_d)
elif page == "anatomy":
    page_anatomy(design_in, ut_d)
elif page == "missions":
    page_missions()
elif page == "transient":
    page_transient(inputs, ut_)
elif page == "ai":
    top("ai")
    import ai_page                    # AI module lives in ai_page.py + ai_lab/ (PyTorch optional)
    ai_page.render(design_in, P, plot)
    pager("ai")
else:
    page_validation()
