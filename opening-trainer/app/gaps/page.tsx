"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import {
  analyzePgn,
  fetchCourses,
  fetchImportedGame,
  type CourseSummary,
  type OpeningGapAnalysis,
} from "@/lib/api";
import { useStudyClientId } from "@/lib/use-study-client-id";

export default function GapsPage() {
  return (
    <Suspense fallback={<div className="trainer-animate-in px-4 py-10">Loading…</div>}>
      <GapsPageInner />
    </Suspense>
  );
}

function GapsPageInner() {
  const searchParams = useSearchParams();
  const clientId = useStudyClientId();
  const gameParam = searchParams.get("game");
  const [pgn, setPgn] = useState("");
  const [side, setSide] = useState<"white" | "black">("white");
  const [courseId, setCourseId] = useState<string>("");
  const [courses, setCourses] = useState<CourseSummary[]>([]);
  const [result, setResult] = useState<OpeningGapAnalysis | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    fetchCourses()
      .then(setCourses)
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!clientId || !gameParam) return;
    const id = parseInt(gameParam, 10);
    if (!Number.isFinite(id)) return;
    fetchImportedGame(clientId, id)
      .then((g) => {
        setPgn(g.raw_pgn);
        const un = g.provider_username?.toLowerCase();
        if (un) {
          if (g.white_player.toLowerCase() === un) setSide("white");
          else if (g.black_player.toLowerCase() === un) setSide("black");
        }
      })
      .catch(() => {});
  }, [clientId, gameParam]);

  const run = async () => {
    setErr(null);
    setResult(null);
    if (!pgn.trim()) {
      setErr("Paste a PGN first.");
      return;
    }
    setLoading(true);
    try {
      const data = await analyzePgn(pgn, side, courseId || undefined);
      setResult(data);
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Analysis failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="trainer-animate-in mx-auto max-w-3xl px-4 py-10">
      <h1 className="text-2xl font-bold tracking-tight">Opening gaps</h1>
      <p className="mt-1 text-sm" style={{ color: "var(--text-muted)" }}>
        Compare a game PGN against your repertoire and find where you left the book.
      </p>

      <div className="trainer-card mt-6 space-y-4 p-5">
        <textarea
          className="trainer-input min-h-[140px] font-mono text-xs"
          placeholder="Paste PGN here…"
          value={pgn}
          onChange={(e) => setPgn(e.target.value)}
        />
        <div className="flex flex-wrap gap-4">
          <label className="flex items-center gap-2 text-sm">
            <span style={{ color: "var(--text-muted)" }}>Your side</span>
            <select
              className="trainer-input w-auto py-1"
              value={side}
              onChange={(e) => setSide(e.target.value as "white" | "black")}
            >
              <option value="white">White</option>
              <option value="black">Black</option>
            </select>
          </label>
          <label className="flex items-center gap-2 text-sm">
            <span style={{ color: "var(--text-muted)" }}>Course (optional)</span>
            <select
              className="trainer-input w-auto max-w-[220px] py-1"
              value={courseId}
              onChange={(e) => setCourseId(e.target.value)}
            >
              <option value="">All courses</option>
              {courses.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.title}
                </option>
              ))}
            </select>
          </label>
        </div>
        <button
          type="button"
          className="trainer-btn trainer-btn--primary"
          disabled={loading}
          onClick={() => void run()}
        >
          {loading ? "Analyzing…" : "Analyze"}
        </button>
      </div>

      {err ? (
        <p className="trainer-card mt-4 px-4 py-3 text-sm" style={{ color: "var(--danger)" }}>
          {err}
        </p>
      ) : null}

      {result ? (
        <div className="mt-8 space-y-4">
          <div className="trainer-card p-4">
            {result.in_book_throughout ? (
              <p className="font-medium" style={{ color: "var(--success)" }}>
                In book for all {result.moves_played} plies checked.
              </p>
            ) : (
              <p>
                <strong>{result.gaps.length}</strong> deviation
                {result.gaps.length === 1 ? "" : "s"}
                {result.first_gap_ply != null
                  ? ` · first off-book at ply ${result.first_gap_ply}`
                  : ""}
              </p>
            )}
            {result.matched_line ? (
              <p className="mt-2 text-sm" style={{ color: "var(--text-muted)" }}>
                Best match: {result.matched_line.line_name} ({result.matched_line.plies_matched}{" "}
                plies)
              </p>
            ) : null}
          </div>

          <ul className="space-y-2">
            {result.gaps.map((g, i) => (
              <li key={`${g.ply}-${i}`} className="trainer-card px-4 py-3">
                <p className="font-medium">
                  Move {g.move_number}: <code className="trainer-code">{g.played_san}</code>
                </p>
                <p className="mt-1 text-sm" style={{ color: "var(--text-muted)" }}>
                  {g.reason}
                  {g.book_moves.length > 0
                    ? ` · Book: ${g.book_moves.join(", ")}`
                    : ""}
                </p>
                {g.line_id ? (
                  <Link
                    href={`/train/${g.line_id}`}
                    className="mt-2 inline-block text-sm font-medium"
                    style={{ color: "var(--accent)" }}
                  >
                    Train {g.line_name ?? "line"} →
                  </Link>
                ) : null}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
