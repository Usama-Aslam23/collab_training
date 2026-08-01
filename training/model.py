"""Residual CNN multi-label classifier for tactical motifs."""

from __future__ import annotations

import torch
import torch.nn as nn

from encode_board import NUM_PLANES


class ResidualBlock(nn.Module):
    def __init__(self, channels: int):
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv2d(channels, channels, kernel_size=3, padding=1, bias=False),
            nn.BatchNorm2d(channels),
            nn.ReLU(inplace=True),
            nn.Conv2d(channels, channels, kernel_size=3, padding=1, bias=False),
            nn.BatchNorm2d(channels),
        )
        self.act = nn.ReLU(inplace=True)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.act(x + self.net(x))


class TacticalClassifier(nn.Module):
    """
    Deeper CNN with residual blocks:
      stem -> residual blocks -> global pool -> linear
    Outputs raw logits (use BCEWithLogitsLoss).
    """

    def __init__(self, num_labels: int, in_planes: int = NUM_PLANES):
        super().__init__()
        self.stem = nn.Sequential(
            nn.Conv2d(in_planes, 64, kernel_size=3, padding=1, bias=False),
            nn.BatchNorm2d(64),
            nn.ReLU(inplace=True),
            nn.Conv2d(64, 128, kernel_size=3, padding=1, bias=False),
            nn.BatchNorm2d(128),
            nn.ReLU(inplace=True),
            nn.Conv2d(128, 256, kernel_size=3, padding=1, bias=False),
            nn.BatchNorm2d(256),
            nn.ReLU(inplace=True),
        )
        self.res = nn.Sequential(
            ResidualBlock(256),
            ResidualBlock(256),
        )
        self.pool = nn.AdaptiveAvgPool2d((1, 1))
        self.head = nn.Linear(256, num_labels)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.stem(x)
        x = self.res(x)
        x = self.pool(x).flatten(1)
        return self.head(x)
