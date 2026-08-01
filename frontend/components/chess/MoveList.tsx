"use client";

import type { GamePositionAnalysis, MoveTagType } from "@/lib/types";

interface MoveListProps {
  positions: GamePositionAnalysis[];
  selectedPly: number;
  onSelectPly: (ply: number) => void;
  /** When true, show engine best next to the move for the selected ply. */
  showBestOnSelectedPly?: boolean;
}

/** Move quality styling: tweak these to change colors. */
const TAG_STYLE: Record<NonNullable<MoveTagType>, { color: string; symbol: string }> = {
  blunder: { color: "#b71c1c", symbol: "??" },
  mistake: { color: "#e65100", symbol: "?" },
  inaccuracy: { color: "#f9a825", symbol: "?!" },
};

interface MoveEntry {
  ply: number;
  san: string;
  tag_type?: MoveTagType | null;
  cp_loss?: number | null;
  best_move_san?: string | null;
  best_move_uci?: string | null;
}

/** Build move-pair rows: 1. d4 d5, 2. c4 e6 ... Skip ply 0. */
function buildPairs(positions: GamePositionAnalysis[]): { moveNumber: number; white?: MoveEntry; black?: MoveEntry }[] {
  const pairs: { moveNumber: number; white?: MoveEntry; black?: MoveEntry }[] = [];
  for (let i = 1; i < positions.length; i++) {
    const pos = positions[i];
    const san = pos.move_san ?? pos.move_uci ?? "?";
    const moveNumber = Math.ceil(pos.ply_number / 2);
    const isWhiteMove = pos.side_to_move === "black";
    const entry: MoveEntry = {
      ply: pos.ply_number,
      san,
      tag_type: pos.tag_type ?? null,
      cp_loss: pos.cp_loss ?? null,
      best_move_san: pos.best_move_san ?? null,
      best_move_uci: pos.best_move_uci ?? null,
    };
    if (isWhiteMove) {
      pairs.push({ moveNumber, white: entry });
    } else {
      const last = pairs[pairs.length - 1];
      if (last && last.moveNumber === moveNumber && !last.black) last.black = entry;
      else pairs.push({ moveNumber, black: entry });
    }
  }
  return pairs;
}

function MoveButton({
  entry,
  selectedPly,
  onSelectPly,
  showBest,
}: {
  entry: MoveEntry;
  selectedPly: number;
  onSelectPly: (ply: number) => void;
  showBest: boolean;
}) {
  const tag = entry.tag_type ? TAG_STYLE[entry.tag_type] : null;
  const isSelected = selectedPly === entry.ply;
  const bestLabel = entry.best_move_san ?? entry.best_move_uci;
  const showBestLine = showBest && isSelected && bestLabel;
  return (
    <span style={{ display: "inline-flex", flexDirection: "column", alignItems: "flex-start", gap: 1 }}>
      <span style={{ display: "inline-flex", alignItems: "baseline", gap: 2 }}>
        <button
          type="button"
          onClick={() => onSelectPly(entry.ply)}
          style={{
            padding: "2px 6px",
            border: "none",
            borderRadius: 2,
            cursor: "pointer",
            background: isSelected ? "#c8e6c9" : "transparent",
            fontWeight: isSelected ? 600 : 400,
            color: tag?.color ?? "inherit",
          }}
        >
          {entry.san}
        </button>
        {(tag || entry.cp_loss != null) && (
          <span style={{ fontSize: 11, color: tag?.color ?? "#666" }}>
            {tag?.symbol ?? ""}
            {entry.cp_loss != null && (tag?.symbol ? ` ${entry.cp_loss}` : entry.cp_loss)}
          </span>
        )}
      </span>
      {showBestLine && (
        <span style={{ fontSize: 10, color: "#2563eb", paddingLeft: 2, whiteSpace: "nowrap" }}>
          best {bestLabel}
          {entry.best_move_san && entry.best_move_uci ? ` (${entry.best_move_uci})` : ""}
        </span>
      )}
    </span>
  );
}

export default function MoveList({
  positions,
  selectedPly,
  onSelectPly,
  showBestOnSelectedPly = false,
}: MoveListProps) {
  const pairs = buildPairs(positions);

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        minWidth: 180,
        maxHeight: 420,
        overflowY: "auto",
        border: "1px solid #ddd",
        borderRadius: 4,
        padding: 8,
        background: "#fafafa",
      }}
    >
      <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 8 }}>Moves</div>
      {pairs.length === 0 ? (
        <span style={{ fontSize: 12, color: "#666" }}>No moves</span>
      ) : (
        <div style={{ display: "flex", flexWrap: "wrap", gap: "4px 12px", fontSize: 13 }}>
          {pairs.map((p) => (
            <span key={p.moveNumber} style={{ display: "flex", alignItems: "center", gap: 4 }}>
              <span style={{ color: "#666", minWidth: 20 }}>{p.moveNumber}.</span>
              {p.white && (
                <MoveButton
                  entry={p.white}
                  selectedPly={selectedPly}
                  onSelectPly={onSelectPly}
                  showBest={showBestOnSelectedPly}
                />
              )}
              {p.black && (
                <MoveButton
                  entry={p.black}
                  selectedPly={selectedPly}
                  onSelectPly={onSelectPly}
                  showBest={showBestOnSelectedPly}
                />
              )}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
