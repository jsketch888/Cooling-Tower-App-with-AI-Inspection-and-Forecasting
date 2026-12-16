"""Multimodal cross-attention fusion and the full hybrid network.

Sensor tokens attend to visual tokens (what does the camera say about this behaviour?) and visual tokens attend to
sensor tokens (which sensor trends explain this defect?). The fused memory feeds a transformer decoder that is
queried with the assumed future conditions (the scenario) and returns, per forecast hour, a mean and a log-variance
for each target (heteroscedastic Gaussian -> confidence intervals). Health and degradation-rate heads read pooled
tokens of both modalities.
"""
from __future__ import annotations

import torch
from torch import nn
from torch.nn import functional as F

from ai_lab import config as C
from ai_lab.models.temporal import make_temporal, sinusoid
from ai_lab.models.vision import VisionBranch


class CrossBlock(nn.Module):
    def __init__(self, dim, heads, dropout=0.1):
        super().__init__()
        self.nq, self.nk = nn.LayerNorm(dim), nn.LayerNorm(dim)
        self.att = nn.MultiheadAttention(dim, heads, dropout=dropout, batch_first=True)
        self.ff = nn.Sequential(nn.LayerNorm(dim), nn.Linear(dim, 2 * dim), nn.GELU(), nn.Dropout(dropout),
                                nn.Linear(2 * dim, dim))

    def forward(self, q, kv):
        a, w = self.att(self.nq(q), self.nk(kv), self.nk(kv), need_weights=True, average_attn_weights=True)
        q = q + a
        return q + self.ff(q), w


class CrossAttentionFusion(nn.Module):
    def __init__(self, dim, heads=4, depth=2):
        super().__init__()
        self.s2v = nn.ModuleList(CrossBlock(dim, heads) for _ in range(depth))
        self.v2s = nn.ModuleList(CrossBlock(dim, heads) for _ in range(depth))
        self.mod = nn.Parameter(torch.randn(2, dim) * 0.02)           # modality embeddings

    def forward(self, s, v):
        s, v = s + self.mod[0], v + self.mod[1]
        w_sv = None
        for a, b in zip(self.s2v, self.v2s):
            s_new, w_sv = a(s, v)
            v_new, _ = b(v, s)
            s, v = s_new, v_new
        return torch.cat([s, v], 1), s, v, w_sv                       # w_sv: [B, T, 65] sensor->image attention


class HybridTowerNet(nn.Module):
    def __init__(self, temporal="gru", dim=96, heads=4):
        super().__init__()
        self.cfg = dict(temporal=temporal, dim=dim, heads=heads)
        nt = len(C.TARGETS)
        self.vision = VisionBranch(dim)
        self.temporal = make_temporal(temporal, len(C.SENSORS), dim)
        self.fusion = CrossAttentionFusion(dim, heads)
        self.q_in = nn.Linear(len(C.EXOG), dim)
        self.register_buffer("q_pe", sinusoid(C.HORIZON, dim), persistent=False)
        layer = nn.TransformerDecoderLayer(dim, heads, 2 * dim, 0.1, batch_first=True, norm_first=True,
                                           activation="gelu")
        self.dec = nn.TransformerDecoder(layer, 2)
        self.out = nn.Linear(dim, 2 * nt)
        self.health = nn.Sequential(nn.Linear(3 * dim, dim), nn.GELU(), nn.Linear(dim, 2 * len(C.COMPONENTS)))

    def forward(self, hist, exog, img):
        v = self.vision(img)
        s = self.temporal(hist)
        mem, s_f, v_f, w = self.fusion(s, v["tokens"])
        q = self.q_in(exog) + self.q_pe[: exog.shape[1]]
        h = self.dec(q, mem)
        o = self.out(h)
        nt = len(C.TARGETS)
        mu, logvar = o[..., :nt], o[..., nt:].clamp(-8, 4)
        pooled = torch.cat([v_f[:, 0], s_f[:, -1], s_f.mean(1)], -1)
        hh = self.health(pooled)
        k = len(C.COMPONENTS)
        health = torch.sigmoid(hh[:, :k])
        rate = 0.05 * torch.sigmoid(hh[:, k:])                        # health lost per day, 0 .. 0.05
        return dict(mu=mu, logvar=logvar, health=health, rate=rate, attn=w, **{k_: v[k_] for k_ in
                                                                              ("seg", "obj", "gcls", "sev")})


def gaussian_nll(mu, logvar, y):
    return 0.5 * (logvar + (y - mu) ** 2 / logvar.exp()).mean()


def seg_loss(seg, mask):
    w = torch.tensor([0.5, 1.0, 1.0, 1.0, 1.0, 3.0], device=seg.device)     # defects are rare, weigh them up
    return F.cross_entropy(seg, mask, weight=w)
