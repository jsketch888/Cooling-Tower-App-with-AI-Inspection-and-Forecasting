"""AI module checks (needs torch, fastapi, httpx):  python tests/run_ai_tests.py"""
import base64, pathlib, sys, time, traceback
root = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import numpy as np
import torch
from ai_lab import config as C, physics, synth
from ai_lab.models.fusion import HybridTowerNet
from ai_lab.preprocess import grid_targets


def test_synthetic_episode_shapes_and_degradation():
    healthy = synth.Scenario(seed=3)
    worn = synth.Scenario(seed=3, health0=dict(fan=0.4, fill=0.5, drift=1.0, basin=1.0))
    h1, e1, y1, *_ = synth.simulate(healthy)
    h2, e2, y2, *_ = synth.simulate(worn)
    assert h1.shape == (C.T_HIST, len(C.SENSORS)) and e1.shape == (C.HORIZON, len(C.EXOG))
    assert y1.shape == (C.HORIZON, len(C.TARGETS))
    k = C.TARGETS.index("Tout")
    assert (y2[:, k] > y1[:, k] + 0.5).all(), "worn fan and fouled fill must give warmer cold water"


def test_physics_residuals_zero_on_engine_truth():
    s = synth.random_scenario(np.random.default_rng(5), 5)
    _, exog, tgt, hnow, *_ = synth.simulate(s)
    r = physics.residuals(torch.from_numpy(tgt[None]), torch.from_numpy(exog[None]), torch.from_numpy(hnow[None]))
    for name, v in r.items():
        lim = 0.05 if name == "degradation" else 1e-3
        assert float(v.abs().max()) < lim, (name, float(v.abs().max()))


def test_physics_penalises_cold_water_below_wet_bulb():
    s = synth.Scenario(seed=2)
    _, exog, tgt, hnow, *_ = synth.simulate(s)
    bad = tgt.copy(); bad[:, C.TARGETS.index("Tout")] = exog[:, C.EXOG.index("Twb")] - 2.0
    r = physics.residuals(torch.from_numpy(bad[None]), torch.from_numpy(exog[None]))
    assert float(r["second_law"].min()) > 1.9


def test_image_mask_and_grid_targets():
    img, mask = synth.render_inspection(dict(fan=0.3, fill=0.3, drift=0.3, basin=0.3), seed=1)
    assert img.shape == (C.IMG, C.IMG, 3) and img.dtype == np.uint8
    assert set(np.unique(mask)) <= set(range(len(C.SEG_CLASSES))) and (mask == 5).sum() > 50
    clean, cmask = synth.render_inspection({c: 1.0 for c in C.COMPONENTS}, seed=1)
    assert (cmask == 5).sum() == 0
    obj, cls, sev = grid_targets(mask[None])
    assert obj.shape == (1, C.GRID, C.GRID) and obj.sum() > 3


def test_model_forward_shapes():
    for kind in ("gru", "transformer"):
        m = HybridTowerNet(kind).eval()
        o = m(torch.randn(2, C.T_HIST, len(C.SENSORS)), torch.randn(2, C.HORIZON, len(C.EXOG)), torch.rand(2, 3, C.IMG, C.IMG))
        assert o["mu"].shape == (2, C.HORIZON, len(C.TARGETS)) and o["seg"].shape == (2, len(C.SEG_CLASSES), C.IMG, C.IMG)
        assert o["health"].shape == (2, 4) and o["attn"].shape == (2, C.T_HIST, C.GRID * C.GRID + 1)


def test_trained_model_and_api():
    if not any(C.CKPT_DIR.glob("*.pt")):
        print("  (skipped: no checkpoint)"); return
    from fastapi.testclient import TestClient
    from ai_lab.api import app
    c = TestClient(app)
    assert c.get("/health").json()["status"] == "ok"
    healthy = c.post("/simulate", json={"Tdb": 30, "RH": 0.5}).json()
    worn = c.post("/simulate", json={"Tdb": 30, "RH": 0.5, "health": {"fan": 0.4, "fill": 0.4, "drift": 1, "basin": 1}}).json()
    assert worn["components"]["fan"]["health"] < healthy["components"]["fan"]["health"] - 0.2
    assert worn["forecast"]["Tout"]["mean"][0] > healthy["forecast"]["Tout"]["mean"][0]
    f = healthy["forecast"]["Tout"]
    assert all(lo <= m <= hi for lo, m, hi in zip(f["lo"], f["mean"], f["hi"]))
    assert c.get("/tower-state").json()["rev"] >= 2
    img, _ = synth.render_inspection(dict(fan=1, fill=0.3, drift=1, basin=1), seed=4)
    q = c.post("/inspect", json={"image_base64": base64.b64encode(img.tobytes()).decode()}).json()
    assert any(d["component"] == "fill" for d in q["defects"])


bad = 0
for name, fn in [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_")]:
    t = time.time()
    try:
        fn(); print(f"PASS {name} ({time.time() - t:.1f} s)")
    except Exception:
        bad += 1; print(f"FAIL {name}"); traceback.print_exc()
sys.exit(1 if bad else 0)
