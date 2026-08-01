"use client";

import { useEffect, useRef } from "react";

type Props = {
  moves: string[];
  activeIndex: number;
  finished: boolean;
};

export function MoveTimeline({ moves, activeIndex, finished }: Props) {
  const endRef = useRef<HTMLLIElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [moves.length, activeIndex]);

  if (moves.length === 0) {
    return (
      <p className="text-xs" style={{ color: "var(--text-muted)" }}>
        Starting position — play the first move on the board.
      </p>
    );
  }

  return (
    <ol className="flex max-h-44 flex-wrap gap-1.5 overflow-y-auto p-0.5 font-mono text-xs">
      {moves.map((san, i) => {
        const isActive = !finished && i === activeIndex - 1;
        const isLast = i === moves.length - 1;
        const moveNum = Math.floor(i / 2) + 1;
        const prefix = i % 2 === 0 ? `${moveNum}.` : "…";
        return (
          <li
            key={`${i}-${san}`}
            ref={isLast ? endRef : undefined}
            className={`rounded-md px-2 py-1 transition-all duration-300 ${
              isActive
                ? "ring-2 ring-[var(--accent)] bg-[color-mix(in_srgb,var(--accent)_14%,white)] text-[var(--accent)] font-semibold"
                : isLast
                  ? "bg-[var(--success-dim)] text-[var(--text)]"
                  : "bg-[var(--bg)] text-[var(--text-muted)] border border-[var(--border)]"
            }`}
          >
            <span className="opacity-60">{prefix}</span> {san}
          </li>
        );
      })}
    </ol>
  );
}
