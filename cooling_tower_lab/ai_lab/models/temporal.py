"""Temporal branch for the sensor history: GRU or Temporal Transformer (both return one token per hour)."""
from __future__ import annotations

import math

import torch
from torch import nn


def sinusoid(n, dim):
    pos = torch.arange(n).unsqueeze(1)
    div = torch.exp(torch.arange(0, dim, 2) * (-math.log(10000.0) / dim))
    pe = torch.zeros(n, dim)
    pe[:, 0::2], pe[:, 1::2] = torch.sin(pos * div), torch.cos(pos * div)
    return pe


class GRUEncoder(nn.Module):
    def __init__(self, n_in, dim=96, layers=2, dropout=0.1):
        super().__init__()
        self.inp = nn.Linear(n_in, dim)
        self.gru = nn.GRU(dim, dim, layers, batch_first=True, dropout=dropout)
        self.norm = nn.LayerNorm(dim)

    def forward(self, x):
        y, _ = self.gru(self.inp(x))
        return self.norm(y)


class TemporalTransformer(nn.Module):
    def __init__(self, n_in, dim=96, depth=3, heads=4, dropout=0.1, max_len=512):
        super().__init__()
        self.inp = nn.Linear(n_in, dim)
        self.register_buffer("pe", sinusoid(max_len, dim), persistent=False)
        layer = nn.TransformerEncoderLayer(dim, heads, dim * 2, dropout, batch_first=True, norm_first=True,
                                           activation="gelu")
        self.enc = nn.TransformerEncoder(layer, depth, enable_nested_tensor=False)
        self.norm = nn.LayerNorm(dim)

    def forward(self, x):
        h = self.inp(x) + self.pe[: x.shape[1]]
        return self.norm(self.enc(h))


def make_temporal(kind: str, n_in: int, dim: int):
    if kind == "gru":
        return GRUEncoder(n_in, dim)
    if kind == "transformer":
        return TemporalTransformer(n_in, dim)
    raise ValueError(kind)
