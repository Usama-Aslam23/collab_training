import type { GamePositionAnalysis, MoveTagType } from "./analysis-types";

/** Mate positions render at ±this many pawns on the graph. */
export const MATE_GRAPH_PAWNS = 8;

export type EvalGraphPoint = {
  ply: number;
  pawns: number;
  tag?: MoveTagType | null;
};

/** White POV eval in pawns for charting (mates clamped). */
export function evalToGraphPawns(
  evalCp: number | null | undefined,
  mateScore: number | null | undefined,
): number | null {
  if (mateScore != null && mateScore !== 0) {
    return mateScore > 0 ? MATE_GRAPH_PAWNS : -MATE_GRAPH_PAWNS;
  }
  if (evalCp != null) return evalCp / 100;
  return null;
}

export function evalGraphPointsFromPositions(
  positions: Pick<GamePositionAnalysis, "ply_number" | "eval_cp" | "mate_score" | "tag_type">[],
): EvalGraphPoint[] {
  return positions
    .map((p) => {
      const pawns = evalToGraphPawns(p.eval_cp, p.mate_score);
      if (pawns == null) return null;
      return { ply: p.ply_number, pawns, tag: p.tag_type };
    })
    .filter((p): p is EvalGraphPoint => p != null)
    .sort((a, b) => a.ply - b.ply);
}

export function evalGraphYDomain(points: EvalGraphPoint[]): number {
  if (points.length === 0) return 3;
  const peak = Math.max(...points.map((p) => Math.abs(p.pawns)));
  return Math.max(3, Math.min(MATE_GRAPH_PAWNS, Math.ceil(peak * 2) / 2));
}
