export { ChessBoard, type ChessBoardProps, type BoardClickArgs } from "./components/ChessBoard";
export { ChessBoardPanel, type ChessBoardPanelProps } from "./components/ChessBoardPanel";
export { EvalBar, type EvalBarProps } from "./components/EvalBar";
export { BoardNavigation, type BoardNavigationProps } from "./components/BoardNavigation";
export { MoveStrip, type MoveStripProps, type MoveStripItem } from "./components/MoveStrip";
export {
  PromotionPicker,
  type PromotionPickerProps,
  type PromotionPiece,
} from "./components/PromotionPicker";

export { useBoardSize, snapBoardSize } from "./hooks/useBoardSize";
export { useClickToMove, type UseClickToMoveOptions } from "./hooks/useClickToMove";
export { useBoardNavigation, type UseBoardNavigationOptions } from "./hooks/useBoardNavigation";
export { usePromotion, type UsePromotionOptions, type PendingPromotion } from "./hooks/usePromotion";

export {
  cpToBarPercent,
  mateToBarPercent,
  formatEvalCp,
  formatMate,
  evalAtPly,
  analysisCoverage,
  type EvalAtPly,
} from "./eval";

export {
  safeFen,
  STARTING_FEN,
  isValidUciPrefix,
  uciToArrow,
} from "./uci";

export {
  analysisArrows,
  boardStylesWithLastMove,
  lastMoveFromUci,
  tagSquareStyle,
  ARROW_BEST,
  ARROW_PLAYED,
  type MoveTagKind,
} from "./analysis";

export {
  BOARD_THEMES,
  themeColors,
  type BoardThemeId,
  type BoardThemeColors,
} from "./board-themes";

export {
  BOARD_LIGHT,
  BOARD_DARK,
  DEFAULT_BOARD_SIZE,
  COMPACT_BOARD_SIZE,
  boardSizeForPreset,
  type BoardSizePreset,
  LAST_MOVE_STYLE,
  SELECTED_SQUARE_STYLE,
  LEGAL_TARGET_STYLE,
} from "./theme";

export {
  lastMoveStyles,
  mergeSquareStyles,
  selectedSquareWithLegalMoves,
} from "./square-styles";
