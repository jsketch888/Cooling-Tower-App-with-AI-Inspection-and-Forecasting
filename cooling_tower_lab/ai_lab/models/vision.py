"""Visual inspection branch: U-Net style CNN segmenter, YOLO-style grid head, hybrid Vision Transformer.

Hybrid ViT (Dosovitskiy et al., 2021): the CNN bottleneck feature map (8x8) is the patch embedding, so the
transformer attends over 64 learned patches plus a CLS token. The YOLO-style head predicts, per 8x8 grid cell,
defect objectness, the component class under the cell and defect severity (no box regression: components are
fixed in the frame). To use a real detector instead, replace GridHead with an Ultralytics YOLO-seg model and feed
its feature map to HybridViT.
"""
from __future__ import annotations

import torch
from torch import nn

from ai_lab import config as C


def block(cin, cout):
    return nn.Sequential(nn.Conv2d(cin, cout, 3, padding=1, bias=False), nn.BatchNorm2d(cout), nn.GELU(),
                         nn.Conv2d(cout, cout, 3, padding=1, bias=False), nn.BatchNorm2d(cout), nn.GELU())


class SegCNN(nn.Module):
    def __init__(self, ch=(16, 32, 64, 96), n_cls=len(C.SEG_CLASSES)):
        super().__init__()
        c1, c2, c3, c4 = ch
        self.e1, self.e2, self.e3, self.e4 = block(3, c1), block(c1, c2), block(c2, c3), block(c3, c4)
        self.pool = nn.MaxPool2d(2)
        self.u3, self.d3 = nn.ConvTranspose2d(c4, c3, 2, 2), block(2 * c3, c3)
        self.u2, self.d2 = nn.ConvTranspose2d(c3, c2, 2, 2), block(2 * c2, c2)
        self.u1, self.d1 = nn.ConvTranspose2d(c2, c1, 2, 2), block(2 * c1, c1)
        self.head = nn.Conv2d(c1, n_cls, 1)
        self.out_ch = c4

    def forward(self, x):
        x1 = self.e1(x)                     # 64
        x2 = self.e2(self.pool(x1))         # 32
        x3 = self.e3(self.pool(x2))         # 16
        x4 = self.e4(self.pool(x3))         # 8   bottleneck
        y = self.d3(torch.cat([self.u3(x4), x3], 1))
        y = self.d2(torch.cat([self.u2(y), x2], 1))
        y = self.d1(torch.cat([self.u1(y), x1], 1))
        return self.head(y), x4


class GridHead(nn.Module):
    """YOLO-style dense head on the 8x8 bottleneck: [obj logit, 4 component logits, severity logit] per cell."""

    def __init__(self, cin):
        super().__init__()
        self.net = nn.Sequential(nn.Conv2d(cin, 64, 3, padding=1), nn.GELU(), nn.Conv2d(64, 6, 1))

    def forward(self, f):
        o = self.net(f)
        return o[:, 0], o[:, 1:5], o[:, 5]


class HybridViT(nn.Module):
    def __init__(self, cin, dim=96, depth=4, heads=4, dropout=0.1):
        super().__init__()
        n = C.GRID * C.GRID
        self.proj = nn.Linear(cin, dim)
        self.cls = nn.Parameter(torch.zeros(1, 1, dim))
        self.pos = nn.Parameter(torch.randn(1, n + 1, dim) * 0.02)
        layer = nn.TransformerEncoderLayer(dim, heads, dim * 2, dropout, batch_first=True, norm_first=True,
                                           activation="gelu")
        self.enc = nn.TransformerEncoder(layer, depth, enable_nested_tensor=False)
        self.norm = nn.LayerNorm(dim)

    def forward(self, f):
        t = self.proj(f.flatten(2).transpose(1, 2))                    # [B, 64, dim]
        t = torch.cat([self.cls.expand(len(t), -1, -1), t], 1) + self.pos
        return self.norm(self.enc(t))                                  # [B, 65, dim]; token 0 = CLS


class VisionBranch(nn.Module):
    def __init__(self, dim=96):
        super().__init__()
        self.cnn = SegCNN()
        self.grid = GridHead(self.cnn.out_ch)
        self.vit = HybridViT(self.cnn.out_ch, dim)

    def forward(self, img):
        seg, f = self.cnn(img)
        obj, gcls, sev = self.grid(f)
        tokens = self.vit(f)
        return dict(seg=seg, obj=obj, gcls=gcls, sev=sev, tokens=tokens)
