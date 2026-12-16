"""Numbers handed to the browser visualisations (anatomy view and transient view)."""
from __future__ import annotations

import json
import numpy as np

from engine import Inputs, Params, steady_state, tower_profile


def _lst(a):
    return [float(x) for x in np.asarray(a)]


def tower_data(u: Inputs, p: Params = Params(), Tb: float | None = None, M_basin: float | None = None) -> dict:
    """Operating point for the anatomy figure (steady design point of u)."""
    s = steady_state(u, p)
    if not s["ok"]:
        return None
    pr = tower_profile(s["Thot"], u.L, u.G, u.Tdb, u.RH(p), u.KaVL, p)
    if pr is None:
        return None
    w = pr["tower"]
    return dict(
        Tdb=u.Tdb, Twb=u.Twb, RH_in=u.RH(p), RH_out=1.0, Thot=s["Thot"], Tout=s["Tout"], Tb=s["Tb"] if Tb is None else Tb,
        Tao=s["Tao"], L=u.L, G=u.G, m_evap=s["m_evap"], m_mu=s["m_mu"], m_bd=s["m_bd"], Q_MW=w["Q_reject"] / 1000.0,
        latent=pr["Q_latent"] / w["Q_reject"], P_fan=s["P_fan"], P_pump=s["P_pump"], eff=s["effectiveness"], KaVL=u.KaVL,
        approach=s["approach"], range=s["range"], M_basin=p.M_set if M_basin is None else M_basin,
        profile=dict(h=_lst(pr["h"]), T=_lst(pr["T"]), ha=_lst(pr["ha"])))


def tower3d_data(u: Inputs, p: Params = Params(), rpm: float | None = None) -> dict:
    """Operating point for the interactive 3D tower (Design module): tower_data plus fan speed and L/G."""
    d = tower_data(u, p)
    if d is None:
        return None
    d.update(Twb=min(u.Twb, u.Tdb), LG=u.LG, rpm=p.fan_rpm_rated if rpm is None else float(rpm), rpm_rated=p.fan_rpm_rated,
             P_fan=d["P_fan"], fill_height=p.fill_height)
    return d


if __name__ == "__main__":
    print(json.dumps(tower_data(Inputs())))


def transient_data(u: Inputs, p: Params = Params(), tb0: float | None = None, dur_min: float = 90.0,
                   fan_ramp_s: float = 600.0, load_ramp_s: float = 600.0, n: int = 121, rows: int = 12) -> dict:
    """Startup run (starts from ambient, fan spins up, process warms up) sampled for the transient viewer."""
    from dataclasses import replace
    from engine import humidity_ratio, run_loop

    tb0 = u.Tdb if tb0 is None else tb0
    u2 = replace(u, fan_ramp_s=fan_ramp_s, load_ramp_s=load_ramp_s)
    res = run_loop(u2, p, [p.M_set, tb0], dur_min * 60.0, n=n, rtol=1e-6)
    heights = np.linspace(0.0, p.fill_height, rows)
    profT, profHa = [], []
    for i in range(n):
        pr = None
        if res["L"][i] > 1e-6:
            pr = tower_profile(res["Thot"][i], res["L"][i], res["G"][i], u.Tdb, u.RH(p), u.KaVL, p)
        if pr is None:
            profT.append([float(res["Tb"][i])] * rows)
            profHa.append([float(res["ha_in"][i])] * rows)
        else:
            profT.append(_lst(np.interp(heights, pr["h"], pr["T"])))
            profHa.append(_lst(np.interp(heights, pr["h"], pr["ha"])))
    wo = 1000.0 * np.asarray(humidity_ratio(res["Tao"], 1.0, p.P_atm))
    s = steady_state(u, p)
    final = dict(Thot=s["Thot"], Tout=s["Tout"], Tb=s["Tb"], Tao=s["Tao"],
                 Wo=float(1000.0 * humidity_ratio(s["Tao"], 1.0, p.P_atm)), eff=100.0 * s["effectiveness"],
                 evap=s["m_evap"], Gp=100.0) if s["ok"] else None
    if final is None:
        return None
    allT = np.concatenate([np.asarray(profT).ravel(), res["Tb"], res["Tout"], res["Thot"]])
    return dict(t=_lst(res["t"] / 60.0), Thot=_lst(res["Thot"]), Tout=_lst(res["Tout"]), Tb=_lst(res["Tb"]),
                Tao=_lst(res["Tao"]), Wo=_lst(wo), eff=_lst(100.0 * res["effectiveness"]), evap=_lst(res["m_evap"]),
                Gp=_lst(100.0 * res["G"] / u.G), profT=profT, profHa=profHa, final=final,
                Tmin=float(np.floor(allT.min())), Tmax=float(np.ceil(allT.max())),
                evapMax=float(max(res["m_evap"].max(), final["evap"]) * 1.05), Tdb=u.Tdb, RH=u.RH(p))


def inject(html: str, start: str, end: str, obj) -> str:
    """Replace the JSON between two marker comments (plain string ops, no regex escapes)."""
    a, b = html.index(start) + len(start), html.index(end)
    return html[:a] + json.dumps(obj) + html[b:]
