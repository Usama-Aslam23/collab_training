"use client";

import { LIMIT_OPTIONS, type InsightsFilters } from "@/lib/insights-filters";

type Props = {
  draft: InsightsFilters;
  onChange: (next: InsightsFilters) => void;
  onApply: () => void;
  loading?: boolean;
};

const TIME_CLASSES = ["", "bullet", "blitz", "rapid", "daily", "classical"] as const;
const SOURCES = ["", "lichess", "chesscom"] as const;

export function InsightsFilterBar({ draft, onChange, onApply, loading }: Props) {
  const set = <K extends keyof InsightsFilters>(key: K, value: InsightsFilters[K]) => {
    onChange({ ...draft, [key]: value });
  };

  return (
    <div className="trainer-card p-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-6">
        <label className="flex flex-col gap-1 text-xs">
          <span style={{ color: "var(--text-muted)" }}>Last N games</span>
          <select
            className="trainer-input text-sm"
            value={draft.limit}
            onChange={(e) => set("limit", Number(e.target.value))}
          >
            {LIMIT_OPTIONS.map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </select>
        </label>

        <label className="flex flex-col gap-1 text-xs">
          <span style={{ color: "var(--text-muted)" }}>Time control</span>
          <select
            className="trainer-input text-sm"
            value={draft.timeClass}
            onChange={(e) => set("timeClass", e.target.value)}
          >
            {TIME_CLASSES.map((tc) => (
              <option key={tc || "all"} value={tc}>
                {tc ? tc.charAt(0).toUpperCase() + tc.slice(1) : "All"}
              </option>
            ))}
          </select>
        </label>

        <label className="flex flex-col gap-1 text-xs">
          <span style={{ color: "var(--text-muted)" }}>Source</span>
          <select
            className="trainer-input text-sm"
            value={draft.source}
            onChange={(e) => set("source", e.target.value)}
          >
            {SOURCES.map((s) => (
              <option key={s || "all"} value={s}>
                {s === "chesscom" ? "Chess.com" : s ? "Lichess" : "All"}
              </option>
            ))}
          </select>
        </label>

        <label className="flex flex-col gap-1 text-xs">
          <span style={{ color: "var(--text-muted)" }}>Since</span>
          <input
            type="date"
            className="trainer-input text-sm"
            value={draft.since}
            onChange={(e) => set("since", e.target.value)}
          />
        </label>

        <label className="flex flex-col gap-1 text-xs">
          <span style={{ color: "var(--text-muted)" }}>Until</span>
          <input
            type="date"
            className="trainer-input text-sm"
            value={draft.until}
            onChange={(e) => set("until", e.target.value)}
          />
        </label>

        <label className="flex flex-col gap-1 text-xs">
          <span style={{ color: "var(--text-muted)" }}>Opening filter</span>
          <input
            type="text"
            className="trainer-input text-sm"
            placeholder="e.g. sicilian"
            value={draft.opening}
            onChange={(e) => set("opening", e.target.value)}
          />
        </label>
      </div>

      <div className="mt-3 flex flex-wrap gap-2">
        <button
          type="button"
          className="trainer-btn trainer-btn--primary text-sm"
          disabled={loading}
          onClick={onApply}
        >
          {loading ? "Loading…" : "Apply filters"}
        </button>
      </div>
    </div>
  );
}
