"""Training pipeline: synthetic data -> preprocessing -> multi-task physics-informed training -> conformal
calibration -> test evaluation -> checkpoint + metrics JSON.

Run:  python -m ai_lab.train --temporal gru            (also: --temporal transformer, --phys 0 for the ablation)
CPU is enough: about one to three minutes per model on four cores.
"""
from __future__ import annotations

import argparse
import json
import time

import numpy as np
import torch
from torch.nn import functional as F
from torch.utils.data import DataLoader

from ai_lab import config as C
from ai_lab import physics, synth
from ai_lab.evaluate import calibrate, evaluate, predict_arrays
from ai_lab.models.fusion import HybridTowerNet, gaussian_nll, seg_loss
from ai_lab.preprocess import Prep, TowerDataset, splits

LOSS_W = dict(nll=1.0, mse=1.0, seg=1.0, grid=0.5, health=20.0, rate=2000.0)


def batch_loss(model, prep, b, lam_phys):
    o = model(b["hist"], b["exog"], b["img"])
    parts = {}
    parts["nll"] = gaussian_nll(o["mu"], o["logvar"], b["y"])
    parts["mse"] = F.mse_loss(o["mu"], b["y"])
    parts["seg"] = seg_loss(o["seg"], b["mask"])
    parts["grid"] = (F.binary_cross_entropy_with_logits(o["obj"], b["obj"])
                     + F.cross_entropy(o["gcls"], b["cls"])
                     + F.binary_cross_entropy_with_logits(o["sev"], b["sev"]))
    parts["health"] = F.mse_loss(o["health"], b["health"])
    parts["rate"] = F.mse_loss(o["rate"], b["rates"])
    loss = sum(LOSS_W[k] * v for k, v in parts.items())
    phys, phys_parts = physics.physics_loss(prep.tgt.inv(o["mu"]), b["exog_raw"], o["health"],
                                            weights={"psychrometric": 0.0})
    if lam_phys > 0:
        loss = loss + lam_phys * phys
    parts = {k: float(v.detach()) for k, v in parts.items()}
    parts["physics"] = float(phys.detach())
    return loss, parts, phys_parts


def train(temporal="gru", n=3000, epochs=30, batch=64, lr=2e-3, lam_phys=0.5, seed=0, name=None, log=print):
    torch.manual_seed(seed); np.random.seed(seed)
    torch.set_num_threads(max(1, torch.get_num_threads()))
    d = synth.load_or_build(n)
    tr, va, te = splits(len(d["hist"]), seed)
    prep = Prep().fit(d, tr)
    dl = DataLoader(TowerDataset(d, tr, prep), batch_size=batch, shuffle=True, drop_last=True)
    dv = DataLoader(TowerDataset(d, va, prep), batch_size=256)
    model = HybridTowerNet(temporal)
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, lr, total_steps=epochs * len(dl), pct_start=0.15)
    best, best_state, hist = 1e18, None, []
    for ep in range(epochs):
        t0 = time.time()
        lam = lam_phys * min(1.0, ep / max(1, 0.3 * epochs))          # physics weight ramps in
        model.train()
        acc = {}
        for b in dl:
            loss, parts, _ = batch_loss(model, prep, b, lam)
            opt.zero_grad(); loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step(); sched.step()
            for k, v in parts.items():
                acc[k] = acc.get(k, 0.0) + v / len(dl)
        model.eval()
        with torch.no_grad():
            vl, vparts, vphys = 0.0, {}, {}
            for b in dv:
                l_, p_, ph_ = batch_loss(model, prep, b, lam_phys)
                vl += float(l_) * len(b["y"]) / len(va)
                for k, v in p_.items():
                    vparts[k] = vparts.get(k, 0.0) + v * len(b["y"]) / len(va)
        score = vparts["mse"] + vparts["seg"] + 20 * vparts["health"] + 2000 * vparts["rate"] + 0.1 * vparts["physics"]
        hist.append(dict(epoch=ep + 1, train=acc, val=vparts, lam_phys=lam, seconds=time.time() - t0))
        log(f"epoch {ep + 1:3d}  train {acc['mse']:.4f} mse  val {vparts['mse']:.4f} mse  seg {vparts['seg']:.3f}  "
            f"health {vparts['health']:.4f}  phys {vparts['physics']:.4f}  ({time.time() - t0:.1f} s)")
        if score < best:
            best, best_state = score, {k: v.clone() for k, v in model.state_dict().items()}
    model.load_state_dict(best_state)
    pv = predict_arrays(model, prep, d, va)
    calib = calibrate(pv, d["targets"][va])
    metrics = evaluate(model, prep, d, te, calib)
    name = name or f"hybrid_{temporal}" + ("" if lam_phys > 0 else "_nophys")
    C.CKPT_DIR.mkdir(parents=True, exist_ok=True)
    meta = dict(name=name, cfg=model.cfg, prep=prep.state(), calib=calib.tolist(), split_seed=seed, n=n,
                epochs=epochs, lam_phys=lam_phys, metrics=metrics, history=hist,
                data="synthetic (engine.py + procedural images)", created=time.strftime("%Y-%m-%d %H:%M"))
    torch.save(dict(state=model.state_dict(), meta=meta), C.CKPT_DIR / f"{name}.pt")
    (C.CKPT_DIR / f"{name}.json").write_text(json.dumps({k: v for k, v in meta.items() if k != "prep"}, indent=1))
    log(json.dumps(metrics["targets"], indent=1))
    return model, prep, meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--temporal", choices=["gru", "transformer"], default="gru")
    ap.add_argument("--n", type=int, default=3000)
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--phys", type=float, default=0.5, help="physics-loss weight (0 = data-only ablation)")
    ap.add_argument("--lr", type=float, default=2e-3)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    train(a.temporal, a.n, a.epochs, lr=a.lr, lam_phys=a.phys, seed=a.seed)
