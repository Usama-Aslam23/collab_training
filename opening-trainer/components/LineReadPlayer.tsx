"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Chess } from "chess.js";
import { ChessboardFrame } from "@/components/ChessboardFrame";
import { MoveTimeline } from "@/components/MoveTimeline";
import { fetchLineDetail, type LineDetail } from "@/lib/api";

type Props = {
  lineId: string;
  maxPlies?: number;
  startAtIndex?: number;
};

export function LineReadPlayer({ lineId, maxPlies, startAtIndex }: Props) {
  const [line, setLine] = useState<LineDetail | null>(null);
  const [moves, setMoves] = useState<string[]>([]);
  const [baseIndex, setBaseIndex] = useState(0);
  const [plyIndex, setPlyIndex] = useState(-1);
  const [fen, setFen] = useState(new Chess().fen());
  const [playedSan, setPlayedSan] = useState<string[]>([]);
  const [comment, setComment] = useState<string | null>(null);
  const [playing, setPlaying] = useState(true);
  const [err, setErr] = useState<string | null>(null);

  const showPosition = useCallback(
    (ln: LineDetail, sanMoves: string[], index: number, baseIndex: number) => {
      const g = ln.starting_fen ? new Chess(ln.starting_fen) : new Chess();
      const prefix = ln.moves_san.slice(0, baseIndex);
      const slice = sanMoves.slice(0, index + 1);
      for (const san of [...prefix, ...slice]) g.move(san);
      setFen(g.fen());
      setPlayedSan([...prefix, ...slice]);
      const step = ln.steps[baseIndex + index];
      setComment(step?.comment || null);
      setPlyIndex(index);
    },
    [],
  );

  const boot = useCallback(async () => {
    setErr(null);
    setPlyIndex(-1);
    setPlayedSan([]);
    setComment(null);
    try {
      const ln = await fetchLineDetail(lineId);
      setLine(ln);
      const base = startAtIndex && startAtIndex > 0 ? startAtIndex : 0;
      setBaseIndex(base);
      const end = maxPlies && maxPlies > 0 ? maxPlies : ln.moves_san.length;
      setMoves(ln.moves_san.slice(base, end));
      const g = ln.starting_fen ? new Chess(ln.starting_fen) : new Chess();
      for (const san of ln.moves_san.slice(0, base)) g.move(san);
      setFen(g.fen());
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Failed to load");
    }
  }, [lineId, maxPlies, startAtIndex]);

  useEffect(() => {
    void boot();
  }, [boot]);

  const finished = line !== null && moves.length > 0 && plyIndex >= moves.length - 1;

  useEffect(() => {
    if (!playing || !line || moves.length === 0 || finished) return;
    const id = setInterval(() => {
      setPlyIndex((prev) => {
        const next = prev + 1;
        if (next >= moves.length) return prev;
        showPosition(line, moves, next, baseIndex);
        return next;
      });
    }, 750);
    return () => clearInterval(id);
  }, [playing, line, moves, finished, showPosition, baseIndex]);

  if (err) {
    return (
      <p className="trainer-card p-6 text-center" style={{ color: "var(--danger)" }}>
        {err}
      </p>
    );
  }

  if (!line) {
    return <p style={{ color: "var(--text-muted)" }}>Loading line…</p>;
  }

  const orientation = line.course_side === "black" ? "black" : "white";

  return (
    <div className="trainer-animate-in mx-auto max-w-4xl">
      <Link
        href={`/course/${line.course_id}`}
        className="text-sm font-medium hover:underline"
        style={{ color: "var(--accent)" }}
      >
        ← {line.course_title}
      </Link>
      <h1 className="mt-2 text-2xl font-bold">{line.name}</h1>
      <p className="text-sm" style={{ color: "var(--text-muted)" }}>
        Read mode
        {maxPlies ? ` · first ${maxPlies} plies` : ""}
        {startAtIndex ? ` · from ply ${startAtIndex}` : ""}
      </p>

      <div className="mt-6 flex flex-col gap-4">
        <ChessboardFrame
          fen={fen}
          orientation={orientation}
          userColor="w"
          allowDrag={false}
          onPieceDrop={() => false}
        />

        {comment ? (
          <p className="trainer-card border-l-4 px-4 py-3 text-sm" style={{ borderColor: "var(--accent)" }}>
            {comment}
          </p>
        ) : null}

        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            className="trainer-btn trainer-btn--primary"
            onClick={() => setPlaying((p) => !p)}
            disabled={finished}
          >
            {playing ? "Pause" : "Play"}
          </button>
          <button
            type="button"
            className="trainer-btn trainer-btn--ghost"
            onClick={() => {
              setPlaying(false);
              void boot().then(() => {
                if (moves.length > 0 && line) showPosition(line, moves, 0, baseIndex);
              });
            }}
          >
            Restart
          </button>
          <button
            type="button"
            className="trainer-btn trainer-btn--ghost"
            disabled={plyIndex <= 0}
            onClick={() => {
              if (line && plyIndex > 0) showPosition(line, moves, plyIndex - 1, baseIndex);
            }}
          >
            ← Prev
          </button>
          <button
            type="button"
            className="trainer-btn trainer-btn--ghost"
            disabled={finished || plyIndex >= moves.length - 1}
            onClick={() => {
              if (line && plyIndex < moves.length - 1)
                showPosition(line, moves, plyIndex + 1, baseIndex);
            }}
          >
            Next →
          </button>
          <Link href={`/train/${lineId}?mode=learn`} className="trainer-btn trainer-btn--ghost">
            Learn
          </Link>
        </div>

        <div className="trainer-card p-4">
          <MoveTimeline moves={playedSan} activeIndex={playedSan.length} finished={finished} />
        </div>
      </div>
    </div>
  );
}
