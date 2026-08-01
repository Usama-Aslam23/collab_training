"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { ChessboardFrame } from "@/components/ChessboardFrame";
import {
  BoardNavigation,
  EvalBar,
  analysisArrows,
  tagSquareStyle,
} from "@/lib/chess-board/dist";
import { GameEvalGraph } from "@/components/GameEvalGraph";
import { LichessBookPanel } from "@/components/LichessBookPanel";
import { PawnStructurePanel } from "@/components/PawnStructurePanel";
import { TacticalMotifChips } from "@/components/TacticalMotifChips";
import type { GameDetailResponse, GamePositionAnalysis, MoveTagType } from "@/lib/analysis-types";
import { analysisCoverage, evalAtPly, formatEvalCp, formatMate } from "@/lib/eval-display";
import {
  PHASE_COLOR,
  PHASE_LABEL,
  TAG_COLOR,
  TAG_LABEL,
  criticalMomentsFromPositions,
  formatMotifLabel,
} from "@/lib/insights-display";
import { moveNumberToPly, plyForMove, plyToMoveNumber } from "@/lib/move-numbers";

type Props = {
  game: GameDetailResponse;
  /** Initial full-move number from ?move= (jumps to end of that move). */
  initialMove?: number;
  /** Initial half-move ply from ?ply=. */
  initialPly?: number;
  /** External jump to a full move (insights / critical moments). */
  jumpToMove?: number;
  /** External jump to a half-move ply (board navigation). */
  jumpToPly?: number;
  onJumpToPly?: (ply: number) => void;
};

export function GameStockfishAnalysis({
  game,
  initialMove,
  initialPly,
  jumpToMove,
  jumpToPly,
  onJumpToPly,
}: Props) {
  const positions = game.positions ?? [];
  const maxPly =
    positions.length > 0 ? Math.max(...positions.map((p) => p.ply_number)) : 0;
  const [selectedPly, setSelectedPly] = useState(0);

  const goToMove = useCallback(
    (move: number) => {
      const ply = plyForMove(positions, move) ?? moveNumberToPly(move);
      setSelectedPly(Math.max(0, Math.min(maxPly, ply)));
    },
    [maxPly, positions],
  );

  useEffect(() => {
    if (jumpToPly != null && Number.isFinite(jumpToPly)) {
      setSelectedPly(Math.max(0, Math.min(maxPly, Math.floor(jumpToPly))));
      return;
    }
    const targetMove = jumpToMove ?? initialMove;
    if (targetMove == null || !Number.isFinite(targetMove)) {
      if (initialPly != null && Number.isFinite(initialPly)) {
        setSelectedPly(Math.max(0, Math.min(maxPly, Math.floor(initialPly))));
      }
      return;
    }
    const ply = plyForMove(positions, Math.floor(targetMove)) ?? moveNumberToPly(Math.floor(targetMove));
    setSelectedPly(Math.max(0, Math.min(maxPly, ply)));
  }, [initialMove, initialPly, jumpToMove, jumpToPly, maxPly, positions, game.id]);

  const current = positions.find((p) => p.ply_number === selectedPly);
  const fen = current?.fen ?? "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
  const evalInfo = evalAtPly(positions, selectedPly);
  const evalCp = evalInfo.evalCp;
  const mateScore = evalInfo.mateScore;
  const coverage = analysisCoverage(positions);
  const bestMoveUci = current?.best_move_uci ?? null;
  const playedMoveUci = selectedPly > 0 ? (current?.move_uci ?? null) : null;
  const tagType = current?.tag_type ?? null;
  const cpLoss = current?.cp_loss ?? null;
  const criticalMoments = useMemo(() => criticalMomentsFromPositions(positions), [positions]);

  const arrows = useMemo(
    () => analysisArrows(bestMoveUci, playedMoveUci),
    [bestMoveUci, playedMoveUci],
  );

  const squareStyles = useMemo(
    () => tagSquareStyle(tagType, playedMoveUci),
    [tagType, playedMoveUci],
  );

  const lastMoveUci = selectedPly > 0 ? playedMoveUci : null;

  const changePly = useCallback(
    (ply: number) => {
      const next = Math.max(0, Math.min(maxPly, ply));
      setSelectedPly(next);
      onJumpToPly?.(next);
    },
    [maxPly, onJumpToPly],
  );

  const moveRows = positions.filter((p) => p.ply_number > 0);

  const evalLabel =
    mateScore != null && mateScore !== 0
      ? formatMate(mateScore)
      : evalCp != null
        ? formatEvalCp(evalCp)
        : null;

  const structureQuery =
    current?.phase === "endgame"
      ? "endgame plans pawn structure"
      : current?.phase === "middlegame"
        ? "middlegame plans typical play"
        : "strategic plans pawn structure";

  return (
    <div className="mt-6 space-y-6">
      <GameEvalGraph
        positions={positions}
        maxPly={maxPly}
        selectedPly={selectedPly}
        onSelectPly={changePly}
      />

      <div className="flex flex-col gap-6 xl:flex-row xl:items-start">
      <div className="flex shrink-0 items-start gap-3">
        <EvalBar evalCp={evalCp} mateScore={mateScore} missing={evalInfo.missing} />
        <div>
          <ChessboardFrame
            fen={fen}
            orientation="white"
            allowDrag={false}
            onPieceDrop={() => false}
            arrows={arrows}
            squareStyles={squareStyles}
            lastMoveUci={lastMoveUci}
          />
          <BoardNavigation
            ply={selectedPly}
            maxPly={maxPly}
            onChange={changePly}
            label={`Move ${plyToMoveNumber(selectedPly) ?? "—"} / ${plyToMoveNumber(maxPly) ?? "—"}${evalLabel ? ` · ${evalLabel}` : ""}`}
          />
          {!coverage.complete && coverage.total > 0 ? (
            <p className="mt-2 text-xs" style={{ color: "var(--warn)" }}>
              Engine eval for {coverage.withEval}/{coverage.total} positions — use Re-analyze to finish.
            </p>
          ) : null}
          <div className="trainer-card mt-4 max-w-md px-4 py-3 text-sm">
            <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
              <dt style={{ color: "var(--text-muted)" }}>Played</dt>
              <dd className="m-0 font-semibold">
                {selectedPly > 0 ? (current?.move_san ?? current?.move_uci ?? "—") : "—"}
                {current?.move_uci && current?.move_san ? (
                  <span className="ml-1 font-normal" style={{ color: "var(--text-muted)" }}>
                    ({current.move_uci})
                  </span>
                ) : null}
              </dd>
              <dt style={{ color: "var(--text-muted)" }}>Best</dt>
              <dd className="m-0 font-semibold" style={{ color: "var(--accent)" }}>
                {current?.best_move_san ?? current?.best_move_uci ?? "—"}
              </dd>
              <dt style={{ color: "var(--text-muted)" }}>Side</dt>
              <dd className="m-0 capitalize">{current?.side_to_move ?? "—"}</dd>
              <dt style={{ color: "var(--text-muted)" }}>Eval</dt>
              <dd className="m-0 tabular-nums">{evalLabel ?? "—"}</dd>
              {current?.phase ? (
                <>
                  <dt style={{ color: "var(--text-muted)" }}>Phase</dt>
                  <dd className="m-0 capitalize" style={{ color: PHASE_COLOR[current.phase] }}>
                    {PHASE_LABEL[current.phase]}
                  </dd>
                </>
              ) : null}
              {tagType ? (
                <>
                  <dt style={{ color: "var(--text-muted)" }}>Quality</dt>
                  <dd className="m-0 font-semibold" style={{ color: TAG_COLOR[tagType] ?? "var(--text)" }}>
                    {TAG_LABEL[tagType as MoveTagType]}
                    {cpLoss != null ? ` · ${cpLoss} cp` : ""}
                  </dd>
                </>
              ) : null}
            </dl>

            {current?.themes && current.themes.length > 0 ? (
              <div className="mt-3 border-t pt-3" style={{ borderColor: "var(--border)" }}>
                <p className="text-xs font-medium uppercase" style={{ color: "var(--text-muted)" }}>
                  Tactical motifs
                </p>
                <div className="mt-2">
                  <TacticalMotifChips themes={current.themes} />
                </div>
              </div>
            ) : null}

            <div className="mt-3 border-t pt-3" style={{ borderColor: "var(--border)" }}>
              <PawnStructurePanel fen={fen} query={structureQuery} />
            </div>

            <div className="mt-3 border-t pt-3" style={{ borderColor: "var(--border)" }}>
              <LichessBookPanel fen={fen} />
            </div>
          </div>
        </div>
      </div>

      <div className="min-w-0 flex-1 space-y-4">
        {criticalMoments.length > 0 ? (
          <section>
            <h3 className="mb-2 text-sm font-semibold">Critical moments</h3>
            <div className="grid gap-2 sm:grid-cols-2">
              {criticalMoments.map((m) => {
                const active = m.ply === selectedPly;
                return (
                  <button
                    key={m.ply}
                    type="button"
                    onClick={() => goToMove(m.move)}
                    className="trainer-card rounded-lg border px-3 py-2 text-left text-xs transition-colors"
                    style={{
                      borderColor: active ? "var(--accent)" : "var(--border)",
                      background: active ? "rgba(59, 111, 217, 0.08)" : "var(--bg-elevated)",
                    }}
                  >
                    <div className="flex items-baseline justify-between gap-2">
                      <span className="font-semibold">
                        {m.move}. {m.san}
                      </span>
                      <span style={{ color: m.tag ? (TAG_COLOR[m.tag] ?? "var(--text-muted)") : "var(--text-muted)" }}>
                        {m.tag
                          ? TAG_LABEL[m.tag]
                          : m.cpLoss != null
                            ? `${m.cpLoss} cp`
                            : m.motifs.length > 0
                              ? "motifs"
                              : ""}
                      </span>
                    </div>
                    {m.phase ? (
                      <p className="mt-0.5 capitalize" style={{ color: "var(--text-muted)" }}>
                        {m.phase}
                      </p>
                    ) : null}
                    {m.motifs.length > 0 ? (
                      <p className="mt-1" style={{ color: "var(--text-muted)" }}>
                        {m.motifs.slice(0, 3).map(formatMotifLabel).join(", ")}
                      </p>
                    ) : null}
                  </button>
                );
              })}
            </div>
          </section>
        ) : null}

        <section>
          <h3 className="mb-2 text-sm font-semibold">Moves</h3>
          <div className="trainer-card flex max-h-80 flex-wrap gap-1 overflow-y-auto p-3">
            {moveRows.length === 0 ? (
              <p className="text-sm" style={{ color: "var(--text-muted)" }}>
                No moves in analysis.
              </p>
            ) : (
              moveRows.map((p) => {
                const n = Math.ceil(p.ply_number / 2);
                const prefix = p.ply_number % 2 === 1 ? `${n}. ` : `${n}… `;
                const label = `${prefix}${p.move_san ?? p.move_uci ?? "?"}`;
                const active = p.ply_number === selectedPly;
                const tag = p.tag_type;
                const hasThemes = (p.themes?.length ?? 0) > 0;
                return (
                  <button
                    key={p.ply_number}
                    type="button"
                    onClick={() => changePly(p.ply_number)}
                    className="relative rounded-md border px-2 py-1 text-xs transition-colors"
                    style={{
                      borderColor: active ? "var(--accent)" : "var(--border)",
                      background: active ? "rgba(59, 111, 217, 0.12)" : "var(--bg-elevated)",
                      color: tag && TAG_COLOR[tag] ? TAG_COLOR[tag] : "var(--text)",
                      fontWeight: tag === "blunder" || tag === "mistake" ? 600 : 400,
                    }}
                    title={
                      p.phase
                        ? `${PHASE_LABEL[p.phase]}${hasThemes ? " · motifs" : ""}`
                        : hasThemes
                          ? "Tactical motifs"
                          : undefined
                    }
                  >
                    {label}
                    {hasThemes ? (
                      <span
                        className="absolute -right-0.5 -top-0.5 h-1.5 w-1.5 rounded-full"
                        style={{ background: "var(--accent)" }}
                      />
                    ) : null}
                  </button>
                );
              })
            )}
          </div>
        </section>
      </div>
      </div>
    </div>
  );
}
