/** White POV centipawns → white share of eval bar (0–100), Lichess-style logistic. */
export function cpToBarPercent(cp: number): number {
  const exponent = cp / 400;
  return 100 / (1 + Math.exp(-exponent));
}

export function mateToBarPercent(matePlies: number): number {
  if (matePlies > 0) return 98;
  if (matePlies < 0) return 2;
  return 50;
}

export function formatEvalCp(evalCp: number): string {
  const pawns = evalCp / 100;
  const sign = pawns > 0 ? "+" : "";
  return `${sign}${pawns.toFixed(1)}`;
}

export function formatMate(matePlies: number): string {
  return matePlies > 0 ? `M${matePlies}` : `M${matePlies}`;
}

export type EvalAtPly = {
  evalCp: number | null;
  mateScore: number | null;
  ply: number;
  missing: boolean;
};

export function evalAtPly(
  positions: { ply_number: number; eval_cp?: number | null; mate_score?: number | null }[],
  selectedPly: number,
): EvalAtPly {
  const row = positions.find((p) => p.ply_number === selectedPly);
  if (!row) {
    return { evalCp: null, mateScore: null, ply: selectedPly, missing: true };
  }
  const hasEval = row.eval_cp != null || row.mate_score != null;
  return {
    evalCp: row.eval_cp ?? null,
    mateScore: row.mate_score ?? null,
    ply: selectedPly,
    missing: !hasEval,
  };
}

export function analysisCoverage(
  positions: { eval_cp?: number | null; mate_score?: number | null }[],
): { total: number; withEval: number; complete: boolean } {
  const total = positions.length;
  const withEval = positions.filter((p) => p.eval_cp != null || p.mate_score != null).length;
  return { total, withEval, complete: total > 0 && withEval === total };
}
