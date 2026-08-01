"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Chess, type Square } from "chess.js";
import type { Arrow } from "react-chessboard";
import {
  BoardNavigation,
  ChessBoardPanel,
  formatEvalCp,
  formatMate,
  safeFen,
  STARTING_FEN,
} from "@/lib/chess-board/dist";
import { CoachSetupPositionBoard } from "@/components/CoachSetupPositionBoard";
import { fetchImportedGame, fetchImportedGameAnalysis, fetchLineDetail } from "@/lib/api";
import { useLiveStockfish } from "@/lib/use-live-stockfish";
import type { CoachBoardSource } from "@/lib/coach-board-catalog";
import { SETUP_BOARD_ID, type SetupBoardState } from "@/lib/coach-setup-board";
import type {
  BoardContext,
  BoardContextProvider,
  CoachGameBoard,
  CoachLineBoard,
  GameBoardPosition,
} from "@/lib/chat-api";
import { positionsFromPgn } from "@/lib/coach-game-positions";

function uciArrow(uci: string | null | undefined, color: string): Arrow | null {
  if (!uci || uci.length < 4) return null;
  return { startSquare: uci.slice(0, 2), endSquare: uci.slice(2, 4), color };
}

function buildChess(startingFen: string | null, played: string[]) {
  const g = startingFen ? new Chess(startingFen) : new Chess();
  for (const m of played) {
    try {
      g.move(m);
    } catch {
      break;
    }
  }
  return g;
}

type Props = {
  sources: CoachBoardSource[];
  activeId: string | null;
  onSelect: (id: string) => void;
  clientId: string;
  setup: SetupBoardState;
  onSetupChange: (next: SetupBoardState) => void;
  boardOrientation: "white" | "black";
  onFlipBoard: () => void;
  onBoardContextProvider?: (provider: BoardContextProvider | null) => void;
};

export function CoachChatSideBoard({
  sources,
  activeId,
  onSelect,
  clientId,
  setup,
  onSetupChange,
  boardOrientation,
  onFlipBoard,
  onBoardContextProvider,
}: Props) {
  const resolvedId = activeId ?? SETUP_BOARD_ID;
  const active = useMemo(
    () => (resolvedId === SETUP_BOARD_ID ? null : sources.find((s) => s.id === resolvedId) ?? null),
    [sources, resolvedId],
  );

  useEffect(() => {
    if (resolvedId === SETUP_BOARD_ID) {
      onBoardContextProvider?.(null);
    }
  }, [resolvedId, onBoardContextProvider]);

  if (resolvedId === SETUP_BOARD_ID) {
    return (
      <SideShell
        sources={sources}
        activeId={resolvedId}
        onSelect={onSelect}
        title="Setup position"
        subtitle="Ask about this position in chat"
        showSetupTab
      >
        <CoachSetupPositionBoard
          setup={setup}
          onSetupChange={onSetupChange}
          orientation={boardOrientation}
          onFlip={onFlipBoard}
        />
      </SideShell>
    );
  }

  if (!active) {
    return (
      <SideShell
        sources={sources}
        activeId={SETUP_BOARD_ID}
        onSelect={onSelect}
        title="Setup position"
        subtitle="Ask about this position in chat"
        showSetupTab
      >
        <CoachSetupPositionBoard
          setup={setup}
          onSetupChange={onSetupChange}
          orientation={boardOrientation}
          onFlip={onFlipBoard}
        />
      </SideShell>
    );
  }

  if (active.attachment.mode === "game") {
    return (
      <GameSideBoard
        board={active.attachment}
        sourceId={active.id}
        sources={sources}
        activeId={active.id}
        onSelect={onSelect}
        clientId={clientId}
        onBoardContextProvider={onBoardContextProvider}
      />
    );
  }

  return (
    <LineSideBoard
      board={active.attachment}
      sourceId={active.id}
      sources={sources}
      activeId={active.id}
      onSelect={onSelect}
      onBoardContextProvider={onBoardContextProvider}
    />
  );
}

function SourceTabs({
  sources,
  activeId,
  onSelect,
  showSetupTab,
}: {
  sources: CoachBoardSource[];
  activeId: string;
  onSelect: (id: string) => void;
  showSetupTab?: boolean;
}) {
  if (!showSetupTab && sources.length <= 1) return null;
  return (
    <div className="flex gap-1 overflow-x-auto border-b px-2 py-1.5" style={{ borderColor: "var(--border)" }}>
      {showSetupTab ? (
        <button
          type="button"
          title="Set up any position"
          className={`shrink-0 rounded-lg px-2 py-1 text-xs ${
            activeId === SETUP_BOARD_ID ? "font-medium" : ""
          }`}
          style={{
            background: activeId === SETUP_BOARD_ID ? "var(--accent-dim)" : "transparent",
            color: activeId === SETUP_BOARD_ID ? "var(--accent)" : "var(--text-muted)",
          }}
          onClick={() => onSelect(SETUP_BOARD_ID)}
        >
          ⊕ Setup
        </button>
      ) : null}
      {sources.map((s) => (
        <button
          key={s.id}
          type="button"
          title={s.label}
          className={`shrink-0 rounded-lg px-2 py-1 text-xs ${
            s.id === activeId ? "font-medium" : ""
          }`}
          style={{
            background: s.id === activeId ? "var(--accent-dim)" : "transparent",
            color: s.id === activeId ? "var(--accent)" : "var(--text-muted)",
          }}
          onClick={() => onSelect(s.id)}
        >
          {s.attachment.mode === "game" ? "♟" : "📖"}{" "}
          {s.label.length > 22 ? `${s.label.slice(0, 20)}…` : s.label}
        </button>
      ))}
    </div>
  );
}

function GameSideBoard({
  board,
  sourceId,
  sources,
  activeId,
  onSelect,
  clientId,
  onBoardContextProvider,
}: {
  board: CoachGameBoard;
  sourceId: string;
  sources: CoachBoardSource[];
  activeId: string;
  onSelect: (id: string) => void;
  clientId: string;
  onBoardContextProvider?: (provider: BoardContextProvider | null) => void;
}) {
  const [positions, setPositions] = useState<GameBoardPosition[]>(board.positions ?? []);
  const [title, setTitle] = useState(board.title);
  const [loading, setLoading] = useState(!board.positions?.length && !board.pgn);
  const [selectedPly, setSelectedPly] = useState(0);
  const [exploreSan, setExploreSan] = useState<string[]>([]);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      setLoading(true);
      setErr(null);
      setExploreSan([]);
      try {
        let pgn = board.pgn;
        if (!pgn) {
          const game = await fetchImportedGame(clientId, board.game_id);
          pgn = game.raw_pgn;
          if (!cancelled) setTitle(`${game.white_player} vs ${game.black_player}`);
        }
        let pos = board.positions ?? [];
        if (!pos.length) {
          try {
            const analysis = await fetchImportedGameAnalysis(clientId, board.game_id);
            if (analysis.status === "ready" && analysis.detail?.positions?.length) {
              pos = analysis.detail.positions.map((p) => ({
                ply: p.ply_number,
                fen: p.fen,
                san: p.move_san,
                tag: p.tag_type,
                best_uci: p.best_move_uci,
                played_uci: p.move_uci,
                eval_cp: p.eval_cp,
                mate_score: p.mate_score,
              }));
            }
          } catch {
            /* optional */
          }
        }
        if (!pos.length && pgn) {
          pos = positionsFromPgn(pgn);
        }
        if (!cancelled) {
          setPositions(pos);
          const start = board.critical_plies?.length ? board.critical_plies[0]! : pos.length ? pos[pos.length - 1]!.ply : 0;
          setSelectedPly(start);
        }
      } catch (e: unknown) {
        if (!cancelled) setErr(e instanceof Error ? e.message : "Could not load game");
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [board, clientId, sourceId]);

  const maxPly = useMemo(
    () => (positions.length ? Math.max(...positions.map((p) => p.ply)) : 0),
    [positions],
  );

  const basePosition = positions.find((p) => p.ply === selectedPly) ?? positions[0];
  const baseFen = basePosition?.fen ?? STARTING_FEN;

  const displayFen = useMemo(() => {
    if (!exploreSan.length) return baseFen;
    const g = new Chess(baseFen);
    for (const san of exploreSan) {
      try {
        g.move(san);
      } catch {
        break;
      }
    }
    return g.fen();
  }, [baseFen, exploreSan]);

  const movesForContext = useMemo(() => {
    const played = positions
      .filter((p) => p.ply > 0 && p.ply <= selectedPly && p.san)
      .map((p) => p.san as string);
    return exploreSan.length ? [...played, ...exploreSan] : played;
  }, [positions, selectedPly, exploreSan]);

  useEffect(() => {
    if (!onBoardContextProvider) return;
    onBoardContextProvider(() => ({
      fen: displayFen,
      moves_san: movesForContext,
      label: `Coach board (game)`,
    }));
    return () => onBoardContextProvider(null);
  }, [displayFen, movesForContext, onBoardContextProvider, title]);

  const { eval: liveEval, loading: evalLoading, error: stockfishError } = useLiveStockfish(
    displayFen,
    { enabled: !loading },
  );

  const evalCpDisplay = liveEval?.eval_cp ?? null;
  const mateDisplay = liveEval?.mate_score ?? null;
  const evalMissing = !evalLoading && liveEval === null;

  const bestUci = liveEval?.best_move_uci ?? null;

  const arrows = useMemo(() => {
    const best = uciArrow(bestUci, "rgba(59, 111, 217, 0.85)");
    return best ? [best] : [];
  }, [bestUci]);

  const changePly = useCallback(
    (ply: number) => {
      setSelectedPly(Math.max(0, Math.min(maxPly, ply)));
      setExploreSan([]);
    },
    [maxPly],
  );

  const handlePieceDrop = useCallback(
    (from: string, to: string) => {
      const g = buildChess(baseFen, exploreSan);
      if (g.isGameOver()) return false;
      const piece = g.get(from as Square);
      if (!piece) return false;
      const needsPromo = piece.type === "p" && (to[1] === "8" || to[1] === "1");
      let move;
      try {
        move = g.move({
          from: from as Square,
          to: to as Square,
          promotion: needsPromo ? "q" : undefined,
        });
      } catch {
        return false;
      }
      if (!move) return false;
      setExploreSan((prev) => [...prev, move.san]);
      return true;
    },
    [baseFen, exploreSan],
  );

  const resetExplore = useCallback(() => setExploreSan([]), []);

  const evalLabel =
    mateDisplay != null && mateDisplay !== 0
      ? formatMate(mateDisplay)
      : evalCpDisplay != null
        ? formatEvalCp(evalCpDisplay)
        : evalLoading
          ? "…"
          : "—";

  const navLabel = exploreSan.length
    ? `Explore +${exploreSan.length} · ${evalLabel}`
    : `${basePosition?.san ?? `Ply ${selectedPly}`}${basePosition?.tag ? ` (${basePosition.tag})` : ""} · ${evalLabel}`;

  if (loading) {
    return (
      <SideShell sources={sources} activeId={activeId} onSelect={onSelect} title="Board" subtitle="Loading game…">
        <p className="p-4 text-xs" style={{ color: "var(--text-muted)" }}>
          Loading…
        </p>
      </SideShell>
    );
  }

  return (
    <SideShell
      sources={sources}
      activeId={activeId}
      onSelect={onSelect}
      title={title}
      subtitle={board.opening_name ?? "Game"}
      footer={
        <Link href={`/games/${board.game_id}`} className="trainer-btn trainer-btn--ghost w-full text-xs">
          Open full game
        </Link>
      }
    >
      {err ? (
        <p className="mb-2 text-xs" style={{ color: "var(--danger)" }}>
          {err}
        </p>
      ) : null}
      {stockfishError ? (
        <p className="mb-2 text-xs" style={{ color: "var(--warn)" }}>
          {stockfishError}
        </p>
      ) : null}
      <ChessBoardPanel
        fen={displayFen}
        orientation={board.orientation}
        dragPieceSide="turn"
        allowDrag
        onPieceDrop={({ sourceSquare, targetSquare }) =>
          handlePieceDrop(sourceSquare, targetSquare ?? sourceSquare)
        }
        arrows={arrows}
        showEval
        evalCp={evalCpDisplay}
        mateScore={mateDisplay}
        evalMissing={evalMissing}
        ply={selectedPly}
        maxPly={maxPly}
        onPlyChange={changePly}
        navLabel={navLabel}
        boardMaxWidth={320}
      />
      {exploreSan.length > 0 ? (
        <button type="button" className="trainer-btn trainer-btn--ghost mt-2 w-full text-xs" onClick={resetExplore}>
          Reset to {basePosition?.san ?? `ply ${selectedPly}`}
        </button>
      ) : null}
      {board.critical_plies?.length ? (
        <div className="mt-2 flex flex-wrap gap-1">
          {board.critical_plies.slice(0, 5).map((ply) => {
            const p = positions.find((x) => x.ply === ply);
            return (
              <button
                key={ply}
                type="button"
                className={`trainer-btn trainer-btn--ghost text-xs ${selectedPly === ply && !exploreSan.length ? "ring-1 ring-[var(--accent)]" : ""}`}
                onClick={() => changePly(ply)}
              >
                {p?.san ?? ply}
              </button>
            );
          })}
        </div>
      ) : null}
    </SideShell>
  );
}

function LineSideBoard({
  board,
  sourceId,
  sources,
  activeId,
  onSelect,
  onBoardContextProvider,
}: {
  board: CoachLineBoard;
  sourceId: string;
  sources: CoachBoardSource[];
  activeId: string;
  onSelect: (id: string) => void;
  onBoardContextProvider?: (provider: BoardContextProvider | null) => void;
}) {
  const [lineName, setLineName] = useState(board.title);
  const [lineIndex, setLineIndex] = useState(board.moves_san.slice(0, board.played_count ?? 0).length);
  const [exploreSan, setExploreSan] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);

  const orientation = board.side;
  const maxIndex = board.moves_san.length;

  const baseSan = useMemo(
    () => board.moves_san.slice(0, Math.max(0, Math.min(lineIndex, maxIndex))),
    [board.moves_san, lineIndex, maxIndex],
  );

  const baseFen = useMemo(
    () => buildChess(board.starting_fen, baseSan).fen(),
    [board.starting_fen, baseSan],
  );

  const displayFen = useMemo(() => {
    if (!exploreSan.length) return baseFen;
    const g = new Chess(baseFen);
    for (const san of exploreSan) {
      try {
        g.move(san);
      } catch {
        break;
      }
    }
    return g.fen();
  }, [baseFen, exploreSan]);

  const movesForContext = useMemo(
    () => (exploreSan.length ? [...baseSan, ...exploreSan] : baseSan),
    [baseSan, exploreSan],
  );

  useEffect(() => {
    if (!onBoardContextProvider) return;
    onBoardContextProvider(() => ({
      fen: displayFen,
      moves_san: movesForContext,
      label: "Coach board (line)",
    }));
    return () => onBoardContextProvider(null);
  }, [displayFen, movesForContext, onBoardContextProvider]);

  useEffect(() => {
    let cancelled = false;
    async function init() {
      setLoading(true);
      setLineIndex(board.moves_san.slice(0, board.played_count ?? 0).length);
      setExploreSan([]);
      try {
        const line = await fetchLineDetail(board.line_id);
        if (!cancelled) setLineName(`${line.course_title} — ${line.name}`);
      } catch {
        if (!cancelled) setLineName(board.title);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void init();
    return () => {
      cancelled = true;
    };
  }, [board.line_id, board.moves_san, board.played_count, board.title, sourceId]);

  const { eval: liveEval, loading: evalLoading, error: stockfishError } = useLiveStockfish(displayFen, {
    enabled: !loading,
  });

  const bestArrow = useMemo(() => {
    const uci = liveEval?.best_move_uci;
    return uci ? uciArrow(uci, "rgba(59, 111, 217, 0.85)") : null;
  }, [liveEval?.best_move_uci]);

  const arrows = useMemo(() => (bestArrow ? [bestArrow] : []), [bestArrow]);

  const goToIndex = useCallback(
    (index: number) => {
      setLineIndex(Math.max(0, Math.min(maxIndex, index)));
      setExploreSan([]);
    },
    [maxIndex],
  );

  const handlePieceDrop = useCallback(
    (from: string, to: string) => {
      const g = buildChess(board.starting_fen, [...baseSan, ...exploreSan]);
      if (g.isGameOver()) return false;
      const piece = g.get(from as Square);
      if (!piece) return false;
      const needsPromo = piece.type === "p" && (to[1] === "8" || to[1] === "1");
      let move;
      try {
        move = g.move({
          from: from as Square,
          to: to as Square,
          promotion: needsPromo ? "q" : undefined,
        });
      } catch {
        return false;
      }
      if (!move) return false;
      setExploreSan((prev) => [...prev, move.san]);
      return true;
    },
    [baseSan, board.starting_fen, exploreSan],
  );

  const evalLabel =
    liveEval?.mate_score != null && liveEval.mate_score !== 0
      ? formatMate(liveEval.mate_score)
      : liveEval?.eval_cp != null
        ? formatEvalCp(liveEval.eval_cp)
        : evalLoading
          ? "…"
          : "—";

  const navLabel = exploreSan.length
    ? `Explore +${exploreSan.length} · ${evalLabel}`
    : `${baseSan.length ? `Move ${baseSan.length}` : "Start"} · ${evalLabel}`;

  if (loading) {
    return (
      <SideShell sources={sources} activeId={activeId} onSelect={onSelect} title="Board" subtitle="Loading line…">
        <p className="p-4 text-xs" style={{ color: "var(--text-muted)" }}>
          Loading…
        </p>
      </SideShell>
    );
  }

  return (
    <SideShell
      sources={sources}
      activeId={activeId}
      onSelect={onSelect}
      title={lineName}
      subtitle="Explore on the board · live engine"
      footer={
        <Link
          href={`/train/${encodeURIComponent(board.line_id)}`}
          className="trainer-btn trainer-btn--ghost w-full text-xs"
        >
          Open full trainer
        </Link>
      }
    >
      {stockfishError ? (
        <p className="mb-2 text-xs" style={{ color: "var(--warn)" }}>
          {stockfishError}
        </p>
      ) : null}
      <ChessBoardPanel
        fen={displayFen}
        orientation={orientation}
        dragPieceSide="turn"
        allowDrag
        onPieceDrop={({ sourceSquare, targetSquare }) =>
          handlePieceDrop(sourceSquare, targetSquare ?? sourceSquare)
        }
        arrows={arrows}
        showEval
        evalCp={liveEval?.eval_cp ?? null}
        mateScore={liveEval?.mate_score ?? null}
        evalMissing={!evalLoading && liveEval === null}
        ply={lineIndex}
        maxPly={maxIndex}
        onPlyChange={goToIndex}
        navStep={2}
        navLabel={navLabel}
        enableKeyboardNav
        boardMaxWidth={320}
      />
      {exploreSan.length > 0 ? (
        <button
          type="button"
          className="trainer-btn trainer-btn--ghost mt-2 w-full text-xs"
          onClick={() => setExploreSan([])}
        >
          Reset explore
        </button>
      ) : null}
    </SideShell>
  );
}

function SideShell({
  children,
  sources,
  activeId,
  onSelect,
  title,
  subtitle,
  footer,
  showSetupTab = true,
}: {
  children: React.ReactNode;
  sources: CoachBoardSource[];
  activeId: string;
  onSelect: (id: string) => void;
  title: string;
  subtitle: string;
  footer?: React.ReactNode;
  showSetupTab?: boolean;
}) {
  return (
    <aside
      className="coach-side-board flex w-[min(380px,40%)] min-w-[280px] shrink-0 flex-col border-l"
      style={{ borderColor: "var(--border)", background: "var(--bg-elevated)" }}
    >
      <div className="border-b px-3 py-2" style={{ borderColor: "var(--border)" }}>
        <h2 className="truncate text-sm font-semibold">{title}</h2>
        <p className="truncate text-xs" style={{ color: "var(--text-muted)" }}>
          {subtitle}
        </p>
      </div>
      <SourceTabs
        sources={sources}
        activeId={activeId}
        onSelect={onSelect}
        showSetupTab={showSetupTab}
      />
      <div className="flex min-h-0 flex-1 flex-col overflow-y-auto p-3">{children}</div>
      {footer ? (
        <div className="shrink-0 border-t p-2" style={{ borderColor: "var(--border)" }}>
          {footer}
        </div>
      ) : null}
    </aside>
  );
}
