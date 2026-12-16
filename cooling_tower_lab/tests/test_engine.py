import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import numpy as np
from engine import *

def close(a, b, tol): return abs(a - b) <= tol

def test_psychrometrics():
    assert close(float(psat_kpa(20)), 2.339, 0.005) and close(float(psat_kpa(35)), 5.628, 0.01)
    W = float(humidity_ratio(30, 0.5)); assert close(W, 0.01331, 2e-5)
    assert close(wet_bulb(30, 0.5), 22.0, 0.05)
    assert close(rh_from_wetbulb(30, 22), 0.4997, 2e-3)

def test_matches_matlab_old_case():
    # MATLAB validated: 500 kW, 20 kg/s, L/G = 1, KaV/L = 1.4, 30 C/50 %, COC 4 -> Tb = 25.8281 C
    p = Params(M_set=5000, Kp_makeup=0.02, mu_max=0.5, G_ref=20, P_fan_ref=5)
    u = Inputs(Tdb=30, Twb=wet_bulb(30, 0.5), L=20, LG=1.0, KaVL=1.4, COC=4, mode="fixed_Q", Q_load=500)
    s = steady_state(u, p); assert s["ok"] and close(s["Tb"], 25.8281, 2e-3), s["Tb"]
    r = run_loop(u, p, [5000, 30], 21600, n=100, rtol=1e-8)
    assert close(r["Tb"][-1], s["Tb"], 1e-3)

def test_website_default():
    p, u = Params(), Inputs()
    w = merkel_tower(40, 225, u.G, 30, u.RH(p), 2.1, p)
    assert close(w["Tw_out"], 27.26, 0.05) and close(w["m_evap"], 4.475, 0.02)

def test_first_law_and_merkel():
    p = Params()
    for Tin in (28, 38, 45):
        for L, G in ((10, 4), (30, 20)):
            w = merkel_tower(Tin, L, G, 25, 0.6, 1.6, p)
            water = L*p.cpw*(Tin - w["Tw_out"]) + w["m_evap"]*p.cpw*w["Tw_out"]
            assert close(w["Q_reject"], water, 1e-6)
            assert close(w["Me"], 1.6, 1e-9)

def test_trends_and_profile():
    p = Params()
    Tb = [steady_state(Inputs(LG=lg), p)["Tb"] for lg in (0.8, 1.2, 1.6)]
    assert Tb[0] < Tb[1] < Tb[2]
    pr = tower_profile(40, 225, 187.5, 30, Inputs().RH(p), 2.1, p)
    assert close(trapz(p.cpw/pr["d"], pr["T"]), 2.1, 2e-3) and pr["z"][0] == 0 and abs(pr["z"][-1]-1) < 1e-12

def test_transient_conservation():
    p, u = Params(), Inputs()
    r = run_loop(u, p, [p.M_set, 30.0], 7200, n=481, rtol=1e-8)
    b = balances(r, p); assert abs(b["energy_residual_rel"]) < 1e-4 and abs(b["mass_residual_rel"]) < 1e-3
    s = steady_state(u, p); assert abs(r["Tb"][-1] - s["Tb"]) < 0.05


def test_startup_ramps():
    from dataclasses import replace
    p = Params()
    u = replace(Inputs(), fan_ramp_s=600, load_ramp_s=600)
    r = run_loop(u, p, [p.M_set, u.Tdb], 7200, n=121, rtol=1e-6)
    assert abs(r["G"][0] / u.G - 0.1) < 1e-9 and abs(r["Thot"][0] - u.Tdb) < 1e-9          # airflow and hot water start low
    assert r["m_evap"][0] < 0.1 * r["m_evap"][-1] and r["effectiveness"][0] < r["effectiveness"][-1]
    assert abs(r["Tb"][-1] - steady_state(Inputs(), p)["Tb"]) < 0.02                         # settles to the same steady state


def test_viz_data():
    import viz_data
    d = viz_data.tower_data(Inputs())
    assert abs(d["Tout"] - 27.264) < 0.01 and len(d["profile"]["h"]) == 80 and 0.8 < d["latent"] <= 1.0
    t = viz_data.transient_data(Inputs(), dur_min=30, n=31)
    assert len(t["t"]) == 31 and len(t["profT"]) == 31 and len(t["profT"][0]) == 12 and t["Tmin"] < t["Tmax"]
    assert abs(t["final"]["Tout"] - d["Tout"]) < 1e-9
    html = viz_data.inject("a /*S*/null/*E*/ b", "/*S*/", "/*E*/", {"x": 1})
    assert html == 'a /*S*/{"x": 1}/*E*/ b'

def test_fan_airflow_and_3d_data():
    import viz_data
    p = Params()
    assert close(fan_airflow(187.5, p.fan_rpm_rated, p), 187.5, 1e-12) and close(fan_airflow(187.5, 75, p), 93.75, 1e-12)
    d = viz_data.tower3d_data(Inputs(), p, 120.0)
    assert d["rpm"] == 120.0 and d["rpm_rated"] == p.fan_rpm_rated and close(d["LG"], 1.2, 1e-12)
    assert d["Tout"] < d["Thot"] and d["profile"]["T"][0] < d["profile"]["T"][-1]
    assert close(wet_bulb(30, rh_from_wetbulb(30, 22)), 22.0, 0.02)
