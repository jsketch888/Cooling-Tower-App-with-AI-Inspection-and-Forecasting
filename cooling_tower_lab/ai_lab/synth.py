"""Synthetic dataset: engine-driven sensor histories with simulated degradation + procedural inspection images.

Nothing here is real plant data. Each "episode" is T_HIST + HORIZON hours of a tower whose fan, fill, drift
eliminator and basin degrade over time. Every hour is solved with the Merkel tower model in engine.py, then
degradation effects (lost airflow, lower Merkel number, extra pump head, drift losses) and sensor noise are applied.
An inspection image of the tower is rendered at the current hour (the last hour of history), with a pixel mask.

Run:  python -m ai_lab.synth --n 2400            (writes ai_lab/data/synthetic.npz)
"""
from __future__ import annotations

import argparse
import math
import multiprocessing as mp
import time
from dataclasses import dataclass, field

import numpy as np

import engine
from ai_lab import config as C

P = engine.Params()


# ----------------------------------------------------------------------------- degradation -> plant behaviour
def plant_step(Tdb, RH, Thot, L_cmd, fan_speed, h, rng=None):
    """One steady hour of the degraded tower. h = dict of component health in [0, 1].
    Returns true values (no sensor noise)."""
    hf, hl, hd, hb = h["fan"], h["fill"], h["drift"], h["basin"]
    L = L_cmd * (0.75 + 0.25 * hb)                                   # scaled strainer / basin restricts flow
    G = C.G_DESIGN * fan_speed * (0.55 + 0.45 * hf) * (0.9 + 0.1 * hl)  # worn fan + fouled fill lose airflow
    kav = C.KAVL_DESIGN * (0.45 + 0.55 * hl) * (0.85 + 0.15 * hb)     # fouling and scale cut transfer
    Twb = engine.wet_bulb(Tdb, RH, P.P_atm)
    Thot = max(Thot, Twb + 3.0)
    tw = engine.merkel_tower(Thot, L, G, Tdb, RH, kav, P)
    Tout = tw["Tw_out"]
    P_fan = C.P_FAN_REF * fan_speed ** 3 * (1.0 + 0.35 * (1.0 - hf))
    P_pump = L * C.GRAV * C.PUMP_HEAD / C.PUMP_ETA / 1000.0 * (1.0 + 0.6 * (1.0 - hb))
    drift = 0.0005 * L * (1.0 + 20.0 * (1.0 - hd))
    Q = L * C.CPW * (Thot - Tout) / 1000.0                           # MW, water-side energy balance
    deg = 1.0 - (0.35 * hf + 0.35 * hl + 0.1 * hd + 0.2 * hb)
    return dict(Tdb=Tdb, RH=RH, Twb=Twb, Thot=Thot, Tout=Tout, L=L, G=G, fan_speed=fan_speed, P_fan=P_fan,
                P_pump=P_pump, m_evap=tw["m_evap"] + drift, vibration=1.0 + 6.0 * (1.0 - hf) ** 1.5,
                dP_fill=120.0 * (G / C.G_DESIGN) ** 2 * (1.0 + 1.5 * (1.0 - hl)),
                effectiveness=(Thot - Tout) / max(Thot - Twb, 1e-6), approach=Tout - Twb, Q_reject=Q,
                energy=P_fan + P_pump, degradation=deg)


NOISE = dict(Tdb=0.2, RH=0.015, Twb=0.0, Thot=0.15, Tout=0.15, L=1.5, fan_speed=0.0, P_fan=1.5, P_pump=0.8,
             m_evap=0.08, vibration=0.25, dP_fill=3.0)


# ----------------------------------------------------------------------------- scenarios
@dataclass
class Scenario:
    """Everything that defines one episode. Times in hours, rates in health per day."""
    Tdb_mean: float = 28.0
    Tdb_amp: float = 5.0
    RH_mean: float = 0.55
    Thot_mean: float = 40.0
    L_mean: float = 225.0
    fan_speed: float = 0.9
    health0: dict = field(default_factory=lambda: {c: 1.0 for c in C.COMPONENTS})   # health at hour 0
    rates: dict = field(default_factory=lambda: {c: 0.0 for c in C.COMPONENTS})     # loss per day
    fault: tuple | None = None          # (component, hour, drop)  sudden fault
    future: dict = field(default_factory=dict)  # dTdb, dRH, dThot, dL, fan_speed  applied over the horizon
    seed: int = 0


def random_scenario(rng: np.random.Generator, seed: int) -> Scenario:
    healthy = rng.random() < 0.3
    h0, rates = {}, {}
    for c in C.COMPONENTS:
        h0[c] = 1.0 if healthy else float(np.clip(1.0 - rng.beta(1.3, 3.0) * 0.85, 0.2, 1.0))
        rates[c] = 0.0 if healthy else float(rng.choice([0.0, rng.uniform(0.0, 0.03)], p=[0.4, 0.6]))
    fault = None
    if not healthy and rng.random() < 0.2:
        fault = (str(rng.choice(C.COMPONENTS)), int(rng.integers(6, C.T_HIST - 2)), float(rng.uniform(0.1, 0.35)))
    fut = {}
    if rng.random() < 0.5:
        fut = dict(dTdb=float(rng.uniform(-4, 6)), dRH=float(rng.uniform(-0.15, 0.2)), dThot=float(rng.uniform(-2, 3)),
                   dL=float(rng.uniform(-30, 30)), fan_speed=float(rng.uniform(0.5, 1.0)))
    return Scenario(Tdb_mean=float(rng.uniform(8, 38)), Tdb_amp=float(rng.uniform(2, 8)),
                    RH_mean=float(rng.uniform(0.25, 0.85)), Thot_mean=float(rng.uniform(36, 46)),
                    L_mean=float(rng.uniform(170, 260)), fan_speed=float(rng.uniform(0.55, 1.0)),
                    health0=h0, rates=rates, fault=fault, future=fut, seed=seed)


def health_at(s: Scenario, t: float) -> dict:
    h = {}
    for c in C.COMPONENTS:
        v = s.health0[c] - s.rates[c] * t / 24.0
        if s.fault and s.fault[0] == c and t >= s.fault[1]:
            v -= s.fault[2]
        h[c] = float(np.clip(v, 0.15, 1.0))
    return h


def simulate(s: Scenario, noise=True, t0: int = 0):
    """Return (history[T_HIST, n_sensors] noisy, exog_future[HORIZON, n_exog], targets[HORIZON, n_targets],
    health_now[4], rates[4], truth list of dicts).
    t0 shifts the window forward in time (hours), which the live-plant stream uses; the default reproduces training."""
    rng = np.random.default_rng(s.seed + 7)
    n = C.T_HIST + C.HORIZON
    m = n + t0
    walk = np.cumsum(rng.normal(0, 0.15, m))[t0:]
    L_steps = s.L_mean + np.repeat(rng.normal(0, 8, m // 8 + 1), 8)[t0:t0 + n]
    fan_steps = np.clip(s.fan_speed + np.repeat(rng.normal(0, 0.05, m // 8 + 1), 8)[t0:t0 + n], 0.4, 1.0)
    rows = []
    for t in range(n):
        ph = 2 * math.pi * (t0 + t - 9) / 24.0
        Tdb = s.Tdb_mean + s.Tdb_amp * math.sin(ph) + walk[t]
        RH = s.RH_mean - 0.12 * (s.Tdb_amp / 8.0) * math.sin(ph) + rng.normal(0, 0.01)
        Thot = s.Thot_mean + 1.5 * math.sin(ph - 1.0) + rng.normal(0, 0.2)
        L, fs = L_steps[t], fan_steps[t]
        if t >= C.T_HIST and s.future:                      # scenario over the forecast horizon
            k = min((t - C.T_HIST + 1) / 4.0, 1.0)          # ramps in over 4 h
            Tdb += k * s.future.get("dTdb", 0.0)
            RH += k * s.future.get("dRH", 0.0)
            Thot += k * s.future.get("dThot", 0.0)
            L += k * s.future.get("dL", 0.0)
            if "fan_speed" in s.future:
                fs = s.future["fan_speed"]
        RH = float(np.clip(RH, 0.08, 0.98))
        rows.append(plant_step(Tdb, RH, Thot, float(np.clip(L, 120, 320)), float(fs), health_at(s, t0 + t)))
    hist = np.array([[r[k] + (rng.normal(0, NOISE[k]) if noise else 0.0) for k in C.SENSORS] for r in rows[:C.T_HIST]],
                    np.float32)
    exog = np.array([[r[k] for k in C.EXOG] for r in rows[C.T_HIST:]], np.float32)
    tgt = np.array([[r[k] for k in C.TARGETS] for r in rows[C.T_HIST:]], np.float32)
    hnow = health_at(s, t0 + C.T_HIST - 1)
    return (hist, exog, tgt, np.array([hnow[c] for c in C.COMPONENTS], np.float32),
            np.array([s.rates[c] for c in C.COMPONENTS], np.float32), rows)


# ----------------------------------------------------------------------------- inspection image renderer
def _shift(a, dy, dx):
    """Translate by (dy, dx) pixels, repeating the edge (camera jitter without wrap-around)."""
    S = a.shape[0]
    pad = [(3, 3), (3, 3)] + [(0, 0)] * (a.ndim - 2)
    b = np.pad(a, pad, mode="edge")
    return b[3 - dy:3 - dy + S, 3 - dx:3 - dx + S]


def render_inspection(h: dict, seed: int = 0, augment=True):
    """Procedural RGB inspection frame (uint8 64x64x3) of the tower cross-section and its class mask (uint8 64x64).
    Defects scale with (1 - health): fan blade loss and corrosion, fill fouling, drift eliminator gaps, basin scale."""
    rng = np.random.default_rng(seed)
    S = C.IMG
    yy, xx = np.mgrid[0:S, 0:S]
    img = np.zeros((S, S, 3), np.float32)
    img[:] = np.array([0.80, 0.84, 0.88]) - (yy[..., None] / S) * 0.12          # background / sky to concrete
    mask = np.zeros((S, S), np.uint8)
    # casing walls
    for x0 in (5, 58):
        img[16:52, x0:x0 + 2] = (0.55, 0.58, 0.62)

    # basin (class 4)
    b = (yy >= 52) & (xx >= 3) & (xx <= 60)
    img[b] = (0.18, 0.33, 0.48)
    mask[b] = 4
    # fill (class 2): corrugated diagonal sheets
    f = (yy >= 27) & (yy <= 46) & (xx >= 8) & (xx <= 56)
    stripe = ((xx + yy) % 6 < 3)
    img[f & stripe] = (0.86, 0.55, 0.25)
    img[f & ~stripe] = (0.74, 0.45, 0.18)
    mask[f] = 2
    # drift eliminator (class 3): chevrons
    d = (yy >= 18) & (yy <= 23) & (xx >= 8) & (xx <= 56)
    chev = (np.abs(((xx % 8) - 4)) + (yy - 18)) % 4 < 2
    img[d & chev] = (0.92, 0.93, 0.95)
    img[d & ~chev] = (0.62, 0.66, 0.70)
    mask[d] = 3
    # fan (class 1): hub + blades
    cx, cy = 32.0, 9.0
    ang = rng.uniform(0, 2 * np.pi)
    nb = 6
    lost = int(round((1.0 - h["fan"]) * 3.2))                     # blades missing or broken
    r = np.hypot(xx - cx, (yy - cy) * 1.6)
    th = np.arctan2((yy - cy) * 1.6, xx - cx)
    fan = r <= 3.0
    broken = np.zeros_like(fan)
    for i in range(nb):
        a = ang + i * 2 * np.pi / nb
        dth = np.angle(np.exp(1j * (th - a)))
        blade = (np.abs(dth) < 0.22) & (r <= 13.0) & (r > 2.0)
        if i < lost:
            stub = blade & (r <= 5.0 + 3.0 * rng.random())
            broken |= blade & ~stub
            blade = stub
        fan |= blade
    img[fan] = (0.30, 0.34, 0.40)
    mask[fan] = 1
    defect = np.zeros((S, S), bool)
    # corrosion on fan
    rust_n = int((1.0 - h["fan"]) * 18)
    for _ in range(rust_n):
        px, py = rng.integers(20, 44), rng.integers(3, 16)
        spot = ((xx - px) ** 2 + (yy - py) ** 2 <= 1.5) & fan
        defect |= spot
        img[spot] = (0.62, 0.30, 0.12)
    # fouling blobs on fill
    for _ in range(int((1.0 - h["fill"]) * 26)):
        px, py, rr = rng.integers(9, 56), rng.integers(28, 46), rng.uniform(1.2, 3.2)
        spot = ((xx - px) ** 2 + ((yy - py) * 1.3) ** 2 <= rr * rr) & f
        defect |= spot
        img[spot] = (0.20, 0.30, 0.15) + rng.normal(0, 0.03, 3)
    # gaps in drift eliminator
    for _ in range(int((1.0 - h["drift"]) * 9)):
        px, w = rng.integers(9, 52), rng.integers(2, 5)
        spot = d & (xx >= px) & (xx < px + w)
        defect |= spot
        img[spot] = (0.25, 0.22, 0.22)
    # scale crust on basin
    for _ in range(int((1.0 - h["basin"]) * 20)):
        px, py, rr = rng.integers(4, 60), rng.integers(52, 64), rng.uniform(1.0, 2.8)
        spot = ((xx - px) ** 2 + ((yy - py) * 1.5) ** 2 <= rr * rr) & b
        defect |= spot
        img[spot] = (0.88, 0.84, 0.70) + rng.normal(0, 0.03, 3)
    mask[defect] = 5

    if augment:
        img = img * rng.uniform(0.8, 1.15) + rng.uniform(-0.06, 0.06)
        img += rng.normal(0, 0.03, img.shape)
        dx, dy = rng.integers(-3, 4, 2)
        img, mask = _shift(img, dy, dx), _shift(mask, dy, dx)
    return (np.clip(img, 0, 1) * 255).astype(np.uint8), mask


# ----------------------------------------------------------------------------- dataset build
def _one(seed):
    rng = np.random.default_rng(seed)
    s = random_scenario(rng, seed)
    hist, exog, tgt, hnow, rates, _ = simulate(s)
    img, mask = render_inspection(health_at(s, C.T_HIST - 1), seed=seed)
    return hist, exog, tgt, hnow, rates, img, mask


def build(n: int, seed0: int = 0, workers: int | None = None) -> dict:
    with mp.Pool(workers or max(1, mp.cpu_count())) as pool:
        out = pool.map(_one, range(seed0, seed0 + n), chunksize=16)
    keys = ["hist", "exog", "targets", "health", "rates", "images", "masks"]
    return {k: np.stack([o[i] for o in out]) for i, k in enumerate(keys)}


def load_or_build(n: int = 2400, path=None, rebuild=False) -> dict:
    path = path or C.DATA_DIR / "synthetic.npz"
    if path.exists() and not rebuild:
        d = dict(np.load(path))
        if len(d["hist"]) >= n:
            return {k: v[:n] for k, v in d.items()}
    path.parent.mkdir(parents=True, exist_ok=True)
    d = build(n)
    np.savez_compressed(path, **d)
    return d


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--n", type=int, default=2400)
    ap.add_argument("--rebuild", action="store_true")
    a = ap.parse_args()
    t0 = time.time()
    d = load_or_build(a.n, rebuild=a.rebuild)
    print({k: v.shape for k, v in d.items()}, f"{time.time() - t0:.1f} s")
