"use client";

import dynamic from "next/dynamic";
import { useState, useCallback } from "react";
import type { GameDetailResponse, GamePositionAnalysis, VerifiedTacticalMotif } from "@/lib/types";

const AnalysisBoard = dynamic(() => import("./AnalysisBoard"), {
  ssr: false,
  loading: () => (
    <div
      style={{
        width: "100%",
        maxWidth: 480,
        minWidth: 280,
        aspectRatio: "1 / 1",
        flexShrink: 0,
        background: "#ececec",
        borderRadius: 4,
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
});
import { EvalBar } from "../../../opening-trainer/lib/chess-board/dist";
import MoveList from "./MoveList";
import BoardControls from "./BoardControls";
import GameSummary from "./GameSummary";
import OpeningBookPanel from "./OpeningBookPanel";
import PawnStructurePanel from "./PawnStructurePanel";

interface GameAnalysisViewProps {
  game: GameDetailResponse;
}

const TAG_LABEL: Record<NonNullable<GamePositionAnalysis["tag_type"]>, string> = {
  blunder: "Blunder",
  mistake: "Mistake",
  inaccuracy: "Inaccuracy",
};

const CRITICAL_CP_LOSS = 200;

const THEME_LABEL_OVERRIDES: Record<string, string> = {
  discoveredAttack: "Discovered Attack",
  discoveredCheck: "Discovered Check",
  hangingPiece: "Hanging Piece",
  trappedPiece: "Trapped Piece",
  xRayAttack: "X-Ray Attack",
  doubleCheck: "Double Check",
  enPassant: "En Passant",
  capturingDefender: "Capturing Defender",
};

function humanizeThemeLabel(raw: string): string {
  const trimmed = raw?.trim();
  if (!trimmed) return "";
  if (THEME_LABEL_OVERRIDES[trimmed]) return THEME_LABEL_OVERRIDES[trimmed];
  // camelCase/PascalCase -> "Title Case"
  const withSpaces = trimmed
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .replace(/[_-]+/g, " ");
  return withSpaces
    .split(" ")
    .filter(Boolean)
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(" ");
}

const MOTIF_CHIP_DISPLAY_MAX = 36;

function truncateDisplay(s: string, max: number): { text: string; truncated: boolean } {
  const t = s.trim();
  if (t.length <= max) return { text: t, truncated: false };
  return { text: `${t.slice(0, Math.max(0, max - 1))}…`, truncated: true };
}

function buildThemeTooltip(t: VerifiedTacticalMotif): string {
  const parts: string[] = [`Motif: ${t.motif}`];
  if (t.associated_move_uci) parts.push(`Trigger (UCI): ${t.associated_move_uci}`);
  if (t.pv_line_uci && t.pv_line_uci !== t.associated_move_uci) {
    parts.push(`PV (UCI): ${t.pv_line_uci}`);
  } else if (t.pv_line_uci) {
    parts.push(`PV (UCI): ${t.pv_line_uci}`);
  }
  if (t.eval_impact_cp != null) parts.push(`Eval impact: ${t.eval_impact_cp} cp`);
  if (t.eval_impact_mate_plies != null) parts.push(`Mate impact: ${t.eval_impact_mate_plies} plies`);
  parts.push(`Confidence: ${Math.round(t.confidence * 100)}%`);
  parts.push(`Tier: ${t.tier}`);
  parts.push(t.engine_confirmed ? "Engine confirmed" : "Engine not confirmed");
  parts.push(t.model_agreed ? "Model agreed" : "Model not agreed");
  if (t.model_probability != null) {
    parts.push(`Model probability: ${Math.round(t.model_probability * 100)}%`);
  }
  return parts.join("\n");
}

function ThemeChips({
  themes,
  max,
}: {
  themes: VerifiedTacticalMotif[];
  max?: number;
}) {
  const items = max != null ? themes.slice(0, max) : themes;
  if (items.length === 0) return null;
  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "flex-start" }}>
      {items.map((t, idx) => {
        const human = humanizeThemeLabel(t.motif);
        const displayBase = human || t.motif;
        const { text: displayText } = truncateDisplay(displayBase, MOTIF_CHIP_DISPLAY_MAX);
        const pct = Number.isFinite(t.confidence) ? Math.round(t.confidence * 100) : null;
        const tooltip = buildThemeTooltip(t);
        return (
          <span
            key={`${t.motif}-${idx}`}
            style={{
              display: "inline-flex",
              alignItems: "flex-start",
              gap: 6,
              padding: "4px 8px",
              border: "1px solid #ddd",
              borderRadius: 8,
              background: "#fff",
              fontSize: 12,
              color: "#333",
              maxWidth: 220,
              whiteSpace: "normal",
              wordBreak: "break-word",
              lineHeight: 1.25,
            }}
            title={tooltip}
          >
            <span>{displayText}</span>
            {pct != null && (
              <span style={{ color: "#666", flexShrink: 0, whiteSpace: "nowrap" }}>({pct}%)</span>
            )}
          </span>
        );
      })}
    </div>
  );
}

export default function GameAnalysisView({ game }: GameAnalysisViewProps) {
  const positions = game.positions ?? [];
  const maxPly =
    positions.length > 0 ? Math.max(...positions.map((p) => p.ply_number)) : 0;
  const [selectedPly, setSelectedPly] = useState(0);

  const current = positions.find((p) => p.ply_number === selectedPly);
  const fen = current?.fen ?? "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
  const evalCp = current?.eval_cp ?? null;
  const mateScore = current?.mate_score ?? null;
  const bestMoveUci = current?.best_move_uci ?? null;
  const bestMoveSan = current?.best_move_san ?? null;
  const playedMoveSan = selectedPly > 0 ? (current?.move_san ?? null) : null;
  const playedMoveUci = selectedPly > 0 ? (current?.move_uci ?? null) : null;
  const bestMoveDisplay = bestMoveSan ?? bestMoveUci;
  const playedDisplay = playedMoveSan ?? playedMoveUci;
  const tagType = current?.tag_type ?? null;
  const cpLoss = current?.cp_loss ?? null;
  const themes = current?.themes ?? [];

  const criticalMoments = positions
    .filter((p) => p.ply_number > 0)
    .filter((p) => p.tag_type === "blunder" || p.tag_type === "mistake" || (p.cp_loss != null && p.cp_loss >= CRITICAL_CP_LOSS))
    .map((p) => ({
      ply: p.ply_number,
      moveNumber: Math.ceil(p.ply_number / 2),
      san: p.move_san ?? p.move_uci ?? "—",
      tag: p.tag_type ?? null,
      cpLoss: p.cp_loss ?? null,
      themes: p.themes ?? [],
    }))
    .sort((a, b) => (b.cpLoss ?? -1) - (a.cpLoss ?? -1))
    .slice(0, 5);

  const handleChangePly = useCallback((ply: number) => {
    setSelectedPly(Math.max(0, Math.min(maxPly, ply)));
  }, [maxPly]);

  const structureQuery = "strategic plans and typical piece play";

  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        gap: 0,
        marginTop: 16,
      }}
    >
      <GameSummary positions={positions} />
      <div
        style={{
          display: "flex",
          flexWrap: "nowrap",
          gap: 16,
          alignItems: "flex-start",
        }}
      >
        <div className="chess-board-panel">
          <EvalBar evalCp={evalCp} mateScore={mateScore} height={400} />
          <div className="chess-board-panel__board-col">
            <AnalysisBoard fen={fen} bestMoveUci={bestMoveUci} playedMoveUci={playedMoveUci} />
            <div
              style={{
                marginTop: 8,
                fontSize: 13,
                lineHeight: 1.45,
                color: "#333",
                maxWidth: 480,
              }}
            >
              <div>
                <span style={{ color: "#666" }}>Played: </span>
                <span style={{ fontWeight: 600 }}>{playedDisplay ?? "—"}</span>
                {playedMoveUci && playedMoveSan ? (
                  <span style={{ color: "#888", fontWeight: 400, marginLeft: 4 }}>({playedMoveUci})</span>
                ) : null}
              </div>
              <div style={{ marginTop: 2 }}>
                <span style={{ color: "#666" }}>Best: </span>
                <span style={{ fontWeight: 600, color: "#1d4ed8" }}>{bestMoveDisplay ?? "—"}</span>
                {bestMoveUci && bestMoveSan ? (
                  <span style={{ color: "#888", fontWeight: 400, marginLeft: 4 }}>({bestMoveUci})</span>
                ) : null}
              </div>
            </div>
            <BoardControls selectedPly={selectedPly} maxPly={maxPly} onChange={handleChangePly} />
            <section
              style={{
                marginTop: 16,
                padding: 12,
                background: "#f5f5f5",
                borderRadius: 4,
                fontSize: 13,
                maxWidth: 480,
              }}
            >
              <div style={{ fontWeight: 600, marginBottom: 8 }}>Position</div>
              <dl style={{ margin: 0, display: "grid", gridTemplateColumns: "auto 1fr", gap: "4px 16px" }}>
                <dt style={{ color: "#666" }}>Ply</dt>
                <dd style={{ margin: 0 }}>{selectedPly}</dd>
                <dt style={{ color: "#666" }}>Played move</dt>
                <dd style={{ margin: 0 }}>
                  {playedMoveSan ? (
                    <>
                      <span style={{ fontWeight: 500 }}>{playedMoveSan}</span>
                      {playedMoveUci ? (
                        <span style={{ color: "#888", marginLeft: 6 }}>{playedMoveUci}</span>
                      ) : null}
                    </>
                  ) : (
                    <span>{playedMoveUci ?? "—"}</span>
                  )}
                </dd>
                <dt style={{ color: "#666" }}>Engine best</dt>
                <dd style={{ margin: 0 }}>
                  {bestMoveSan ? (
                    <>
                      <span style={{ fontWeight: 500, color: "#1e40af" }}>{bestMoveSan}</span>
                      {bestMoveUci ? (
                        <span style={{ color: "#888", marginLeft: 6 }}>{bestMoveUci}</span>
                      ) : null}
                    </>
                  ) : (
                    <span style={{ color: "#1e40af", fontWeight: 500 }}>{bestMoveUci ?? "—"}</span>
                  )}
                </dd>
                <dt style={{ color: "#666" }}>Side to move</dt>
                <dd style={{ margin: 0 }}>{current?.side_to_move ?? "—"}</dd>
                <dt style={{ color: "#666" }}>Eval</dt>
                <dd style={{ margin: 0 }}>
                  {mateScore != null ? `M${mateScore}` : evalCp != null ? (evalCp / 100).toFixed(2) : "—"}
                </dd>
                {tagType && (
                  <>
                    <dt style={{ color: "#666" }}>Move quality</dt>
                    <dd style={{ margin: 0, fontWeight: 600 }}>{TAG_LABEL[tagType]}</dd>
                  </>
                )}
                {cpLoss != null && (
                  <>
                    <dt style={{ color: "#666" }}>Centipawn loss</dt>
                    <dd style={{ margin: 0 }}>{cpLoss}</dd>
                  </>
                )}
              </dl>

              {themes.length > 0 && (
                <div style={{ marginTop: 12 }}>
                  <div style={{ fontWeight: 600, marginBottom: 6 }}>Themes</div>
                  <div style={{ fontSize: 12, color: "#555", marginBottom: 6 }}>
                    Likely tactical ideas in this position:
                  </div>
                  <ThemeChips themes={themes} />
                </div>
              )}

              <PawnStructurePanel fen={fen} query={structureQuery} />

              <OpeningBookPanel
                opening_data={current?.opening_data}
                positions={positions}
                fen={fen}
                ply={selectedPly}
              />

              <div style={{ marginTop: 12, paddingTop: 8, borderTop: "1px solid #ddd" }}>
                <span style={{ fontWeight: 600 }}>{game.white_player ?? "White"}</span>
                {" vs "}
                <span style={{ fontWeight: 600 }}>{game.black_player ?? "Black"}</span>
                {" · "}
                {game.result ?? "*"}
              </div>
            </section>
          </div>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <MoveList
            positions={positions}
            selectedPly={selectedPly}
            onSelectPly={setSelectedPly}
            showBestOnSelectedPly
          />
          <section
            style={{
              border: "1px solid #ddd",
              borderRadius: 4,
              padding: 8,
              background: "#fafafa",
              maxWidth: 360,
            }}
          >
            <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 8 }}>Critical Moments</div>
            {criticalMoments.length === 0 ? (
              <div style={{ fontSize: 12, color: "#666" }}>No critical moments found yet.</div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                {criticalMoments.map((m) => (
                  <button
                    key={m.ply}
                    type="button"
                    onClick={() => setSelectedPly(m.ply)}
                    style={{
                      textAlign: "left",
                      border: "1px solid #e0e0e0",
                      borderRadius: 4,
                      background: selectedPly === m.ply ? "#c8e6c9" : "#fff",
                      padding: "8px 10px",
                      cursor: "pointer",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", gap: 12 }}>
                      <div style={{ fontSize: 13, fontWeight: 600 }}>
                        {m.moveNumber}. {m.san}
                      </div>
                      <div style={{ fontSize: 12, color: "#666", whiteSpace: "nowrap" }}>
                        {m.tag ?? "—"}
                        {m.cpLoss != null ? ` · ${m.cpLoss}` : ""}
                      </div>
                    </div>
                    {m.themes.length > 0 && (
                      <div style={{ marginTop: 6 }}>
                        <ThemeChips themes={m.themes} max={2} />
                      </div>
                    )}
                  </button>
                ))}
              </div>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
