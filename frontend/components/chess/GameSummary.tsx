"use client";

import type { GamePositionAnalysis } from "@/lib/types";

interface GameSummaryProps {
  positions: GamePositionAnalysis[];
}

export default function GameSummary({ positions }: GameSummaryProps) {
  let blunders = 0;
  let mistakes = 0;
  let inaccuracies = 0;
  for (let i = 1; i < positions.length; i++) {
    const tag = positions[i].tag_type;
    if (tag === "blunder") blunders++;
    else if (tag === "mistake") mistakes++;
    else if (tag === "inaccuracy") inaccuracies++;
  }

  return (
    <div
      style={{
        display: "flex",
        gap: 16,
        padding: "8px 12px",
        background: "#f5f5f5",
        borderRadius: 4,
        fontSize: 13,
        marginBottom: 12,
      }}
    >
      <span>
        <strong>??</strong> <span style={{ color: "#b71c1c" }}>{blunders}</span> blunders
      </span>
      <span>
        <strong>?</strong> <span style={{ color: "#e65100" }}>{mistakes}</span> mistakes
      </span>
      <span>
        <strong>?!</strong> <span style={{ color: "#f9a825" }}>{inaccuracies}</span> inaccuracies
      </span>
    </div>
  );
}
