"""Mission Scenarios subtabs: Performance optimization and Failure modes (Streamlit UI).

The numbers come from ops_missions.py; this file only lays out widgets, cards and charts.
Every widget key starts with op_ or fm_ so nothing collides with the rest of app.py.
"""
from __future__ import annotations

import random

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import ops_missions as om
import plots
import ui

S_ = st.session_state
CONTROL_FIXED, CONTROL_SCHED, CONTROL_VFD = "Fixed fan speed", "Time-of-day schedule", "VFD set-point control"


def _kpis(items):
    st.markdown(ui.kgrid([ui.kpi(*it) for it in items]), unsafe_allow_html=True)


def _rules_table(rules):
    st.table(pd.DataFrame([(t, "PASS" if ok else "FAIL") for t, ok in rules], columns=["Criterion", "Result"]))


def _twin_axis_fig(title, x, y1, n1, t1, y2, n2, t2, xt, marker_x=None, hline=None):
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=list(x), y=list(y1), name=n1, mode="lines", line=dict(color="#2B6CB0", width=3)))
    fig.add_trace(go.Scatter(x=list(x), y=list(y2), name=n2, mode="lines", yaxis="y2",
                             line=dict(color="#F59E0B", width=2, dash="dot")))
    plots._base(fig, title, xt, t1)
    fig.update_layout(yaxis2=dict(title=t2, overlaying="y", side="right", showgrid=False))
    if hline is not None:
        fig.add_hline(y=hline, line_dash="dash", line_color="#E5484D")
    if marker_x is not None:
        fig.add_vline(x=marker_x, line_dash="dot", line_color="#0B1F3A")
    return fig


# ============================================================================= PERFORMANCE OPTIMIZATION
def optimization(plot):
    mode = st.radio("Mode", ["Balance the plant", "Optimization challenge", "Expert Engineer"], key="op_mode",
                    horizontal=True, label_visibility="collapsed")
    if mode == "Balance the plant":
        _balance(plot)
    elif mode == "Optimization challenge":
        _challenge()
    else:
        _expert(plot)


def _balance(plot):
    st.markdown(ui.note(
        "Run the tower the way you think is best. Four goals pull against each other: <b>cooling effectiveness</b> "
        "wants more air, <b>energy</b> wants less fan and pump, <b>water</b> wants high cycles of concentration, and "
        "<b>operating cost</b> adds them up in dollars. Set how much each goal matters, then find the best balance."),
        unsafe_allow_html=True)
    st.caption(f"Fixed: {om.BAL_WEATHER['Tdb']:.0f} C dry bulb, {om.BAL_WEATHER['Twb']:.0f} C wet bulb, "
               f"{om.Q_LOAD / 1000:.1f} MW process heat, fill KaV/L {om.KAVL_DESIGN}. Limits: cold water <= {om.COLD_LIMIT} C, "
               f"return water <= {om.HOT_LIMIT} C. Prices: ${om.PRICE_KWH}/kWh, ${om.PRICE_WATER}/m3 makeup, "
               f"${om.PRICE_SEWER}/m3 blowdown (example values).")
    left, right = st.columns([0.9, 1.6], gap="large")
    with left:
        fan = left.slider("Fan speed [%]", 30, 100, 85, 1, key="op_b_fan") / 100.0
        st.caption(f"{om.FAN_RPM * fan:.0f} rpm. Fan power follows the cube of speed.")
        L = left.slider("Water flow rate [kg/s]", 120.0, 300.0, 225.0, 5.0, key="op_b_L")
        coc = left.slider("Cycles of concentration", 1.5, 8.0, 4.0, 0.1, key="op_b_coc")
        with st.expander("What matters most? (weights)", expanded=False):
            w = dict(eff=st.slider("Cooling effectiveness", 0, 5, 3, key="op_w_eff"),
                     P_tot=st.slider("Energy consumption", 0, 5, 3, key="op_w_en"),
                     water_m3h=st.slider("Water consumption", 0, 5, 2, key="op_w_wat"),
                     cost_h=st.slider("Operating cost", 0, 5, 3, key="op_w_cost"))
    r = om.operate(om.BAL_WEATHER["Tdb"], om.BAL_WEATHER["Twb"], L, fan, om.KAVL_DESIGN, coc)
    with right:
        if not r["ok"]:
            st.error(f"The tower cannot carry the load at these settings ({r['note']}).")
            return
        sc = om.balance_score(r, w)
        _kpis([("Balance score", f"{sc['total']:.0f}", "/100", "good" if sc["total"] >= 70 else "warn"),
               ("Cold water", f"{r['Tcold']:.1f}", "C", "good" if sc["ok_cold"] else "warn"),
               ("Effectiveness", f"{100 * r['eff']:.0f}", "%"),
               ("Fan + pump power", f"{r['P_tot']:.0f}", "kW"),
               ("Water use", f"{r['water_m3h']:.1f}", "m3/h"),
               ("Operating cost", f"{r['cost_h']:.0f}", "$/h", "")])
        msgs = []
        if not sc["ok_cold"]:
            msgs.append(f"Cold water {r['Tcold']:.1f} C is above the {om.COLD_LIMIT} C process limit: the score is capped at 40.")
        if not sc["ok_hot"]:
            msgs.append(f"Return water {r['Thot']:.1f} C is above the {om.HOT_LIMIT} C heat-exchanger limit (too little water flow).")
        if not sc["ok_scale"]:
            msgs.append(f"Cycles above {om.COC_SCALE:.0f} scale the fill: it has lost {100 * (1 - om.fouled_kavl(1, coc)):.0f} % of its capability.")
        if msgs:
            st.markdown(ui.note("<br>".join(msgs), "warn"), unsafe_allow_html=True)
        names = {"eff": "Effectiveness", "P_tot": "Energy", "water_m3h": "Water", "cost_h": "Cost"}
        bar = go.Figure(go.Bar(x=[names[k] for k in sc["sub"]], y=[sc["sub"][k] for k in sc["sub"]],
                               marker_color=["#14B8A6", "#2B6CB0", "#7C3AED", "#F59E0B"],
                               text=[f"{v:.0f}" for v in sc["sub"].values()], textposition="outside"))
        plots._base(bar, "Goal scores (100 = best in class)", "", "score", height=280)
        bar.update_layout(yaxis=dict(range=[0, 115]), showlegend=False)
        plot(bar, key="op_bar")
    rows = om.fan_sweep(L, coc)
    fig = _twin_axis_fig("Trade-off at this water flow: colder water costs fan power",
                         [100 * x["fan"] for x in rows], [x["Tcold"] for x in rows], "Cold water [C]", "Cold water [C]",
                         [x["cost_h"] for x in rows], "Operating cost [$/h]", "Operating cost [$/h]",
                         "Fan speed [%]", marker_x=100 * fan, hline=om.COLD_LIMIT)
    plot(fig, key="op_sweep")


def _challenge():
    b = om.opt_baseline()
    st.markdown(ui.note(
        f"<b>Optimization challenge: reduce fan energy while maintaining cooling performance.</b> The plant runs its fan "
        f"flat out at {b['P_fan']:.0f} kW and the cold water is {b['Tcold']:.1f} C, well inside the {om.COLD_LIMIT} C limit. "
        f"Cut the fan power by at least {100 * om.OPT_TARGET_CUT:.0f} % without breaking any process limit. "
        "Hint: the fan is not the only lever."), unsafe_allow_html=True)
    a, c, d = st.columns(3)
    fan = a.slider("Fan speed [%]", 30, 100, 100, 1, key="op_c_fan") / 100.0
    L = c.slider("Water flow rate [kg/s]", 120.0, 300.0, 225.0, 5.0, key="op_c_L")
    coc = d.slider("Cycles of concentration", 1.5, 8.0, 4.0, 0.1, key="op_c_coc")
    r = om.operate(om.BAL_WEATHER["Tdb"], om.BAL_WEATHER["Twb"], L, fan, om.KAVL_DESIGN, coc)
    if not r["ok"]:
        st.error(f"The tower cannot carry the load at these settings ({r['note']}).")
        return
    e = om.evaluate_optimisation(r)
    st.markdown(ui.note("<b>CHALLENGE COMPLETE</b>: same cooling, a fraction of the fan energy." if e["complete"]
                        else "<b>Not there yet.</b> Every criterion must pass.", "" if e["complete"] else "warn"),
                unsafe_allow_html=True)
    _rules_table(e["rules"])
    _kpis([("Fan power", f"{r['P_fan']:.0f}", f"kW ({-100 * e['cut']:+.0f} %)", "good" if e["cut"] >= om.OPT_TARGET_CUT else "warn"),
           ("Pump power", f"{r['P_pump']:.0f}", "kW"),
           ("Cold water", f"{r['Tcold']:.2f}", "C"), ("Return water", f"{r['Thot']:.2f}", "C"),
           ("Operating cost", f"{r['cost_h']:.0f}", f"$/h (baseline {b['cost_h']:.0f})"),
           ("Saving per year", f"{e['saved_per_year'] / 1000:,.0f}", "k$")])
    st.caption("Why it works: less water flow means a smaller pump bill and a higher L/G, but the return water gets "
               "hotter for the same heat load, so the heat-exchanger limit decides how far you can go.")


def _expert(plot):
    st.markdown(ui.note(
        "<b>Expert Engineer: design an efficient tower for a day of changing weather.</b> Pick the fill, the water flow, "
        f"the cycles and a fan control strategy, then run 24 hours. The process needs cold water <= {om.EXPERT_COLD_LIMIT} C "
        f"and return water <= {om.EXPERT_HOT_LIMIT} C every hour; each hour over costs ${om.PENALTY_HOUR:.0f} in lost "
        "production. Your grade compares your daily cost with a benchmark design."), unsafe_allow_html=True)
    wname = st.selectbox("Weather", om.WEATHERS, key="op_x_w")
    Tdb, Twb = om.weather(wname)
    wf = go.Figure()
    wf.add_trace(go.Scatter(x=list(om.HOURS), y=list(Tdb), name="Dry bulb", line=dict(color="#F59E0B", width=2)))
    wf.add_trace(go.Scatter(x=list(om.HOURS), y=list(Twb), name="Wet bulb (the cooling limit)", line=dict(color="#2B6CB0", width=3)))
    plots._base(wf, f"Forecast: {wname}", "Hour of day", "[C]", height=260)
    plot(wf, key="op_x_wfig")
    a, b = st.columns(2)
    fills = list(om.FILLS)
    fill = a.selectbox("Fill", fills, index=1, key="op_x_fill")
    a.caption(f"Capital cost spread over its life: ${om.FILLS[fill][1]:.0f} per day.")
    L = a.slider("Water flow rate [kg/s]", 150.0, 260.0, 225.0, 5.0, key="op_x_L")
    coc = a.slider("Cycles of concentration", 1.5, 8.0, 4.0, 0.1, key="op_x_coc")
    ctrl = b.radio("Fan control", [CONTROL_FIXED, CONTROL_SCHED, CONTROL_VFD], key="op_x_ctrl")
    if ctrl == CONTROL_FIXED:
        d = om.ExpertDesign(fill, L, coc, "fixed", fan_fixed=b.slider("Fan speed [%]", 30, 100, 100, 1, key="op_x_fan") / 100)
    elif ctrl == CONTROL_SCHED:
        sched = tuple(b.slider(f"Fan speed {blk} [%]", 30, 100, 100, 5, key=f"op_x_s{i}") / 100
                      for i, blk in enumerate(om.BLOCKS))
        d = om.ExpertDesign(fill, L, coc, "schedule", schedule=sched)
    else:
        b.caption(f"A drive adds ${om.VFD_COST_DAY:.0f} per day; the controller finds the slowest fan that holds the set-point.")
        d = om.ExpertDesign(fill, L, coc, "vfd",
                            setpoint=b.slider("Cold-water set-point [C]", 25.0, 29.0, 28.0, 0.05, key="op_x_sp"),
                            fan_min=b.slider("Minimum fan speed [%]", 20, 80, 30, 5, key="op_x_fmin") / 100)
    if st.button("Run the 24-hour day", key="op_x_go", type="primary"):
        with st.spinner("Simulating 24 hours ..."):
            S_["op_x_res"] = dict(w=wname, d=d, day=om.run_day(wname, d))
    res = S_.get("op_x_res")
    if not res or res["w"] != wname:
        return
    day, bench = res["day"], om.BENCHMARK[wname]
    g, msg = om.grade(day, bench[2])
    tone = "" if g in "AB" else ("warn" if g in "CD" else "bad")
    st.markdown(ui.note(f"<b>Grade {g}</b>: {msg}", tone), unsafe_allow_html=True)
    if res["d"] != d:
        st.caption("You have changed the design since this run. Run the day again to see the new result.")
    _kpis([("Daily total cost", f"{day['total']:,.0f}", "$", "good" if g in "AB" else "warn"),
           ("Benchmark", f"{bench[2]:,.0f}", "$"),
           ("Electricity", f"{day['energy_kwh']:,.0f}", "kWh"), ("Water", f"{day['water_m3']:,.0f}", "m3"),
           ("Hours over limit", f"{len(day['violations'])}", "h", "good" if not day["violations"] else "warn"),
           ("Fixed costs", f"{day['fixed_cost']:.0f}", "$/day")])
    rows = day["rows"]
    fig = _twin_axis_fig("Your day: cold water and fan speed", om.HOURS, [r["Tcold"] for r in rows], "Cold water [C]",
                         "Cold water [C]", [100 * max(r["fan"], 0) for r in rows], "Fan speed [%]", "Fan speed [%]",
                         "Hour of day", hline=om.EXPERT_COLD_LIMIT)
    plot(fig, key="op_x_day")
    st.table(pd.DataFrame([("Electricity (fan + pump)", day["energy_kwh"] * om.PRICE_KWH),
                           ("Water and sewer", day["op_cost"] - day["energy_kwh"] * om.PRICE_KWH),
                           ("Fill and drive (capital per day)", day["fixed_cost"]),
                           ("Lost production penalty", day["penalty"]),
                           ("Total", day["total"])], columns=["Cost item", "$ per day"]).round(0))
    with st.expander("Show the benchmark design"):
        st.write(f"{bench[0]}, {bench[1]:.0f} kg/s water, 6.0 cycles, VFD holding {om.EXPERT_COLD_LIMIT - 0.15:.2f} C "
                 f"with a 30 % minimum speed: ${bench[2]:,.0f} per day.")


# ============================================================================= FAILURE MODES
def _new_case(key, mystery):
    S_["fm_case"] = dict(key=key, mystery=mystery, dx_wrong=0, fix_wrong=0, hints=0, dx_ok=False, fixed=False, msg="")


def failures(plot):
    st.markdown(ui.note(
        "<b>Troubleshoot the tower.</b> A service call comes in. Read the control-room instruments, decide what is wrong, "
        "then choose the repair. You start with 100 points: a wrong diagnosis costs 25, a wrong repair 20, a hint 10."),
        unsafe_allow_html=True)
    mode = st.radio("Mode", ["Mystery service call", "Practice a chosen fault"], key="fm_mode", horizontal=True,
                    label_visibility="collapsed")
    names = [f.name for f in om.FAULTS]
    case = S_.get("fm_case")
    if mode == "Practice a chosen fault":
        key = om.FAULTS[names.index(st.selectbox("Fault to practise", names, key="fm_pick"))].key
        if not case or case["mystery"] or case["key"] != key or st.button("Restart this fault", key="fm_reset"):
            _new_case(key, False)
    else:
        if st.button("New service call", key="fm_new", icon=":material/call:") or not case or not case["mystery"]:
            prev = case["key"] if case else None
            _new_case(random.choice([f.key for f in om.FAULTS if f.key != prev]), True)
    case = S_["fm_case"]
    fault = om.FAULT_BY_KEY[case["key"]]
    normal, cur = om.sensors(None), om.sensors(fault, fixed=False)
    st.markdown(ui.note(f"<b>Service call:</b> {fault.call}", "bad" if not case["fixed"] else ""), unsafe_allow_html=True)

    left, right = st.columns([1.15, 1], gap="large")
    with right:                       # filled first: a submitted fix or hint must show in the instrument table this run
        _diagnose(case, fault, names)
        if case["fixed"]:
            _after_fix(case, fault, cur, normal, plot)
    with left:
        st.markdown("**Control-room instruments**")
        if case["hints"] == 0 and not case["fixed"]:
            if st.button("Hint: compare with normal readings (-10 points)", key="fm_hint"):
                case["hints"] += 1
        show = case["hints"] > 0 or case["fixed"]
        odd = set(om.suspicious(cur, normal)) if show else set()
        rows = []
        for k, v in cur.items():
            row = {"Reading": k, "Now": v if isinstance(v, str) else round(v, 2)}
            if show:
                n = normal[k]
                row["Normal"] = n if isinstance(n, str) else round(n, 2)
                row["Flag"] = "abnormal" if k in odd else ""
            rows.append(row)
        st.dataframe(pd.DataFrame(rows).astype(str), hide_index=True, use_container_width=True, height=35 * len(rows) + 40)


def _diagnose(case, fault, names):
    st.markdown("**Step 1. What is wrong?**")
    if not case["dx_ok"]:
        dx = st.selectbox("Diagnosis", ["Choose a diagnosis ..."] + names, key=f"fm_dx_{case['key']}")
        if st.button("Submit diagnosis", key="fm_dx_go", type="primary") and dx in names:
            if dx == fault.name:
                case["dx_ok"], case["msg"] = True, ""
            else:
                case["dx_wrong"] += 1
                case["msg"] = f"Not {dx.split(' (')[0].lower()}: the instruments do not support it. Look again."
        if case["msg"]:
            st.markdown(ui.note(case["msg"], "warn"), unsafe_allow_html=True)
    if case["dx_ok"]:
        st.markdown(ui.note(f"Correct diagnosis: <b>{fault.name}</b>. {fault.explain}"), unsafe_allow_html=True)
        st.markdown("**Step 2. Fix it.**")
        if not case["fixed"]:
            fixes = om.all_fixes()
            fx = st.selectbox("Corrective action", ["Choose an action ..."] + fixes, key=f"fm_fx_{case['key']}")
            if st.button("Apply fix", key="fm_fx_go", type="primary") and fx in fixes:
                if fx == fault.fix:
                    case["fixed"], case["msg"] = True, ""
                else:
                    case["fix_wrong"] += 1
                    case["msg"] = "That action did not solve it. The alarm is still active."
            if case["msg"]:
                st.markdown(ui.note(case["msg"], "warn"), unsafe_allow_html=True)


def _after_fix(case, fault, cur, normal, plot):
    after = om.sensors(fault, fixed=True)
    pts = om.score_fault(case["dx_wrong"], case["fix_wrong"], case["hints"])
    st.markdown(ui.note(f"<b>FIXED.</b> {fault.fix}. Score <b>{pts}/100</b> "
                        f"({case['dx_wrong']} wrong diagnoses, {case['fix_wrong']} wrong repairs, {case['hints']} hints)."),
                unsafe_allow_html=True)
    keys = ["Cold water temperature [C]", "Hot (return) water temperature [C]"]
    keys += [k for k in om.suspicious(cur, normal) if k not in keys]
    r2 = lambda v: v if isinstance(v, str) else round(v, 2)
    tab = pd.DataFrame([(k, r2(cur[k]), r2(after[k]), r2(normal[k])) for k in keys], columns=["Reading", "Faulty", "After fix", "Normal"])
    st.dataframe(tab.astype(str), hide_index=True, use_container_width=True)
    fig = go.Figure(go.Bar(x=["Faulty", "After fix", "Normal"],
                           y=[cur[keys[0]], after[keys[0]], normal[keys[0]]],
                           marker_color=["#E5484D", "#14B8A6", "#94A3B8"],
                           text=[f"{v:.1f} C" for v in (cur[keys[0]], after[keys[0]], normal[keys[0]])], textposition="outside"))
    plots._base(fig, "Cold water temperature", "", "[C]", height=260)
    fig.update_layout(showlegend=False)
    plot(fig, key="fm_bar")
    if fault.key == "humid":
        st.caption("The weather has not changed, so the cold water stays a little above normal even with two cells running.")
