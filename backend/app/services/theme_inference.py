"""
Tactical motif inference service.

Loads the trained multi-label motif model once and exposes prediction from a single FEN.
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

import chess
import torch
import torch.nn as nn


def _repo_root() -> Path:
    # .../backend/app/services/theme_inference.py -> repo root at parents[3]
    return Path(__file__).resolve().parents[3]


def _default_model_paths() -> tuple[Path, Path, Path]:
    root = _repo_root()
    # Defaults requested by user (repo_root/output/...)
    return (
        root / "output" / "best_model.pt",
        root / "output" / "thresholds.json",
        root / "output" / "final_labels.json",
    )


NUM_PLANES = 22


PIECE_TO_PLANE_WHITE = {"P": 0, "N": 1, "B": 2, "R": 3, "Q": 4, "K": 5}
PIECE_TO_PLANE_BLACK = {"p": 6, "n": 7, "b": 8, "r": 9, "q": 10, "k": 11}


def _square_to_rc(square: chess.Square) -> tuple[int, int]:
    file = chess.square_file(square)
    rank = chess.square_rank(square)
    return 7 - rank, file


def fen_to_tensor(fen: str) -> torch.Tensor:
    """
    Same board encoding as training:
      - pieces (12)
      - side to move (1)
      - castling rights (4)
      - attacked squares by white/black (2)
      - check status (1)
      - pinned white/black pieces (2)
    Shape: (22, 8, 8), float32.
    """
    board = chess.Board(fen)
    out = torch.zeros(NUM_PLANES, 8, 8, dtype=torch.float32)
    piece_map = board.piece_map()

    attacked_white: set = set()
    attacked_black: set = set()
    for square, piece in piece_map.items():
        row, col = _square_to_rc(square)
        sym = piece.symbol()
        plane = PIECE_TO_PLANE_WHITE.get(sym) if piece.color == chess.WHITE else PIECE_TO_PLANE_BLACK.get(sym)
        if plane is not None:
            out[plane, row, col] = 1.0
        attacked = board.attacks(square)
        if piece.color == chess.WHITE:
            attacked_white.update(attacked)
        else:
            attacked_black.update(attacked)
        if piece.color == chess.WHITE and board.is_pinned(chess.WHITE, square):
            out[20, row, col] = 1.0
        elif piece.color == chess.BLACK and board.is_pinned(chess.BLACK, square):
            out[21, row, col] = 1.0

    for sq in attacked_white:
        r, c = _square_to_rc(sq)
        out[17, r, c] = 1.0
    for sq in attacked_black:
        r, c = _square_to_rc(sq)
        out[18, r, c] = 1.0

    out[12, :, :] = 1.0 if board.turn == chess.WHITE else 0.0

    if board.has_kingside_castling_rights(chess.WHITE):
        out[13, :, :] = 1.0
    if board.has_queenside_castling_rights(chess.WHITE):
        out[14, :, :] = 1.0
    if board.has_kingside_castling_rights(chess.BLACK):
        out[15, :, :] = 1.0
    if board.has_queenside_castling_rights(chess.BLACK):
        out[16, :, :] = 1.0

    if board.is_check():
        out[19, :, :] = 1.0

    return out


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
    Must match training architecture for state_dict loading.
    Outputs raw logits (B, num_labels).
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
        self.res = nn.Sequential(ResidualBlock(256), ResidualBlock(256))
        self.pool = nn.AdaptiveAvgPool2d((1, 1))
        self.head = nn.Linear(256, num_labels)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.stem(x)
        x = self.res(x)
        x = self.pool(x).flatten(1)
        return self.head(x)


class ThemeInferenceService:
    def __init__(
        self,
        model_path: Path | None = None,
        thresholds_path: Path | None = None,
        labels_path: Path | None = None,
        device: str | None = None,
    ):
        default_model, default_thr, default_labels = _default_model_paths()
        self.model_path = Path(model_path) if model_path else default_model
        self.thresholds_path = Path(thresholds_path) if thresholds_path else default_thr
        self.labels_path = Path(labels_path) if labels_path else default_labels

        missing = [p for p in [self.model_path, self.thresholds_path, self.labels_path] if not p.exists()]
        if missing:
            raise FileNotFoundError(
                "Motif model files missing: "
                + ", ".join(str(p) for p in missing)
                + ". Expected under repo_root/output/ by default (or set env vars)."
            )

        self.device = torch.device(device or ("cpu"))

        with open(self.labels_path, "r") as f:
            self.labels: list[str] = json.load(f)
        if not isinstance(self.labels, list) or not all(isinstance(x, str) for x in self.labels):
            raise ValueError(f"Invalid labels file: {self.labels_path} (expected JSON list[str])")

        with open(self.thresholds_path, "r") as f:
            raw_thr = json.load(f)
        if not isinstance(raw_thr, dict):
            raise ValueError(f"Invalid thresholds file: {self.thresholds_path} (expected JSON object)")
        self.thresholds: dict[str, float] = {k: float(v) for k, v in raw_thr.items()}

        self.model = TacticalClassifier(num_labels=len(self.labels))
        ckpt = torch.load(self.model_path, map_location="cpu", weights_only=False)
        state = ckpt["model_state_dict"] if isinstance(ckpt, dict) and "model_state_dict" in ckpt else ckpt
        self.model.load_state_dict(state)
        self.model.to(self.device)
        self.model.eval()

    def predict_from_fen(self, fen: str) -> list[dict]:
        x = fen_to_tensor(fen).unsqueeze(0).to(self.device)  # (1, C, 8, 8)
        with torch.no_grad():
            logits = self.model(x)[0].cpu()
            probs = torch.sigmoid(logits).numpy()

        results: list[dict] = []
        for i, label in enumerate(self.labels):
            p = float(probs[i])
            thr = float(self.thresholds.get(label, 0.5))
            if p >= thr:
                results.append({"label": label, "probability": p, "threshold": thr})
        results.sort(key=lambda d: d["probability"], reverse=True)
        return results

    def predict_probabilities(self, fen: str) -> dict[str, float]:
        """
        Raw sigmoid probabilities for every label (supporting signal for tactical verification).
        """
        x = fen_to_tensor(fen).unsqueeze(0).to(self.device)
        with torch.no_grad():
            logits = self.model(x)[0].cpu()
            probs = torch.sigmoid(logits).numpy()
        return {label: float(probs[i]) for i, label in enumerate(self.labels)}


@lru_cache(maxsize=1)
def get_theme_inference_service() -> ThemeInferenceService:
    """
    Singleton-style service (created once per process).
    Configure with env vars:
      - MOTIF_MODEL_PATH
      - MOTIF_THRESHOLDS_PATH
      - MOTIF_LABELS_PATH
      - MOTIF_DEVICE (default cpu)
    """
    model_path = os.environ.get("MOTIF_MODEL_PATH")
    thresholds_path = os.environ.get("MOTIF_THRESHOLDS_PATH")
    labels_path = os.environ.get("MOTIF_LABELS_PATH")
    device = os.environ.get("MOTIF_DEVICE", "cpu")
    return ThemeInferenceService(
        model_path=Path(model_path) if model_path else None,
        thresholds_path=Path(thresholds_path) if thresholds_path else None,
        labels_path=Path(labels_path) if labels_path else None,
        device=device,
    )

