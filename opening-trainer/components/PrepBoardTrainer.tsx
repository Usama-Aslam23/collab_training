"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Chess, type Square } from "chess.js";
import { ChessboardFrame } from "@/components/ChessboardFrame";
import { MoveTimeline } from "@/components/MoveTimeline";
import { PromotionModal } from "@/components/PromotionModal";
import {
  mergeSquareStyles,
  selectedSquareWithLegalMoves,
  useClickToMove,
} from "@/lib/chess-board/dist";
import type { OpeningState, StudyMode } from "@/lib/api";
import {
  acceptableMovesAtPath,
  emptyRoot,
  listTrainingUnitsDfs,
  pathsEqual,
  trainingUnitLabel,
  type PrepTreeRoot,
} from "@/lib/prep-tree";
import {
  fetchPrepLine,
  fetchPrepVariations,
  postPrepOpeningState,
  updatePrepProgress,
  type PrepLineDetail,
  type PrepVariationSummary,
} from "@/lib/prep-api";
import { useStudyClientId } from "@/lib/use-study-client-id";

type PromoPiece = "q" | "r" | "b" | "n";

function buildChess(line: PrepLineDetail, played: string[]) {
  const g = line.starting_fen ? new Chess(line.starting_fen) : new Chess();
  for (const m of played) g.move(m);
  return g;
}

function tryMove(g: Chess, from: string, to: string, promotion?: PromoPiece) {
  if (from === to) return null;
  const piece = g.get(from as Square);
  if (!piece) return null;
  const needsPromo = piece.type === "p" && (to[1] === "8" || to[1] === "1");
  try {
    return g.move({
      from: from as Square,
      to: to as Square,
      promotion: needsPromo ? (promotion ?? "q") : undefined,
    });
  } catch {
    return null;
  }
}

function userPieceColor(side: string): "w" | "b" {
  return side.toLowerCase() === "black" ? "b" : "w";
}

type MoveSquares = { from: string; to: string };

/** FEN-only boards have no history — derive squares by replaying SAN. */
function moveSquaresFromSan(
  line: PrepLineDetail,
  pathBefore: string[],
  san: string,
): MoveSquares | null {
  try {
    const g = buildChess(line, pathBefore);
    const m = g.move(san);
    return m ? { from: m.from, to: m.to } : null;
  } catch {
    return null;
  }
}

/** When it is your turn, highlight the opponent's last move on the board. */
function opponentLastMoveWhenUserTurn(
  line: PrepLineDetail,
  playedSan: string[],
  userToMove: boolean,
): MoveSquares | null {
  if (!userToMove || playedSan.length === 0) return null;
  const san = playedSan[playedSan.length - 1]!;
  return moveSquaresFromSan(line, playedSan.slice(0, -1), san);
}

const OPPONENT_MOVE_PAUSE_MS = 420;

type PrepBoardStep = {
  playedSan: string[];
  fen: string;
  lastMove: MoveSquares | null;
  userToMove: boolean;
  opponentSan?: string;
};

function hydrateResult(
  line: PrepLineDetail,
  playedSan: string[],
  res: OpeningState,
) {
  return {
    playedSan,
    fen: res.fen!,
    finished: res.finished,
    userToMove: res.user_to_move,
    comment: res.comment,
    arrows: res.arrows ?? [],
    acceptableMoves: res.acceptable_moves ?? [],
    lastMove: opponentLastMoveWhenUserTurn(line, playedSan, res.user_to_move),
  };
}

/** Resume at fork FEN, then auto-play opponent moves along target_path until user plays. */
async function resumePrepAtFork(
  line: PrepLineDetail,
  clientId: string,
  lineId: string,
  startPath: string[],
  targetPath: string[],
  mode: StudyMode,
  onOpponentStep?: (step: PrepBoardStep) => void | Promise<void>,
) {
  if (!targetPath.length) throw new Error("Empty variation");
  if (startPath.length > targetPath.length || !targetPath.slice(0, startPath.length).every((m, i) => m === startPath[i])) {
    throw new Error("start_path must be a prefix of target_path");
  }

  let playedSan = [...startPath];
  const opts = { mode, target_path: targetPath };

  for (let i = 0; i < 64; i++) {
    const res = await postPrepOpeningState(clientId, lineId, playedSan, opts);
    if (!res.valid || !res.fen) throw new Error(res.error ?? "Invalid state");

    if (res.finished || playedSan.length >= targetPath.length) {
      return {
        playedSan,
        fen: res.fen,
        finished: true,
        userToMove: false,
        comment: res.comment,
        arrows: (res.arrows ?? []) as OpeningState["arrows"],
        acceptableMoves: [] as string[],
        lastMove: null,
      };
    }

    if (res.opponent_move_san) {
      const next = [...playedSan, res.opponent_move_san];
      if (next.length > targetPath.length || next[next.length - 1] !== targetPath[next.length - 1]) {
        throw new Error(`Opponent played ${res.opponent_move_san} but this line expects ${targetPath[next.length - 1] ?? "end"}`);
      }
      playedSan = next;
      const lastMove = moveSquaresFromSan(line, playedSan.slice(0, -1), res.opponent_move_san);
      const fen = buildChess(line, playedSan).fen();
      if (onOpponentStep) {
        await onOpponentStep({
          playedSan,
          fen,
          lastMove,
          userToMove: res.user_to_move,
          opponentSan: res.opponent_move_san,
        });
        await new Promise((r) => setTimeout(r, OPPONENT_MOVE_PAUSE_MS));
      }
      if (res.user_to_move) {
        const h = hydrateResult(line, playedSan, res);
        return {
          ...h,
          fen,
          acceptableMoves: res.acceptable_moves ?? h.acceptableMoves,
          lastMove: lastMove ?? h.lastMove,
        };
      }
      continue;
    }

    if (res.user_to_move) {
      const h = hydrateResult(line, playedSan, res);
      return {
        ...h,
        acceptableMoves: res.acceptable_moves ?? h.acceptableMoves,
        lastMove: h.lastMove,
      };
    }

    break;
  }
  throw new Error("Could not reach training position");
}

function resolveVariationIndex(
  vars: PrepVariationSummary[],
  opts: { trainAll?: boolean; variationIndex?: number | null; targetPath?: string[] | null },
): number {
  if (opts.variationIndex !== null && opts.variationIndex !== undefined) {
    return Math.max(0, Math.min(opts.variationIndex, vars.length - 1));
  }
  if (opts.targetPath?.length) {
    const idx = vars.findIndex((v) => pathsEqual(v.path, opts.targetPath!));
    if (idx >= 0) return idx;
  }
  return 0;
}

type Props = {
  lineId: string;
  mode?: StudyMode;
  trainAll?: boolean;
  variationIndex?: number | null;
  targetPath?: string[] | null;
};

export function PrepBoardTrainer({
  lineId,
  mode = "learn",
  trainAll = false,
  variationIndex: variationIndexProp = null,
  targetPath: targetPathProp = null,
}: Props) {
  const clientId = useStudyClientId();
  const [line, setLine] = useState<PrepLineDetail | null>(null);
  const [tree, setTree] = useState<PrepTreeRoot>(emptyRoot());
  const [fen, setFen] = useState(new Chess().fen());
  const [playedSan, setPlayedSan] = useState<string[]>([]);
  const [userToMove, setUserToMove] = useState(false);
  const [finished, setFinished] = useState(false);
  const [loadErr, setLoadErr] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [hint, setHint] = useState<string | null>(null);
  const [showSquares, setShowSquares] = useState(false);
  const [positionComment, setPositionComment] = useState<string | null>(null);
  const [boardArrows, setBoardArrows] = useState<OpeningState["arrows"]>([]);
  const [lastMove, setLastMove] = useState<{ from: string; to: string } | null>(null);
  const [pendingPromo, setPendingPromo] = useState<{ from: string; to: string } | null>(null);
  const [isBusy, setIsBusy] = useState(false);
  const [acceptableMoves, setAcceptableMoves] = useState<string[]>([]);
  const [flipBoard, setFlipBoard] = useState(false);
  const [variations, setVariations] = useState<PrepVariationSummary[]>([]);
  const [variationIndex, setVariationIndex] = useState(0);
  const [activeTarget, setActiveTarget] = useState<string[] | null>(null);
  const [startPath, setStartPath] = useState<string[]>([]);
  const [allComplete, setAllComplete] = useState(false);

  const lineRef = useRef<PrepLineDetail | null>(null);
  const treeRef = useRef<PrepTreeRoot>(emptyRoot());
  const targetRef = useRef<string[]>([]);
  const variationsRef = useRef<PrepVariationSummary[]>([]);
  const trainAllRef = useRef(trainAll);
  const variationIndexRef = useRef(0);
  lineRef.current = line;
  treeRef.current = tree;
  targetRef.current = activeTarget ?? [];
  variationsRef.current = variations;
  trainAllRef.current = trainAll;
  variationIndexRef.current = variationIndex;

  const loadVariation = useCallback(
    async (index: number, vars: PrepVariationSummary[], ln: PrepLineDetail) => {
      const v = vars[index];
      if (!v) return;

      setVariationIndex(index);
      variationIndexRef.current = index;
      setActiveTarget(v.path);
      targetRef.current = v.path;
      setStartPath(v.start_path);
      setFinished(false);
      setAllComplete(false);
      setHint(null);
      setShowSquares(false);
      setPositionComment(null);
      const segment = v.path.slice(v.start_path.length);
      setStatusMessage(
        vars.length > 1
          ? `Variation ${index + 1} of ${vars.length}${
              v.start_path.length
                ? ` · from ${v.start_path.join(" ")} → ${segment.join(" ")}`
                : ""
            }`
          : null,
      );

      const h = await resumePrepAtFork(ln, clientId!, lineId, v.start_path, v.path, mode, async (step) => {
        setPlayedSan(step.playedSan);
        setFen(step.fen);
        setLastMove(step.lastMove);
        setUserToMove(step.userToMove);
        if (step.opponentSan) {
          setStatusMessage(`Opponent played ${step.opponentSan}`);
        }
      });
      setPlayedSan(h.playedSan);
      setFen(h.fen);
      setFinished(h.finished);
      setUserToMove(h.userToMove);
      setPositionComment(h.comment);
      setBoardArrows(h.arrows);
      setAcceptableMoves(h.acceptableMoves);
      setLastMove(h.lastMove);

      if (h.finished) {
        return { completedImmediately: true as const, index };
      }
      if (h.userToMove && h.acceptableMoves[0]) {
        const opp = h.playedSan[h.playedSan.length - 1];
        setStatusMessage(
          opp ? `Opponent played ${opp} · Your move: ${h.acceptableMoves[0]}` : `Your move: ${h.acceptableMoves[0]}`,
        );
      }
      return { completedImmediately: false as const, index };
    },
    [clientId, lineId, mode],
  );

  const advanceAfterComplete = useCallback(
    async (completedIndex: number) => {
      const vars = variationsRef.current;
      if (!trainAllRef.current || completedIndex + 1 >= vars.length) {
        if (trainAllRef.current && vars.length > 1) {
          setAllComplete(true);
          setStatusMessage("All variations complete!");
        } else {
          setStatusMessage("Variation complete!");
        }
        setFinished(true);
        return;
      }
      setStatusMessage(`Variation ${completedIndex + 1} done — next line…`);
      setFinished(false);
      setIsBusy(true);
      await new Promise((r) => setTimeout(r, 600));
      const ln = lineRef.current;
      if (!ln || !clientId) return;
      try {
        await loadVariation(completedIndex + 1, vars, ln);
      } finally {
        setIsBusy(false);
      }
    },
    [clientId, loadVariation],
  );

  const init = useCallback(async () => {
    if (!clientId) return;
    setLoadErr(null);
    setIsBusy(true);
    try {
      const ln = await fetchPrepLine(clientId, lineId);
      const t = ln.tree ?? emptyRoot();
      let vars: PrepVariationSummary[] = [];
      try {
        vars = await fetchPrepVariations(clientId, lineId);
      } catch {
        vars = listTrainingUnitsDfs(t).map((u, i) => ({
          path: u.path,
          label: trainingUnitLabel(u.start_path, u.path),
          start_path: u.start_path,
          is_main: i === 0,
        }));
      }

      if (!vars.length) {
        setLoadErr("No complete lines in this prep tree. Add moves in the editor.");
        return;
      }

      const startIdx = resolveVariationIndex(vars, {
        trainAll,
        variationIndex: variationIndexProp,
        targetPath: targetPathProp,
      });

      setLine(ln);
      setTree(t);
      treeRef.current = t;
      setVariations(vars);
      variationsRef.current = vars;
      setFlipBoard(false);

      const result = await loadVariation(startIdx, vars, ln);
      if (result?.completedImmediately && trainAll) {
        await advanceAfterComplete(result.index);
      }
    } catch (e: unknown) {
      setLoadErr(e instanceof Error ? e.message : "Failed to load");
    } finally {
      setIsBusy(false);
    }
  }, [clientId, lineId, mode, trainAll, variationIndexProp, targetPathProp, loadVariation, advanceAfterComplete]);

  useEffect(() => {
    void init();
  }, [init]);

  useEffect(() => {
    if (!statusMessage) return;
    const t = setTimeout(() => setStatusMessage(null), 5000);
    return () => clearTimeout(t);
  }, [statusMessage]);

  const displayStatus = hint ?? statusMessage ?? (positionComment && userToMove ? positionComment : null);

  const treeMovesAtPosition = useMemo(
    () => acceptableMovesAtPath(tree, playedSan),
    [tree, playedSan],
  );

  const expectedMoves =
    acceptableMoves.length > 0 ? acceptableMoves : treeMovesAtPosition;

  const expectedSan = expectedMoves[0] ?? null;

  const revealHint = useCallback(() => {
    if (!expectedMoves.length) {
      setHint("No booked move here — check your prep tree.");
      return;
    }
    setHint(
      expectedMoves.length > 1
        ? `Play ${expectedMoves.join(" or ")}`
        : `Play ${expectedMoves[0]}`,
    );
    setShowSquares(true);
  }, [expectedMoves]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;
      const key = e.key.toLowerCase();
      if (key === "h") {
        e.preventDefault();
        revealHint();
      } else if (key === "s") {
        e.preventDefault();
        setShowSquares((v) => !v);
      } else if (key === "f") {
        e.preventDefault();
        setFlipBoard((v) => !v);
      } else if (key === "r") {
        e.preventDefault();
        void init();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [init, revealHint]);

  const applyState = useCallback(
    (played: string[], res: OpeningState, opponentSan?: string | null) => {
      const ln = lineRef.current;
      const t = treeRef.current;
      const moves =
        (res.acceptable_moves?.length ? res.acceptable_moves : acceptableMovesAtPath(t, played)) ?? [];
      setFen(res.fen!);
      setUserToMove(res.user_to_move);
      setPositionComment(res.comment);
      setBoardArrows(res.arrows ?? []);
      setAcceptableMoves(moves);
      if (ln) {
        const lm = opponentSan
          ? moveSquaresFromSan(ln, played.slice(0, -1), opponentSan)
          : opponentLastMoveWhenUserTurn(ln, played, res.user_to_move);
        setLastMove(lm);
      }
      if (res.user_to_move && moves[0]) {
        const opp = opponentSan ?? (played.length ? played[played.length - 1] : null);
        setStatusMessage(
          opp ? `Opponent played ${opp} · Your move: ${moves[0]}` : `Your move: ${moves[0]}`,
        );
      }
    },
    [],
  );

  const tryUserMove = useCallback(
    (from: string, to: string, promotion?: PromoPiece) => {
      const ln = lineRef.current;
      if (!ln || finished || !userToMove || isBusy || !clientId) return false;

      const g = buildChess(ln, playedSan);
      const m = tryMove(g, from, to, promotion);
      if (!m) return false;

      const target = targetRef.current;
      const expected = target[playedSan.length];

      if (m.san !== expected) {
        setHint(null);
        setStatusMessage(`This line expects ${expected ?? "another move"}`);
        void updatePrepProgress(clientId, lineId, {
          failed: true,
          step_index: playedSan.length,
          step_correct: false,
        });
        return false;
      }

      setHint(null);
      const nextPlayed = [...playedSan, m.san];
      setPlayedSan(nextPlayed);
      setFen(g.fen());
      setUserToMove(false);
      setIsBusy(true);

      void (async () => {
        try {
          const res = await postPrepOpeningState(clientId, lineId, nextPlayed, {
            mode,
            target_path: target,
          });
          if (!res.valid || !res.fen) {
            setStatusMessage(res.error ?? "Rejected");
            setUserToMove(true);
            setPlayedSan(playedSan);
            setFen(buildChess(ln, playedSan).fen());
            return;
          }
          void updatePrepProgress(clientId, lineId, {
            step_index: playedSan.length,
            step_correct: true,
          });

          if (res.finished || pathsEqual(nextPlayed, target)) {
            setPlayedSan(nextPlayed);
            applyState(nextPlayed, res);
            await updatePrepProgress(clientId, lineId, { completed: true });
            await advanceAfterComplete(variationIndexRef.current);
            return;
          }

          let path = nextPlayed;
          let opponentSan: string | null = null;
          if (res.opponent_move_san) {
            path = [...nextPlayed, res.opponent_move_san];
            opponentSan = res.opponent_move_san;
            if (path.length > target.length || path[path.length - 1] !== target[path.length - 1]) {
              setStatusMessage("Line mismatch — check your prep tree.");
              setUserToMove(true);
              setPlayedSan(playedSan);
              setFen(buildChess(ln, playedSan).fen());
              return;
            }
            const oppLast = moveSquaresFromSan(ln, nextPlayed, res.opponent_move_san);
            setPlayedSan(path);
            setFen(buildChess(ln, path).fen());
            setLastMove(oppLast);
            setStatusMessage(`Opponent played ${res.opponent_move_san}`);
            await new Promise((r) => setTimeout(r, OPPONENT_MOVE_PAUSE_MS));
          }

          const sync = await postPrepOpeningState(clientId, lineId, path, {
            mode,
            target_path: target,
          });
          if (sync.valid && sync.fen) {
            applyState(path, sync, opponentSan);
            if (sync.finished || pathsEqual(path, target)) {
              await updatePrepProgress(clientId, lineId, { completed: true });
              await advanceAfterComplete(variationIndexRef.current);
            }
          }
        } finally {
          setIsBusy(false);
        }
      })();
      return true;
    },
    [clientId, lineId, playedSan, finished, userToMove, isBusy, mode, applyState, advanceAfterComplete],
  );

  const jumpToVariation = (index: number) => {
    const ln = lineRef.current;
    const vars = variationsRef.current;
    if (!ln || !vars[index]) return;
    setIsBusy(true);
    void loadVariation(index, vars, ln).finally(() => setIsBusy(false));
  };

  const trainUserColor = line ? userPieceColor(line.side) : "w";
  const baseOrientation = line?.side === "black" ? "black" : "white";
  const orientation = flipBoard
    ? baseOrientation === "white"
      ? "black"
      : "white"
    : baseOrientation;

  const { selectedSquare, clearSelection, onBoardClick } = useClickToMove({
    enabled: userToMove && !finished && !isBusy && !pendingPromo,
    userColor: trainUserColor,
    onMove: (from, to) => {
      const g = new Chess(fen);
      const piece = g.get(from as Square);
      const needsPromo = piece?.type === "p" && (to[1] === "8" || to[1] === "1");
      if (needsPromo) {
        setPendingPromo({ from, to });
        return false;
      }
      const ok = tryUserMove(from, to);
      if (ok) clearSelection();
      return ok;
    },
  });

  const onPieceDrop = useCallback(
    ({ sourceSquare, targetSquare }: { sourceSquare: string; targetSquare: string | null }) => {
      if (!targetSquare) return false;
      return tryUserMove(sourceSquare, targetSquare);
    },
    [tryUserMove],
  );

  const squareStyles = useMemo(() => {
    const hintStyles: Record<string, React.CSSProperties> = {};
    if (showSquares && line && userToMove && expectedMoves.length) {
      try {
        const g = buildChess(line, playedSan);
        for (const san of expectedMoves) {
          const mv = g.moves({ verbose: true }).find((x) => x.san === san);
          if (mv) {
            hintStyles[mv.from] = { backgroundColor: "rgba(74, 222, 128, 0.5)" };
            hintStyles[mv.to] = { backgroundColor: "rgba(74, 222, 128, 0.45)" };
          }
        }
      } catch {
        /* ignore */
      }
    }
    let selectStyles: Record<string, React.CSSProperties> = {};
    if (selectedSquare && line && userToMove) {
      try {
        selectStyles = selectedSquareWithLegalMoves(buildChess(line, playedSan), selectedSquare);
      } catch {
        /* ignore */
      }
    }
    return mergeSquareStyles(selectStyles, hintStyles);
  }, [showSquares, line, playedSan, userToMove, expectedMoves, selectedSquare]);

  const chessboardArrows = useMemo(
    () =>
      boardArrows.map((a) => ({
        startSquare: a.from,
        endSquare: a.to,
        color: a.color || "rgba(108, 155, 255, 0.85)",
      })),
    [boardArrows],
  );

  const lastMoveUci = lastMove ? `${lastMove.from}${lastMove.to}` : null;

  if (loadErr) {
    return (
      <p className="text-sm text-red-600" role="alert">
        {loadErr}
      </p>
    );
  }

  if (!line) {
    return <div className="py-10 text-sm">Loading…</div>;
  }

  return (
    <div className="trainer-animate-in mx-auto max-w-6xl">
      <Link href={`/prep/${lineId}`} className="text-sm font-medium" style={{ color: "var(--accent)" }}>
        ← {line.name}
      </Link>
      <h1 className="mt-2 text-2xl font-bold">Train: {line.name}</h1>
      {activeTarget && (
        <p className="mt-1 font-mono text-sm" style={{ color: "var(--text-muted)" }}>
          {startPath.length > 0 ? (
            <>
              <span>{startPath.join(" ")}</span>
              <span> → </span>
              <span>{activeTarget.slice(startPath.length).join(" ") || activeTarget.join(" ")}</span>
            </>
          ) : (
            activeTarget.join(" ")
          )}
        </p>
      )}

      {/* Fixed-height status so the board never jumps */}
      <div
        className="trainer-card mt-4 flex min-h-[3.25rem] items-center px-4 py-2 text-sm"
        role="status"
        aria-live="polite"
      >
        <p className="font-medium leading-snug" style={{ color: displayStatus ? "var(--text)" : "var(--text-muted)" }}>
          {displayStatus ?? (userToMove && expectedSan ? `Your move: ${expectedSan}` : "\u00a0")}
        </p>
      </div>

      <div className="mt-4 grid gap-6 xl:grid-cols-[minmax(0,1fr)_300px]">
        <section className="flex flex-col gap-3">
          <p className="text-center text-xs" style={{ color: "var(--text-muted)" }}>
            {userToMove && !finished && !isBusy
              ? "Play the move shown above · H hint · S targets"
              : isBusy
                ? "Thinking…"
                : "\u00a0"}
          </p>
          <ChessboardFrame
            fen={fen}
            orientation={orientation}
            userColor={trainUserColor}
            allowDrag={userToMove && !finished && !isBusy}
            onPieceDrop={onPieceDrop}
            onBoardClick={onBoardClick}
            squareStyles={squareStyles}
            arrows={chessboardArrows}
            yourTurn={userToMove && !finished}
            lastMoveUci={lastMoveUci}
          />
          <div className="flex flex-wrap items-center justify-center gap-2">
            <button
              type="button"
              className="trainer-btn trainer-btn--primary"
              onClick={revealHint}
              disabled={finished || !userToMove || isBusy}
            >
              Hint <kbd className="opacity-70">H</kbd>
            </button>
            <button
              type="button"
              className={`trainer-btn trainer-btn--ghost ${showSquares ? "ring-2 ring-[var(--success)]" : ""}`}
              onClick={() => setShowSquares((v) => !v)}
              disabled={finished || !userToMove}
            >
              Targets <kbd className="opacity-70">S</kbd>
            </button>
            <button type="button" className="trainer-btn trainer-btn--ghost" onClick={() => setFlipBoard((v) => !v)}>
              Flip <kbd className="opacity-70">F</kbd>
            </button>
            <button type="button" className="trainer-btn trainer-btn--ghost" onClick={() => void init()}>
              Restart <kbd className="opacity-70">R</kbd>
            </button>
          </div>
        </section>

        <aside className="flex flex-col gap-4">
          {trainAll && variations.length > 1 ? (
            <p className="text-xs" style={{ color: "var(--text-muted)" }}>
              Training all {variations.length} variations in order.
            </p>
          ) : null}

          <div className="trainer-card p-4">
            <p className="mb-2 text-xs font-semibold uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
              Variation {variationIndex + 1} / {variations.length}
            </p>
            <select
              className="trainer-input w-full font-mono text-xs"
              value={String(variationIndex)}
              disabled={isBusy}
              onChange={(e) => jumpToVariation(Number.parseInt(e.target.value, 10))}
            >
              {variations.map((v, i) => (
                <option key={`${i}-${v.label}`} value={String(i)}>
                  {v.is_main ? "★ " : ""}
                  {v.label}
                  {v.start_path.length ? ` (from ${v.start_path.join(" ")})` : ""}
                </option>
              ))}
            </select>
          </div>

          {finished && trainAll && variationIndex < variations.length - 1 && !allComplete ? (
            <button
              type="button"
              className="trainer-btn trainer-btn--primary w-full"
              onClick={() => jumpToVariation(variationIndex + 1)}
            >
              Next variation
            </button>
          ) : null}

          <div className="trainer-card p-4">
            <p className="mb-2 text-xs font-semibold uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
              Session
            </p>
            <MoveTimeline moves={playedSan} activeIndex={playedSan.length} finished={finished} />
          </div>
        </aside>
      </div>

      {pendingPromo && (
        <PromotionModal
          color={orientation}
          onPick={(p) => {
            tryUserMove(pendingPromo.from, pendingPromo.to, p);
            setPendingPromo(null);
          }}
          onCancel={() => setPendingPromo(null)}
        />
      )}
    </div>
  );
}
