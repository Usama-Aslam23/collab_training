"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import {
  fetchIntelligenceReport,
  rebuildIntelligenceSnapshots,
  type IntelligenceReport,
} from "@/lib/api";

type Props = {
  clientId: string | null;
};

export function StudyQueuePanel({ clientId }: Props) {
  const [report, setReport] = useState<IntelligenceReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [rebuilding, setRebuilding] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  const load = useCallback(async () => {
    if (!clientId) return;
    setLoading(true);
    setErr(null);
    try {
      const r = await fetchIntelligenceReport(clientId);
      setReport(r);
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Could not load intelligence report");
    } finally {
      setLoading(false);
    }
  }, [clientId]);

  useEffect(() => {
    void load();
  }, [load]);

  const onRebuild = async () => {
    if (!clientId) return;
    setRebuilding(true);
    setErr(null);
    try {
      await rebuildIntelligenceSnapshots(clientId);
      await load();
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Rebuild failed");
    } finally {
      setRebuilding(false);
    }
  };

  if (!clientId) return null;

  return (
    <section className="mt-10">
      <div className="mb-3 flex flex-wrap items-end justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold">Study queue</h2>
          <p className="text-sm" style={{ color: "var(--text-muted)" }}>
            Prioritized from your analyzed games — critical moments, repertoire gaps, deep reviews.
          </p>
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            className="trainer-btn trainer-btn--ghost text-xs"
            disabled={loading}
            onClick={() => void load()}
          >
            Refresh
          </button>
          {report && report.pending_snapshot > 0 ? (
            <button
              type="button"
              className="trainer-btn trainer-btn--ghost text-xs"
              disabled={rebuilding}
              onClick={() => void onRebuild()}
            >
              {rebuilding ? "Building…" : `Build snapshots (${report.pending_snapshot})`}
            </button>
          ) : null}
        </div>
      </div>

      {err ? (
        <p className="trainer-card mt-2 px-4 py-3 text-sm" style={{ color: "var(--danger)" }}>
          {err}
        </p>
      ) : null}

      {loading && !report ? (
        <p className="mt-4 text-sm" style={{ color: "var(--text-muted)" }}>
          Loading intelligence…
        </p>
      ) : null}

      {report && report.insights.length > 0 ? (
        <ul className="trainer-card mt-4 space-y-2 p-4 text-sm">
          {report.insights.map((line) => (
            <li key={line} style={{ color: "var(--text-muted)" }}>
              {line}
            </li>
          ))}
        </ul>
      ) : null}

      {report && report.study_queue.length === 0 ? (
        <p className="trainer-card mt-4 px-4 py-6 text-center text-sm" style={{ color: "var(--text-muted)" }}>
          No study items yet.{" "}
          <Link href="/games" style={{ color: "var(--accent)" }}>
            Sync and analyze games
          </Link>{" "}
          to populate your queue.
        </p>
      ) : null}

      {report && report.study_queue.length > 0 ? (
        <ul className="mt-4 space-y-2">
          {report.study_queue.map((item) => (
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
      ) : null}

      {report ? (
        <p className="mt-3 text-xs tabular-nums" style={{ color: "var(--text-muted)" }}>
          {report.games_with_snapshot} / {report.games_analyzed} analyzed games with intelligence data
        </p>
      ) : null}
    </section>
  );
}
