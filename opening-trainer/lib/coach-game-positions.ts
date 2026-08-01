import { Chess } from "chess.js";
import type { GameBoardPosition } from "@/lib/chat-api";

export function positionsFromPgn(pgn: string): GameBoardPosition[] {
  const g = new Chess();
  try {
    g.loadPgn(pgn);
  } catch {
    return [{ ply: 0, fen: g.fen() }];
  }
  const history = g.history({ verbose: true });
  g.reset();
  const out: GameBoardPosition[] = [{ ply: 0, fen: g.fen() }];
  for (let i = 0; i < history.length; i++) {
    g.move(history[i]);
    out.push({
      ply: i + 1,
      fen: g.fen(),
      san: history[i].san,
    });
  }
  return out;
}
