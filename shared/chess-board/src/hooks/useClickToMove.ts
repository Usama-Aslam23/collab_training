"use client";

import { useCallback, useState } from "react";

export type BoardClickArgs = {
  square: string;
  piece: { pieceType: string } | null;
};

export type UseClickToMoveOptions = {
  enabled: boolean;
  /** w or b — only this color can be selected */
  userColor: "w" | "b";
  onMove: (from: string, to: string) => boolean;
};

/**
 * Click-to-move: select a piece, then click a destination (or another own piece to reselect).
 * Pair with drag-and-drop on the same board for Lichess/Chess.com-style input.
 */
export function useClickToMove({ enabled, userColor, onMove }: UseClickToMoveOptions) {
  const [selectedSquare, setSelectedSquare] = useState<string | null>(null);

  const clearSelection = useCallback(() => setSelectedSquare(null), []);

  const onBoardClick = useCallback(
    ({ square, piece }: BoardClickArgs) => {
      if (!enabled) return;
      const sq = square.toLowerCase();

      if (!selectedSquare) {
        if (piece && piece.pieceType[0] === userColor) {
          setSelectedSquare(sq);
        }
        return;
      }

      if (sq === selectedSquare) {
        setSelectedSquare(null);
        return;
      }

      if (piece && piece.pieceType[0] === userColor) {
        setSelectedSquare(sq);
        return;
      }

      const ok = onMove(selectedSquare, sq);
      if (ok) setSelectedSquare(null);
    },
    [enabled, onMove, selectedSquare, userColor],
  );

  return { selectedSquare, setSelectedSquare, clearSelection, onBoardClick };
}
