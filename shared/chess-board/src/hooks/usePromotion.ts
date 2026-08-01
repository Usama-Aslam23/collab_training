"use client";

import { useCallback, useState } from "react";
import type { PromotionPiece } from "../components/PromotionPicker";

export type PendingPromotion = { from: string; to: string };

export type UsePromotionOptions = {
  onPromote: (from: string, to: string, piece: PromotionPiece) => boolean;
};

/**
 * Queue promotion when a pawn reaches the last rank; complete via PromotionPicker.
 */
export function usePromotion({ onPromote }: UsePromotionOptions) {
  const [pending, setPending] = useState<PendingPromotion | null>(null);

  const clearPending = useCallback(() => setPending(null), []);

  const needsPromotion = useCallback((pieceType: string, toSquare: string) => {
    if (pieceType !== "p") return false;
    const rank = toSquare[1];
    return rank === "8" || rank === "1";
  }, []);

  const requestMove = useCallback(
    (from: string, to: string, pieceType: string): "promote" | boolean => {
      if (needsPromotion(pieceType, to)) {
        setPending({ from, to });
        return "promote";
      }
      return onPromote(from, to, "q");
    },
    [needsPromotion, onPromote],
  );

  const completePromotion = useCallback(
    (piece: PromotionPiece) => {
      if (!pending) return;
      const { from, to } = pending;
      setPending(null);
      onPromote(from, to, piece);
    },
    [onPromote, pending],
  );

  return {
    pending,
    clearPending,
    needsPromotion,
    requestMove,
    completePromotion,
  };
}
