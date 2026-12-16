"""Data preprocessing: normalisation, YOLO-style grid targets, splits and the PyTorch dataset."""
from __future__ import annotations

import numpy as np
import torch
from torch.utils.data import Dataset

from ai_lab import config as C


class Normalizer:
    """Per-feature standardisation; stats come from the training split only and travel with the checkpoint."""

    def __init__(self, mean=None, std=None):
        self.mean, self.std = mean, std

    def fit(self, x):
        flat = x.reshape(-1, x.shape[-1])
        self.mean = flat.mean(0).astype(np.float32)
        self.std = np.maximum(flat.std(0), 1e-3).astype(np.float32)
        return self

    def fwd(self, x):
        return (x - self.mean) / self.std

    def inv(self, x):
        if isinstance(x, torch.Tensor):
            return x * torch.as_tensor(self.std, device=x.device) + torch.as_tensor(self.mean, device=x.device)
        return x * self.std + self.mean

    def state(self):
        return dict(mean=self.mean.tolist(), std=self.std.tolist())

    @classmethod
    def from_state(cls, s):
        return cls(np.array(s["mean"], np.float32), np.array(s["std"], np.float32))


def grid_targets(masks: np.ndarray):
    """YOLO-style per-cell labels from pixel masks [N, S, S]:
    obj (defect present in cell), cls (component the cell sits on, 0..3), sev (defect pixel fraction)."""
    n, S, _ = masks.shape
    g = S // C.GRID
    cells = masks.reshape(n, C.GRID, g, C.GRID, g).transpose(0, 1, 3, 2, 4).reshape(n, C.GRID, C.GRID, g * g)
    sev = (cells == 5).mean(-1).astype(np.float32)
    obj = (sev > 0.02).astype(np.float32)
    counts = np.stack([(cells == k).sum(-1) for k in (1, 2, 3, 4)], -1)       # fan, fill, drift, basin
    cls = counts.argmax(-1).astype(np.int64)
    return obj, cls, sev


def splits(n: int, seed: int = 0, frac=(0.7, 0.15)):
    idx = np.random.default_rng(seed).permutation(n)
    a, b = int(frac[0] * n), int((frac[0] + frac[1]) * n)
    return idx[:a], idx[a:b], idx[b:]


class Prep:
    """Holds the three normalisers. fit() on training data, then transform any batch of raw arrays."""

    def __init__(self, sens=None, exog=None, tgt=None):
        self.sens, self.exog, self.tgt = sens or Normalizer(), exog or Normalizer(), tgt or Normalizer()

    def fit(self, d, idx):
        self.sens.fit(d["hist"][idx]); self.exog.fit(d["exog"][idx]); self.tgt.fit(d["targets"][idx])
        return self

    def state(self):
        return dict(sens=self.sens.state(), exog=self.exog.state(), tgt=self.tgt.state())

    @classmethod
    def from_state(cls, s):
        return cls(Normalizer.from_state(s["sens"]), Normalizer.from_state(s["exog"]), Normalizer.from_state(s["tgt"]))

    def inputs(self, hist, exog, images):
        """Raw numpy -> model tensors. hist [B,T,F], exog [B,H,Fx], images uint8 [B,S,S,3]."""
        return (torch.from_numpy(self.sens.fwd(hist).astype(np.float32)),
                torch.from_numpy(self.exog.fwd(exog).astype(np.float32)),
                torch.from_numpy(images.astype(np.float32) / 255.0).permute(0, 3, 1, 2).contiguous())


class TowerDataset(Dataset):
    def __init__(self, d, idx, prep: Prep):
        self.hist, self.exog, self.img = prep.inputs(d["hist"][idx], d["exog"][idx], d["images"][idx])
        self.exog_raw = torch.from_numpy(d["exog"][idx])
        self.y = torch.from_numpy(prep.tgt.fwd(d["targets"][idx]).astype(np.float32))
        self.mask = torch.from_numpy(d["masks"][idx].astype(np.int64))
        obj, cls, sev = grid_targets(d["masks"][idx])
        self.obj, self.cls, self.sev = map(torch.from_numpy, (obj, cls, sev))
        self.health = torch.from_numpy(d["health"][idx])
        self.rates = torch.from_numpy(d["rates"][idx])

    def __len__(self):
        return len(self.y)

    def __getitem__(self, i):
        return {k: getattr(self, k)[i] for k in
                ("hist", "exog", "img", "exog_raw", "y", "mask", "obj", "cls", "sev", "health", "rates")}
