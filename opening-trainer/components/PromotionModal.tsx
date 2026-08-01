"use client";

import { PromotionPicker, type PromotionPiece } from "@/lib/chess-board/dist";

type Props = {
  onPick: (piece: PromotionPiece) => void;
  onCancel: () => void;
};

export function PromotionModal({ onPick, onCancel }: Props) {
  return <PromotionPicker variant="overlay" onPick={onPick} onCancel={onCancel} />;
}
