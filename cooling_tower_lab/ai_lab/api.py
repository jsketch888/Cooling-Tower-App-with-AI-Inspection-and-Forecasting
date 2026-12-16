"""FastAPI service for the trained PyTorch models.

Run:  uvicorn ai_lab.api:app --port 8000        (from the cooling_tower_lab folder)
Docs: http://127.0.0.1:8000/docs

Endpoints
  GET  /health                 service and model status
  GET  /models                 evaluation metrics of every checkpoint
  POST /predict                your own data: 48 h sensor history, 12 h future conditions, optional inspection image
  POST /simulate               synthetic plant (engine.py) at given conditions/health -> prediction
  POST /inspect                inspection image only -> segmentation, defects, health
  GET  /tower-state            latest state for the Three.js twin (polled by the AI tab's 3D view)
  WS   /ws/tower-state         pushes the state whenever it changes
  POST /live/start, /live/step, /live/stop   real-time stream: the synthetic plant advances one hour per step
"""
from __future__ import annotations

import asyncio
import threading
from typing import Optional

import numpy as np
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from ai_lab import config as C
from ai_lab import synth
from ai_lab.inference import TowerAI, decode_image, json_safe, png_data_url

app = FastAPI(title="Cooling Tower AI", version="1.0",
              description="Hybrid vision + temporal + physics-informed models trained on SYNTHETIC data.")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

_svc: TowerAI | None = None
_lock = threading.Lock()
STATE = {"state": None, "rev": 0}
LIVE = {"on": False, "t0": 0, "kw": None, "model": None}


def svc() -> TowerAI:
    global _svc
    if _svc is None:
        try:
            _svc = TowerAI()
        except FileNotFoundError as e:
            raise HTTPException(503, str(e))
    return _svc


def publish(state):
    with _lock:
        STATE["state"], STATE["rev"] = state, STATE["rev"] + 1


class Health(BaseModel):
    fan: float = Field(1.0, ge=0, le=1)
    fill: float = Field(1.0, ge=0, le=1)
    drift: float = Field(1.0, ge=0, le=1)
    basin: float = Field(1.0, ge=0, le=1)


class Future(BaseModel):
    dTdb: float = 0.0
    dRH: float = 0.0
    dThot: float = 0.0
    dL: float = 0.0
    fan_speed: Optional[float] = Field(None, ge=0.3, le=1.0)


class SimRequest(BaseModel):
    Tdb: float = Field(30.0, ge=-5, le=50)
    RH: float = Field(0.5, ge=0.05, le=1.0)
    Thot: float = Field(40.0, ge=20, le=60)
    L: float = Field(225.0, ge=100, le=350)
    fan_speed: float = Field(1.0, ge=0.3, le=1.0)
    health: Health = Health()
    rates: Health = Health(fan=0, fill=0, drift=0, basin=0)
    future: Future = Future()
    seed: int = 1
    model: Optional[str] = None

    def kw(self):
        fut = {k: v for k, v in self.future.model_dump().items() if v is not None}
        return dict(Tdb=self.Tdb, RH=self.RH, Thot=self.Thot, L=self.L, fan_speed=self.fan_speed,
                    health=self.health.model_dump(), rates=self.rates.model_dump(), future=fut, seed=self.seed)


class PredictRequest(BaseModel):
    sensor_history: list[list[float]] = Field(..., description=f"{C.T_HIST} rows x {len(C.SENSORS)}: {C.SENSORS}")
    future_conditions: list[list[float]] = Field(..., description=f"{C.HORIZON} rows x {len(C.EXOG)}: {C.EXOG}")
    image_base64: Optional[str] = Field(None, description="PNG/JPEG (needs Pillow) or raw 64x64x3 uint8, base64")
    model: Optional[str] = None


class InspectRequest(BaseModel):
    image_base64: str
    model: Optional[str] = None


@app.get("/health")
def health():
    s = svc()
    return dict(status="ok", models=list(s.models), default=s.default, sensors=C.SENSORS, exog=C.EXOG,
                targets=C.TARGETS, history_hours=C.T_HIST, horizon_hours=C.HORIZON, data="synthetic")


@app.get("/models")
def models():
    return {k: {kk: vv for kk, vv in v.items() if kk != "history"} for k, v in svc().metrics().items()}


@app.post("/predict")
def predict(req: PredictRequest):
    hist, exog = np.asarray(req.sensor_history, np.float32), np.asarray(req.future_conditions, np.float32)
    if hist.shape != (C.T_HIST, len(C.SENSORS)) or exog.shape != (C.HORIZON, len(C.EXOG)):
        raise HTTPException(422, f"expected history {C.T_HIST}x{len(C.SENSORS)} and future {C.HORIZON}x{len(C.EXOG)}")
    note = ""
    if req.image_base64:
        img = decode_image(req.image_base64)
    else:
        img, _ = synth.render_inspection({c: 1.0 for c in C.COMPONENTS}, augment=False)
        note = "no inspection image given: a clean reference frame was used, so visual health is not informative"
    s = svc()
    pred = s.predict(hist, exog, img, req.model)
    publish(s.tower_state(pred, hist, exog, dict(source="predict")))
    return dict(json_safe(pred), note=note)


@app.post("/simulate")
def simulate(req: SimRequest):
    s = svc()
    obs, pred, state = s.run(model=req.model, **req.kw())
    publish(dict(state, source="simulate"))
    return dict(json_safe(pred), image_png=png_data_url(obs["image"]), truth=obs["truth"].tolist(),
                health_true=obs["health_true"].tolist(), tower_state=state)


@app.post("/inspect")
def inspect(req: InspectRequest):
    s = svc()
    img = decode_image(req.image_base64)
    _, prep, _ = s.models[req.model if req.model in s.models else s.default]
    hist = np.tile(prep.sens.mean, (C.T_HIST, 1)).astype(np.float32)          # vision-only use: neutral sensors
    exog = np.tile(prep.exog.mean, (C.HORIZON, 1)).astype(np.float32)
    p = json_safe(s.predict(hist, exog, img, req.model))
    return {k: p[k] for k in ("model", "segmentation_png", "defects", "attention")} | {
        "health": {c: v["health"] for c, v in p["components"].items()},
        "note": "vision-only call: sensor inputs set to training means"}


@app.get("/tower-state")
def tower_state():
    if STATE["state"] is None:
        obs, pred, st = svc().run()
        publish(dict(st, source="default"))
    return dict(STATE["state"], rev=STATE["rev"])


@app.websocket("/ws/tower-state")
async def ws_state(ws: WebSocket):
    await ws.accept()
    seen = -1
    try:
        while True:
            if STATE["rev"] != seen and STATE["state"] is not None:
                seen = STATE["rev"]
                await ws.send_json(dict(STATE["state"], rev=seen))
            await asyncio.sleep(0.5)
    except WebSocketDisconnect:
        return


@app.post("/live/start")
def live_start(req: SimRequest):
    LIVE.update(on=True, t0=0, kw=req.kw(), model=req.model)
    return live_step()


@app.post("/live/step")
def live_step(hours: int = 1):
    if not LIVE["on"]:
        raise HTTPException(409, "live stream not started: POST /live/start first")
    LIVE["t0"] += max(0, hours) if STATE["state"] is not None and STATE["state"].get("source") == "live" else 0
    # the window moves forward in time, so health keeps falling at the given rates while the stream runs
    obs, pred, st = svc().run(model=LIVE["model"], t0=LIVE["t0"], **LIVE["kw"])
    publish(dict(st, source="live", live_hour=LIVE["t0"]))
    return dict(STATE["state"], rev=STATE["rev"])


@app.post("/live/stop")
def live_stop():
    LIVE["on"] = False
    return {"on": False, "hour": LIVE["t0"]}
