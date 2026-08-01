"use client";

import Link from "next/link";
import type { StudyQueueItem } from "@/lib/api";

type Props = {
  items: StudyQueueItem[];
};

export function InsightsStudyQueue({ items }: Props) {
  if (items.length === 0) {
    return (
      <p className="text-sm" style={{ color: "var(--text-muted)" }}>
        No study items in this window.{" "}
        <Link href="/games" style={{ color: "var(--accent)" }}>
          Sync and analyze games
        </Link>
        .
      </p>
    );
  }

  return (
    <ul className="space-y-2">
      {items.map((item) => (
        <li key={item.id}>
          <Link
            href={item.href}
            className="trainer-variation-card flex flex-col gap-1 py-3 sm:flex-row sm:items-center sm:justify-between"
          >
            <div>
              <span
                className="text-[10px] font-semibold uppercase tracking-wide"
                style={{ color: "var(--accent)" }}
              >
                {item.kind.replace(/_/g, " ")}
              </span>
              <p className="font-semibold">{item.title}</p>
              <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                {item.subtitle}
              </p>
            </div>
            <span className="text-sm font-medium" style={{ color: "var(--accent)" }}>
              {item.action_label} →
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
