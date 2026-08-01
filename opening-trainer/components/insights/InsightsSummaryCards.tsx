"use client";

import type { InsightsStatRow } from "@/lib/insights-types";
import { formatRecord } from "@/lib/opening-tree";

type Props = {
  scopeLabel: string;
  matched: number;
  scanned: number;
  pendingSnapshots: number;
  overall?: InsightsStatRow;
  onRebuild?: () => void;
  rebuilding?: boolean;
};

export function InsightsSummaryCards({
  scopeLabel,
  matched,
  scanned,
  pendingSnapshots,
  overall,
  onRebuild,
  rebuilding,
}: Props) {
  const rec = overall?.record;

  return (
    <div className="space-y-3">
      <p className="text-sm" style={{ color: "var(--text-muted)" }}>
        {scopeLabel}
        {scanned > 0 ? (
          <>
            {" "}
            · <span className="tabular-nums">{matched}</span> matched of{" "}
            <span className="tabular-nums">{scanned}</span> scanned
          </>
        ) : null}
      </p>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div className="trainer-card p-4">
          <p className="text-xs uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
            Games
          </p>
          <p className="mt-1 text-2xl font-bold tabular-nums">{matched}</p>
        </div>
        <div className="trainer-card p-4">
          <p className="text-xs uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
            Record
          </p>
          <p className="mt-1 text-2xl font-bold tabular-nums">{formatRecord(rec)}</p>
        </div>
        <div className="trainer-card p-4">
          <p className="text-xs uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
            Score
          </p>
          <p className="mt-1 text-2xl font-bold tabular-nums">
            {overall?.score_pct != null ? `${overall.score_pct}%` : "—"}
          </p>
        </div>
        <div className="trainer-card p-4">
          <p className="text-xs uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
            Avg accuracy
          </p>
          <p className="mt-1 text-2xl font-bold tabular-nums">
            {overall?.avg_accuracy != null ? `${overall.avg_accuracy}%` : "—"}
          </p>
        </div>
      </div>

      {pendingSnapshots > 0 ? (
        <div
          className="trainer-card flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm"
          style={{ borderColor: "color-mix(in srgb, var(--warn) 40%, var(--border))" }}
        >
          <span style={{ color: "var(--text-muted)" }}>
            {pendingSnapshots} analyzed game(s) missing intelligence snapshots.
          </span>
          {onRebuild ? (
            <button
              type="button"
              className="trainer-btn trainer-btn--ghost text-xs"
              disabled={rebuilding}
              onClick={onRebuild}
            >
              {rebuilding ? "Building…" : "Build snapshots"}
            </button>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
