"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { deletePrepLine, fetchPrepLines, type PrepLineSummary } from "@/lib/prep-api";
import { useStudyClientId } from "@/lib/use-study-client-id";

export default function PrepPage() {
  const clientId = useStudyClientId();
  const [lines, setLines] = useState<PrepLineSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState<string | null>(null);

  const reload = useCallback(async () => {
    if (!clientId) return;
    setLoading(true);
    try {
      setLines(await fetchPrepLines(clientId));
      setErr(null);
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Failed to load");
    } finally {
      setLoading(false);
    }
  }, [clientId]);

  useEffect(() => {
    void reload();
  }, [reload]);

  const remove = async (id: string) => {
    if (!clientId || !confirm("Delete this prep line?")) return;
    await deletePrepLine(clientId, id);
    void reload();
  };

  return (
    <div className="trainer-animate-in mx-auto max-w-3xl px-4 py-10">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Chess prep</h1>
          <p className="mt-1 text-sm" style={{ color: "var(--text-muted)" }}>
            Build lines, add comments, and train them later. Import or export PGN anytime.
          </p>
        </div>
        <Link href="/prep/new" className="trainer-btn trainer-btn--primary">
          New line
        </Link>
      </div>

      {loading && <p className="mt-8 text-sm">Loading…</p>}
      {err && (
        <p className="mt-8 text-sm text-red-600" role="alert">
          {err}
        </p>
      )}

      {!loading && !lines.length && !err && (
        <p className="trainer-card mt-8 px-4 py-6 text-sm" style={{ color: "var(--text-muted)" }}>
          No saved lines yet.{" "}
          <Link href="/prep/new" className="font-medium underline" style={{ color: "var(--accent)" }}>
            Create one
          </Link>{" "}
          or ask the coach to add a line from chat.
        </p>
      )}

      <ul className="mt-6 flex flex-col gap-3">
        {lines.map((ln) => (
          <li key={ln.id} className="trainer-card flex flex-wrap items-center justify-between gap-3 px-4 py-4">
            <div>
              <Link href={`/prep/${ln.id}`} className="font-semibold hover:underline">
                {ln.name}
              </Link>
              <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                {ln.side} · {ln.move_count} plies main line
                {ln.branch_count > ln.move_count
                  ? ` · ${ln.branch_count} branches`
                  : ln.branch_count > 0
                    ? ` · ${ln.branch_count} moves in tree`
                    : ""}
                {ln.mastery > 0 ? ` · ${Math.round(ln.mastery)}% mastery` : ""}
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Link href={`/prep/train/${ln.id}?all=1`} className="trainer-btn trainer-btn--primary">
                Train
              </Link>
              <Link href={`/prep/${ln.id}`} className="trainer-btn trainer-btn--ghost">
                Edit
              </Link>
              <button
                type="button"
                className="trainer-btn trainer-btn--ghost text-red-600"
                onClick={() => void remove(ln.id)}
              >
                Delete
              </button>
            </div>
          </li>
        ))}
      </ul>
    </div>
  );
}
