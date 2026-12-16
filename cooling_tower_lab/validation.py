"""Built-in validation checks (shown in the app and used as report evidence)."""
from __future__ import annotations

import numpy as np
from engine import (Inputs, Params, trapz, balances, humidity_ratio, merkel_tower, psat_kpa, rh_from_wetbulb,
                    run_loop, steady_state, tower_profile, wet_bulb)

# Values reported by the LearnChemE cooling-tower simulation at its default inputs.
LEARNCHEME = {"Cold water T [C]": 27.3, "Range [K]": 12.7, "Approach [K]": 5.3, "Effectiveness [%]": 71.0,
              "Evaporation [kg/s]": 4.28, "Evaporation / L [%]": 1.90, "Blowdown [kg/s]": 1.43,
              "Makeup [kg/s]": 5.71, "Dry air flow G [kg/s]": 188.0, "Inlet RH [%]": 50.0,
              "Air out, dry bulb [C]": 35.1, "Heat duty [MW]": 12.0}


def checks(p: Params = Params()):
    rows = []

    def add(name, ok, detail):
        rows.append((name, "PASS" if ok else "FAIL", detail))

    add("Psat(20 C), Psat(35 C) vs steam tables", abs(float(psat_kpa(20)) - 2.339) < 0.005 and abs(float(psat_kpa(35)) - 5.628) < 0.01,
        f"{float(psat_kpa(20)):.4f}, {float(psat_kpa(35)):.4f} kPa")
    add("Humidity ratio at 30 C / 50 % RH", abs(float(humidity_ratio(30, 0.5)) - 0.01331) < 2e-5, f"{float(humidity_ratio(30, 0.5)):.5f}")
    add("Wet bulb at 30 C / 50 % RH", abs(wet_bulb(30, 0.5) - 22.0) < 0.05, f"{wet_bulb(30, 0.5):.3f} C")

    close, merk = 0.0, 0.0
    for Tin in (28, 38, 45):
        for L, G in ((10, 4), (30, 20)):
            w = merkel_tower(Tin, L, G, 25, 0.6, 1.6, p)
            water = L * p.cpw * (Tin - w["Tw_out"]) + w["m_evap"] * p.cpw * w["Tw_out"]
            close, merk = max(close, abs(w["Q_reject"] - water)), max(merk, abs(w["Me"] - 1.6))
    add("Tower first law: air gain = water-side loss", close < 1e-6, f"max |diff| = {close:.1e} kW")
    add("Merkel integral equals KaV/L", merk < 1e-6, f"max |diff| = {merk:.1e}")

    Tb_lg = [steady_state(Inputs(LG=x), p)["Tb"] for x in (0.8, 1.2, 1.6)]
    Tb_q = [steady_state(Inputs(mode="fixed_Q", Q_load=q), p)["Tb"] for q in (6000, 12000, 18000)]
    Tb_wb = [steady_state(Inputs(Twb=x), p)["Tb"] for x in (16, 22, 28)]
    add("Basin T rises with L/G (less air)", Tb_lg[0] < Tb_lg[1] < Tb_lg[2], f"{Tb_lg[0]:.1f} -> {Tb_lg[2]:.1f} C")
    add("Basin T rises with heat load", Tb_q[0] < Tb_q[1] < Tb_q[2], f"{Tb_q[0]:.1f} -> {Tb_q[2]:.1f} C")
    add("Basin T rises with wet bulb", Tb_wb[0] < Tb_wb[1] < Tb_wb[2], f"{Tb_wb[0]:.1f} -> {Tb_wb[2]:.1f} C")

    u = Inputs()
    s = steady_state(u, p)
    r = run_loop(u, p, [p.M_set, 30.0], 4 * 3600, n=241, rtol=1e-8)
    add("Transient ODE converges to the steady-state solver", abs(r["Tb"][-1] - s["Tb"]) < 0.01,
        f"ODE {r['Tb'][-1]:.4f} vs algebraic {s['Tb']:.4f} C")
    b = balances(r, p)
    add("Mass balance of the transient run", abs(b["mass_residual_rel"]) < 1e-3, f"residual {b['mass_residual_rel']:.1e} of evaporated mass")
    add("Energy balance of the transient run", abs(b["energy_residual_rel"]) < 1e-4, f"residual {100*b['energy_residual_rel']:.1e} % of heat input")
    add("Makeup = evaporation + blowdown at steady state", abs(r["m_mu"][-1] - r["m_evap"][-1] - r["m_bd"][-1]) < 1e-3,
        f"residual {r['m_mu'][-1] - r['m_evap'][-1] - r['m_bd'][-1]:.1e} kg/s")
    pr = tower_profile(40, 225, u.G, 30, u.RH(p), 2.1, p)
    me = float(trapz(p.cpw / pr["d"], pr["T"]))
    add("Profile integral reproduces KaV/L", abs(me - 2.1) < 5e-3, f"{me:.4f}")
    return rows


def website_table(p: Params = Params()):
    u = Inputs()
    w = merkel_tower(40, 225, u.G, 30, u.RH(p), 2.1, p)
    L, G = 225.0, u.G
    model = {"Cold water T [C]": w["Tw_out"], "Range [K]": w["range"], "Approach [K]": w["approach"],
             "Effectiveness [%]": 100 * w["effectiveness"], "Evaporation [kg/s]": w["m_evap"],
             "Evaporation / L [%]": 100 * w["m_evap"] / L, "Blowdown [kg/s]": w["m_evap"] / 3,
             "Makeup [kg/s]": w["m_evap"] * 4 / 3, "Dry air flow G [kg/s]": G, "Inlet RH [%]": 100 * u.RH(p),
             "Air out, dry bulb [C]": w["Tao"], "Heat duty [MW]": L * p.cpw * w["range"] / 1000}
    return [(k, LEARNCHEME[k], model[k], model[k] - LEARNCHEME[k], 100 * (model[k] - LEARNCHEME[k]) / LEARNCHEME[k])
            for k in LEARNCHEME]
