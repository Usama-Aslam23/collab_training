"use client";

import { useId, type CSSProperties } from "react";
import { Chessboard } from "react-chessboard";
import type { Arrow } from "react-chessboard";
import { boardStylesWithLastMove } from "../analysis";
import { themeColors, type BoardThemeId } from "../board-themes";
import { useBoardSize } from "../hooks/useBoardSize";
import { type BoardSizePreset, boardSizeForPreset } from "../theme";
import { safeFen } from "../uci";

function sideToMoveFromFen(fen: string): "w" | "b" {
  const part = safeFen(fen).split(/\s+/)[1];
  return part === "b" ? "b" : "w";
}

export type BoardClickArgs = {
  square: string;
  piece: { pieceType: string } | null;
};

/** Side whose pieces may be dragged. `turn` = side to move in FEN (coach / analysis explore). */
export type DragPieceSide = "w" | "b" | "turn";

export type ChessBoardProps = {
  fen: string;
  orientation?: "white" | "black";
  userColor?: "w" | "b";
  /** When set, overrides userColor for canDragPiece (use `turn` to play either side). */
  dragPieceSide?: DragPieceSide;
  interactive?: boolean;
  allowDrag?: boolean;
  onPieceDrop?: (args: { sourceSquare: string; targetSquare: string | null }) => boolean;
  onBoardClick?: (args: BoardClickArgs) => void;
  squareStyles?: Record<string, CSSProperties>;
  arrows?: Arrow[];
  activeTurn?: boolean;
  shake?: boolean;
  sizePreset?: BoardSizePreset;
  maxWidth?: number;
  className?: string;
  showNotation?: boolean;
  /** UCI of the move that reached this position (highlights from/to squares). */
  lastMoveUci?: string | null;
  boardTheme?: BoardThemeId;
  /** Shift+drag arrows on the board (study / analysis). */
  allowDrawArrows?: boolean;
};

export function ChessBoard({
  fen,
  orientation = "white",
  userColor = "w",
  dragPieceSide,
  interactive = false,
  allowDrag,
  onPieceDrop,
  onBoardClick,
  squareStyles = {},
  arrows = [],
  activeTurn = false,
  shake = false,
  sizePreset = "default",
  maxWidth: maxWidthProp,
  className = "",
  showNotation = true,
  lastMoveUci,
  boardTheme = "classic",
  allowDrawArrows = false,
}: ChessBoardProps) {
  const colors = themeColors(boardTheme);
  const preset = boardSizeForPreset(sizePreset);
  const maxWidth = maxWidthProp ?? preset.max;
  const { sizerRef, size } = useBoardSize(preset.min, maxWidth, preset.default);
  const boardId = useId().replace(/:/g, "");
  const position = safeFen(fen);
  const dragging = allowDrag ?? interactive;
  const dragSide: "w" | "b" =
    dragPieceSide === "turn" ? sideToMoveFromFen(position) : (dragPieceSide ?? userColor);

  const shellClass = [
    "chess-board-shell",
    activeTurn ? "chess-board-shell--active" : "",
    shake ? "chess-board-shell--shake" : "",
    className,
  ]
    .filter(Boolean)
    .join(" ");

  const mergedSquareStyles = boardStylesWithLastMove(lastMoveUci, squareStyles);

  const shellStyle = {
    ["--chess-board-light" as string]: colors.light,
    ["--chess-board-dark" as string]: colors.dark,
    width: size,
    height: size,
  } as CSSProperties;

  const boardStyle: CSSProperties = {
    width: size,
    height: size,
    minWidth: size,
    minHeight: size,
    maxWidth: size,
    maxHeight: size,
    boxSizing: "border-box",
  };

  return (
    <div className="chess-board-root" style={{ maxWidth }}>
      <div ref={sizerRef} className="chess-board-sizer" aria-hidden />
      <div className={shellClass} style={shellStyle}>
        <Chessboard
          key={`${boardId}-${size}`}
          options={{
            id: boardId,
            position,
            boardOrientation: orientation,
            allowDragging: dragging,
            allowDragOffBoard: false,
            allowAutoScroll: false,
            dragActivationDistance: 6,
            allowDrawingArrows: allowDrawArrows,
            clearArrowsOnClick: !allowDrawArrows,
            canDragPiece: ({ piece }) =>
              dragging && !!piece && piece.pieceType[0] === dragSide,
            onPieceDrop: onPieceDrop ?? (() => false),
            onSquareClick: onBoardClick
              ? ({ square, piece }) => onBoardClick({ square, piece })
              : undefined,
            showNotation,
            showAnimations: true,
            animationDurationInMs: 260,
            lightSquareStyle: { backgroundColor: colors.light },
            darkSquareStyle: { backgroundColor: colors.dark },
            darkSquareNotationStyle: { color: colors.light },
            lightSquareNotationStyle: { color: colors.dark },
            boardStyle,
            dropSquareStyle: {
              boxShadow: "inset 0 0 0 4px rgba(59, 111, 217, 0.65)",
            },
            draggingPieceStyle: {
              transform: "none",
              filter: "drop-shadow(0 8px 16px rgba(0,0,0,0.35))",
              cursor: "grabbing",
            },
            squareStyles: mergedSquareStyles,
            arrows,
          }}
        />
      </div>
    </div>
  );
}

export type { Arrow };
