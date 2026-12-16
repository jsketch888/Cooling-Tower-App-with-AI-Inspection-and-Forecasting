"""Physics-informed loss terms (differentiable, PyTorch).

Each term is a residual of a physical law evaluated on the network's de-normalised predictions and the known
forecast-hour conditions (dry bulb, RH, wet bulb, hot-water temperature, water flow, fan speed):

  energy        Q_reject = L cp (T_hot - T_out)                                  energy conservation (water side)
  approach      approach = T_out - T_wb                                         definition
  effectiveness eff = (T_hot - T_out) / (T_hot - T_wb)                          definition
  second_law    T_wb <= T_out <= T_hot                                          water cannot be cooled below wet bulb
  air_capacity  Q_reject <= G_max (h_sat(T_hot) - h_air,in(T_db, RH))          heat & mass transfer limit: exit air
                                                                                at most saturated at T_hot (Merkel)
  psychrometric T_wb from (T_db, RH) satisfies the wet-bulb equation          psychrometric relationship
  fan_law       P_ref s^3 + P_pump(L) <= energy <= degraded upper bound        fan affinity law + pump power
  degradation   forecast degradation ~ 1 - weighted health of the health head   consistency between heads

Psychrometrics use the same Hyland-Wexler saturation pressure as engine.py, written in torch.
"""
from __future__ import annotations

import torch
from torch.nn import functional as F

from ai_lab import config as C

IDX = {k: i for i, k in enumerate(C.TARGETS)}
EX = {k: i for i, k in enumerate(C.EXOG)}
W_HEALTH = torch.tensor([0.35, 0.35, 0.1, 0.2])
TERMS = ["energy", "approach", "effectiveness", "second_law", "air_capacity", "psychrometric", "fan_law",
         "degradation"]


def psat(T):
    Tk = T + 273.15
    lnp = (-5.8002206e3 / Tk + 1.3914993 - 4.8640239e-2 * Tk + 4.1764768e-5 * Tk ** 2
           - 1.4452093e-8 * Tk ** 3 + 6.5459673 * torch.log(Tk))
    return torch.exp(lnp) / 1000.0


def humidity_ratio(T, RH, P=C.P_ATM):
    pv = RH * psat(T)
    return 0.621945 * pv / (P - pv)


def enthalpy(T, W):
    return 1.006 * T + W * (2501.0 + 1.86 * T)


def wetbulb_residual(Tdb, RH, Twb, P=C.P_ATM):
    """Psychrometric wet-bulb equation residual (humidity ratio from wet bulb minus from RH)."""
    W = humidity_ratio(Tdb, RH, P)
    Ws = humidity_ratio(Twb, torch.ones_like(Twb), P)
    W_wb = ((2501.0 - 2.326 * Twb) * Ws - 1.006 * (Tdb - Twb)) / (2501.0 + 1.86 * Tdb - 4.186 * Twb)
    return W_wb - W


def residuals(pred, exog, health=None):
    """pred [B,H,6] de-normalised targets, exog [B,H,6] raw future conditions. Returns dict of residual tensors
    in natural units scaled to O(1)."""
    Tout, eff, app, Q, E, deg = (pred[..., IDX[k]] for k in C.TARGETS)
    Tdb, RH, Twb, Thot, L, fs = (exog[..., EX[k]] for k in C.EXOG)
    r = {}
    r["energy"] = (Q - L * C.CPW * (Thot - Tout) / 1000.0) / 1.0                         # MW
    r["approach"] = app - (Tout - Twb)                                                    # K
    r["effectiveness"] = (eff - (Thot - Tout) / (Thot - Twb).clamp_min(0.5)) * 10.0       # 0.1 -> 1
    r["second_law"] = F.relu(Twb - Tout) + F.relu(Tout - Thot)                            # K
    ha_in = enthalpy(Tdb, humidity_ratio(Tdb, RH))
    hs_hot = enthalpy(Thot, humidity_ratio(Thot, torch.ones_like(Thot)))
    q_max = C.G_DESIGN * fs * (hs_hot - ha_in) / 1000.0                                  # MW
    r["air_capacity"] = F.relu(Q - q_max)
    r["psychrometric"] = wetbulb_residual(Tdb, RH, Twb) * 1000.0                          # g/kg
    p_pump = L * C.GRAV * C.PUMP_HEAD / C.PUMP_ETA / 1000.0
    lo = C.P_FAN_REF * fs ** 3 + p_pump
    hi = C.P_FAN_REF * fs ** 3 * 1.35 + p_pump * 1.6
    r["fan_law"] = (F.relu(lo - E) + F.relu(E - hi)) / 10.0                               # 10 kW
    if health is not None:
        w = W_HEALTH.to(health.device)
        r["degradation"] = (deg[:, 0] - (1.0 - (health * w).sum(-1))) * 10.0
    return r


def physics_loss(pred, exog, health=None, weights=None):
    r = residuals(pred, exog, health)
    weights = weights or {}
    parts = {k: (v ** 2).mean() for k, v in r.items()}
    total = sum(weights.get(k, 1.0) * v for k, v in parts.items())
    return total, {k: float(v.detach()) for k, v in parts.items()}
