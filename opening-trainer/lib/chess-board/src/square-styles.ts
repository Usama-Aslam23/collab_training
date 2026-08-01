import type { Square } from "chess.js";
import type { Chess } from "chess.js";
import {
  LAST_MOVE_STYLE,
  LEGAL_TARGET_STYLE,
  SELECTED_SQUARE_STYLE,
} from "./theme";

import type { CSSProperties } from "react";

export function lastMoveStyles(from: string, to: string): Record<string, CSSProperties> {
  return {
    [from]: LAST_MOVE_STYLE,
    [to]: LAST_MOVE_STYLE,
  };
}

export function mergeSquareStyles(
  ...maps: (Record<string, CSSProperties> | undefined)[]
): Record<string, CSSProperties> {
  const out: Record<string, CSSProperties> = {};
  for (const m of maps) {
    if (!m) continue;
    for (const [sq, style] of Object.entries(m)) {
      out[sq] = { ...out[sq], ...style };
    }
  }
  return out;
}

export function selectedSquareWithLegalMoves(
  game: Chess,
  selectedSquare: string,
): Record<string, CSSProperties> {
  const styles: Record<string, CSSProperties> = {
    [selectedSquare]: SELECTED_SQUARE_STYLE,
  };
  try {
    const legal = game.moves({ square: selectedSquare as Square, verbose: true });
    for (const m of legal) {
      styles[m.to] = LEGAL_TARGET_STYLE;
    }
  } catch {
    /* ignore invalid square */
  }
  return styles;
}
