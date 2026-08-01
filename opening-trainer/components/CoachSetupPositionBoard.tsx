"use client";

import { useCallback, useMemo, useState } from "react";
import { Chess, type Square } from "chess.js";
import { ChessBoardPanel, formatEvalCp, formatMate, STARTING_FEN } from "@/lib/chess-board/dist";
import { useLiveStockfish } from "@/lib/use-live-stockfish";
import {
  applyMovesToFen,
  formatMovesLine,
  type SetupBoardState,
} from "@/lib/coach-setup-board";

function uciArrow(uci: string | null | undefined, color: string) {
  if (!uci || uci.length < 4) return null;
  return { startSquare: uci.slice(0, 2), endSquare: uci.slice(2, 4), color };
}

type Props = {
  setup: SetupBoardState;
  onSetupChange: (next: SetupBoardState) => void;
  orientation: "white" | "black";
  onFlip: () => void;
};

export function CoachSetupPositionBoard({ setup, onSetupChange, orientation, onFlip }: Props) {
  const [fenDraft, setFenDraft] = useState("");
  const [showFen, setShowFen] = useState(false);

  const { eval: liveEval, loading: evalLoading, error: stockfishError } = useLiveStockfish(
    setup.fen,
  );

  const moveLabel = useMemo(() => formatMovesLine(setup.movesSan), [setup.movesSan]);

  const evalLabel =
    liveEval?.mate_score != null && liveEval.mate_score !== 0
      ? formatMate(liveEval.mate_score)
      : liveEval?.eval_cp != null
        ? formatEvalCp(liveEval.eval_cp)
        : evalLoading
          ? "…"
          : "—";

  const arrows = useMemo(() => {
    const best = uciArrow(liveEval?.best_move_uci, "rgba(59, 111, 217, 0.85)");
    return best ? [best] : [];
  }, [liveEval?.best_move_uci]);

  const handlePieceDrop = useCallback(
    (from: string, to: string) => {
      const g = new Chess(setup.fen);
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
      onSetupChange({
        ...setup,
        movesSan: [...setup.movesSan, move.san],
        fen: g.fen(),
      });
      return true;
    },
    [onSetupChange, setup],
  );

  const stepBack = useCallback(() => {
    if (!setup.movesSan.length) return;
    const moves = setup.movesSan.slice(0, -1);
    onSetupChange({
      ...setup,
      movesSan: moves,
      fen: applyMovesToFen(setup.startFen, moves),
    });
  }, [onSetupChange, setup]);

  const resetStart = useCallback(() => {
    onSetupChange({
      startFen: STARTING_FEN,
      fen: STARTING_FEN,
      movesSan: [],
    });
    setFenDraft("");
  }, [onSetupChange]);

  const applyFen = useCallback(() => {
    const raw = fenDraft.trim();
    if (!raw) return;
    try {
      const g = new Chess(raw);
      onSetupChange({
        startFen: g.fen(),
        fen: g.fen(),
        movesSan: [],
      });
      setShowFen(false);
    } catch {
      /* invalid fen */
    }
  }, [fenDraft, onSetupChange]);

  return (
    <div className="space-y-2">
      <p className="text-xs" style={{ color: "var(--text-muted)" }}>
        Play moves or paste a FEN to set a position; the chat only includes the board once you do.
      </p>
      {stockfishError ? (
        <p className="text-xs" style={{ color: "var(--warn)" }}>
          {stockfishError}
        </p>
      ) : null}
      <ChessBoardPanel
        fen={setup.fen}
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
        navLabel={`${moveLabel} · ${evalLabel}`}
        boardMaxWidth={320}
      />
      <div className="flex flex-wrap gap-1">
        <button type="button" className="trainer-btn trainer-btn--ghost text-xs" onClick={onFlip}>
          Flip board
        </button>
        <button type="button" className="trainer-btn trainer-btn--ghost text-xs" onClick={stepBack} disabled={!setup.movesSan.length}>
          Undo
        </button>
        <button type="button" className="trainer-btn trainer-btn--ghost text-xs" onClick={resetStart}>
          Start over
        </button>
        <button
          type="button"
          className="trainer-btn trainer-btn--ghost text-xs"
          onClick={() => {
            setFenDraft(setup.fen);
            setShowFen((v) => !v);
          }}
        >
          {showFen ? "Hide FEN" : "Paste FEN"}
        </button>
      </div>
      {showFen ? (
        <div className="space-y-1">
          <textarea
            value={fenDraft}
            onChange={(e) => setFenDraft(e.target.value)}
            rows={2}
            className="w-full rounded-lg border px-2 py-1 font-mono text-xs"
            style={{ borderColor: "var(--border)", background: "var(--bg)" }}
            placeholder="Paste a FEN…"
          />
          <button type="button" className="trainer-btn trainer-btn--primary w-full text-xs" onClick={applyFen}>
            Load position
          </button>
        </div>
      ) : null}
    </div>
  );
}
