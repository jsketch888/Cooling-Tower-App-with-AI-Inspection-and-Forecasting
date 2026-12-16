"""Thermodynamic engine for the wet cooling-tower virtual lab (no UI code).

SSSF counterflow wet tower (Merkel method) + one transient control volume (the cold-water basin).
Units: kg, s, kW, kJ, degC, kPa.  Ported from the validated MATLAB engine.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import brentq

P_ATM = 101.325
trapz = getattr(np, "trapezoid", None) or getattr(np, "trapz")   # NumPy 1.x / 2.x


# ----------------------------------------------------------------------------- parameters
@dataclass(frozen=True)
class Params:
    P_atm: float = 101.325      # kPa
    cpw: float = 4.186          # kJ/kg-K, liquid water
    T_makeup: float = 20.0      # C
    fill_height: float = 1.5    # m, ASSUMED depth, used only to scale the profile plots
    G_ref: float = 187.5        # kg/s dry air at the reference point (225 kg/s water, L/G = 1.2)
    P_fan_ref: float = 120.0    # kW at G_ref (ASSUMED); fan law P ~ G^3
    pump_head: float = 20.0     # m (ASSUMED)
    pump_eta: float = 0.70      # (ASSUMED)
    g: float = 9.81
    M_set: float = 100000.0     # kg, basin level setpoint (about 100 m3)
    M_min: float = 20000.0      # kg, low-level warning
    M_max: float = 120000.0     # kg, overflow warning
    Kp_makeup: float = 0.002    # (kg/s)/kg, proportional makeup valve gain
    mu_max: float = 20.0        # kg/s, makeup valve fully open
    fan_rpm_rated: float = 150.0  # rpm at the design airflow (ASSUMED); airflow ~ speed, power ~ speed^3


@dataclass(frozen=True)
class Inputs:
    Tdb: float = 30.0           # C
    Twb: float = 22.0           # C (cannot exceed Tdb)
    L: float = 225.0            # kg/s circulating water
    LG: float = 1.2             # kg water / kg dry air
    KaVL: float = 2.1           # Merkel number of the fill
    COC: float = 4.0            # cycles of concentration
    mode: str = "fixed_T"       # "fixed_T": hot-water inlet T is given;  "fixed_Q": process heat load is given
    Thot: float = 40.0          # C   (fixed_T mode)
    Q_load: float = 12000.0     # kW  (fixed_Q mode)
    pump_on: bool = True
    makeup_auto: bool = True
    fan_ramp_s: float = 0.0     # s, fan spin-up time (0 = full airflow from t = 0)
    load_ramp_s: float = 0.0    # s, process warm-up time (0 = full heat load from t = 0)

    @property
    def G(self) -> float:
        return self.L / self.LG

    def RH(self, p: Params = Params()) -> float:
        return rh_from_wetbulb(self.Tdb, min(self.Twb, self.Tdb), p.P_atm)


# ----------------------------------------------------------------------------- psychrometrics
def psat_kpa(T):
    """Saturation pressure of water [kPa] (ASHRAE Hyland-Wexler), T in C."""
    Tk = np.asarray(T, dtype=float) + 273.15
    lnp = (-5.8002206e3 / Tk + 1.3914993 - 4.8640239e-2 * Tk + 4.1764768e-5 * Tk**2
           - 1.4452093e-8 * Tk**3 + 6.5459673 * np.log(Tk))
    return np.exp(lnp) / 1000.0


def humidity_ratio(T, RH, P=P_ATM):
    pv = RH * psat_kpa(T)
    return 0.621945 * pv / (P - pv)


def moist_air_h(T, W):
    """Moist-air enthalpy [kJ/kg dry air], reference 0 C."""
    return 1.006 * T + W * (2501.0 + 1.86 * T)


def wet_bulb(Tdb, RH, P=P_ATM):
    W = humidity_ratio(Tdb, RH, P)

    def f(Tw):
        return ((2501.0 - 2.326 * Tw) * humidity_ratio(Tw, 1.0, P) - 1.006 * (Tdb - Tw)) \
            / (2501.0 + 1.86 * Tdb - 4.186 * Tw) - W
    return brentq(f, Tdb - 40.0, Tdb)


def rh_from_wetbulb(Tdb, Twb, P=P_ATM):
    Twb = min(Twb, Tdb)
    Ws = humidity_ratio(Twb, 1.0, P)
    W = ((2501.0 - 2.326 * Twb) * Ws - 1.006 * (Tdb - Twb)) / (2501.0 + 1.86 * Tdb - 4.186 * Twb)
    pv = W * P / (0.621945 + W)
    return float(min(max(pv / psat_kpa(Tdb), 0.001), 1.0))


def fan_airflow(G_rated, rpm, p: Params = Params()) -> float:
    """Dry-air flow [kg/s] at fan speed rpm, from the airflow at rated speed (fan law: flow ~ speed)."""
    return float(G_rated) * float(rpm) / p.fan_rpm_rated


# ----------------------------------------------------------------------------- tower (SSSF)
def merkel_integral(Tin, Tout, LG, ha_in, p: Params) -> float:
    """Four-point Chebyshev Merkel number  Me = cp * Int dT / (h_sat - h_air)."""
    R = Tin - Tout
    if R <= 0:
        return 0.0
    fr = np.array([0.1, 0.4, 0.6, 0.9])
    Ti = Tout + fr * R
    hai = ha_in + fr * R * LG * p.cpw
    d = moist_air_h(Ti, humidity_ratio(Ti, 1.0, p.P_atm)) - hai
    if np.any(d <= 1e-6):
        return 1e6                      # infeasible (past the wet bulb)
    return float(p.cpw * R / 4.0 * np.sum(1.0 / d))


def merkel_tower(Tw_in, L, G, Tdb, RH, KaVL, p: Params = Params()) -> dict:
    """Steady counterflow tower. Solves the outlet water temperature so the Merkel integral
    equals KaV/L, then closes the energy balance (saturated exit air, evaporated-water enthalpy
    included) to get the evaporation."""
    cp, P = p.cpw, p.P_atm
    Wi = float(humidity_ratio(Tdb, RH, P))
    ha_in = float(moist_air_h(Tdb, Wi))
    Twb = wet_bulb(Tdb, RH, P)
    LG = L / G
    out = dict(Twb=Twb, Wi=Wi, ha_in=ha_in, LG=LG, Me_req=KaVL, warn="")
    if Tw_in <= Twb + 0.05:
        To = Tw_in
        out["warn"] = "Hot water at/below wet bulb: no cooling possible"
    else:
        def f(To_):
            return merkel_integral(Tw_in, To_, LG, ha_in, p) - KaVL
        lo = Twb + 1e-3
        To = lo if f(lo) <= 0 else brentq(f, lo, Tw_in - 1e-6)
    out.update(Tw_in=Tw_in, Tw_out=To, range=Tw_in - To, approach=To - Twb,
               effectiveness=(Tw_in - To) / max(Tw_in - Twb, 1e-12),
               Me=merkel_integral(Tw_in, To, LG, ha_in, p))
    Qw = L * cp * (Tw_in - To)

    def f2(Ta):
        Ws = float(humidity_ratio(Ta, 1.0, P))
        return G * (float(moist_air_h(Ta, Ws)) - ha_in) - Qw - G * (Ws - Wi) * cp * To
    Tao = brentq(f2, 0.0, 85.0)
    Wo = float(humidity_ratio(Tao, 1.0, P))
    out.update(Tao=Tao, Wo=Wo, ha_out=float(moist_air_h(Tao, Wo)),
               m_evap=max(G * (Wo - Wi), 0.0))
    out["Q_reject"] = G * (out["ha_out"] - ha_in)
    return out


def tower_profile(Tw_in, L, G, Tdb, RH, KaVL, p: Params = Params()):
    """Profiles along the fill height (uniform fill: height proportional to accumulated Merkel number).
    Returns None when there is no cooling."""
    w = merkel_tower(Tw_in, L, G, Tdb, RH, KaVL, p)
    if Tw_in <= w["Twb"] + 0.05:
        return None
    To, LG = w["Tw_out"], L / G
    T = np.linspace(To, Tw_in, 80)
    ha = w["ha_in"] + LG * p.cpw * (T - To)
    hs = moist_air_h(T, humidity_ratio(T, 1.0, p.P_atm))
    d = hs - ha
    if np.any(d <= 0):
        return None
    f = p.cpw / d
    Mec = np.concatenate([[0.0], np.cumsum(0.5 * (f[1:] + f[:-1]) * np.diff(T))])
    z = Mec / Mec[-1]
    hfg = 2501.0 - 2.361 * (To + Tw_in) / 2.0
    q_lat = min(w["m_evap"] * hfg, w["Q_reject"])
    return dict(z=z, h=z * p.fill_height, T=T, ha=ha, hs=hs, d=d, Q_latent=q_lat,
                Q_sens=w["Q_reject"] - q_lat, tower=w)


# ----------------------------------------------------------------------------- loop with basin
def _smooth(t, T):
    """Smoothstep ramp 0 -> 1 over T seconds (T <= 0: already 1)."""
    if T <= 0:
        return 1.0
    x = min(max(t / T, 0.0), 1.0)
    return x * x * (3.0 - 2.0 * x)


def _idle_tower(Tb, u, p):
    Twb = wet_bulb(u.Tdb, u.RH(p), p.P_atm)
    ha_in = float(moist_air_h(u.Tdb, humidity_ratio(u.Tdb, u.RH(p), p.P_atm)))
    return dict(Tw_out=Tb, m_evap=0.0, Q_reject=0.0, range=0.0, approach=float("nan"), Twb=Twb,
                Tao=u.Tdb, effectiveness=0.0, ha_in=ha_in, ha_out=ha_in, Me=0.0)


def loop_algebraic(M, Tb, u: Inputs, p: Params, t: float = 1e9) -> dict:
    """Instantaneous loop quantities. t [s] only matters when the startup ramps are enabled."""
    L = u.L if u.pump_on else 0.0
    fan = 1.0 if u.fan_ramp_s <= 0 else 0.1 + 0.9 * _smooth(t, u.fan_ramp_s)     # 10 % natural draft at start
    G = u.G * fan
    rl = _smooth(t, u.load_ramp_s)
    if L > 1e-6:
        if u.mode == "fixed_T":
            Thot = u.Thot if u.load_ramp_s <= 0 else u.Tdb + (u.Thot - u.Tdb) * rl
        else:
            Thot = Tb + u.Q_load * rl / (L * p.cpw)
        tw = merkel_tower(Thot, L, G, u.Tdb, u.RH(p), u.KaVL, p)
        Qload = L * p.cpw * (Thot - Tb)
    else:
        Thot, tw = Tb, _idle_tower(Tb, u, p)
        Qload = 0.0 if u.mode == "fixed_T" else u.Q_load * rl
    mu = min(max(p.Kp_makeup * (p.M_set - M), 0.0), p.mu_max) if u.makeup_auto else 0.0
    bd = tw["m_evap"] / (max(u.COC, 1.5) - 1.0)
    return dict(L=L, G=G, Thot=Thot, tw=tw, Q_load=Qload, m_mu=mu, m_bd=bd, m_evap=tw["m_evap"],
                P_fan=p.P_fan_ref * (G / p.G_ref) ** 3,
                P_pump=L * p.g * p.pump_head / p.pump_eta / 1000.0)


def _rhs(t, x, u, p):
    M, Tb = x
    a = loop_algebraic(M, Tb, u, p, t)
    dM = a["m_mu"] - a["m_evap"] - a["m_bd"]
    dTb = ((a["L"] - a["m_evap"]) * (a["tw"]["Tw_out"] - Tb) + a["m_mu"] * (p.T_makeup - Tb)) / M
    return [dM, dTb]


_SERIES = ["Thot", "Tout", "Twb", "Tao", "range", "approach", "effectiveness", "m_evap", "m_mu", "m_bd",
           "P_fan", "P_pump", "Q_load", "Q_reject", "ha_in", "ha_out", "L", "G", "Me"]


def run_loop(u: Inputs, p: Params, x0, t_end, n=241, rtol=1e-6) -> dict:
    """Integrate the basin ODE and return time histories (t in s)."""
    sol = solve_ivp(_rhs, (0.0, t_end), x0, args=(u, p), method="RK45", rtol=rtol,
                    atol=[1e-6, 1e-9], dense_output=True)
    t = np.linspace(0.0, t_end, n)
    X = sol.sol(t)
    res = {"t": t, "M": X[0], "Tb": X[1]}
    for k in _SERIES:
        res[k] = np.zeros(n)
    for i in range(n):
        a = loop_algebraic(X[0, i], X[1, i], u, p, t[i])
        w = a["tw"]
        res["Thot"][i], res["Tout"][i], res["Twb"][i], res["Tao"][i] = a["Thot"], w["Tw_out"], w["Twb"], w["Tao"]
        res["range"][i], res["approach"][i], res["effectiveness"][i] = w["range"], w["approach"], w["effectiveness"]
        res["m_evap"][i], res["m_mu"][i], res["m_bd"][i] = a["m_evap"], a["m_mu"], a["m_bd"]
        res["P_fan"][i], res["P_pump"][i], res["Q_load"][i] = a["P_fan"], a["P_pump"], a["Q_load"]
        res["Q_reject"][i], res["ha_in"][i], res["ha_out"][i] = w["Q_reject"], w["ha_in"], w["ha_out"]
        res["L"][i], res["G"][i], res["Me"][i] = a["L"], a["G"], w["Me"]
    return res


def balances(res: dict, p: Params) -> dict:
    """Mass and energy conservation residuals of a run (trapezoid rule on the output grid)."""
    t = res["t"]
    dM_state = res["M"][-1] - res["M"][0]
    dM_flows = trapz(res["m_mu"] - res["m_evap"] - res["m_bd"], t)
    E = res["M"] * p.cpw * res["Tb"]
    dE_flows = trapz(res["Q_load"] - res["Q_reject"] + res["m_mu"] * p.cpw * p.T_makeup
                            - res["m_bd"] * p.cpw * res["Tb"], t)
    return dict(mass_residual_kg=dM_state - dM_flows,
                mass_residual_rel=(dM_state - dM_flows) / max(trapz(res["m_evap"], t), 1e-12),
                energy_residual_kJ=(E[-1] - E[0]) - dE_flows,
                energy_residual_rel=((E[-1] - E[0]) - dE_flows) / max(trapz(res["Q_load"], t), 1e-12))


def steady_state(u: Inputs, p: Params) -> dict:
    """Steady basin temperature and all flows for fixed inputs (algebraic solve)."""
    lo = wet_bulb(u.Tdb, u.RH(p), p.P_atm) + 0.06
    hi = 60.0

    def resid(Tb):
        a = loop_algebraic(p.M_set, Tb, u, p)
        return (a["Q_load"] + (a["m_evap"] + a["m_bd"]) * p.cpw * p.T_makeup
                - a["m_bd"] * p.cpw * Tb - a["tw"]["Q_reject"])
    note = ""
    try:
        if resid(lo) <= 0:
            Tb, note = lo, "load below tower resolution"
        elif resid(hi) > 0:
            return dict(ok=False, note="overload: tower cannot reject the load")
        else:
            Tb = brentq(resid, lo, hi)
    except Exception as exc:                        # outside model range
        return dict(ok=False, note=f"solver failed ({exc})")
    a = loop_algebraic(p.M_set, Tb, u, p)
    w = a["tw"]
    return dict(ok=True, note=note, Tb=Tb, Thot=a["Thot"], Tout=w["Tw_out"], Twb=w["Twb"], Tao=w["Tao"],
                approach=w["approach"], range=w["range"], effectiveness=w["effectiveness"],
                m_evap=a["m_evap"], m_bd=a["m_bd"], m_mu=a["m_evap"] + a["m_bd"], P_fan=a["P_fan"],
                P_pump=a["P_pump"], Q_reject=w["Q_reject"], Q_load=a["Q_load"], G=a["G"], L=a["L"],
                duty_MW=a["L"] * p.cpw * (a["Thot"] - w["Tw_out"]) / 1000.0, RH=u.RH(p))


def sweep_LG(u: Inputs, p: Params, lgs=None):
    """Cold-water temperature versus L/G for the given inputs."""
    lgs = np.linspace(0.3, 3.0, 40) if lgs is None else np.asarray(lgs)
    Thot = u.Thot
    out = []
    for lg in lgs:
        try:
            out.append(merkel_tower(Thot, u.L, u.L / lg, u.Tdb, u.RH(p), u.KaVL, p)["Tw_out"])
        except Exception:
            out.append(float("nan"))
    return lgs, np.array(out)


def design_window(s: dict, u: Inputs) -> list[str]:
    """Rule-of-thumb check (my own limits)."""
    msg = []
    if s["approach"] < 2.8:
        msg.append(f"Approach {s['approach']:.1f} K is below the usual 2.8 K minimum (very large tower).")
    if u.LG < 0.5 or u.LG > 2.0:
        msg.append(f"L/G = {u.LG:.2f} is outside the usual 0.5 to 2.0 range.")
    if s["range"] < 1.0:
        msg.append("Range below 1 K: almost no cooling duty.")
    return msg
