"""Operations missions: performance optimisation and failure diagnosis (no UI code).

Everything is computed with the steady-state loop solver in engine.py, at a fixed process heat load
(the plant keeps producing heat; the tower decides how cold the water comes back).
Prices, limits, equipment ratings and sensor scales below are ASSUMED example values.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
import math
import numpy as np
from scipy.optimize import brentq

from engine import Inputs, Params, steady_state, rh_from_wetbulb

# ----------------------------------------------------------------------------- plant and prices (ASSUMED)
Q_LOAD = 9400.0          # kW process heat load
L_DESIGN = 225.0         # kg/s circulating water
G_DESIGN = 187.5         # kg/s dry air at 100 % fan speed (one cell)
FAN_RPM = 180.0          # rpm at 100 % speed
KAVL_DESIGN = 2.1
COC_SCALE = 6.0          # above this the water scales the fill
PRICE_KWH = 0.12         # $/kWh
PRICE_WATER = 2.50       # $/m3 makeup
PRICE_SEWER = 1.50       # $/m3 blowdown
COLD_LIMIT = 28.0        # C, process cold-water limit (optimisation)
HOT_LIMIT = 40.0         # C, process return-water limit (heat-exchanger design)
NATURAL_DRAFT = 0.15     # airflow fraction with the fan stopped


def fouled_kavl(kavl: float, coc: float) -> float:
    """Scaling penalty: every cycle above 6 removes 8 % of the fill capability (ASSUMED)."""
    return kavl * max(1.0 - 0.08 * max(coc - COC_SCALE, 0.0), 0.3)


def operate(Tdb, Twb, L, fan, kavl=KAVL_DESIGN, coc=4.0, Q=Q_LOAD, p: Params = Params(), cells=1, fan_power_scale=1.0):
    """Steady operating point plus the business numbers. fan = speed fraction (0..1.1)."""
    Twb = min(Twb, Tdb)
    f = max(fan, NATURAL_DRAFT)                         # a stopped fan still leaves some natural draft
    G = G_DESIGN * f * cells
    u = Inputs(Tdb=Tdb, Twb=Twb, L=L, LG=L / G, KaVL=fouled_kavl(kavl, coc), COC=coc, mode="fixed_Q", Q_load=Q)
    s = steady_state(u, p)
    if not s["ok"]:
        return dict(ok=False, note=s["note"], fan=fan, L=L, coc=coc)
    P_fan = cells * p.P_fan_ref * (G / cells / p.G_ref) ** 3 * fan_power_scale if fan > NATURAL_DRAFT else 0.0
    P_tot = P_fan + s["P_pump"]
    mu_m3h = s["m_mu"] * 3.6                            # kg/s -> m3/h
    bd_m3h = s["m_bd"] * 3.6
    cost = P_tot * PRICE_KWH + mu_m3h * PRICE_WATER + bd_m3h * PRICE_SEWER
    return dict(ok=True, fan=fan, L=L, coc=coc, Tcold=s["Tout"], Thot=s["Thot"], Twb=s["Twb"], Tdb=Tdb,
                approach=s["approach"], range=s["range"], eff=s["effectiveness"], P_fan=P_fan, P_pump=s["P_pump"],
                P_tot=P_tot, water_m3h=mu_m3h, bd_m3h=bd_m3h, evap=s["m_evap"], makeup=s["m_mu"], bd=s["m_bd"],
                cost_h=cost, G=G, RH=s["RH"], Q=s["Q_reject"], kw_per_mw=P_tot / (Q / 1000.0))


# ----------------------------------------------------------------------------- 1. balance sandbox
BAL_WEATHER = dict(Tdb=30.0, Twb=22.0)
# Scoring ranges (best, worst) for the four objectives
BAL_RANGE = dict(eff=(0.80, 0.45), P_tot=(40.0, 210.0), water_m3h=(14.0, 40.0), cost_h=(45.0, 150.0))


def _lin(x, best, worst):
    return float(np.clip((x - worst) / (best - worst), 0.0, 1.0))


def balance_score(r: dict, weights: dict) -> dict:
    """0-100 sub-scores and a weighted total; missing the cold-water limit caps the total at 40."""
    sub = {k: 100 * _lin(r[k], *BAL_RANGE[k]) for k in BAL_RANGE}
    wsum = sum(weights.values()) or 1.0
    total = sum(sub[k] * weights[k] for k in sub) / wsum
    ok_cold, ok_hot, ok_scale = r["Tcold"] <= COLD_LIMIT, r["Thot"] <= HOT_LIMIT, r["coc"] <= COC_SCALE
    if not (ok_cold and ok_hot):
        total = min(total, 40.0)
    return dict(sub=sub, total=total, ok_cold=ok_cold, ok_hot=ok_hot, ok_scale=ok_scale)


def fan_sweep(L, coc, kavl=KAVL_DESIGN, w=BAL_WEATHER, fans=None):
    fans = np.linspace(0.3, 1.0, 15) if fans is None else fans
    rows = [operate(w["Tdb"], w["Twb"], L, f, kavl, coc) for f in fans]
    return [r for r in rows if r["ok"]]


# ----------------------------------------------------------------------------- 2. optimisation challenge
BASELINE = dict(fan=1.0, L=L_DESIGN, coc=4.0)
OPT_TARGET_CUT = 0.60    # cut fan power by at least 60 % (fan speed alone cannot do it within the limits)


@lru_cache(maxsize=1)
def opt_baseline():
    return operate(BAL_WEATHER["Tdb"], BAL_WEATHER["Twb"], **BASELINE)


def evaluate_optimisation(r: dict) -> dict:
    b = opt_baseline()
    cut = 1.0 - r["P_fan"] / b["P_fan"]
    rules = [(f"Cold water <= {COLD_LIMIT:.1f} C (process limit)", r["Tcold"] <= COLD_LIMIT),
             (f"Return water <= {HOT_LIMIT:.1f} C (heat-exchanger limit)", r["Thot"] <= HOT_LIMIT),
             (f"Fan power cut by >= {100 * OPT_TARGET_CUT:.0f} % (baseline {b['P_fan']:.0f} kW)", cut >= OPT_TARGET_CUT),
             ("Total electrical power below baseline", r["P_tot"] < b["P_tot"]),
             (f"Cycles of concentration <= {COC_SCALE:.0f} (scaling limit)", r["coc"] <= COC_SCALE)]
    saved = (b["cost_h"] - r["cost_h"]) * 8760
    return dict(rules=rules, complete=all(ok for _, ok in rules), cut=cut, saved_per_year=saved, base=b)


# ----------------------------------------------------------------------------- 3. expert engineer: a day of weather
FILLS = {  # name: (KaV/L, capital cost spread per day $)
    "Standard splash fill (KaV/L 1.6)": (1.6, 0.0),
    "Film fill (KaV/L 2.1)": (2.1, 45.0),
    "High-efficiency film fill (KaV/L 2.6)": (2.6, 110.0),
}
VFD_COST_DAY = 30.0       # $/day, variable-frequency drive
PENALTY_HOUR = 400.0      # $ lost production for each hour above the cold-water limit
EXPERT_COLD_LIMIT = 29.0
EXPERT_HOT_LIMIT = 41.0
HOURS = np.arange(24)


def _cos(h, peak=15):
    return np.cos(2 * np.pi * (h - peak) / 24.0)


def weather(name: str):
    h = HOURS.astype(float)
    if name == "Hot humid summer day":
        Tdb, Twb = 28 + 5 * _cos(h), 22.5 + 1.5 * _cos(h)
    elif name == "Dry heat wave":
        Tdb, Twb = 33 + 8 * _cos(h), 20.0 + 2.5 * _cos(h)
    else:  # Afternoon storm front: muggy build-up, wet-bulb spike 13-17 h, then cooler air
        Tdb = 29 + 4 * _cos(h)
        Twb = 21.5 + 1.5 * _cos(h)
        spike = np.exp(-0.5 * ((h - 15) / 1.6) ** 2)
        Twb = Twb + 3.0 * spike
        Tdb = np.where(h >= 17, Tdb - 3.0, Tdb)
    Twb = np.minimum(Twb, Tdb - 0.3)
    return Tdb, Twb


WEATHERS = ["Hot humid summer day", "Dry heat wave", "Afternoon storm front"]
BLOCKS = ["00-06 h", "06-12 h", "12-18 h", "18-24 h"]


def _min_fan_for(Tdb, Twb, L, kavl, coc, setpoint, fmin):
    """Lowest fan speed that holds the cold water at the setpoint (VFD controller)."""
    def g(f):
        r = operate(Tdb, Twb, L, f, kavl, coc)
        return (r["Tcold"] if r["ok"] else 99.0) - setpoint
    if g(fmin) <= 0:
        return fmin
    if g(1.0) > 0:
        return 1.0
    return brentq(g, fmin, 1.0, xtol=0.004)


@dataclass(frozen=True)
class ExpertDesign:
    fill: str
    L: float
    coc: float
    control: str                    # "fixed", "schedule", "vfd"
    fan_fixed: float = 1.0
    schedule: tuple = (1.0, 1.0, 1.0, 1.0)
    setpoint: float = 28.5
    fan_min: float = 0.3


def run_day(wname: str, d: ExpertDesign) -> dict:
    Tdb, Twb = weather(wname)
    kavl, capex = FILLS[d.fill]
    rows = []
    for h in HOURS:
        if d.control == "fixed":
            f = d.fan_fixed
        elif d.control == "schedule":
            f = d.schedule[h // 6]
        else:
            f = _min_fan_for(Tdb[h], Twb[h], d.L, kavl, d.coc, d.setpoint, d.fan_min)
        r = operate(Tdb[h], Twb[h], d.L, f, kavl, d.coc)
        if not r["ok"]:
            r = dict(ok=False, fan=f, Tcold=60.0, Thot=60.0, P_tot=0.0, P_fan=0.0, water_m3h=0.0, cost_h=0.0, Twb=Twb[h], Tdb=Tdb[h])
        rows.append(r)
    viol = [h for h, r in zip(HOURS, rows) if r["Tcold"] > EXPERT_COLD_LIMIT + 1e-6 or r["Thot"] > EXPERT_HOT_LIMIT + 1e-6]
    energy = sum(r["P_tot"] for r in rows)                 # kWh over the day (1 h steps)
    water = sum(r["water_m3h"] for r in rows)
    op_cost = sum(r["cost_h"] for r in rows)
    fixed = capex + (VFD_COST_DAY if d.control == "vfd" else 0.0)
    total = op_cost + fixed + PENALTY_HOUR * len(viol)
    return dict(rows=rows, Tdb=Tdb, Twb=Twb, violations=viol, energy_kwh=energy, water_m3=water,
                op_cost=op_cost, fixed_cost=fixed, penalty=PENALTY_HOUR * len(viol), total=total,
                scaling=d.coc > COC_SCALE)


def search_benchmark(wname: str) -> tuple:
    """A good engineer's answer, found by a small search (VFD control, every fill, a few flows).
    Takes about 10 s, so the results are stored in BENCHMARK; tests check they still agree."""
    best = None
    for fill in FILLS:
        for L in (170.0, 195.0, 225.0):
            d = ExpertDesign(fill=fill, L=L, coc=6.0, control="vfd", setpoint=EXPERT_COLD_LIMIT - 0.15, fan_min=0.3)
            r = run_day(wname, d)
            if not r["violations"] and (best is None or r["total"] < best[1]["total"]):
                best = (d, r)
    return best[0], best[1]["total"]


BENCHMARK = {   # weather -> (fill, flow kg/s, daily total $), from search_benchmark
    "Hot humid summer day": ("Film fill (KaV/L 2.1)", 195.0, 1273.4),
    "Dry heat wave": ("Film fill (KaV/L 2.1)", 195.0, 1304.7),
    "Afternoon storm front": ("High-efficiency film fill (KaV/L 2.6)", 195.0, 1319.2),
}


def grade(day: dict, bench_total: float) -> tuple[str, str]:
    if day["violations"]:
        return "F", f"The process ran too hot for {len(day['violations'])} h. Meet the limit every hour first."
    if day["scaling"]:
        return "D", "Cycles above 6 scale the fill. Cheap today, a cleaning bill next month."
    ratio = day["total"] / bench_total
    for g, lim, msg in (("A", 1.03, "Expert level: within 3 % of the benchmark design."),
                        ("B", 1.10, "Good design, within 10 % of the benchmark."),
                        ("C", 1.25, "Works, but money is being left on the table.")):
        if ratio <= lim:
            return g, msg
    return "D", "Meets the limit, but costs far more than it needs to."


# ----------------------------------------------------------------------------- 4. failure modes
NORMAL = dict(Tdb=30.0, Twb=22.0, L=L_DESIGN, fan=1.0, kavl=KAVL_DESIGN, coc=4.0)


@dataclass(frozen=True)
class Fault:
    key: str
    name: str
    call: str                                   # what the operator reports
    proc: dict = field(default_factory=dict)    # changes to the operating point
    sensors: dict = field(default_factory=dict) # sensor multipliers / overrides
    fix: str = ""
    explain: str = ""


FAULTS = [
    Fault("fan_trip", "Fan failure (motor tripped)",
          "High cold-water alarm. The water coming back to the plant is climbing fast.",
          proc=dict(fan=0.0), sensors=dict(fan_vib=0.2),
          fix="Reset the motor overload, find the trip cause and restart the fan",
          explain="Fan speed and motor current read zero: the tower is running on natural draft only."),
    Fault("fan_belt", "Fan drive wear (belt slip / gearbox)",
          "Cold water has crept up over the week. Maintenance hears a squeal from the fan deck.",
          proc=dict(fan=0.72), sensors=dict(fan_vib=4.5, motor_frac=0.62),
          fix="Re-tension or replace the belts and service the gearbox",
          explain="The motor is commanded to 100 % but the fan turns at about 72 % speed with high vibration."),
    Fault("fill_block", "Blocked fill (debris / biofouling)",
          "Cold water is high even though the fan and pump look normal.",
          proc=dict(kavl_mult=0.6, fan=0.88), sensors=dict(dp_mult=2.1, motor_frac=0.97),
          fix="Clean or replace the blocked fill packs and dose biocide",
          explain="Air-side pressure drop across the fill has doubled and airflow fell: the fill passages are choked."),
    Fault("low_flow", "Low water flow (clogged suction strainer)",
          "Return water to the plant is unusually hot and the flow meter looks low.",
          proc=dict(L_mult=0.55), sensors=dict(strainer=48.0, pump_p_mult=0.9),
          fix="Clean the pump suction strainer",
          explain="Strainer differential pressure is six times normal while the pump itself is healthy (no vibration)."),
    Fault("pump", "Pump malfunction (worn impeller / cavitation)",
          "The circulating pump sounds like gravel and the return water is hot.",
          proc=dict(L_mult=0.7), sensors=dict(pump_p_mult=0.62, pump_vib=4.0, pump_kw_mult=0.95),
          fix="Switch to the standby pump and rebuild the impeller",
          explain="Flow and discharge pressure are both low while the pump still draws nearly full power and vibrates: "
                  "the pump is not converting power into head. The strainer is clean."),
    Fault("humid", "High ambient humidity (equipment healthy)",
          "Muggy day. Cold water is over the limit and operators suspect the tower is broken.",
          proc=dict(Twb=26.8, Tdb=30.0), sensors={},
          fix="Bring the standby tower cell online to add air and fill",
          explain="Every equipment reading is normal; the wet bulb is 26.8 C. A wet tower cannot cool below the "
                  "wet bulb, so the only cure is more tower: put the second cell in service."),
    Fault("scaling", "Excessive scaling (blowdown valve stuck shut)",
          "White crust on the fill and basin walls; cold water slowly rising.",
          proc=dict(coc=9.0, kavl_mult=0.85), sensors=dict(bd_zero=True),
          fix="Free the blowdown valve, restore water treatment and descale the fill",
          explain="Conductivity is over twice normal and blowdown reads zero: the dissolved solids are concentrating "
                  "and depositing scale on the fill."),
    Fault("nozzle", "Clogged spray nozzles",
          "Dry patches visible in the fill from the access door; hot-water basin overflowing at one corner.",
          proc=dict(kavl_mult=0.68, L_mult=0.94), sensors=dict(pump_p_mult=1.2, overflow=True),
          fix="Clean or replace the blocked distribution nozzles",
          explain="Pump discharge pressure is up with slightly less flow and the distribution basin overflows: "
                  "water is not getting through the nozzles, so part of the fill runs dry."),
    Fault("drift", "Damaged drift eliminators",
          "Cars in the car park are spotted with water and the makeup meter is running high.",
          proc={}, sensors=dict(drift_mult=25.0),
          fix="Re-seat or replace the damaged drift eliminator panels",
          explain="Thermal performance is normal but drift loss is 25 times normal and makeup is up: droplets "
                  "are escaping with the exhaust air."),
    Fault("makeup", "Makeup valve stuck closed",
          "Low basin level alarm. Pump suction pressure is drifting down.",
          proc={}, sensors=dict(makeup_zero=True, level=38.0),
          fix="Open the makeup bypass and repair the makeup valve",
          explain="Makeup flow is zero while the tower still evaporates, so the basin level falls; "
                  "left alone the pump will lose suction."),
]
FAULT_BY_KEY = {f.key: f for f in FAULTS}
DECOY_FIXES = ["Raise the cycles of concentration to save water", "Reduce the fan speed to cut energy",
               "Increase the process heat load set-point", "Add more water treatment chemical only"]


def all_fixes():
    return sorted([f.fix for f in FAULTS] + DECOY_FIXES)


def _state(fault: Fault | None, fixed: bool):
    s = dict(NORMAL)
    cells, sens = 1, {}
    if fault is not None and not fixed:
        pr = fault.proc
        s["Tdb"], s["Twb"] = pr.get("Tdb", s["Tdb"]), pr.get("Twb", s["Twb"])
        s["fan"] = pr.get("fan", s["fan"])
        s["kavl"] *= pr.get("kavl_mult", 1.0)
        s["L"] *= pr.get("L_mult", 1.0)
        s["coc"] = pr.get("coc", s["coc"])
        sens = fault.sensors
    elif fault is not None and fault.key == "humid":    # fixed: weather stays, second cell in service
        s["Tdb"], s["Twb"] = fault.proc["Tdb"], fault.proc["Twb"]
        cells = 2
    return s, cells, sens


def sensors(fault: Fault | None, fixed: bool = False, p: Params = Params()) -> dict:
    """Control-room readings for the normal plant, the faulted plant, or the plant after the fix."""
    s, cells, x = _state(fault, fixed)
    r = operate(s["Tdb"], s["Twb"], s["L"], s["fan"], s["kavl"], s["coc"], cells=cells, p=p)
    if not r["ok"]:
        raise ValueError(r["note"])
    motor_kw = r["P_fan"] if "motor_frac" not in x else p.P_fan_ref * cells * x["motor_frac"]
    amps = motor_kw * 1000.0 / (math.sqrt(3) * 460.0 * 0.86)
    G_frac = r["G"] / (G_DESIGN * cells)
    dp = 125.0 * G_frac ** 2 * x.get("dp_mult", 1.0)
    pump_p = 196.0 * (s["L"] / L_DESIGN) ** 2 * 0.3 + 196.0 * 0.7
    pump_p *= x.get("pump_p_mult", 1.0)
    level = x.get("level", 72.0)
    makeup = 0.0 if x.get("makeup_zero") else r["makeup"]
    bd = 0.0 if x.get("bd_zero") else r["bd"]
    drift = 0.0002 * s["L"] * x.get("drift_mult", 1.0)
    if makeup > 0:
        makeup += drift                                  # makeup also replaces the drift
    return {
        "Cold water temperature [C]": r["Tcold"],
        "Hot (return) water temperature [C]": r["Thot"],
        "Ambient dry bulb [C]": s["Tdb"],
        "Ambient wet bulb [C]": r["Twb"],
        "Relative humidity [%]": 100 * r["RH"],
        "Approach [K]": r["approach"],
        "Fan speed [rpm]": FAN_RPM * (s["fan"] if s["fan"] > NATURAL_DRAFT else 0.0),
        "Fan motor power [kW]": motor_kw,
        "Fan motor current [A]": amps,
        "Fan vibration [mm/s]": 1.8 * (s["fan"] > NATURAL_DRAFT) + x.get("fan_vib", 0.0),
        "Fill air pressure drop [Pa]": dp,
        "Circulating water flow [kg/s]": s["L"],
        "Pump discharge pressure [kPa]": pump_p,
        "Pump power [kW]": (L_DESIGN * p.g * p.pump_head / p.pump_eta / 1000.0 * x["pump_kw_mult"]
                            if "pump_kw_mult" in x else r["P_pump"]),
        "Pump vibration [mm/s]": 2.2 + x.get("pump_vib", 0.0),
        "Suction strainer dP [kPa]": x.get("strainer", 8.0),
        "Hot-water basin": "OVERFLOWING" if x.get("overflow") else "normal",
        "Basin level [%]": level,
        "Makeup flow [kg/s]": makeup,
        "Blowdown flow [kg/s]": bd,
        "Conductivity [uS/cm]": 380.0 * s["coc"],
        "Drift loss [kg/s]": drift,
        "Tower cells in service": cells,
    }


def suspicious(cur: dict, ref: dict, tol=0.12) -> list[str]:
    """Readings that differ from normal by more than tol (used for the 'hint')."""
    out = []
    for k, v in cur.items():
        r = ref[k]
        if isinstance(v, str):
            if v != r:
                out.append(k)
        elif abs(v - r) > tol * max(abs(r), 1.0):
            out.append(k)
    return out


def score_fault(wrong_dx: int, wrong_fix: int, hints: int) -> int:
    return max(100 - 25 * wrong_dx - 20 * wrong_fix - 10 * hints, 0)
