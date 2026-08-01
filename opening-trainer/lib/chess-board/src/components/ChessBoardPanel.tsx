"use client";

import type { ReactNode } from "react";
import type { Arrow } from "react-chessboard";
import { EvalBar } from "./EvalBar";
import { ChessBoard, type ChessBoardProps } from "./ChessBoard";
import { BoardNavigation } from "./BoardNavigation";

export type ChessBoardPanelProps = Omit<
  ChessBoardProps,
  "className" | "maxWidth"
> & {
  /** Show engine eval bar beside the board */
  showEval?: boolean;
  evalCp?: number | null;
  mateScore?: number | null;
  evalMissing?: boolean;
  /** Ply navigation */
  ply?: number;
  maxPly?: number;
  onPlyChange?: (ply: number) => void;
  navLabel?: string;
  enableKeyboardNav?: boolean;
  /** Half-moves per nav step (default 1). Use 2 for trainer full-move review. */
  navStep?: number;
  onFlip?: () => void;
  children?: ReactNode;
  className?: string;
  boardMaxWidth?: number;
  /** Slim eval bar above board (chat / embed). */
  compactEval?: boolean;
};

/**
 * Analysis-style layout: eval bar + board + arrow navigation.
 * Used for game review, Stockfish analysis, and standalone analyzer UI.
 */
export function ChessBoardPanel({
  showEval = true,
  evalCp,
  mateScore,
  evalMissing = false,
  ply,
  maxPly,
  onPlyChange,
  navLabel,
  enableKeyboardNav = true,
  navStep = 1,
  onFlip,
  children,
  className = "",
  boardMaxWidth,
  compactEval = false,
  ...boardProps
}: ChessBoardPanelProps) {
  const panelClass = [
    "chess-board-panel",
    compactEval ? "chess-board-panel--compact-eval" : "",
    className,
  ]
    .filter(Boolean)
    .join(" ");
  const showNav = ply != null && maxPly != null && onPlyChange != null;
  const evalHeight = compactEval ? 8 : (boardMaxWidth ?? 400);

  return (
    <div className={panelClass}>
      {showEval ? (
        <EvalBar
          evalCp={evalCp}
          mateScore={mateScore}
          missing={evalMissing}
          height={evalHeight}
        />
      ) : null}
      <div className="chess-board-panel__board-col">
        <ChessBoard {...boardProps} maxWidth={boardMaxWidth} />
        {showNav ? (
          <BoardNavigation
            ply={ply!}
            maxPly={maxPly!}
            onChange={onPlyChange!}
            label={navLabel}
            enableKeyboard={enableKeyboardNav}
            step={navStep}
            onFlip={onFlip}
          />
        ) : null}
        {children}
      </div>
    </div>
  );
}

export type { Arrow };
