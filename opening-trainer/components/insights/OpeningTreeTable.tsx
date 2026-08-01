"use client";

import { useMemo, useState } from "react";
import type { InsightsOpeningTreeRow } from "@/lib/insights-types";
import {
  buildOpeningForest,
  formatRecord,
  type OpeningTreeNode,
} from "@/lib/opening-tree";

type Props = {
  rows: InsightsOpeningTreeRow[];
  emptyMessage?: string;
};

function StatCells({ stats }: { stats: OpeningTreeNode["stats"] }) {
  if (!stats) {
    return (
      <>
        <td className="tabular-nums text-right" style={{ color: "var(--text-muted)" }}>
          —
        </td>
        <td className="tabular-nums text-right">—</td>
        <td className="tabular-nums text-right">—</td>
        <td className="tabular-nums text-right">—</td>
      </>
    );
  }
  return (
    <>
      <td className="tabular-nums text-right">{stats.games}</td>
      <td className="tabular-nums text-right">{formatRecord(stats.record)}</td>
      <td className="tabular-nums text-right">
        {stats.score_pct != null ? `${stats.score_pct}%` : "—"}
      </td>
      <td className="tabular-nums text-right">
        {stats.avg_accuracy != null ? `${stats.avg_accuracy}%` : "—"}
      </td>
    </>
  );
}

function TreeRow({
  node,
  expanded,
  onToggle,
}: {
  node: OpeningTreeNode;
  expanded: Set<string>;
  onToggle: (id: string) => void;
}) {
  const hasChildren = node.children.length > 0;
  const isOpen = expanded.has(node.id);
  const indent = node.depth * 16;

  return (
    <>
      <tr
        className="border-t"
        style={{ borderColor: "var(--border)" }}
        title={node.label}
      >
        <td className="py-2 pr-2">
          <div className="flex items-start gap-1" style={{ paddingLeft: indent }}>
            {hasChildren ? (
              <button
                type="button"
                className="mt-0.5 w-5 shrink-0 text-left text-xs"
                style={{ color: "var(--accent)" }}
                aria-expanded={isOpen}
                onClick={() => onToggle(node.id)}
              >
                {isOpen ? "▼" : "▶"}
              </button>
            ) : (
              <span className="inline-block w-5 shrink-0" />
            )}
            <span className={node.depth === 0 ? "font-semibold" : ""}>{node.shortLabel}</span>
          </div>
        </td>
        <StatCells stats={node.stats} />
      </tr>
      {hasChildren && isOpen
        ? node.children.map((child) => (
            <TreeRow
              key={child.id}
              node={child}
              expanded={expanded}
              onToggle={onToggle}
            />
          ))
        : null}
    </>
  );
}

export function OpeningTreeTable({ rows, emptyMessage }: Props) {
  const forest = useMemo(() => buildOpeningForest(rows), [rows]);
  const [expanded, setExpanded] = useState<Set<string>>(() => new Set());

  const toggle = (id: string) => {
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  if (forest.length === 0) {
    return (
      <p className="text-sm" style={{ color: "var(--text-muted)" }}>
        {emptyMessage ?? "No opening data for this filter."}
      </p>
    );
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] text-sm">
        <thead>
          <tr className="text-left text-xs uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
            <th className="pb-2 font-medium">Opening / variation</th>
            <th className="pb-2 text-right font-medium">Games</th>
            <th className="pb-2 text-right font-medium">W-D-L</th>
            <th className="pb-2 text-right font-medium">Score</th>
            <th className="pb-2 text-right font-medium">Acc</th>
          </tr>
        </thead>
        <tbody>
          {forest.map((root) => (
            <TreeRow key={root.id} node={root} expanded={expanded} onToggle={toggle} />
          ))}
        </tbody>
      </table>
    </div>
  );
}
