"use client";

import type { VerifiedTacticalMotif } from "@/lib/analysis-types";
import { formatMotifLabel, motifTooltip } from "@/lib/insights-display";

type Props = {
  themes: VerifiedTacticalMotif[];
  max?: number;
  compact?: boolean;
};

export function TacticalMotifChips({ themes, max, compact }: Props) {
  const items = max != null ? themes.slice(0, max) : themes;
  if (items.length === 0) return null;

  return (
    <div className="flex flex-wrap gap-1.5" role="list">
      {items.map((t, idx) => {
        const label = formatMotifLabel(t.motif);
        const pct = Number.isFinite(t.confidence) ? Math.round(t.confidence * 100) : null;
        return (
          <span
            key={`${t.motif}-${t.associated_move_uci}-${idx}`}
            title={motifTooltip(t)}
            className={
              compact
                ? "inline-flex items-center gap-1 rounded-md border px-1.5 py-0.5 text-[10px]"
                : "inline-flex items-center gap-1.5 rounded-lg border px-2 py-1 text-xs"
            }
            style={{
              borderColor: "var(--border)",
              background: t.engine_confirmed ? "var(--success-dim)" : "var(--bg-elevated)",
            }}
          >
            <span className="font-medium">{label}</span>
            {pct != null ? (
              <span className="tabular-nums" style={{ color: "var(--text-muted)" }}>
                {pct}%
              </span>
            ) : null}
            {!compact && t.eval_impact_cp != null ? (
              <span className="tabular-nums" style={{ color: "var(--text-muted)" }}>
                · {t.eval_impact_cp} cp
              </span>
            ) : null}
          </span>
        );
      })}
    </div>
  );
}
