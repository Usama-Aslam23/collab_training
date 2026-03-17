"""Multi-label evaluation: micro/macro metrics and per-label table."""

from __future__ import annotations

import torch
from sklearn.metrics import f1_score, precision_score, recall_score


def evaluate(logits: torch.Tensor, targets: torch.Tensor, threshold: float = 0.5) -> dict[str, float]:
    pred = (torch.sigmoid(logits) >= threshold).float()
    pred_np = pred.numpy()
    targets_np = targets.numpy()
    micro_p = precision_score(targets_np, pred_np, average="micro", zero_division=0)
    micro_r = recall_score(targets_np, pred_np, average="micro", zero_division=0)
    micro_f1 = f1_score(targets_np, pred_np, average="micro", zero_division=0)
    macro_p = precision_score(targets_np, pred_np, average="macro", zero_division=0)
    macro_r = recall_score(targets_np, pred_np, average="macro", zero_division=0)
    macro_f1 = f1_score(targets_np, pred_np, average="macro", zero_division=0)
    n_labels = targets_np.shape[1]
    label_p = precision_score(targets_np, pred_np, average=None, zero_division=0)
    label_r = recall_score(targets_np, pred_np, average=None, zero_division=0)
    label_f1 = f1_score(targets_np, pred_np, average=None, zero_division=0)
    result = {
        "micro_precision": float(micro_p), "micro_recall": float(micro_r), "micro_f1": float(micro_f1),
        "macro_precision": float(macro_p), "macro_recall": float(macro_r), "macro_f1": float(macro_f1),
    }
    for i in range(n_labels):
        result[f"label_{i}_precision"] = float(label_p[i])
        result[f"label_{i}_recall"] = float(label_r[i])
        result[f"label_{i}_f1"] = float(label_f1[i])
    return result


def evaluate_with_names(logits: torch.Tensor, targets: torch.Tensor, label_names: list[str], threshold: float = 0.5) -> dict:
    metrics = evaluate(logits, targets, threshold=threshold)
    out = {k: metrics[k] for k in ["micro_precision", "micro_recall", "micro_f1", "macro_precision", "macro_recall", "macro_f1"]}
    per_label = []
    for i, name in enumerate(label_names):
        per_label.append({"label": name, "precision": metrics.get(f"label_{i}_precision", 0), "recall": metrics.get(f"label_{i}_recall", 0), "f1": metrics.get(f"label_{i}_f1", 0)})
    out["per_label"] = per_label
    return out


def format_per_label_table(per_label: list[dict]) -> str:
    header = f"{'Label':20} | {'Precision':9} | {'Recall':6} | {'F1':6}"
    lines = [header, "-" * len(header)]
    for row in per_label:
        label = str(row["label"])[:20]
        p, r, f1 = float(row["precision"]), float(row["recall"]), float(row["f1"])
        lines.append(f"{label:20} | {p:9.4f} | {r:6.4f} | {f1:6.4f}")
    return "\n".join(lines)
