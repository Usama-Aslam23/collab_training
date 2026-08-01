"use client";

import { useBoardNavigation } from "../hooks/useBoardNavigation";

export type BoardNavigationProps = {
  ply: number;
  maxPly: number;
  onChange: (ply: number) => void;
  /** e.g. "Move 12 / 40" or "12 / 40" */
  label?: string;
  enableKeyboard?: boolean;
  className?: string;
  /** Optional flip board control */
  onFlip?: () => void;
  flipLabel?: string;
  /** Half-moves per step (default 1). Use 2 for trainer full-move review. */
  step?: number;
};

function IconFirst() {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden>
      <path d="M6 6h2v12H6V6zm4 0h2v12h-2V6zm8 0v12h-2l-4-6 4-6h2z" />
    </svg>
  );
}

function IconPrev() {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden>
      <path d="M14 6l-6 6 6 6V6z" />
    </svg>
  );
}

function IconNext() {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden>
      <path d="M10 6l6 6-6 6V6z" />
    </svg>
  );
}

function IconLast() {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor" aria-hidden>
      <path d="M6 6h2v12H6V6zm10 0l4 6-4 6h-2l4-6-4-6h2z" />
    </svg>
  );
}

function IconFlip() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden>
      <path d="M7 16V4m0 0L3 8m4-4l4 4M17 8v12m0 0l4-4m-4 4l-4-4" />
    </svg>
  );
}

export function BoardNavigation({
  ply,
  maxPly,
  onChange,
  label,
  enableKeyboard = true,
  className = "",
  onFlip,
  flipLabel = "Flip",
  step = 1,
}: BoardNavigationProps) {
  const { atStart, atEnd, goFirst, goPrev, goNext, goLast } = useBoardNavigation({
    ply,
    maxPly,
    onChange,
    enabled: enableKeyboard,
    step,
  });

  const navClass = className ? `chess-board-nav ${className}` : "chess-board-nav";

  return (
    <div className={navClass} role="toolbar" aria-label="Board navigation">
      <button
        type="button"
        className="chess-board-nav__btn"
        disabled={atStart}
        onClick={goFirst}
        title="First move (Home)"
        aria-label="First move"
      >
        <IconFirst />
      </button>
      <button
        type="button"
        className="chess-board-nav__btn"
        disabled={atStart}
        onClick={goPrev}
        title="Previous move (Left arrow)"
        aria-label="Previous move"
      >
        <IconPrev />
      </button>
      <button
        type="button"
        className="chess-board-nav__btn"
        disabled={atEnd}
        onClick={goNext}
        title="Next move (Right arrow)"
        aria-label="Next move"
      >
        <IconNext />
      </button>
      <button
        type="button"
        className="chess-board-nav__btn"
        disabled={atEnd}
        onClick={goLast}
        title="Last move (End)"
        aria-label="Last move"
      >
        <IconLast />
      </button>
      {onFlip ? (
        <button
          type="button"
          className="chess-board-nav__btn"
          onClick={onFlip}
          title={flipLabel}
          aria-label={flipLabel}
        >
          <IconFlip />
        </button>
      ) : null}
      <span className="chess-board-nav__label">
        {label ?? `${ply} / ${maxPly}`}
      </span>
    </div>
  );
}
