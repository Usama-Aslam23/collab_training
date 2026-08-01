"use client";

import dynamic from "next/dynamic";
import { uciToArrow } from "../../../opening-trainer/lib/chess-board/dist";

const ChessBoard = dynamic(
  () => import("../../../opening-trainer/lib/chess-board/dist").then((m) => m.ChessBoard),
  {
    ssr: false,
    loading: () => (
      <div
        style={{
          width: "100%",
          maxWidth: 480,
          aspectRatio: "1 / 1",
          background: "#ececec",
          borderRadius: 12,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          color: "#666",
          fontSize: 14,
        }}
      >
        Loading board…
      </div>
    ),
  },
);

interface AnalysisBoardProps {
  fen: string;
  bestMoveUci?: string | null;
  playedMoveUci?: string | null;
}

export default function AnalysisBoard({ fen, bestMoveUci, playedMoveUci }: AnalysisBoardProps) {
  const arrows = [
    uciToArrow(playedMoveUci, "rgba(217, 119, 6, 0.85)"),
    uciToArrow(bestMoveUci, "rgba(59, 111, 217, 0.85)"),
  ].filter(Boolean) as NonNullable<ReturnType<typeof uciToArrow>>[];

  return (
    <ChessBoard
      fen={fen}
      orientation="white"
      allowDrag={false}
      arrows={arrows}
      maxWidth={480}
    />
  );
}
