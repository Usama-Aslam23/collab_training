"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Chess, type Square } from "chess.js";
import { ChessboardFrame } from "@/components/ChessboardFrame";
import {
  mergeSquareStyles,
  selectedSquareWithLegalMoves,
  useClickToMove,
} from "@/lib/chess-board/dist";
import { LichessBookPanel } from "@/components/LichessBookPanel";
import { MoveTimeline } from "@/components/MoveTimeline";
import { PromotionModal } from "@/components/PromotionModal";
import {
  fetchLineDetail,
  postOpeningState,
  updateProgress,
  type LineDetail,
  type OpeningState,
  type StudyMode,
} from "@/lib/api";
import { useStudyClientId } from "@/lib/use-study-client-id";

type PromoPiece = "q" | "r" | "b" | "n";

function acceptableAt(line: LineDetail, index: number): string[] {
  if (line.steps.length > index && line.steps[index]?.moves?.length) {
    return line.steps[index].moves;
  }
  if (index < line.moves_san.length) return [line.moves_san[index]];
  return [];
}

function isBookMove(line: LineDetail, index: number, san: string) {
  return acceptableAt(line, index).includes(san);
}

function buildChess(line: LineDetail, played: string[]) {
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

function lastMoveFromFen(fen: string): { from: string; to: string } | null {
  try {
    const g = new Chess(fen);
    const h = g.history({ verbose: true });
    const m = h[h.length - 1];
    return m ? { from: m.from, to: m.to } : null;
  } catch {
    return null;
  }
}

function formatPlyLabel(playedCount: number, san: string): string {
  const moveNum = Math.ceil(playedCount / 2);
  return playedCount % 2 === 1 ? `${moveNum}.${san}` : `${moveNum}…${san}`;
}

function userPieceColor(side: string): "w" | "b" {
  return side.toLowerCase() === "black" ? "b" : "w";
}

function hydrateResult(playedSan: string[], res: OpeningState) {
  return {
    playedSan,
    fen: res.fen!,
    finished: res.finished,
    userToMove: res.user_to_move,
    comment: res.comment,
    arrows: res.arrows ?? [],
    acceptableMoves: res.acceptable_moves ?? [],
    lastMove: lastMoveFromFen(res.fen!),
  };
}

async function hydrate(
  lineId: string,
  mode: StudyMode,
  startAtIndex?: number,
  maxPlies?: number,
) {
  let playedSan: string[] = [];
  const opts = { mode, start_at_index: startAtIndex, max_plies: maxPlies };
  for (let i = 0; i < 64; i++) {
    const res = await postOpeningState(lineId, playedSan, opts);
    if (!res.valid || !res.fen) throw new Error(res.error ?? "Invalid state");
    if (res.finished) {
      return {
        playedSan,
        fen: res.fen,
        finished: true,
        userToMove: false,
        comment: null,
        arrows: [] as OpeningState["arrows"],
        acceptableMoves: [] as string[],
        lastMove: null as { from: string; to: string } | null,
      };
    }
    // Opponent move may arrive in the same response as user_to_move — record it first.
    if (res.opponent_move_san) {
      playedSan = [...playedSan, res.opponent_move_san];
      if (res.user_to_move) {
        const sync = await postOpeningState(lineId, playedSan, opts);
        if (!sync.valid || !sync.fen) throw new Error(sync.error ?? "Sync failed");
        return hydrateResult(playedSan, sync);
      }
      await new Promise((r) => setTimeout(r, 120));
      continue;
    }
    if (res.user_to_move) {
      return hydrateResult(playedSan, res);
    }
    break;
  }
  const last = await postOpeningState(lineId, playedSan, opts);
  if (!last.valid || !last.fen) throw new Error("Sync failed");
  return hydrateResult(playedSan, last);
}

type Props = {
  lineId: string;
  mode?: StudyMode;
  startAtIndex?: number;
  maxPlies?: number;
};

export function OpeningBoardTrainer({
  lineId,
  mode = "learn",
  startAtIndex,
  maxPlies,
}: Props) {
  const isReview = mode === "review";
  const isPractice = mode === "practice";
  const clientId = useStudyClientId();

  const [line, setLine] = useState<LineDetail | null>(null);
  const [fen, setFen] = useState(new Chess().fen());
  const [playedSan, setPlayedSan] = useState<string[]>([]);
  const [userToMove, setUserToMove] = useState(false);
  const [finished, setFinished] = useState(false);
  const [loadErr, setLoadErr] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<"success" | "error" | null>(null);
  const [toast, setToast] = useState<string | null>(null);
  const [hint, setHint] = useState<string | null>(null);
  const [showSquares, setShowSquares] = useState(false);
  const [positionComment, setPositionComment] = useState<string | null>(null);
  const [boardArrows, setBoardArrows] = useState<OpeningState["arrows"]>([]);
  const [lastMove, setLastMove] = useState<{ from: string; to: string } | null>(null);
  const [pendingPromo, setPendingPromo] = useState<{ from: string; to: string } | null>(null);
  const [boardShake, setBoardShake] = useState(false);
  const [flipBoard, setFlipBoard] = useState(false);
  const [isBusy, setIsBusy] = useState(false);
  const [setupNote, setSetupNote] = useState<string | null>(null);
  const [acceptableMoves, setAcceptableMoves] = useState<string[]>([]);

  const snapshot = useRef<{ fen: string; playedSan: string[] } | null>(null);
  const lineRef = useRef<LineDetail | null>(null);
  lineRef.current = line;

  const boot = useCallback(async () => {
    setLoadErr(null);
    setToast(null);
    setHint(null);
    setFeedback(null);
    setShowSquares(false);
    setPendingPromo(null);
    setSetupNote(null);
    setAcceptableMoves([]);
    setIsBusy(true);
    try {
      const ln = await fetchLineDetail(lineId);
      setLine(ln);
      setFlipBoard(false);
      const h = await hydrate(lineId, mode, startAtIndex, maxPlies);
      const moves =
        h.acceptableMoves.length > 0
          ? h.acceptableMoves
          : acceptableAt(ln, h.playedSan.length);
      setPlayedSan(h.playedSan);
      setFen(h.fen);
      setFinished(h.finished);
      setUserToMove(h.userToMove);
      setPositionComment(h.comment);
      setBoardArrows(h.arrows);
      setLastMove(h.lastMove);
      setAcceptableMoves(moves);
      if (h.userToMove && h.playedSan.length > 0) {
        const oppSan = h.playedSan[h.playedSan.length - 1];
        setSetupNote(
          `Opponent played ${formatPlyLabel(h.playedSan.length, oppSan)}. Play your move on the board.`,
        );
      }
    } catch (e: unknown) {
      setLoadErr(e instanceof Error ? e.message : "Failed to load");
    } finally {
      setIsBusy(false);
    }
  }, [lineId, mode, startAtIndex, maxPlies]);

  useEffect(() => {
    void boot();
  }, [boot]);

  useEffect(() => {
    if (!toast && !feedback) return;
    const t = setTimeout(() => {
      setToast(null);
      setFeedback(null);
    }, 3200);
    return () => clearTimeout(t);
  }, [toast, feedback]);

  const stepCount = line?.steps.length ?? line?.moves_san.length ?? 0;
  const progressPct = stepCount ? Math.round((playedSan.length / stepCount) * 100) : 0;
  const baseOrientation = line?.course_side === "black" ? "black" : "white";
  const orientation = flipBoard ? (baseOrientation === "white" ? "black" : "white") : baseOrientation;
  const stepIndex = playedSan.length;
  const expectedMoves =
    acceptableMoves.length > 0
      ? acceptableMoves
      : line
        ? acceptableAt(line, stepIndex)
        : [];
  const expectedSan = expectedMoves[0] ?? null;


  const chessboardArrows = useMemo(
    () =>
      boardArrows.map((a) => ({
        startSquare: a.from,
        endSquare: a.to,
        color: a.color || "rgba(108, 155, 255, 0.85)",
      })),
    [boardArrows],
  );

  const triggerShake = () => {
    setBoardShake(true);
    setFeedback("error");
    setTimeout(() => setBoardShake(false), 500);
  };

  const applyMove = useCallback(
    (from: string, to: string, promotion?: PromoPiece) => {
      const ln = lineRef.current;
      if (!ln || finished || !userToMove || isBusy) return false;

      const g = buildChess(ln, playedSan);
      const m = tryMove(g, from, to, promotion);
      if (!m) return false;

      const idx = playedSan.length;
      if (!isBookMove(ln, idx, m.san)) {
        setToast(
          expectedMoves.length > 1
            ? `Book moves: ${expectedMoves.join(", ")}`
            : "That is not the booked move.",
        );
        triggerShake();
        if (clientId) void updateProgress(clientId, lineId, { failed: true, step_index: idx, step_correct: false });
        return false;
      }

      setToast(null);
      setHint(null);
      setSetupNote(null);
      setFeedback("success");
      setLastMove({ from, to });
      snapshot.current = { fen, playedSan: [...playedSan] };
      const nextPlayed = [...playedSan, m.san];
      setPlayedSan(nextPlayed);
      setFen(g.fen());
      setUserToMove(false);
      setIsBusy(true);

      void (async () => {
        try {
          await new Promise((r) => setTimeout(r, 50));
          const res = await postOpeningState(lineId, nextPlayed, { mode, max_plies: maxPlies });
          if (!res.valid || !res.fen) {
            const snap = snapshot.current;
            if (snap) {
              setFen(snap.fen);
              setPlayedSan(snap.playedSan);
            }
            setUserToMove(true);
            setToast(res.error ?? "Rejected");
            triggerShake();
            return;
          }
          if (clientId) void updateProgress(clientId, lineId, { step_index: idx, step_correct: true });

          if (res.finished) {
            setFen(res.fen);
            setFinished(true);
            setToast(isReview ? "Review complete!" : "Line mastered!");
            if (clientId) await updateProgress(clientId, lineId, { completed: true });
            return;
          }
          if (res.opponent_move_san) {
            await new Promise((r) => setTimeout(r, 180));
            const g2 = new Chess(res.fen);
            const verbose = g2.history({ verbose: true });
            const opp = verbose[verbose.length - 1];
            if (opp) setLastMove({ from: opp.from, to: opp.to });
            const afterOpp = [...nextPlayed, res.opponent_move_san];
            setPlayedSan(afterOpp);
            setFen(res.fen);
            if (res.user_to_move) {
              const sync = await postOpeningState(lineId, afterOpp, { mode, max_plies: maxPlies });
              if (sync.valid && sync.fen) {
                setFen(sync.fen);
                setPositionComment(sync.comment);
                setBoardArrows(sync.arrows ?? []);
                const ln2 = lineRef.current;
                setAcceptableMoves(
                  sync.acceptable_moves ?? (ln2 ? acceptableAt(ln2, afterOpp.length) : []),
                );
              }
            } else {
              setAcceptableMoves([]);
            }
            setUserToMove(res.user_to_move);
            return;
          }
          setFen(res.fen);
          setUserToMove(res.user_to_move);
          setPositionComment(res.comment);
          setBoardArrows(res.arrows ?? []);
          const ln2 = lineRef.current;
          setAcceptableMoves(
            res.acceptable_moves ?? (ln2 ? acceptableAt(ln2, nextPlayed.length) : []),
          );
        } catch {
          const snap = snapshot.current;
          if (snap) {
            setFen(snap.fen);
            setPlayedSan(snap.playedSan);
          }
          setUserToMove(true);
          setToast("Connection lost — try again");
        } finally {
          setIsBusy(false);
        }
      })();

      return true;
    },
    [clientId, expectedMoves, fen, finished, isBusy, isReview, lineId, maxPlies, mode, playedSan, userToMove],
  );

  const tryUserMove = useCallback(
    (from: string, to: string) => {
      if (from === to) return false;
      const ln = lineRef.current;
      if (!ln || finished || !userToMove || isBusy) return false;
      const g = buildChess(ln, playedSan);
      const piece = g.get(from as Square);
      if (!piece) return false;
      const color = userPieceColor(ln.course_side);
      if (piece.color !== color) {
        setToast("That is your opponent's piece — play your own.");
        return false;
      }
      const probe = buildChess(ln, playedSan);
      const trial = tryMove(probe, from, to);
      if (!trial) {
        setToast("That square is not legal for this piece.");
        return false;
      }
      const needsPromo = piece.type === "p" && (to[1] === "8" || to[1] === "1");
      if (needsPromo && !pendingPromo) {
        setPendingPromo({ from, to });
        return false;
      }
      return applyMove(from, to);
    },
    [applyMove, finished, isBusy, pendingPromo, playedSan, userToMove],
  );

  const onPieceDrop = useCallback(
    ({ sourceSquare, targetSquare }: { sourceSquare: string; targetSquare: string | null }) => {
      if (!targetSquare) return false;
      return tryUserMove(sourceSquare, targetSquare);
    },
    [tryUserMove],
  );

  const trainUserColor = line ? userPieceColor(line.course_side) : "w";

  const { selectedSquare, clearSelection, onBoardClick: clickToMove } = useClickToMove({
    enabled: userToMove && !finished && !isBusy && !pendingPromo,
    userColor: trainUserColor,
    onMove: (from, to) => {
      const ok = tryUserMove(from, to);
      if (ok) clearSelection();
      return ok;
    },
  });

  const onBoardClick = clickToMove;

  useEffect(() => {
    if (!userToMove || finished || isBusy) clearSelection();
  }, [userToMove, finished, isBusy, fen, clearSelection]);

  useEffect(() => {
    if (pendingPromo) clearSelection();
  }, [pendingPromo, clearSelection]);

  useEffect(() => {
    clearSelection();
  }, [lineId, clearSelection]);

  const squareStyles = useMemo(() => {
    const hintStyles: Record<string, React.CSSProperties> = {};
    if (showSquares && line && userToMove) {
      try {
        const g = buildChess(line, playedSan);
        for (const san of expectedMoves) {
          const m = g.moves({ verbose: true }).find((x) => x.san === san);
          if (m) {
            hintStyles[m.from] = { backgroundColor: "rgba(74, 222, 128, 0.5)" };
            hintStyles[m.to] = { backgroundColor: "rgba(74, 222, 128, 0.45)" };
          }
        }
      } catch {
        /* ignore */
      }
    }
    let selectStyles: Record<string, React.CSSProperties> = {};
    if (selectedSquare && line && userToMove) {
      try {
        const g = buildChess(line, playedSan);
        selectStyles = selectedSquareWithLegalMoves(g, selectedSquare);
      } catch {
        /* ignore */
      }
    }
    return mergeSquareStyles(selectStyles, hintStyles);
  }, [selectedSquare, showSquares, line, playedSan, userToMove, expectedMoves]);

  const lastMoveUci = lastMove ? `${lastMove.from}${lastMove.to}` : null;

  const revealHint = useCallback(() => {
    if (isReview || !expectedMoves.length) return;
    setHint(
      expectedMoves.length > 1
        ? `Play ${expectedMoves.join(" or ")}`
        : `Play ${expectedMoves[0]}`,
    );
    setShowSquares(true);
  }, [expectedMoves, isReview]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;
      const key = e.key.toLowerCase();
      if (key === "h" && !isReview) {
        e.preventDefault();
        revealHint();
      } else if (key === "s" && !isReview) {
        e.preventDefault();
        setShowSquares((v) => !v);
      } else if (key === "f") {
        e.preventDefault();
        setFlipBoard((v) => !v);
      } else if (key === "r") {
        e.preventDefault();
        void boot();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [boot, isReview, revealHint]);

  if (loadErr) {
    return (
      <div className="trainer-card p-8 text-center trainer-animate-in">
        <p className="text-[var(--danger)]">{loadErr}</p>
        <Link href="/" className="trainer-btn trainer-btn--primary mt-4 inline-flex">
          Back to courses
        </Link>
      </div>
    );
  }

  if (!line) {
    return (
      <div className="flex min-h-[60vh] flex-col items-center justify-center gap-4">
        <div
          className="h-10 w-10 animate-spin rounded-full border-2 border-[var(--border)] border-t-[var(--accent)]"
          aria-hidden
        />
        <p style={{ color: "var(--text-muted)" }}>Preparing board…</p>
      </div>
    );
  }

  const statusLabel = finished
    ? "Complete"
    : isBusy
      ? "Thinking…"
      : userToMove
        ? "Your move"
        : "Opponent";

  return (
    <div className="mx-auto max-w-6xl">
      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Link
              href={`/course/${line.course_id}`}
              className="text-sm font-medium hover:underline"
              style={{ color: "var(--accent)" }}
            >
              ← {line.course_title}
            </Link>
            <span
              className="rounded-full px-2.5 py-0.5 text-xs font-semibold uppercase tracking-wide"
              style={{
                background: isReview ? "var(--warn-dim)" : "rgba(108, 155, 255, 0.2)",
                color: isReview ? "var(--warn)" : "var(--accent)",
              }}
            >
              {isReview ? "Review" : isPractice ? "Practice" : "Learn"}
            </span>
          </div>
          <h1 className="mt-2 text-2xl font-bold tracking-tight md:text-3xl">{line.name}</h1>
        </div>
        <div
          className={`trainer-card flex items-center gap-3 px-4 py-2.5 ${userToMove && !finished ? "ring-2 ring-[var(--accent)]" : ""}`}
        >
          <span
            className={`h-2.5 w-2.5 rounded-full ${userToMove && !finished ? "bg-[var(--success)] animate-pulse" : "bg-[var(--text-muted)]"}`}
          />
          <span className="text-sm font-semibold">{statusLabel}</span>
          <span className="text-sm tabular-nums" style={{ color: "var(--text-muted)" }}>
            {progressPct}%
          </span>
        </div>
      </div>

      {setupNote && userToMove && !finished ? (
        <p
          className="trainer-card mb-4 border-l-4 px-4 py-3 text-sm trainer-animate-in"
          style={{ borderColor: "var(--warn)", color: "var(--text)" }}
        >
          {setupNote}
        </p>
      ) : null}

      {(toast || feedback === "success") && (
        <div
          className={`mb-4 rounded-xl px-4 py-3 text-sm font-medium trainer-animate-in ${
            feedback === "success"
              ? "border border-[var(--success)]/40 bg-[var(--success-dim)]"
              : "trainer-card"
          }`}
          role="status"
        >
          {toast ?? "Correct!"}
        </div>
      )}

      {positionComment && mode === "learn" && !isReview && userToMove ? (
        <p
          className="trainer-card mb-4 border-l-4 px-4 py-3 text-sm trainer-animate-in"
          style={{ borderColor: "var(--accent)" }}
        >
          {positionComment}
        </p>
      ) : null}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_320px]">
        <section className="flex flex-col gap-4">
          {userToMove && !finished && !isBusy ? (
            <p className="text-center text-xs" style={{ color: "var(--text-muted)" }}>
              Click a piece, then a square — or drag and drop
            </p>
          ) : null}
          <ChessboardFrame
            fen={fen}
            orientation={orientation}
            userColor={line ? userPieceColor(line.course_side) : "w"}
            allowDrag={userToMove && !finished && !isBusy}
            onPieceDrop={onPieceDrop}
            onBoardClick={onBoardClick}
            squareStyles={squareStyles}
            arrows={chessboardArrows}
            yourTurn={userToMove && !finished}
            shake={boardShake}
            lastMoveUci={lastMoveUci}
          />

          <div className="flex flex-wrap items-center justify-center gap-2">
            {!isReview ? (
              <>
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
              </>
            ) : null}
            <button
              type="button"
              className="trainer-btn trainer-btn--ghost"
              onClick={() => setFlipBoard((v) => !v)}
            >
              Flip <kbd className="opacity-70">F</kbd>
            </button>
            <button type="button" className="trainer-btn trainer-btn--ghost" onClick={() => void boot()}>
              Reset <kbd className="opacity-70">R</kbd>
            </button>
          </div>

          {hint ? (
            <p className="text-center text-sm font-medium" style={{ color: "var(--success)" }}>
              {hint}
            </p>
          ) : null}
        </section>

        <aside className="flex flex-col gap-4">
          <div className="trainer-card p-4">
            <div className="mb-2 flex items-center justify-between text-xs uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
              <span>Progress</span>
              <span className="tabular-nums">
                {playedSan.length}/{stepCount}
              </span>
            </div>
            <div className="trainer-progress-track">
              <div className="trainer-progress-fill" style={{ width: `${progressPct}%` }} />
            </div>
          </div>

          {mode === "learn" && userToMove && !finished ? (
            <div className="trainer-card p-4">
              <p className="mb-2 text-xs font-semibold uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
                Master games
              </p>
              <LichessBookPanel fen={fen} expectedSan={expectedSan} />
            </div>
          ) : null}

          {expectedMoves.length > 1 && userToMove ? (
            <div className="trainer-card px-3 py-2 text-xs" style={{ color: "var(--text-muted)" }}>
              <span className="font-medium text-[var(--text)]">Branches: </span>
              {expectedMoves.join(" · ")}
            </div>
          ) : null}

          <div className="trainer-card p-4">
            <p className="mb-2 text-xs font-semibold uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>
              Line
            </p>
            <MoveTimeline moves={playedSan} activeIndex={stepIndex} finished={finished} />
          </div>
        </aside>
      </div>

      {pendingPromo ? (
        <PromotionModal
          onPick={(piece) => {
            const p = pendingPromo;
            setPendingPromo(null);
            if (p) applyMove(p.from, p.to, piece);
          }}
          onCancel={() => setPendingPromo(null)}
        />
      ) : null}
    </div>
  );
}
