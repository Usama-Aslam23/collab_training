"use client";

import { formatMotifLabel } from "@/lib/insights-display";
import type { InsightsMotifRow, InsightsMotifsByStructure } from "@/lib/insights-types";

type Props = {
  motifs: InsightsMotifRow[];
  byStructure?: InsightsMotifsByStructure[];
};

export function MissedMotifsPanel({ motifs, byStructure }: Props) {
  const maxCount = motifs[0]?.count ?? 1;

  if (motifs.length === 0) {
    return (
      <p className="text-sm" style={{ color: "var(--text-muted)" }}>
        No tagged tactical motifs in this window.
      </p>
    );
  }

  return (
    <div className="space-y-6">
      <ul className="space-y-2">
        {motifs.map((m) => (
          <li key={m.motif} className="flex items-center gap-3 text-sm">
            <span className="w-36 shrink-0 font-medium">{formatMotifLabel(m.motif)}</span>
            <div
              className="h-2 flex-1 rounded-full"
              style={{ background: "var(--border)" }}
            >
              <div
                className="h-2 rounded-full"
                style={{
                  width: `${Math.max(4, (m.count / maxCount) * 100)}%`,
                  background: "var(--accent)",
                }}
              />
            </div>
            <span className="w-8 text-right tabular-nums" style={{ color: "var(--text-muted)" }}>
              {m.count}
            </span>
          </li>
        ))}
      </ul>

      {byStructure && byStructure.length > 0 ? (
        <div>
          <h4 className="mb-2 text-xs font-semibold uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
            By structure
          </h4>
          <ul className="space-y-2 text-sm">
            {byStructure.slice(0, 8).map((block) => (
              <li key={block.structure_id}>
                <span className="font-medium">{block.name}</span>
                <span style={{ color: "var(--text-muted)" }}>
                  {" "}
                  —{" "}
                  {block.motifs
                    .slice(0, 3)
                    .map((m) => `${formatMotifLabel(m.motif)} (${m.count})`)
                    .join(", ")}
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
