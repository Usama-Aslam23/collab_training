/** Platform analysis API (Lichess book, pawn structures). Proxied via `/analysis-api` → :8000. */

const analysisBase = () => {
  const env = process.env.NEXT_PUBLIC_ANALYSIS_API_BASE?.trim();
  if (env) return env.replace(/\/$/, "");
  return "/analysis-api";
};

export type LichessOpeningMove = {
  uci: string;
  san: string;
  popularity: number;
  winrate: number;
};

export type LichessOpeningInfo = {
  opening: { name: string; eco: string };
  moves: LichessOpeningMove[];
  isBook: boolean;
};

export type PawnStructureHit = {
  id: string | null;
  name: string | null;
  family_label?: string | null;
  confidence?: number | null;
  theory_excerpt?: string | null;
};

export type PawnStructureAnalyze = {
  fen: string;
  primary_structure: { id: string; name: string | null } | null;
  structures: PawnStructureHit[];
  structure_count: number;
  structure_context_for_agent?: string | null;
};

export async function fetchPawnStructure(
  fen: string,
  query?: string | null,
): Promise<PawnStructureAnalyze | null> {
  try {
    const params = new URLSearchParams({ position: fen });
    if (query?.trim()) params.set("query", query.trim());
    const res = await fetch(`${analysisBase()}/api/analysis/structure/analyze?${params}`, {
      cache: "no-store",
    });
    if (!res.ok) return null;
    return (await res.json()) as PawnStructureAnalyze;
  } catch {
    return null;
  }
}

export async function fetchLichessOpening(fen: string): Promise<LichessOpeningInfo | null> {
  try {
    const res = await fetch(
      `${analysisBase()}/api/analysis/opening?position=${encodeURIComponent(fen)}`,
      { cache: "no-store" },
    );
    if (!res.ok) return null;
    const data = (await res.json()) as LichessOpeningInfo & { is_book?: boolean };
    return {
      ...data,
      isBook: data.isBook ?? data.is_book ?? false,
    };
  } catch {
    return null;
  }
}
