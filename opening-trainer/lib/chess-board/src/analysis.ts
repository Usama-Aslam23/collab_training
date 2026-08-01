import type { CSSProperties } from "react";
import type { Arrow } from "react-chessboard";
import { lastMoveStyles, mergeSquareStyles } from "./square-styles";
import { isValidUciPrefix, uciToArrow } from "./uci";

export const ARROW_BEST = "rgba(59, 111, 217, 0.85)";
export const ARROW_PLAYED = "rgba(217, 119, 6, 0.75)";

export type MoveTagKind = "blunder" | "mistake" | "inaccuracy" | "good" | "best" | "book" | string;

const TAG_SQUARE_BG: Record<string, string> = {
  blunder: "rgba(220, 38, 38, 0.45)",
  mistake: "rgba(194, 65, 12, 0.4)",
  inaccuracy: "rgba(217, 119, 6, 0.35)",
  good: "rgba(34, 197, 94, 0.3)",
  best: "rgba(59, 111, 217, 0.28)",
};

export function lastMoveFromUci(uci: string | null | undefined): { from: string; to: string } | null {
  if (!uci || !isValidUciPrefix(uci)) return null;
  const base = uci.trim().slice(0, 4).toLowerCase();
  return { from: base.slice(0, 2), to: base.slice(2, 4) };
}

/** Best (blue) and played (orange) arrows when they differ. */
export function analysisArrows(
  bestUci: string | null | undefined,
  playedUci: string | null | undefined,
): Arrow[] {
  const out: Arrow[] = [];
  const best = uciToArrow(bestUci, ARROW_BEST);
  if (best) out.push(best);
  if (playedUci && playedUci !== bestUci) {
    const played = uciToArrow(playedUci, ARROW_PLAYED);
    if (played) out.push(played);
  }
  return out;
}

/** Highlight the square the played move landed on when tagged. */
export function tagSquareStyle(
  tag: MoveTagKind | null | undefined,
  playedUci: string | null | undefined,
): Record<string, CSSProperties> {
  if (!tag || !playedUci) return {};
  const bg = TAG_SQUARE_BG[tag.toLowerCase()];
  if (!bg) return {};
  const lm = lastMoveFromUci(playedUci);
  if (!lm) return {};
  return { [lm.to]: { backgroundColor: bg, boxShadow: `inset 0 0 0 2px ${bg}` } };
}

export function boardStylesWithLastMove(
  lastMoveUci: string | null | undefined,
  ...rest: (Record<string, CSSProperties> | undefined)[]
): Record<string, CSSProperties> {
  const lm = lastMoveFromUci(lastMoveUci);
  const last = lm ? lastMoveStyles(lm.from, lm.to) : {};
  return mergeSquareStyles(last, ...rest);
}
