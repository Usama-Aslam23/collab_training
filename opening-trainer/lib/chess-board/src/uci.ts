import type { Arrow } from "react-chessboard";

export function isValidUciPrefix(uci: string): boolean {
  const base = uci.trim().slice(0, 4).toLowerCase();
  return /^[a-h][1-8][a-h][1-8]$/.test(base);
}

export function uciToArrow(uci: string | null | undefined, color: string): Arrow | null {
  if (!uci || !isValidUciPrefix(uci)) return null;
  const base = uci.trim().slice(0, 4).toLowerCase();
  return { startSquare: base.slice(0, 2), endSquare: base.slice(2, 4), color };
}

export const STARTING_FEN =
  "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

export function safeFen(fen: string): string {
  const t = (fen || "").trim();
  if (!t) return STARTING_FEN;
  const placement = t.split(/\s+/)[0] || "";
  const ranks = placement.split("/");
  if (ranks.length !== 8) return STARTING_FEN;
  return t;
}
