"use client";

import type { CoachBoardSource } from "@/lib/coach-board-catalog";

type Props = {
  sources: CoachBoardSource[];
  activeId: string | null;
  onSelect: (id: string) => void;
};

export function CoachBoardPicker({ sources, activeId, onSelect }: Props) {
  if (!sources.length) return null;
  return (
    <div className="flex flex-wrap gap-1.5">
      {sources.map((s) => (
        <button
          key={s.id}
          type="button"
          className={`trainer-btn trainer-btn--ghost text-xs ${
            activeId === s.id ? "ring-1 ring-[var(--accent)]" : ""
          }`}
          onClick={() => onSelect(s.id)}
        >
          {s.attachment.mode === "game" ? "♟ " : "📖 "}
          {s.label}
        </button>
      ))}
    </div>
  );
}
