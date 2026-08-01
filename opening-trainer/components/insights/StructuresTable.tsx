"use client";

import type { InsightsStructureRow } from "@/lib/insights-types";
import { formatRecord } from "@/lib/opening-tree";

type Props = {
  rows: InsightsStructureRow[];
};

export function StructuresTable({ rows }: Props) {
  if (rows.length === 0) {
    return (
      <p className="text-sm" style={{ color: "var(--text-muted)" }}>
        No pawn structures reached in this window.
      </p>
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[520px] text-sm">
        <thead>
          <tr className="text-left text-xs uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
            <th className="pb-2 font-medium">Structure</th>
            <th className="pb-2 text-right font-medium">Games</th>
            <th className="pb-2 text-right font-medium">W-D-L</th>
            <th className="pb-2 text-right font-medium">Score</th>
            <th className="pb-2 text-right font-medium">Acc</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr
              key={row.structure_id}
              className="border-t"
              style={{ borderColor: "var(--border)" }}
            >
              <td className="py-2 font-medium">{row.name}</td>
              <td className="py-2 text-right tabular-nums">{row.games}</td>
              <td className="py-2 text-right tabular-nums">{formatRecord(row.record)}</td>
              <td className="py-2 text-right tabular-nums">
                {row.score_pct != null ? `${row.score_pct}%` : "—"}
              </td>
              <td className="py-2 text-right tabular-nums">
                {row.avg_accuracy != null ? `${row.avg_accuracy}%` : "—"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
