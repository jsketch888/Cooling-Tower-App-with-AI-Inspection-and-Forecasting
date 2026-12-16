import sys, pathlib, runpy, traceback
root = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent / "fakes"))
sys.path.insert(0, str(root))
import streamlit as st

def run(label, state=None, buttons=()):
    st.session_state.clear(); st.session_state.update(state or {})
    st.BUTTONS_TRUE.clear(); st.BUTTONS_TRUE.update(buttons)
    for k in st.CALLS: st.CALLS[k] = 0
    st.HTML_SIZES.clear()
    try:
        runpy.run_path(str(root / "app.py"), run_name="__main__")
        print(f"OK   {label:46s} page={st.session_state['page']:12s} charts={st.CALLS['plotly_chart']:2d} html={st.CALLS['html']} errors={st.CALLS['error']} warnings={st.CALLS['warning']}")
    except Exception:
        print(f"FAIL {label}"); traceback.print_exc()

Q = "Fixed process heat load"
for pg in ["home", "design", "performance", "anatomy", "missions", "transient", "validation", "ai"]:
    run(f"page {pg}", {"page": pg})
run("performance + compare cases", {"page": "performance"}, buttons={"c_go"})
run("missions + start", {"page": "missions"}, buttons={"m_go"})
run("mission 2 + start", {"page": "missions", "mis_name": "Water saver", "m_lg": 1.45, "m_coc": 5.0}, buttons={"m_go"})
run("home -> click card (design)", {"page": "home"}, buttons={"open_design"})
run("home -> top CTA", {"page": "home"}, buttons={"cta_anat"})
run("pager next from design", {"page": "design"}, buttons={"next_design"})
run("fixed heat load: design", {"page": "design", "mode": Q})
run("fixed heat load: anatomy", {"page": "anatomy", "mode": Q})
run("fixed heat load: transient", {"page": "transient", "mode": Q})
run("pump off: transient", {"page": "transient", "pump": False})
run("pump off: anatomy", {"page": "anatomy", "pump": False})
run("pump off: design", {"page": "design", "pump": False})
run("saturated air, RH 100 %", {"page": "design", "db": 20.0, "rh": 100.0})
run("hot water below wet bulb", {"page": "performance", "db": 35.0, "rh": 60.0, "th": 25.0})
run("transient no ambient start", {"page": "transient", "t_amb": False, "t_tb0": 35.0, "t_fan": 0, "t_load": 0})
run("undersized fill, high L/G", {"page": "performance", "kav": 1.0, "G": 80.0})
run("winter preset values", {"page": "anatomy", "db": 5.0, "rh": 70.0})
run("preset applied", {"page": "design", "preset": "Dry climate"})
run("design: slow fan, low airflow", {"page": "design", "rpm": 15.0, "G": 50.0, "L": 500.0})
run("design: fast fan, high airflow, dry air", {"page": "design", "rpm": 165.0, "G": 500.0, "L": 20.0, "rh": 5.0, "db": 45.0})
run("design: freezing saturated air", {"page": "design", "db": 0.0, "rh": 100.0, "th": 25.0})
run("design: hot water below wet bulb", {"page": "design", "db": 35.0, "rh": 95.0, "th": 25.0})
run("design: fixed heat load, slow fan", {"page": "design", "mode": Q, "rpm": 60.0})
run("preset applied (humid day)", {"page": "design", "preset": "Humid day"})

# Mission subtabs: performance optimization and failure modes
import ops_missions as om
run("optimization: balance (default)", {"page": "missions"})
run("optimization: balance, limits broken", {"page": "missions", "op_b_fan": 30, "op_b_L": 120.0, "op_b_coc": 8.0})
run("optimization: challenge solved", {"page": "missions", "op_mode": "Optimization challenge", "op_c_fan": 72, "op_c_L": 190.0})
for ctrl in ["Fixed fan speed", "Time-of-day schedule", "VFD set-point control"]:
    run(f"expert: {ctrl}", {"page": "missions", "op_mode": "Expert Engineer", "op_x_ctrl": ctrl,
                            "op_x_w": "Afternoon storm front"}, buttons={"op_x_go"})
run("failures: mystery call + hint", {"page": "missions"}, buttons={"fm_new", "fm_hint"})
for f in om.FAULTS:
    run(f"failure solved: {f.key}", {"page": "missions", "fm_mode": "Practice a chosen fault", "fm_pick": f.name,
                                     f"fm_dx_{f.key}": f.name, f"fm_fx_{f.key}": f.fix}, buttons={"fm_dx_go", "fm_fx_go"})
run("failure: wrong diagnosis", {"page": "missions", "fm_mode": "Practice a chosen fault", "fm_pick": om.FAULTS[2].name,
                                 f"fm_dx_{om.FAULTS[2].key}": om.FAULTS[0].name}, buttons={"fm_dx_go"})
run("ai: several faults, heat wave, fan 60 %", {"page": "ai", "ai_fault": "Several faults", "ai_dTdb": 6.0,
    "ai_dRH": 15.0, "ai_fan": 60})
run("ai: FastAPI source unreachable falls back", {"page": "ai", "ai_src": "FastAPI service", "ai_url": "http://127.0.0.1:9"})
run("ai: pager next from validation", {"page": "validation"}, buttons={"next_validation"})
