"""Mission definitions and scoring (engineering criteria, not arbitrary points)."""
from __future__ import annotations

from dataclasses import dataclass
import numpy as np
from engine import Inputs, Params, run_loop, balances, trapz


@dataclass(frozen=True)
class Mission:
    name: str
    desc: str
    Thot: float
    L: float
    Tdb: float
    Twb: float
    KaVL: float
    duration_min: float
    Tb0: float
    target: float


# Thresholds were sized with the engine so each mission is achievable but not trivial.
MISSIONS = [
    Mission("Cold-water target",
            "Hold the basin at or below 29.0 C by minute 45 on a hot day while using no more than 90 kW mean fan power. "
            "Less air (higher L/G) saves fan power but lets the water run warmer.",
            Thot=42, L=225, Tdb=35, Twb=24, KaVL=2.1, duration_min=45, Tb0=32, target=29.0),
    Mission("Water saver",
            "Keep the basin at or below 28.0 C while consuming no more than 19,500 kg of water "
            "(evaporation + blowdown) in 60 min. Raise the cycles of concentration, but above 6 the water scales the fill.",
            Thot=40, L=225, Tdb=30, Twb=22, KaVL=2.1, duration_min=60, Tb0=29, target=28.0),
    Mission("Heat wave, undersized fill",
            "A 38 C / 26 C wet-bulb heat wave with 45 C hot water and a fill that is too small (KaV/L = 1.3). "
            "Keep the basin at or below 32.5 C without exceeding 100 kW mean fan power.",
            Thot=45, L=225, Tdb=38, Twb=26, KaVL=1.3, duration_min=60, Tb0=34, target=32.5),
]


def run_mission(m: Mission, LG: float, COC: float, p: Params = Params()):
    u = Inputs(Tdb=m.Tdb, Twb=m.Twb, L=m.L, LG=LG, KaVL=m.KaVL, COC=COC, mode="fixed_T", Thot=m.Thot)
    res = run_loop(u, p, [p.M_set, m.Tb0], m.duration_min * 60.0, n=181, rtol=1e-5)
    return u, res


def evaluate(m: Mission, res: dict, COC: float, p: Params = Params()) -> dict:
    t = res["t"]
    last = t >= t[-1] - 600.0
    stab = float(np.max(np.abs(np.diff(res["Tb"][last]) / np.diff(t[last]))) * 60.0)
    k = dict(Tend=float(res["Tb"][-1]),
             Pfan_mean=float(trapz(res["P_fan"], t) / (t[-1] - t[0])),
             water=float(trapz(res["m_evap"] + res["m_bd"], t)),
             COC=COC, minM=float(res["M"].min()), stab=stab)
    E_kwh = float(trapz(res["P_fan"] + res["P_pump"], t) / 3600.0)
    q_mwh = float(trapz(res["Q_reject"], t) / 3.6e6)
    k["specific_kWh_per_MWh"] = E_kwh / q_mwh
    b = balances(res, p)
    k["mass_res_kg"], k["energy_res_pct"] = b["mass_residual_kg"], 100 * b["energy_residual_rel"]
    settled = ("Settled: |dTb/dt| < 0.05 K/min", k["stab"] < 0.05)
    if m.name.startswith("Cold"):
        rules = [(f"Final basin temperature <= {m.target} C", k["Tend"] <= m.target),
                 ("Mean fan power <= 90 kW", k["Pfan_mean"] <= 90), settled,
                 ("Basin level stays above the low limit", k["minM"] > p.M_min)]
    elif m.name.startswith("Water"):
        rules = [(f"Final basin temperature <= {m.target} C", k["Tend"] <= m.target),
                 ("Water consumed <= 19,500 kg", k["water"] <= 19500),
                 ("Cycles of concentration <= 6 (scaling limit)", COC <= 6), settled]
    else:
        rules = [(f"Final basin temperature <= {m.target} C", k["Tend"] <= m.target),
                 ("Mean fan power <= 100 kW", k["Pfan_mean"] <= 100), settled]
    k["rules"] = rules
    k["complete"] = all(ok for _, ok in rules)
    return k
