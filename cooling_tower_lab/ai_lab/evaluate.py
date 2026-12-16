"""Model evaluation: forecast accuracy, calibrated confidence intervals, segmentation, detection, health, RUL,
anomaly detection and physics-residual statistics.

Run:  python -m ai_lab.evaluate --ckpt ai_lab/checkpoints/hybrid_gru.pt
"""
from __future__ import annotations

import argparse
import json

import numpy as np
import torch

import engine
from ai_lab import config as C
from ai_lab import physics
from ai_lab.preprocess import grid_targets

@torch.no_grad()
def predict_arrays(model, prep, d, idx, batch=128):
    """Run the model over d[idx]; returns de-normalised numpy outputs."""
    model.eval()
    out = {k: [] for k in ("mu", "sigma", "health", "rate", "seg", "obj", "gcls", "sev")}
    for s in range(0, len(idx), batch):
        j = idx[s:s + batch]
        h, e, im = prep.inputs(d["hist"][j], d["exog"][j], d["images"][j])
        o = model(h, e, im)
        std = torch.as_tensor(prep.tgt.std)
        out["mu"].append(prep.tgt.inv(o["mu"]).numpy())
        out["sigma"].append((o["logvar"].mul(0.5).exp() * std).numpy())
        out["health"].append(o["health"].numpy()); out["rate"].append(o["rate"].numpy())
        out["seg"].append(o["seg"].argmax(1).numpy().astype(np.uint8))
        out["obj"].append(torch.sigmoid(o["obj"]).numpy()); out["gcls"].append(o["gcls"].argmax(1).numpy())
        out["sev"].append(torch.sigmoid(o["sev"]).numpy())
    return {k: np.concatenate(v) for k, v in out.items()}


def calibrate(pred, y):
    """Split-conformal scale per target: k such that 95 % of |y - mu| <= k * sigma on the validation split."""
    z = np.abs(y - pred["mu"]) / np.maximum(pred["sigma"], 1e-9)
    return np.quantile(z.reshape(-1, z.shape[-1]), 0.95, axis=0)


def auroc(score, label):
    label = np.asarray(label, bool)
    if label.all() or (~label).all():
        return float("nan")
    order = np.argsort(score)
    ranks = np.empty(len(score)); ranks[order] = np.arange(1, len(score) + 1)
    npos = label.sum()
    return float((ranks[label].sum() - npos * (npos + 1) / 2) / (npos * (~label).sum()))


def rul_days(health, rate):
    with np.errstate(divide="ignore"):
        r = np.where(health > C.RUL_THRESHOLD, (health - C.RUL_THRESHOLD) / np.maximum(rate, 1e-4), 0.0)
    return np.minimum(r, 365.0)


def healthy_baseline_residual(hist):
    """Measured cold-water temperature at the current hour minus what a healthy tower (engine.py) would give."""
    i = {k: n for n, k in enumerate(C.SENSORS)}
    p = engine.Params()
    res = []
    for h in hist:
        x = h[-1]
        G = C.G_DESIGN * x[i["fan_speed"]]
        try:
            To = engine.merkel_tower(float(x[i["Thot"]]), float(x[i["L"]]), float(G), float(x[i["Tdb"]]),
                                     float(np.clip(x[i["RH"]], 0.05, 1.0)), C.KAVL_DESIGN, p)["Tw_out"]
        except Exception:
            To = float(x[i["Tout"]])
        res.append(float(x[i["Tout"]]) - To)
    return np.array(res)


def evaluate(model, prep, d, idx, calib):
    p = predict_arrays(model, prep, d, idx)
    y = d["targets"][idx]
    m = {"n_test": int(len(idx)), "targets": {}}
    sig = p["sigma"] * calib
    for k, name in enumerate(C.TARGETS):
        err = p["mu"][..., k] - y[..., k]
        ss = ((y[..., k] - y[..., k].mean()) ** 2).sum()
        m["targets"][name] = dict(
            MAE=float(np.abs(err).mean()), RMSE=float(np.sqrt((err ** 2).mean())),
            R2=float(1 - (err ** 2).sum() / max(ss, 1e-12)),
            MAE_h1=float(np.abs(err[:, 0]).mean()), MAE_h12=float(np.abs(err[:, -1]).mean()),
            CI95_coverage=float((np.abs(err) <= sig[..., k]).mean()),
            CI95_halfwidth=float(sig[..., k].mean()))
    # segmentation
    masks = d["masks"][idx]
    ious = []
    for c in range(len(C.SEG_CLASSES)):
        inter = ((p["seg"] == c) & (masks == c)).sum(); union = ((p["seg"] == c) | (masks == c)).sum()
        ious.append(float(inter / union) if union else float("nan"))
    m["segmentation"] = dict(mIoU=float(np.nanmean(ious)), IoU={n: v for n, v in zip(C.SEG_CLASSES, ious)},
                             pixel_acc=float((p["seg"] == masks).mean()))
    obj, cls, sev = grid_targets(masks)
    pd_ = p["obj"] > 0.5
    tp = (pd_ & (obj > 0.5)).sum(); fp = (pd_ & (obj < 0.5)).sum(); fn = (~pd_ & (obj > 0.5)).sum()
    m["grid_detection"] = dict(precision=float(tp / max(tp + fp, 1)), recall=float(tp / max(tp + fn, 1)),
                               F1=float(2 * tp / max(2 * tp + fp + fn, 1)),
                               cell_component_acc=float((p["gcls"] == cls).mean()),
                               severity_MAE=float(np.abs(p["sev"] - sev).mean()))
    h_true, r_true = d["health"][idx], d["rates"][idx]
    m["health"] = {c: float(np.abs(p["health"][:, i] - h_true[:, i]).mean()) for i, c in enumerate(C.COMPONENTS)}
    m["rate_MAE_per_day"] = float(np.abs(p["rate"] - r_true).mean())
    sel = r_true > 0.005
    m["RUL_MAE_days"] = float(np.abs(rul_days(p["health"], p["rate"]) - rul_days(h_true, r_true))[sel].mean())
    label = h_true.min(1) < C.ANOMALY_HEALTH
    s_model = 1 - p["health"].min(1)
    s_phys = healthy_baseline_residual(d["hist"][idx])
    m["anomaly"] = dict(AUROC_model=auroc(s_model, label), AUROC_physics_baseline=auroc(s_phys, label),
                        AUROC_combined=auroc(np.maximum(s_model, s_phys / 8.0), label),
                        positives=int(label.sum()))
    r = physics.residuals(torch.from_numpy(p["mu"]), torch.from_numpy(d["exog"][idx]),
                          torch.from_numpy(p["health"]))
    m["physics_residual_rms"] = {k: float(v.pow(2).mean().sqrt()) for k, v in r.items()}
    rt = physics.residuals(torch.from_numpy(y), torch.from_numpy(d["exog"][idx]), torch.from_numpy(h_true))
    m["physics_residual_rms_ground_truth"] = {k: float(v.pow(2).mean().sqrt()) for k, v in rt.items()}
    return m


if __name__ == "__main__":
    from ai_lab import synth
    from ai_lab.inference import load_model
    from ai_lab.preprocess import splits
    ap = argparse.ArgumentParser()
    ap.add_argument("--ckpt", default=str(C.CKPT_DIR / "hybrid_gru.pt"))
    ap.add_argument("--n", type=int, default=3000)
    a = ap.parse_args()
    model, prep, meta = load_model(a.ckpt)
    d = synth.load_or_build(a.n)
    _, _, te = splits(len(d["hist"]), meta.get("split_seed", 0))
    print(json.dumps(evaluate(model, prep, d, te, np.array(meta["calib"])), indent=2))
