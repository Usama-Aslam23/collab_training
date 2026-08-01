import type { CSSProperties } from "react";

/** Classic cream/brown — hex for inline board styles. */
export const BOARD_LIGHT = "#f0d9b5";
export const BOARD_DARK = "#b58863";

export const DEFAULT_BOARD_SIZE = {
  min: 288,
  max: 560,
  default: 400,
} as const;

/** Inline chat panels — same board chrome, smaller measure */
export const COMPACT_BOARD_SIZE = {
  min: 200,
  max: 280,
  default: 264,
} as const;

export type BoardSizePreset = "default" | "compact";

export function boardSizeForPreset(preset: BoardSizePreset) {
  return preset === "compact" ? COMPACT_BOARD_SIZE : DEFAULT_BOARD_SIZE;
}

export const LAST_MOVE_STYLE: CSSProperties = {
  backgroundColor: "rgba(255, 234, 120, 0.55)",
};

export const SELECTED_SQUARE_STYLE: CSSProperties = {
  backgroundColor: "rgba(59, 111, 217, 0.55)",
  boxShadow: "inset 0 0 0 3px rgba(59, 111, 217, 0.9)",
};

export const LEGAL_TARGET_STYLE: CSSProperties = {
  backgroundImage: "radial-gradient(circle, rgba(59,111,217,0.75) 22%, transparent 23%)",
  backgroundSize: "100% 100%",
};
