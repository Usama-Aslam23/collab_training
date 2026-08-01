export type BoardThemeId = "classic" | "blue" | "green";

export type BoardThemeColors = {
  light: string;
  dark: string;
};

export const BOARD_THEMES: Record<BoardThemeId, BoardThemeColors> = {
  classic: { light: "#f0d9b5", dark: "#b58863" },
  blue: { light: "#dee3e6", dark: "#8ca2ad" },
  green: { light: "#ffffdd", dark: "#86a666" },
};

export function themeColors(theme: BoardThemeId = "classic"): BoardThemeColors {
  return BOARD_THEMES[theme] ?? BOARD_THEMES.classic;
}
