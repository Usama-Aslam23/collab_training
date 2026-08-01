"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  enqueueAnalysisV2,
  fetchActiveAnalysisJobV2,
  fetchAnalysisJobV2,
  listImportedGames,
  resetLegacyBatchAnalysis,
  type AnalysisJobV2Status,
  type ImportedGameSummary,
} from "@/lib/api";
import { useStudyClientId } from "@/lib/use-study-client-id";

const TIME_FILTERS = ["bullet", "blitz", "rapid", "daily"] as const;
const PAGE_SIZE = 25;
const JOB_STORAGE_KEY = "chessapp:analysisJobId";

function jobStorageKey(clientId: string) {
  return `${JOB_STORAGE_KEY}:${clientId}`;
}

function isJobFinished(job: AnalysisJobV2Status): boolean {
  if (job.status === "done" || job.status === "cancelled") return true;
  const finished = job.completed + job.failed;
  return job.total > 0 && finished >= job.total;
}

function isJobActive(job: AnalysisJobV2Status | null): boolean {
  if (job == null) return false;
  if (isJobFinished(job)) return false;
  return job.status === "queued" || job.status === "running";
}

function jobProgress(job: AnalysisJobV2Status) {
  const finished = job.completed + job.failed;
  const pct = job.total > 0 ? Math.min(100, Math.round((finished / job.total) * 100)) : 0;
  return { finished, pct };
}

function runningStatusMessage(job: AnalysisJobV2Status): string {
  const { finished, pct } = jobProgress(job);
  if (job.status === "queued") {
    return `Queued ${job.total} games — waiting for worker…`;
  }
  const parallel = job.running_game_ids?.length ?? job.counts?.running ?? 0;
  return `Analyzing ${finished} of ${job.total} (${pct}%) · ${parallel} in parallel`;
}

function finishedStatusMessage(job: AnalysisJobV2Status): string {
  if (job.failed > 0) {
    return `Analysis finished: ${job.completed} succeeded, ${job.failed} failed.`;
  }
  return `Analysis finished: ${job.completed} of ${job.total} games analyzed.`;
}

function jobToBatchUi(job: AnalysisJobV2Status) {
  const active = isJobActive(job);
  const done = isJobFinished(job);
  return {
    status: active ? ("running" as const) : done ? ("done" as const) : ("idle" as const),
    total: job.total,
    completed: job.completed,
    failed: job.failed,
    current_game_ids: job.running_game_ids ?? [],
    current_run_ids: [] as number[],
    errors: [] as { game_id: number; run_id?: number; error: string }[],
  };
}

type AppliedFilters = {
  timeClasses: string[];
  sinceDate: string;
  untilDate: string;
  source: string;
};

const EMPTY_FILTERS: AppliedFilters = {
  timeClasses: [],
  sinceDate: "",
  untilDate: "",
  source: "",
};

export default function GamesPage() {
  const clientId = useStudyClientId();
  const [games, setGames] = useState<ImportedGameSummary[]>([]);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [initialized, setInitialized] = useState(false);

  const [draft, setDraft] = useState<AppliedFilters>(EMPTY_FILTERS);
  const [applied, setApplied] = useState<AppliedFilters>(EMPTY_FILTERS);
  const [batch, setBatch] = useState<ReturnType<typeof jobToBatchUi> | null>(null);
  const [liveJob, setLiveJob] = useState<AnalysisJobV2Status | null>(null);
  const [batchMsg, setBatchMsg] = useState<string | null>(null);
  const [activeJobId, setActiveJobId] = useState<number | null>(null);
  const [page, setPage] = useState(1);
  const prevBatchRunning = useRef(false);

  const fetchGames = useCallback(
    async (filters: AppliedFilters) => {
      if (!clientId) return;
      setLoading(true);
      setErr(null);
      try {
        const rows = await listImportedGames(clientId, {
          limit: 500,
          source: filters.source || undefined,
          time_class: filters.timeClasses.length ? filters.timeClasses : undefined,
          since_date: filters.sinceDate || undefined,
          until_date: filters.untilDate || undefined,
        });
        setGames(rows);
        setApplied(filters);
        setPage(1);
      } catch (e: unknown) {
        setErr(e instanceof Error ? e.message : "Failed to load games");
        setGames([]);
      } finally {
        setLoading(false);
        setInitialized(true);
      }
    },
    [clientId],
  );

  useEffect(() => {
    if (!clientId) return;
    void fetchGames(EMPTY_FILTERS);
    void resetLegacyBatchAnalysis(clientId).catch(() => undefined);
  }, [clientId, fetchGames]);

  useEffect(() => {
    if (!clientId) return;
    const stored = sessionStorage.getItem(jobStorageKey(clientId));
    if (stored) {
      const id = Number(stored);
      if (Number.isFinite(id) && id > 0) setActiveJobId(id);
    }
  }, [clientId]);

  useEffect(() => {
    if (!clientId) return;
    let cancelled = false;
    const poll = async () => {
      try {
        let job: AnalysisJobV2Status | null = null;
        if (activeJobId) {
          job = await fetchAnalysisJobV2(clientId, activeJobId);
        } else {
          const active = await fetchActiveAnalysisJobV2(clientId);
          if (active && "job_id" in active && active.job_id != null) {
            job = active as AnalysisJobV2Status;
            if (!cancelled) {
              setActiveJobId(job.job_id);
              sessionStorage.setItem(jobStorageKey(clientId), String(job.job_id));
            }
          }
        }
        if (!cancelled && job) {
          const wasRunning = prevBatchRunning.current;
          const running = isJobActive(job);
          const finished = isJobFinished(job);
          setLiveJob(job);
          setBatch(jobToBatchUi(job));
          if (running) {
            prevBatchRunning.current = true;
            setBatchMsg(runningStatusMessage(job));
          } else if (wasRunning && finished) {
            prevBatchRunning.current = false;
            setBatchMsg(finishedStatusMessage(job));
            sessionStorage.removeItem(jobStorageKey(clientId));
            setActiveJobId(null);
            void fetchGames(applied);
          } else if (finished) {
            prevBatchRunning.current = false;
            setBatchMsg(finishedStatusMessage(job));
            sessionStorage.removeItem(jobStorageKey(clientId));
            setActiveJobId(null);
            void fetchGames(applied);
          }
        }
      } catch {
        /* ignore */
      }
    };
    void poll();
    const intervalMs = activeJobId != null ? 1000 : 2500;
    const timer = setInterval(() => {
      void poll();
    }, intervalMs);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [clientId, activeJobId, applied, fetchGames]);

  const startBatchAnalyze = async (opts: {
    limit?: number;
    game_ids?: number[];
    rerun?: boolean;
    only_unanalyzed?: boolean;
  }) => {
    if (!clientId) return;
    setBatchMsg(null);
    setLiveJob(null);
    setErr(null);
    try {
      await resetLegacyBatchAnalysis(clientId).catch(() => undefined);
      const res = await enqueueAnalysisV2(clientId, {
        limit: opts.limit ?? 20,
        game_ids: opts.game_ids,
        rerun: opts.rerun ?? false,
        only_unanalyzed: opts.only_unanalyzed ?? true,
        concurrency: 5,
      });
      if (!res.job_id || res.queued === 0) {
        setBatchMsg(res.queued === 0 ? "No games need analysis." : res.message);
        setBatch(null);
        setActiveJobId(null);
        sessionStorage.removeItem(jobStorageKey(clientId));
        return;
      }
      setActiveJobId(res.job_id);
      sessionStorage.setItem(jobStorageKey(clientId), String(res.job_id));
      const placeholder: AnalysisJobV2Status = {
        job_id: res.job_id,
        status: "queued",
        concurrency: 5,
        total: res.queued,
        completed: 0,
        failed: 0,
        running_game_ids: [],
      };
      setLiveJob(placeholder);
      setBatch(jobToBatchUi(placeholder));
      setBatchMsg(runningStatusMessage(placeholder));
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Batch analysis failed");
    }
  };

  const applyFilters = () => {
    void fetchGames(draft);
  };

  const clearFilters = () => {
    setDraft(EMPTY_FILTERS);
    void fetchGames(EMPTY_FILTERS);
  };

  const toggleDraftTc = (tc: string) => {
    setDraft((prev) => ({
      ...prev,
      timeClasses: prev.timeClasses.includes(tc)
        ? prev.timeClasses.filter((x) => x !== tc)
        : [...prev.timeClasses, tc],
    }));
  };

  const activeFilterCount =
    applied.timeClasses.length +
    (applied.source ? 1 : 0) +
    (applied.sinceDate ? 1 : 0) +
    (applied.untilDate ? 1 : 0);

  const totalPages = Math.max(1, Math.ceil(games.length / PAGE_SIZE));
  const currentPage = Math.min(page, totalPages);
  const pageStart = (currentPage - 1) * PAGE_SIZE;
  const pageGames = games.slice(pageStart, pageStart + PAGE_SIZE);
  const showProgress =
    liveJob != null &&
    liveJob.total > 0 &&
    (isJobActive(liveJob) || isJobFinished(liveJob));
  const progress = liveJob ? jobProgress(liveJob) : { finished: 0, pct: 0 };

  return (
    <div className="trainer-animate-in mx-auto max-w-5xl px-4 py-10">
      <h1 className="text-2xl font-bold tracking-tight">Cached games</h1>
      <p className="mt-1 text-sm" style={{ color: "var(--text-muted)" }}>
        Stored in your trainer database after sync.{" "}
        <Link href="/account" style={{ color: "var(--accent)" }}>
          Account → Sync games
        </Link>
      </p>

      <div className="mt-6 flex flex-col gap-6 lg:flex-row lg:items-start">
        <div className="min-w-0 flex-1">
      <div className="trainer-card flex flex-wrap items-center gap-3 p-4">
        <button
          type="button"
          className="trainer-btn text-sm"
          disabled={!clientId || isJobActive(liveJob)}
          onClick={() => void startBatchAnalyze({ limit: 20 })}
        >
          {isJobActive(liveJob) && liveJob && !isJobFinished(liveJob)
            ? `Analyzing ${jobProgress(liveJob).finished}/${liveJob.total}…`
            : "Analyze up to 20 games"}
        </button>
        <button
          type="button"
          className="trainer-btn trainer-btn--ghost text-sm"
          disabled={!clientId || isJobActive(liveJob) || games.length === 0}
          onClick={() => void startBatchAnalyze({ game_ids: games.map((g) => g.id) })}
        >
          Analyze all shown
        </button>
        <button
          type="button"
          className="trainer-btn trainer-btn--ghost text-sm"
          disabled={!clientId || isJobActive(liveJob) || games.length === 0}
          onClick={() =>
            void startBatchAnalyze({
              game_ids: games.map((g) => g.id),
              rerun: true,
              only_unanalyzed: false,
            })
          }
        >
          Re-analyze all shown
        </button>
      </div>

      {showProgress && liveJob ? (
        <div
          className="trainer-card mt-3 px-4 py-3"
          role="status"
          aria-live="polite"
          aria-busy={isJobActive(liveJob)}
        >
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <p className="text-sm font-medium tabular-nums">
              {batchMsg ?? runningStatusMessage(liveJob)}
            </p>
            <span className="text-sm font-semibold tabular-nums" style={{ color: "var(--accent)" }}>
              {progress.pct}%
            </span>
          </div>
          <div
            className="mt-2 h-3 rounded-full overflow-hidden"
            style={{ background: "var(--border)" }}
          >
            <div
              className="h-full transition-all duration-500"
              style={{
                width: `${progress.pct}%`,
                background: liveJob.status === "done" ? "var(--accent)" : "var(--accent)",
              }}
            />
          </div>
          <p className="mt-2 text-xs tabular-nums" style={{ color: "var(--text-muted)" }}>
            {liveJob.completed} succeeded
            {liveJob.failed > 0 ? ` · ${liveJob.failed} failed` : ""}
            {isJobActive(liveJob) && liveJob.counts?.pending != null
              ? ` · ${liveJob.counts.pending} queued`
              : ""}
            {isJobActive(liveJob) && (liveJob.running_game_ids?.length ?? 0) > 0
              ? ` · ${liveJob.running_game_ids!.length} running now`
              : ""}
          </p>
        </div>
      ) : null}

      <p className="mt-4 text-sm" style={{ color: "var(--text-muted)" }}>
        {!clientId
          ? "Loading account…"
          : !initialized
            ? "Loading games…"
            : loading
              ? "Updating list…"
              : `Showing ${games.length} game${games.length === 1 ? "" : "s"}${
                  activeFilterCount > 0 ? ` (${activeFilterCount} filter${activeFilterCount === 1 ? "" : "s"} active)` : ""
                }`}
      </p>

      {err ? (
        <p className="trainer-card mt-4 px-4 py-3 text-sm" style={{ color: "var(--danger)" }}>
          {err}
        </p>
      ) : null}

      <ul className="mt-4 space-y-2">
        {!initialized || (loading && games.length === 0) ? (
          <li style={{ color: "var(--text-muted)" }}>Loading…</li>
        ) : games.length === 0 ? (
          <li className="trainer-card px-4 py-8 text-center" style={{ color: "var(--text-muted)" }}>
            No cached games match these filters.{" "}
            <Link href="/account" style={{ color: "var(--accent)" }}>
              Sync games
            </Link>{" "}
            on Account first, or clear filters.
          </li>
        ) : (
          pageGames.map((g) => (
            <li key={g.id}>
              <Link
                href={`/games/${g.id}`}
                className="trainer-card block px-4 py-3 transition-shadow hover:shadow-md"
              >
                <span className="font-semibold">
                  {g.white_player} vs {g.black_player}
                </span>
                <span className="ml-2 text-sm tabular-nums" style={{ color: "var(--text-muted)" }}>
                  {g.result}
                </span>
                <br />
                <span className="text-xs" style={{ color: "var(--text-muted)" }}>
                  {g.source}
                  {g.time_class ? ` · ${g.time_class}` : ""}
                  {g.opening_name ? ` · ${g.opening_name}` : ""}
                  {g.played_at ? ` · ${new Date(g.played_at).toLocaleDateString()}` : ""}
                  {g.analysis_complete ? " · analyzed" : " · needs analysis"}
                  {batch?.current_game_ids.includes(g.id) ? " · analyzing…" : ""}
                </span>
              </Link>
            </li>
          ))
        )}
      </ul>

      {totalPages > 1 ? (
        <div className="mt-4 flex items-center justify-between gap-3">
          <button
            type="button"
            className="trainer-btn trainer-btn--ghost text-xs"
            disabled={currentPage <= 1}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
          >
            ← Prev
          </button>
          <span className="text-xs tabular-nums" style={{ color: "var(--text-muted)" }}>
            Page {currentPage} of {totalPages} · {pageStart + 1}–
            {Math.min(pageStart + PAGE_SIZE, games.length)} of {games.length}
          </span>
          <button
            type="button"
            className="trainer-btn trainer-btn--ghost text-xs"
            disabled={currentPage >= totalPages}
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
          >
            Next →
          </button>
        </div>
      ) : null}
        </div>

        <aside className="w-full shrink-0 lg:w-72">
          <form
            className="trainer-card space-y-3 p-4 lg:sticky lg:top-20"
            onSubmit={(e) => {
              e.preventDefault();
              applyFilters();
            }}
          >
            <p className="text-xs font-semibold uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
              Filters
            </p>
            <div className="flex flex-wrap gap-3">
              {TIME_FILTERS.map((tc) => (
                <label key={tc} className="flex items-center gap-1.5 text-sm capitalize">
                  <input
                    type="checkbox"
                    checked={draft.timeClasses.includes(tc)}
                    onChange={() => toggleDraftTc(tc)}
                  />
                  {tc}
                </label>
              ))}
            </div>
            <select
              className="trainer-input w-full py-1"
              value={draft.source}
              onChange={(e) => setDraft((d) => ({ ...d, source: e.target.value }))}
            >
              <option value="">All sources</option>
              <option value="chesscom">Chess.com</option>
              <option value="lichess">Lichess</option>
            </select>
            <label className="block text-xs" style={{ color: "var(--text-muted)" }}>
              From
              <input
                type="date"
                className="trainer-input mt-1 w-full py-1"
                value={draft.sinceDate}
                onChange={(e) => setDraft((d) => ({ ...d, sinceDate: e.target.value }))}
                aria-label="From date"
              />
            </label>
            <label className="block text-xs" style={{ color: "var(--text-muted)" }}>
              Until
              <input
                type="date"
                className="trainer-input mt-1 w-full py-1"
                value={draft.untilDate}
                onChange={(e) => setDraft((d) => ({ ...d, untilDate: e.target.value }))}
                aria-label="Until date"
              />
            </label>
            <div className="flex items-center gap-2 pt-1">
              <button
                type="submit"
                className="trainer-btn trainer-btn--primary text-xs"
                disabled={loading || !clientId}
              >
                {loading ? "Loading…" : "Apply"}
              </button>
              <button
                type="button"
                className="trainer-btn trainer-btn--ghost text-xs"
                disabled={loading || !clientId}
                onClick={clearFilters}
              >
                Clear
              </button>
            </div>
          </form>
        </aside>
      </div>
    </div>
  );
}
