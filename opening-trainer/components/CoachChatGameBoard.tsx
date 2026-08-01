"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  ChessBoardPanel,
  MoveStrip,
  analysisArrows,
  formatEvalCp,
  formatMate,
  tagSquareStyle,
  type MoveStripItem,
} from "@/lib/chess-board/dist";
import { fetchImportedGame, fetchImportedGameAnalysis } from "@/lib/api";
import type { CoachGameBoard, GameBoardPosition } from "@/lib/chat-api";
import { positionsFromPgn } from "@/lib/coach-game-positions";

type Props = {
  board: CoachGameBoard;
  clientId: string;
};

export function CoachChatGameBoard({ board, clientId }: Props) {
  const [positions, setPositions] = useState<GameBoardPosition[]>(board.positions ?? []);
  const [title, setTitle] = useState(board.title);
  const [loading, setLoading] = useState(!board.positions?.length && !board.pgn);
  const [selectedPly, setSelectedPly] = useState(0);
  const [err, setErr] = useState<string | null>(null);
  const [flip, setFlip] = useState(board.orientation);

  useEffect(() => {
    setFlip(board.orientation);
  }, [board.orientation]);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      setLoading(true);
      setErr(null);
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
          const last = pos.length ? pos[pos.length - 1].ply : 0;
          setSelectedPly(board.critical_plies?.length ? board.critical_plies[0]! : last);
        }
      } catch (e: unknown) {
        if (!cancelled) {
          setErr(e instanceof Error ? e.message : "Could not load game");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [board.game_id, board.pgn, board.positions, clientId, board.critical_plies]);

  const maxPly = useMemo(
    () => (positions.length ? Math.max(...positions.map((p) => p.ply)) : 0),
    [positions],
  );

  const current = positions.find((p) => p.ply === selectedPly) ?? positions[0];
  const fen = current?.fen ?? "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

  const lastMoveUci = selectedPly > 0 ? (current?.played_uci ?? null) : null;

  const arrows = useMemo(
    () => analysisArrows(current?.best_uci, current?.played_uci),
    [current],
  );

  const squareStyles = useMemo(
    () => tagSquareStyle(current?.tag, current?.played_uci),
    [current],
  );

  const changePly = useCallback(
    (ply: number) => setSelectedPly(Math.max(0, Math.min(maxPly, ply))),
    [maxPly],
  );

  const criticalPlies = board.critical_plies?.length
    ? board.critical_plies
    : positions.filter((p) => p.tag).map((p) => p.ply);

  const stripItems: MoveStripItem[] = useMemo(
    () =>
      criticalPlies.map((ply) => {
        const p = positions.find((x) => x.ply === ply);
        return {
          ply,
          label: p?.san ?? `Ply ${ply}`,
          tag: p?.tag ?? null,
        };
      }),
    [criticalPlies, positions],
  );

  const showEval = current?.eval_cp != null || (current?.mate_score != null && current.mate_score !== 0);

  const navLabel = useMemo(() => {
    const move = current?.san ? current.san : `Ply ${selectedPly}`;
    const tag = current?.tag ? ` · ${current.tag}` : "";
    const ev =
      current?.mate_score != null && current.mate_score !== 0
        ? ` · ${formatMate(current.mate_score)}`
        : current?.eval_cp != null
          ? ` · ${formatEvalCp(current.eval_cp)}`
          : "";
    return `${move}${tag}${ev}`;
  }, [current, selectedPly]);

  if (loading) {
    return (
      <div className="coach-board-panel coach-board-panel--loading text-xs" style={{ color: "var(--text-muted)" }}>
        Loading board…
      </div>
    );
  }

  if (err) {
    return (
      <div className="coach-board-panel text-xs" style={{ color: "var(--danger)" }}>
        {err}
      </div>
    );
  }

  return (
    <div className="coach-board-panel">
      <div className="mb-1.5 flex w-full items-start justify-between gap-2">
        <div>
          <p className="text-xs font-semibold">{title}</p>
          {board.opening_name ? (
            <p className="text-xs" style={{ color: "var(--text-muted)" }}>
              {board.opening_name}
              {board.result ? ` · ${board.result}` : ""}
            </p>
          ) : null}
        </div>
        <Link
          href={`/games/${board.game_id}`}
          className="trainer-btn trainer-btn--ghost shrink-0 text-xs"
        >
          Full game
        </Link>
      </div>

      <ChessBoardPanel
        fen={fen}
        orientation={flip}
        sizePreset="compact"
        boardMaxWidth={280}
        compactEval
        showEval={showEval}
        evalCp={current?.eval_cp ?? null}
        mateScore={current?.mate_score ?? null}
        evalMissing={!showEval && positions.some((p) => p.eval_cp != null)}
        ply={selectedPly}
        maxPly={maxPly}
        onPlyChange={changePly}
        navLabel={navLabel}
        enableKeyboardNav
        onFlip={() => setFlip((o) => (o === "white" ? "black" : "white"))}
        allowDrag={false}
        onPieceDrop={() => false}
        arrows={arrows}
        squareStyles={squareStyles}
        lastMoveUci={lastMoveUci}
      >
        {stripItems.length > 0 ? (
          <MoveStrip items={stripItems} selectedPly={selectedPly} onSelect={changePly} maxVisible={8} />
        ) : null}
      </ChessBoardPanel>
    </div>
  );
}
