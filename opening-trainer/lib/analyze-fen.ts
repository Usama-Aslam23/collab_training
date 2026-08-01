export type FenAnalysis = {
  eval_cp: number | null;
  mate_score: number | null;
  best_move_uci: string | null;
  best_move_san: string | null;
  depth: number;
};

function analysisBase(): string {
  const env = process.env.NEXT_PUBLIC_ANALYSIS_API_URL?.trim();
  if (env) return env.replace(/\/$/, "");
  return "/analysis-api";
}

export async function analyzeFen(
  fen: string,
  opts?: { depth?: number; signal?: AbortSignal },
): Promise<FenAnalysis> {
  const res = await fetch(`${analysisBase()}/api/analysis/fen`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ fen, depth: opts?.depth }),
    signal: opts?.signal,
    cache: "no-store",
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(text || `Analysis failed (${res.status})`);
  }
  return res.json() as Promise<FenAnalysis>;
}
