"use client";

import { useCallback, useEffect } from "react";

export type UseBoardNavigationOptions = {
  ply: number;
  maxPly: number;
  onChange: (ply: number) => void;
  /** When false, keyboard shortcuts are disabled */
  enabled?: boolean;
  /** Half-moves per nav step. Use 2 for opening-trainer full-move review. */
  step?: number;
};

/**
 * Keyboard: Home/End = first/last, ArrowLeft/ArrowRight = prev/next ply.
 * Matches analysis boards on Lichess and Chess.com.
 */
export function useBoardNavigation({
  ply,
  maxPly,
  onChange,
  enabled = true,
  step = 1,
}: UseBoardNavigationOptions) {
  const delta = Math.max(1, step);
  const goFirst = useCallback(() => onChange(0), [onChange]);
  const goPrev = useCallback(() => onChange(Math.max(0, ply - delta)), [delta, onChange, ply]);
  const goNext = useCallback(() => onChange(Math.min(maxPly, ply + delta)), [delta, maxPly, onChange, ply]);
  const goLast = useCallback(() => onChange(maxPly), [maxPly, onChange]);

  useEffect(() => {
    if (!enabled) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;
      switch (e.key) {
        case "ArrowLeft":
          e.preventDefault();
          if (ply > 0) goPrev();
          break;
        case "ArrowRight":
          e.preventDefault();
          if (ply < maxPly) goNext();
          break;
        case "Home":
          e.preventDefault();
          if (ply > 0) goFirst();
          break;
        case "End":
          e.preventDefault();
          if (ply < maxPly) goLast();
          break;
        default:
          break;
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [enabled, goFirst, goLast, goNext, goPrev, maxPly, ply]);

  return {
    atStart: ply <= 0,
    atEnd: maxPly <= 0 || ply >= maxPly,
    goFirst,
    goPrev,
    goNext,
    goLast,
  };
}
