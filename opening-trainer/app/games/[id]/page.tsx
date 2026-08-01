"use client";

import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { jumpMoveHref, jumpPlyHref } from "@/lib/insights-display";
import { GameInsightsBar } from "@/components/GameInsightsBar";
import { GameStockfishAnalysis } from "@/components/GameStockfishAnalysis";
import {
  fetchImportedGame,
  fetchAnalysisRun,
  fetchImportedGameAnalysis,
  runImportedGameAnalysis,
  type ImportedGameDetail,
} from "@/lib/api";
import type { GameDetailResponse } from "@/lib/analysis-types";
import { useStudyClientId } from "@/lib/use-study-client-id";

export default function GameDetailPage() {
  const params = useParams();
  const router = useRouter();
  const searchParams = useSearchParams();
  const gameId = Number(params.id);
  const clientId = useStudyClientId();
  const initialPly = (() => {
    const p = searchParams.get("ply");
    if (!p) return undefined;
    const n = parseInt(p, 10);
    return Number.isFinite(n) ? n : undefined;
  })();
  const initialMove = (() => {
    const m = searchParams.get("move");
    if (!m) return undefined;
    const n = parseInt(m, 10);
    return Number.isFinite(n) ? n : undefined;
  })();

  const [game, setGame] = useState<ImportedGameDetail | null>(null);
  const [analysis, setAnalysis] = useState<GameDetailResponse | null>(null);
  const [analysisStatus, setAnalysisStatus] = useState<
    "loading" | "pending" | "running" | "ready" | "error"
  >("loading");
  const [err, setErr] = useState<string | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [analyzeMsg, setAnalyzeMsg] = useState<string | null>(null);
  const [focusPly, setFocusPly] = useState<number | undefined>(initialPly);
  const [focusMove, setFocusMove] = useState<number | undefined>(initialMove);

  const goToPly = useCallback(
    (ply: number) => {
      setFocusPly(ply);
      setFocusMove(undefined);
      router.replace(jumpPlyHref(`/games/${gameId}`, ply), { scroll: false });
    },
    [gameId, router],
  );

  const goToMove = useCallback(
    (move: number) => {
      setFocusMove(move);
      setFocusPly(undefined);
      router.replace(jumpMoveHref(`/games/${gameId}`, move), { scroll: false });
    },
    [gameId, router],
  );

  const loadAnalysis = useCallback(async () => {
    if (!clientId || !Number.isFinite(gameId)) return;
    // Prefer run-centric polling when available (Phase 2).
    if (game?.analysis_run_id) {
      const run = await fetchAnalysisRun(clientId, game.analysis_run_id);
      const status = (run.status || "").toLowerCase();
      if (status === "processing" || status === "pending" || status === "running") {
        setAnalysisStatus("running");
        setAnalyzeMsg("Game analysis in progress…");
        return;
      }
      setAnalyzing(false);
      if (status === "failed" || status === "error") {
        setAnalysis(null);
        setAnalysisStatus("error");
        setAnalyzeMsg(run.error ?? "Could not load analysis");
        return;
      }
      if (run.detail) {
        setAnalysis(run.detail);
        setAnalysisStatus("ready");
        setAnalyzeMsg("Stockfish analysis complete.");
        return;
      }
      setAnalysisStatus("pending");
      setAnalyzeMsg("Analysis incomplete. Run analysis again.");
      return;
    }

    const res = await fetchImportedGameAnalysis(clientId, gameId);
    if (res.status === "running") {
      setAnalysisStatus("running");
      if (res.message) setAnalyzeMsg(res.message);
      return;
    }
    setAnalyzing(false);
    if (res.status === "ready" && res.detail) {
      setAnalysis(res.detail);
      setAnalysisStatus("ready");
      setAnalyzeMsg("Stockfish analysis complete.");
    } else if (res.status === "error") {
      setAnalysis(null);
      setAnalysisStatus("error");
      setAnalyzeMsg(res.message ?? "Could not load analysis");
    } else {
      setAnalysisStatus("pending");
      setAnalysis(res.detail?.positions?.length ? res.detail : null);
      if (res.message) setAnalyzeMsg(res.message);
    }
  }, [clientId, gameId, game?.analysis_run_id]);

  useEffect(() => {
    if (!clientId || (analysisStatus !== "running" && !analyzing)) return;
    let polls = 0;
    const maxPolls = 150; // ~6 min at 2.5s
    const timer = setInterval(() => {
      polls += 1;
      if (polls > maxPolls) {
        setAnalyzing(false);
        setAnalysisStatus("error");
        setAnalyzeMsg("Analysis is taking too long. Try again or check STOCKFISH_PATH in platform/.env.");
        return;
      }
      void loadAnalysis();
    }, 2500);
    return () => clearInterval(timer);
  }, [clientId, analysisStatus, analyzing, loadAnalysis]);

  useEffect(() => {
    if (!clientId || !Number.isFinite(gameId)) return;
    let cancelled = false;
    setErr(null);
    void (async () => {
      try {
        const g = await fetchImportedGame(clientId, gameId);
        if (cancelled) return;
        setGame(g);
        await loadAnalysis();
      } catch (e: unknown) {
        if (!cancelled) setErr(e instanceof Error ? e.message : "Failed to load game");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [clientId, gameId, loadAnalysis]);

  async function handleAnalyze(rerun = false) {
    if (!clientId) return;
    setAnalyzing(true);
    setAnalyzeMsg(null);
    setErr(null);
    try {
      const res = await runImportedGameAnalysis(clientId, gameId, { rerun });
      if (res.status === "running") {
        setAnalysisStatus("running");
        setAnalyzeMsg(res.message ?? "Stockfish analysis running…");
        if (res.analysis_run_id && game) {
          setGame({ ...game, analysis_run_id: res.analysis_run_id });
        }
        return;
      }
      if (res.status === "ready" && res.detail) {
        setAnalysis(res.detail);
        setAnalysisStatus("ready");
        setAnalyzeMsg("Stockfish analysis complete.");
        setAnalyzing(false);
        if (game && res.analysis_run_id) {
          setGame({ ...game, analysis_run_id: res.analysis_run_id });
        }
      } else if (res.status === "error") {
        setAnalyzeMsg(res.message ?? "Analysis failed.");
        setAnalysisStatus("error");
        setAnalyzing(false);
      } else {
        setAnalyzeMsg(res.message ?? "Analysis did not complete.");
        setAnalysisStatus("pending");
        setAnalyzing(false);
      }
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Analysis failed");
      setAnalysisStatus("error");
      setAnalyzing(false);
    }
  }

  if (!Number.isFinite(gameId)) {
    return <p className="p-8">Invalid game id.</p>;
  }

  return (
    <div className="mx-auto max-w-6xl px-4 py-8">
      <Link href="/games" className="text-sm" style={{ color: "var(--accent)" }}>
        ← Games
      </Link>

      {err ? (
        <p className="trainer-card mt-4 px-4 py-3 text-sm" style={{ color: "var(--danger)" }}>
          {err}
        </p>
      ) : null}

      {!game ? (
        <p className="mt-6 text-sm" style={{ color: "var(--text-muted)" }}>
          Loading game…
        </p>
      ) : (
        <>
          <header className="mt-4">
            <h1 className="text-2xl font-bold">
              {game.white_player} vs {game.black_player}
            </h1>
            <p className="mt-1 text-sm" style={{ color: "var(--text-muted)" }}>
              {game.result}
              {game.time_class ? ` · ${game.time_class}` : ""}
              {game.opening_name ? ` · ${game.opening_name}` : ""}
              {game.played_at ? ` · ${new Date(game.played_at).toLocaleString()}` : ""}
              {` · ${game.source}`}
            </p>
            <div className="mt-4 flex flex-wrap gap-2">
              <Link href={`/gaps?game=${game.id}`} className="trainer-btn trainer-btn--ghost text-sm">
                Opening gaps
              </Link>
              <button
                type="button"
                className="trainer-btn text-sm"
                disabled={analyzing || analysisStatus === "running" || !clientId}
                onClick={() => void handleAnalyze(analysisStatus === "ready")}
              >
                {analyzing
                  ? "Running Stockfish…"
                  : analysisStatus === "ready"
                    ? "Re-analyze"
                    : "Run Stockfish analysis"}
              </button>
            </div>
            {analyzeMsg ? (
              <p className="mt-2 text-xs" style={{ color: "var(--text-muted)" }}>
                {analyzeMsg}
              </p>
            ) : null}
            {analysisStatus === "pending" && !analyzing ? (
              <p className="mt-2 text-xs" style={{ color: "var(--text-muted)" }}>
                Requires the platform API on port 8000 with STOCKFISH_PATH set.
              </p>
            ) : null}
          </header>

          {analysis?.insights ? (
            <GameInsightsBar
              insights={analysis.insights}
              insightsStatus={analysis.insights_status}
              positions={analysis.positions}
              openingFallback={game.opening_name}
              providerUsername={game.provider_username}
              whitePlayer={analysis.white_player}
              blackPlayer={analysis.black_player}
              onSelectMove={goToMove}
            />
          ) : null}

          {analysis?.positions?.length ? (
            <GameStockfishAnalysis
              game={analysis}
              initialPly={initialPly}
              initialMove={initialMove}
              jumpToPly={focusPly}
              jumpToMove={focusMove}
              onJumpToPly={goToPly}
            />
          ) : null}
        </>
      )}
    </div>
  );
}
