"""Inference service shared by the FastAPI app and the Streamlit tab.

TowerAI loads the trained checkpoints and turns one inspection image + 48 h of sensor history + 12 h of assumed
future conditions into: a 12 h forecast with calibrated 95 % confidence intervals, component health, degradation
rates, remaining useful life, anomaly score, maintenance actions, segmentation / defect maps, cross-attention map,
physics-residual check and the `tower_state` payload that drives the Three.js twin.
"""
from __future__ import annotations

import base64
import io
import struct
import time
import zlib

import numpy as np
import torch

from ai_lab import config as C
from ai_lab import physics, synth
from ai_lab.evaluate import healthy_baseline_residual, rul_days
from ai_lab.models.fusion import HybridTowerNet
from ai_lab.preprocess import Prep

MODEL_LABELS = {"hybrid_gru": "Hybrid GRU (physics-informed)",
                "hybrid_transformer": "Hybrid Temporal Transformer (physics-informed)",
                "hybrid_gru_nophys": "Hybrid GRU, no physics loss (ablation)"}
SEG_COLORS = np.array([[0, 0, 0], [99, 102, 241], [245, 158, 11], [203, 213, 225], [37, 99, 235], [239, 68, 68]],
                      np.uint8)
ACTIONS = {
    "fan": "Inspect fan blades, hub and gearbox; check balance and vibration, replace damaged blades.",
    "fill": "Clean or replace fouled fill packs; review biocide dosing.",
    "drift": "Repair or replace damaged drift-eliminator panels to cut drift loss.",
    "basin": "Descale basin and suction strainer; review water treatment and cycles of concentration.",
}


def load_model(path):
    ck = torch.load(path, map_location="cpu", weights_only=False)
    meta = ck["meta"]
    model = HybridTowerNet(**meta["cfg"])
    model.load_state_dict(ck["state"])
    model.eval()
    return model, Prep.from_state(meta["prep"]), meta


def png_bytes(rgb: np.ndarray) -> bytes:
    """Minimal PNG encoder (uint8 HxWx3), so no imaging library is needed to show frames."""
    rgb = np.ascontiguousarray(rgb, np.uint8)
    h, w, _ = rgb.shape
    raw = b"".join(b"\x00" + rgb[y].tobytes() for y in range(h))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def png_data_url(rgb):
    return "data:image/png;base64," + base64.b64encode(png_bytes(rgb)).decode()


def decode_image(b64: str) -> np.ndarray:
    """Base64 PNG/JPEG (needs Pillow) or raw 64x64x3 uint8 bytes -> uint8 [64, 64, 3]."""
    raw = base64.b64decode(b64.split(",")[-1])
    if len(raw) == C.IMG * C.IMG * 3:
        return np.frombuffer(raw, np.uint8).reshape(C.IMG, C.IMG, 3).copy()
    from PIL import Image                                   # optional, only for real photos
    im = Image.open(io.BytesIO(raw)).convert("RGB").resize((C.IMG, C.IMG))
    return np.asarray(im, np.uint8).copy()


def status_of(h):
    return "critical" if h < C.RUL_THRESHOLD else ("watch" if h < C.ANOMALY_HEALTH else "ok")


def fan_speed_from(L, LG):
    """Fan speed fraction that gives the airflow of the sidebar operating point (L / LG)."""
    return float(min(max(L / LG / C.G_DESIGN, 0.4), 1.0)) if LG > 0 else 1.0


class TowerAI:
    def __init__(self, ckpt_dir=C.CKPT_DIR):
        self.models = {p.stem: load_model(p) for p in sorted(ckpt_dir.glob("*.pt"))}
        if not self.models:
            raise FileNotFoundError(f"no checkpoints in {ckpt_dir}; run  python -m ai_lab.train")
        self.default = "hybrid_gru" if "hybrid_gru" in self.models else next(iter(self.models))

    def metrics(self):
        return {k: dict(label=MODEL_LABELS.get(k, k), metrics=m[2]["metrics"], epochs=m[2]["epochs"],
                        lam_phys=m[2]["lam_phys"], created=m[2]["created"], data=m[2]["data"],
                        history=m[2]["history"]) for k, m in self.models.items()}

    # ------------------------------------------------------------------ inputs (synthetic plant)
    @staticmethod
    def scenario(Tdb=30.0, RH=0.5, Thot=40.0, L=225.0, fan_speed=1.0, health=None, rates=None, future=None,
                 seed=1, amp=4.0):
        """A synthetic plant whose health at the current hour equals `health` (rates in health lost per day)."""
        health = {c: float((health or {}).get(c, 1.0)) for c in C.COMPONENTS}
        rates = {c: float((rates or {}).get(c, 0.0)) for c in C.COMPONENTS}
        h0 = {c: min(1.0, health[c] + rates[c] * (C.T_HIST - 1) / 24.0) for c in C.COMPONENTS}
        return synth.Scenario(Tdb_mean=Tdb, Tdb_amp=amp, RH_mean=RH, Thot_mean=Thot, L_mean=L,
                              fan_speed=fan_speed, health0=h0, rates=rates, future=dict(future or {}), seed=seed)

    @staticmethod
    def observe(sc, t0=0):
        hist, exog, tgt, hnow, rates, _ = synth.simulate(sc, t0=t0)
        img, mask = synth.render_inspection(synth.health_at(sc, t0 + C.T_HIST - 1), seed=sc.seed + t0)
        return dict(hist=hist, exog=exog, truth=tgt, health_true=hnow, rates_true=rates, image=img, mask=mask)

    # ------------------------------------------------------------------ prediction
    @torch.no_grad()
    def predict(self, hist, exog, image, model=None):
        name = model if model in self.models else self.default
        net, prep, meta = self.models[name]
        h, e, im = prep.inputs(np.asarray(hist, np.float32)[None], np.asarray(exog, np.float32)[None],
                               np.asarray(image, np.uint8)[None])
        o = net(h, e, im)
        mu = prep.tgt.inv(o["mu"])[0].numpy()
        sigma = (o["logvar"].mul(0.5).exp() * torch.as_tensor(prep.tgt.std))[0].numpy()
        half = sigma * np.array(meta["calib"], np.float32)              # conformal 95 % half-width
        health, rate = o["health"][0].numpy(), o["rate"][0].numpy()
        rul = rul_days(health, rate)
        resid = float(healthy_baseline_residual(np.asarray(hist, np.float32)[None])[0])
        score = float(max(1.0 - health.min(), resid / 8.0, 0.0))
        level = "alarm" if score > 0.5 else ("warning" if score > 0.25 else "normal")
        seg = o["seg"][0].argmax(0).numpy().astype(np.uint8)
        obj, gcls, sev = (torch.sigmoid(o["obj"][0]).numpy(), o["gcls"][0].argmax(0).numpy(),
                          torch.sigmoid(o["sev"][0]).numpy())
        attn = o["attn"][0, :, 1:].mean(0).numpy().reshape(C.GRID, C.GRID)      # sensor tokens -> image patches
        attn = attn / max(float(attn.max()), 1e-9)
        res = physics.residuals(torch.from_numpy(mu[None]), torch.from_numpy(np.asarray(exog, np.float32)[None]),
                                torch.from_numpy(health[None]))
        defects = [dict(row=int(r), col=int(c), component=C.COMPONENTS[int(gcls[r, c])],
                        confidence=float(obj[r, c]), severity=float(sev[r, c])) for r, c in zip(*np.where(obj > 0.5))]
        comps = {}
        for i, c in enumerate(C.COMPONENTS):
            mine = [d["severity"] for d in defects if d["component"] == c]
            comps[c] = dict(label=C.COMPONENT_LABELS[c], health=float(health[i]), rate_per_day=float(rate[i]),
                            rul_days=float(rul[i]), status=status_of(float(health[i])), defects=len(mine),
                            defect_severity=float(np.mean(mine)) if mine else 0.0,
                            action=ACTIONS[c] if health[i] < C.ANOMALY_HEALTH or rul[i] < 30 else "")
        return dict(model=name, model_label=MODEL_LABELS.get(name, name), hours=list(range(1, C.HORIZON + 1)),
                    forecast={k: dict(mean=mu[:, j].tolist(), lo=(mu[:, j] - half[:, j]).tolist(),
                                      hi=(mu[:, j] + half[:, j]).tolist()) for j, k in enumerate(C.TARGETS)},
                    components=comps, anomaly=dict(score=score, level=level, baseline_residual_K=resid),
                    segmentation=seg, defects=defects, attention=attn,
                    physics={k: float(v.abs().mean()) for k, v in res.items()})

    @staticmethod
    def tower_state(pred, hist, exog, extra=None):
        """JSON contract for the Three.js twin (also served at GET /tower-state and posted as a window message)."""
        i = {k: n for n, k in enumerate(C.SENSORS)}
        x = np.asarray(hist)[-1]
        exog = np.asarray(exog)
        st = dict(version=1, t=time.time(), model=pred["model"], model_label=pred["model_label"],
                  hours=pred["hours"], forecast=pred["forecast"], components=pred["components"],
                  anomaly=pred["anomaly"],
                  conditions={k: exog[:, j].tolist() for j, k in enumerate(C.EXOG)},
                  now={k: float(x[i[k]]) for k in C.SENSORS})
        if extra:
            st.update(extra)
        return st

    def run(self, model=None, t0=0, **scenario_kw):
        """Simulate the synthetic plant, predict, and return (observation, prediction, tower_state)."""
        obs = self.observe(self.scenario(**scenario_kw), t0)
        pred = self.predict(obs["hist"], obs["exog"], obs["image"], model)
        return obs, pred, self.tower_state(pred, obs["hist"], obs["exog"])


def json_safe(pred: dict) -> dict:
    """Prediction dict -> JSON-serialisable (arrays to lists, mask to a PNG data URL)."""
    out = {}
    for k, v in pred.items():
        if k == "segmentation":
            out["segmentation_png"] = png_data_url(SEG_COLORS[v])
        elif isinstance(v, np.ndarray):
            out[k] = v.tolist()
        else:
            out[k] = v
    return out
