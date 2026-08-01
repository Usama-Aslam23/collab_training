import type { GameInsights, GamePhase, GamePositionAnalysis, MoveTagType, VerifiedTacticalMotif } from "./analysis-types";
import { plyForMove, plyToMoveNumber } from "./move-numbers";

export const TAG_LABEL: Record<MoveTagType, string> = {
  blunder: "Blunder",
  mistake: "Mistake",
  inaccuracy: "Inaccuracy",
  good: "Good",
  best: "Best",
  book: "Book",
};

export const TAG_COLOR: Record<string, string> = {
  blunder: "var(--danger)",
  mistake: "#c2410c",
  inaccuracy: "var(--warn)",
  good: "var(--success)",
  best: "var(--accent)",
  book: "var(--text-muted)",
};

export const PHASE_LABEL: Record<GamePhase, string> = {
  opening: "Opening",
  middlegame: "Middlegame",
  endgame: "Endgame",
};

export const PHASE_COLOR: Record<GamePhase, string> = {
  opening: "var(--accent)",
  middlegame: "#7c3aed",
  endgame: "var(--success)",
};

const MOTIF_LABEL: Record<string, string> = {
  discovered_attack: "Discovered attack",
  discovered_check: "Discovered check",
  double_check: "Double check",
  hanging_piece: "Hanging piece",
  trapped_piece: "Trapped piece",
  x_ray_attack: "X-ray attack",
  en_passant: "En passant",
  capturing_defender: "Capturing defender",
};

export function formatMotifLabel(raw: string): string {
  const key = raw.trim().toLowerCase();
  if (MOTIF_LABEL[key]) return MOTIF_LABEL[key];
  return key
    .replace(/_/g, " ")
    .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
    .split(" ")
    .filter(Boolean)
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(" ");
}

export function formatVariationLine(moves: string[]): string {
  if (moves.length === 0) return "";
  const parts: string[] = [];
  for (let i = 0; i < moves.length; i++) {
    const moveNum = Math.floor(i / 2) + 1;
    if (i % 2 === 0) parts.push(`${moveNum}. ${moves[i]}`);
    else parts.push(moves[i]);
  }
  return parts.join(" ");
}

export type TaggedMoveRow = {
  ply: number;
  move: number;
  san: string;
  tag: MoveTagType | null;
  cpLoss: number | null;
  phase: GamePhase | null;
  motifs: string[];
};

const TAG_SEVERITY: Record<string, number> = {
  blunder: 3,
  mistake: 2,
  inaccuracy: 1,
};

export function taggedMovesFromPositions(positions: GamePositionAnalysis[]): TaggedMoveRow[] {
  return positions
    .filter((p) => p.ply_number > 0 && p.tag_type && TAG_SEVERITY[p.tag_type] != null)
    .map((p) => ({
      ply: p.ply_number,
      move: plyToMoveNumber(p.ply_number) ?? Math.ceil(p.ply_number / 2),
      san: p.move_san ?? p.move_uci ?? "?",
      tag: p.tag_type ?? null,
      cpLoss: p.cp_loss ?? null,
      phase: p.phase ?? null,
      motifs: (p.themes ?? []).map((t) => t.motif),
    }))
    .sort((a, b) => {
      const sa = a.tag ? (TAG_SEVERITY[a.tag] ?? 0) : 0;
      const sb = b.tag ? (TAG_SEVERITY[b.tag] ?? 0) : 0;
      if (sb !== sa) return sb - sa;
      return (b.cpLoss ?? 0) - (a.cpLoss ?? 0);
    });
}

export function criticalMomentsFromPositions(
  positions: GamePositionAnalysis[],
  limit = 8,
): TaggedMoveRow[] {
  const critical = positions
    .filter((p) => p.ply_number > 0)
    .filter(
      (p) =>
        p.tag_type === "blunder" ||
        p.tag_type === "mistake" ||
        (p.cp_loss != null && p.cp_loss >= 150) ||
        (p.themes && p.themes.length > 0),
    )
    .map((p) => ({
      ply: p.ply_number,
      move: plyToMoveNumber(p.ply_number) ?? Math.ceil(p.ply_number / 2),
      san: p.move_san ?? p.move_uci ?? "?",
      tag: p.tag_type ?? null,
      cpLoss: p.cp_loss ?? null,
      phase: p.phase ?? null,
      motifs: (p.themes ?? []).map((t) => t.motif),
    }))
    .sort((a, b) => (b.cpLoss ?? 0) - (a.cpLoss ?? 0));
  return critical.slice(0, limit);
}

export function motifTooltip(t: VerifiedTacticalMotif): string {
  const lines = [`${formatMotifLabel(t.motif)}`, `Move: ${t.associated_move_uci}`];
  if (t.pv_line_uci && t.pv_line_uci !== t.associated_move_uci) lines.push(`PV: ${t.pv_line_uci}`);
  if (t.eval_impact_cp != null) lines.push(`Eval impact: ${t.eval_impact_cp} cp`);
  if (t.eval_impact_mate_plies != null) lines.push(`Mate: ${t.eval_impact_mate_plies} plies`);
  lines.push(`Confidence: ${Math.round(t.confidence * 100)}% · Tier ${t.tier}`);
  if (t.engine_confirmed) lines.push("Engine confirmed");
  if (t.model_agreed) lines.push("Model agreed");
  return lines.join("\n");
}

export function jumpMoveHref(gamePath: string, move: number): string {
  return `${gamePath}?move=${move}`;
}

export function jumpPlyHref(gamePath: string, ply: number): string {
  return `${gamePath}?ply=${ply}`;
}

export function resolvePlyForMove(positions: GamePositionAnalysis[], move: number): number | null {
  return plyForMove(positions, move) ?? null;
}

export function phaseBoundaries(insights: GameInsights) {
  const { phases } = insights;
  return {
    openingEnd: phases.opening_end_move,
    middlegameStart: phases.middlegame_start_move ?? phases.opening_end_move + 1,
    endgameStart: phases.endgame_start_move,
    openingEndEvalCp: phases.opening_end_eval_cp ?? null,
    segments: phases.segments,
  };
}

export function openingStandingFromEval(
  evalCpWhite: number | null | undefined,
  userColor: "white" | "black" | null,
  equalThresholdCp = 30,
): "equal" | "better" | "worse" | null {
  if (evalCpWhite == null || userColor == null) return null;
  const userCp = userColor === "white" ? evalCpWhite : -evalCpWhite;
  if (Math.abs(userCp) <= equalThresholdCp) return "equal";
  return userCp > 0 ? "better" : "worse";
}
