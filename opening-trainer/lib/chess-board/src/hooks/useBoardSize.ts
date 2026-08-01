"use client";

import { useEffect, useRef, useState } from "react";
import { DEFAULT_BOARD_SIZE } from "../theme";

/** Snap to multiple of 8 so each square gets whole pixels (avoids grid bleed). */
export function snapBoardSize(
  width: number,
  min: number = DEFAULT_BOARD_SIZE.min,
  max: number = DEFAULT_BOARD_SIZE.max,
): number {
  const clamped = Math.min(Math.max(width, min), max);
  return Math.round(clamped / 8) * 8;
}

export function useBoardSize(
  min: number = DEFAULT_BOARD_SIZE.min,
  max: number = DEFAULT_BOARD_SIZE.max,
  defaultSize: number = DEFAULT_BOARD_SIZE.default,
) {
  /** Measures available width only — not the pixel-sized board (avoids DnD/grid mismatch). */
  const sizerRef = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState<number>(() => snapBoardSize(defaultSize, min, max));

  useEffect(() => {
    const el = sizerRef.current;
    if (!el) return;

    let frame = 0;
    const update = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const w = Math.floor(el.getBoundingClientRect().width);
        if (w < 16) return;
        const next = snapBoardSize(w, min, max);
        setSize((prev) => (prev === next ? prev : next));
      });
    };

    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    window.addEventListener("resize", update);
    return () => {
      cancelAnimationFrame(frame);
      ro.disconnect();
      window.removeEventListener("resize", update);
    };
  }, [min, max]);

  return { sizerRef, size };
}
