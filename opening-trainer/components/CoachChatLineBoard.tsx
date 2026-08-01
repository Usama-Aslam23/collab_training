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
} from "@/lib/chess-board/dist";
import { fetchLineDetail } from "@/lib/api";
import type { CoachLineBoard } from "@/lib/chat-api";
import { useLiveStockfish } from "@/lib/use-live-stockfish";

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

function uciArrow(uci: string | null | undefined, color: string): Arrow | null {
  if (!uci || uci.length < 4) return null;
  return { startSquare: uci.slice(0, 2), endSquare: uci.slice(2, 4), color };
}

type Props = {
  board: CoachLineBoard;
};

export function CoachChatLineBoard({ board }: Props) {
  const startIndex = board.moves_san.slice(0, board.played_count ?? 0).length;
  const [lineName, setLineName] = useState(board.title);
  const [lineIndex, setLineIndex] = useState(startIndex);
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
  }, [board.line_id, board.moves_san, board.played_count, board.title]);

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
      <div className="coach-board-panel coach-board-panel--loading text-xs" style={{ color: "var(--text-muted)" }}>
        Loading line…
      </div>
    );
  }

  return (
    <div className="coach-board-panel">
      <div className="mb-1.5 flex w-full items-start justify-between gap-2">
        <div>
          <p className="text-xs font-semibold">{lineName}</p>
          <p className="text-xs" style={{ color: "var(--text-muted)" }}>
            Explore on the board · live engine
          </p>
        </div>
        <Link
          href={`/train/${encodeURIComponent(board.line_id)}`}
          className="trainer-btn trainer-btn--ghost shrink-0 text-xs"
        >
          Full trainer
        </Link>
      </div>

      {stockfishError ? (
        <p className="mb-1 text-xs" style={{ color: "var(--warn)" }}>
          {stockfishError}
        </p>
      ) : null}

      <ChessBoardPanel
        fen={displayFen}
        orientation={orientation}
        dragPieceSide="turn"
        sizePreset="compact"
        boardMaxWidth={280}
        compactEval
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
      />

      {exploreSan.length > 0 ? (
        <button
          type="button"
          className="trainer-btn trainer-btn--ghost mt-2 w-full text-xs"
          onClick={() => setExploreSan([])}
        >
          Reset explore (back to line move {lineIndex || "start"})
        </button>
      ) : null}
    </div>
  );
}
