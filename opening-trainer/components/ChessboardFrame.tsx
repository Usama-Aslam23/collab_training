"use client";

import {
  ChessBoard,
  type BoardClickArgs,
  type BoardSizePreset,
  type BoardThemeId,
  type ChessBoardProps,
} from "@/lib/chess-board/dist";

export type ChessboardFrameProps = {
  fen: string;
  orientation: "white" | "black";
  userColor?: "w" | "b";
  allowDrag: boolean;
  onPieceDrop: (args: { sourceSquare: string; targetSquare: string | null }) => boolean;
  onBoardClick?: (args: BoardClickArgs) => void;
  squareStyles?: Record<string, React.CSSProperties>;
  arrows?: ChessBoardProps["arrows"];
  yourTurn?: boolean;
  shake?: boolean;
  sizePreset?: BoardSizePreset;
  lastMoveUci?: string | null;
  boardTheme?: BoardThemeId;
  allowDrawArrows?: boolean;
};

export function ChessboardFrame({
  fen,
  orientation,
  userColor = "w",
  allowDrag,
  onPieceDrop,
  onBoardClick,
  squareStyles = {},
  arrows = [],
  yourTurn = false,
  shake = false,
  sizePreset = "default",
  lastMoveUci,
  boardTheme,
  allowDrawArrows,
}: ChessboardFrameProps) {
  return (
    <ChessBoard
      fen={fen}
      orientation={orientation}
      userColor={userColor}
      allowDrag={allowDrag}
      onPieceDrop={onPieceDrop}
      onBoardClick={onBoardClick}
      squareStyles={squareStyles}
      arrows={arrows}
      activeTurn={yourTurn}
      shake={shake}
      sizePreset={sizePreset}
      lastMoveUci={lastMoveUci}
      boardTheme={boardTheme}
      allowDrawArrows={allowDrawArrows}
    />
  );
}
