import { Chess } from "chess.js";
import { STARTING_FEN, safeFen } from "@/lib/chess-board/dist";

export const SETUP_BOARD_ID = "setup";

export type SetupBoardState = {
  /** FEN before any moves on the setup board (usually standard start). */
  startFen: string;
  fen: string;
  movesSan: string[];
};

export function defaultSetupBoard(): SetupBoardState {
  return {
    startFen: STARTING_FEN,
    fen: STARTING_FEN,
    movesSan: [],
  };
}

export function applyMovesToFen(startFen: string, movesSan: string[]): string {
  const g = new Chess(safeFen(startFen));
  for (const san of movesSan) {
    try {
      g.move(san);
    } catch {
      break;
    }
  }
  return g.fen();
}

export function isSetupBoardActive(activeBoardId: string | null): boolean {
  return activeBoardId === null || activeBoardId === SETUP_BOARD_ID;
}

/** True when the board carries a real position (moves played or non-standard FEN). */
export function boardContextIsMeaningful(fen: string, movesSan: string[] = []): boolean {
  if (movesSan.length > 0) return true;
  try {
    const current = new Chess(safeFen(fen)).fen();
    const start = new Chess(STARTING_FEN).fen();
    return current !== start;
  } catch {
    return false;
  }
}

export function shouldAttachSetupBoardContext(setup: SetupBoardState): boolean {
  return boardContextIsMeaningful(setup.fen, setup.movesSan);
}

export function setupBoardContext(setup: SetupBoardState): {
  fen: string;
  moves_san: string[];
  label: string;
} {
  return {
    fen: setup.fen,
    moves_san: setup.movesSan,
    label: "Coach board (setup)",
  };
}

export function formatMovesLine(movesSan: string[]): string {
  if (!movesSan.length) return "(starting position)";
  const parts: string[] = [];
  let moveNum = 1;
  for (let i = 0; i < movesSan.length; i++) {
    if (i % 2 === 0) {
      parts.push(`${moveNum}. ${movesSan[i]}`);
      if (i + 1 < movesSan.length) {
        parts.push(movesSan[i + 1]);
      }
      moveNum += 1;
    }
  }
  return parts.join(" ");
}
