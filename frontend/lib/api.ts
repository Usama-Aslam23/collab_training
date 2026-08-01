/**
 * Backend base URL and endpoint paths.
 * Change these if your API uses different paths.
 */
/** Set `NEXT_PUBLIC_API_BASE_URL` in `.env.local` to match your FastAPI host (e.g. http://127.0.0.1:8000 or :8001). */
export const BASE_URL =
  typeof process !== "undefined" && process.env.NEXT_PUBLIC_API_BASE_URL
    ? process.env.NEXT_PUBLIC_API_BASE_URL.replace(/\/$/, "")
    : "http://127.0.0.1:8000";

export const ENDPOINTS = {
  /** POST: import PGN */
  importPgn: "/api/games/import",
  /** GET: list games */
  listGames: "/api/games",
  /** GET: single game by id */
  gameDetail: (id: number | string) => `/api/games/${id}`,
  /** POST: run engine analysis on a game */
  analyzeGame: (id: number | string) => `/api/games/${id}/analyze`,
  /** POST: compute and persist move quality tags (blunder/mistake/inaccuracy) */
  tagMistakes: (id: number | string) => `/api/games/${id}/tag-mistakes`,
  /** GET: opening stats for URL-encoded FEN or comma-separated UCI from start (ad-hoc; prefer game payload). */
  opening: "/api/opening",
  structureAnalyze: "/api/structure/analyze",
  /** GET: lookup Lichess / Chess.com profile */
  externalProfile: "/api/external/profile",
  connectedAccounts: (userId: number | string) => `/api/users/${userId}/connected-accounts`,
  syncConnectedAccount: (userId: number | string, accountId: number | string) =>
    `/api/users/${userId}/connected-accounts/${accountId}/sync`,
} as const;

import type {
  PGNImportRequest,
  PGNImportResponse,
  GameSummary,
  GameDetail,
  GameDetailResponse,
  GamePositionAnalysis,
  VerifiedTacticalMotif,
  OpeningInfo,
  OpeningMoveInfo,
  ExternalProfile,
  ConnectedAccount,
  SyncGamesResponse,
} from "./types";

/** Map backend position keys to our type (adjust if your API uses different names) */
const POSITION_KEYS = {
  ply_number: "ply_number",
  move_san: "move_san",
  move_uci: "move_uci",
  side_to_move: "side_to_move",
  position_id: "position_id",
  fen: "fen",
  eval_cp: "eval_cp",
  mate_score: "mate_score",
  best_move_uci: "best_move_uci",
  best_move_san: "best_move_san",
  tag_type: "tag_type",
  cp_loss: "cp_loss",
  themes: "themes",
  opening_data: "opening_data",
} as const;

async function handleResponse<T>(res: Response): Promise<T> {
  const text = await res.text();
  if (!res.ok) {
    throw new Error(`API error ${res.status}: ${text || res.statusText}`);
  }
  if (!text) return {} as T;
  try {
    return JSON.parse(text) as T;
  } catch {
    return { raw: text } as T;
  }
}

/** POST import PGN. Body: { user_id, source, pgn } */
export async function importPGN(payload: PGNImportRequest): Promise<PGNImportResponse> {
  const res = await fetch(`${BASE_URL}${ENDPOINTS.importPgn}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handleResponse<PGNImportResponse>(res);
}

export async function lookupExternalProfile(
  provider: "lichess" | "chesscom",
  username: string,
): Promise<ExternalProfile> {
  const params = new URLSearchParams({ provider, username });
  const res = await fetch(`${BASE_URL}${ENDPOINTS.externalProfile}?${params}`);
  return handleResponse<ExternalProfile>(res);
}

export async function listConnectedAccounts(userId: number): Promise<ConnectedAccount[]> {
  const res = await fetch(`${BASE_URL}${ENDPOINTS.connectedAccounts(userId)}`);
  const data = await handleResponse<{ accounts: ConnectedAccount[] }>(res);
  return data.accounts ?? [];
}

export async function linkConnectedAccount(
  userId: number,
  provider: "lichess" | "chesscom",
  username: string,
): Promise<ConnectedAccount> {
  const res = await fetch(`${BASE_URL}${ENDPOINTS.connectedAccounts(userId)}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ provider, username }),
  });
  return handleResponse<ConnectedAccount>(res);
}

export async function unlinkConnectedAccount(userId: number, accountId: number): Promise<void> {
  const res = await fetch(
    `${BASE_URL}${ENDPOINTS.connectedAccounts(userId)}/${accountId}`,
    { method: "DELETE" },
  );
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`API error ${res.status}: ${text || res.statusText}`);
  }
}

export async function syncConnectedAccountGames(
  userId: number,
  accountId: number,
  maxGames = 20,
): Promise<SyncGamesResponse> {
  const res = await fetch(`${BASE_URL}${ENDPOINTS.syncConnectedAccount(userId, accountId)}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ max_games: maxGames }),
  });
  return handleResponse<SyncGamesResponse>(res);
}

/** GET list of games */
export async function getGames(): Promise<GameSummary[]> {
  const res = await fetch(`${BASE_URL}${ENDPOINTS.listGames}`);
  const data = await handleResponse<GameSummary[] | { games?: GameSummary[] }>(res);
  if (Array.isArray(data)) return data;
  if (data && typeof data === "object" && "games" in data && Array.isArray(data.games)) {
    return data.games;
  }
  return [];
}

/** Normalize a raw position from `GET /api/games/{id}` to GamePositionAnalysis (field parity with backend). */
function normalizeGamePosition(raw: Record<string, unknown>): GamePositionAnalysis {
  return {
    ply_number: Number(raw[POSITION_KEYS.ply_number] ?? raw["ply_number"] ?? 0),
    move_san: (raw[POSITION_KEYS.move_san] ?? raw["move_san"]) as string | null | undefined,
    move_uci: (raw[POSITION_KEYS.move_uci] ?? raw["move_uci"]) as string | null | undefined,
    side_to_move: String(raw[POSITION_KEYS.side_to_move] ?? raw["side_to_move"] ?? "white"),
    position_id: Number(raw[POSITION_KEYS.position_id] ?? raw["position_id"] ?? 0),
    fen: String(raw[POSITION_KEYS.fen] ?? raw["fen"] ?? ""),
    eval_cp: (raw[POSITION_KEYS.eval_cp] ?? raw["eval_cp"]) as number | null | undefined,
    mate_score: (raw[POSITION_KEYS.mate_score] ?? raw["mate_score"]) as number | null | undefined,
    best_move_uci: (raw[POSITION_KEYS.best_move_uci] ?? raw["best_move_uci"]) as string | null | undefined,
    best_move_san: (raw[POSITION_KEYS.best_move_san] ?? raw["best_move_san"]) as string | null | undefined,
    tag_type: normalizeTagType(raw[POSITION_KEYS.tag_type] ?? raw["tag_type"]),
    cp_loss: normalizeCpLoss(raw[POSITION_KEYS.cp_loss] ?? raw["cp_loss"]),
    themes: normalizeThemes(raw[POSITION_KEYS.themes] ?? raw["themes"]),
    opening_data: normalizeOpeningDataField(raw),
  };
}

function clamp01(n: number): number {
  if (!Number.isFinite(n)) return 0;
  return Math.max(0, Math.min(1, n));
}

/** Parse `opening_data` from game detail, or a raw `/api/opening` JSON body. */
export function parseOpeningInfoPayload(v: unknown): OpeningInfo {
  if (v === null || v === undefined || typeof v !== "object") {
    return { opening: { name: "", eco: "" }, moves: [], isBook: false };
  }
  const o = v as Record<string, unknown>;
  const openingRaw = o.opening;
  let name = "";
  let eco = "";
  if (openingRaw && typeof openingRaw === "object") {
    const op = openingRaw as Record<string, unknown>;
    name = String(op.name ?? "");
    eco = String(op.eco ?? "");
  }
  const moves: OpeningMoveInfo[] = [];
  const movesRaw = o.moves;
  if (Array.isArray(movesRaw)) {
    for (const m of movesRaw) {
      if (!m || typeof m !== "object") continue;
      const mr = m as Record<string, unknown>;
      const uci = String(mr.uci ?? "");
      const san = String(mr.san ?? "");
      if (!uci && !san) continue;
      moves.push({
        uci,
        san,
        popularity: clamp01(Number(mr.popularity)),
        winrate: clamp01(Number(mr.winrate)),
      });
    }
  }
  const isBook = Boolean(o.isBook ?? o.is_book);
  return { opening: { name, eco }, moves, isBook };
}

function normalizeOpeningDataField(raw: Record<string, unknown>): OpeningInfo | null | undefined {
  const hasSnake = Object.prototype.hasOwnProperty.call(raw, "opening_data");
  const hasCamel = Object.prototype.hasOwnProperty.call(raw, "openingData");
  if (!hasSnake && !hasCamel) return undefined;
  const v = raw.opening_data ?? raw.openingData;
  if (v === null) return null;
  return parseOpeningInfoPayload(v);
}

function normalizeTagType(
  v: unknown
): "inaccuracy" | "mistake" | "blunder" | null | undefined {
  if (v == null) return v === null ? null : undefined;
  const s = String(v).toLowerCase().trim();
  if (s === "blunder" || s === "mistake" || s === "inaccuracy") return s;
  return null;
}

function normalizeCpLoss(v: unknown): number | null | undefined {
  if (v == null) return v === null ? null : undefined;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

function normalizeThemes(v: unknown): VerifiedTacticalMotif[] {
  if (!Array.isArray(v)) return [];
  return v
    .map((t) => (typeof t === "object" && t !== null ? (t as Record<string, unknown>) : null))
    .filter((t): t is Record<string, unknown> => Boolean(t))
    .map((t) => normalizeOneTheme(t))
    .filter((t) => t.motif.length > 0 && Number.isFinite(t.confidence));
}

/** One theme object: prefer current `VerifiedTacticalMotif` shape; map legacy `{ label, probability, threshold }` if present. */
function normalizeOneTheme(t: Record<string, unknown>): VerifiedTacticalMotif {
  const hasMotifField = Object.prototype.hasOwnProperty.call(t, "motif");
  if (hasMotifField) {
    return {
      motif: String(t.motif ?? ""),
      associated_move_uci: String(t.associated_move_uci ?? ""),
      pv_line_uci: String(t.pv_line_uci ?? ""),
      confidence: normalizeConfidence(t.confidence),
      eval_impact_cp: normalizeNullableNumber(t.eval_impact_cp),
      eval_impact_mate_plies: normalizeNullableNumber(t.eval_impact_mate_plies),
      engine_confirmed: Boolean(t.engine_confirmed),
      model_agreed: Boolean(t.model_agreed),
      model_probability: normalizeNullableNumber(t.model_probability),
      tier: normalizeTier(t.tier),
    };
  }
  // Legacy (pre–VerifiedTacticalMotif): keep UI from crashing during rollout
  const label = String(t.label ?? "");
  const prob = normalizeConfidence(t.probability);
  return {
    motif: label,
    associated_move_uci: "",
    pv_line_uci: "",
    confidence: prob,
    eval_impact_cp: null,
    eval_impact_mate_plies: null,
    engine_confirmed: false,
    model_agreed: false,
    model_probability: null,
    tier: 0,
  };
}

function normalizeNullableNumber(v: unknown): number | null {
  if (v === null || v === undefined) return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

function normalizeConfidence(v: unknown): number {
  if (v === null || v === undefined) return 0;
  const n = Number(v);
  if (!Number.isFinite(n)) return 0;
  // backend: 0..1; clamp defensively
  return Math.max(0, Math.min(1, n));
}

function normalizeTier(v: unknown): number {
  const n = Number(v);
  return Number.isFinite(n) ? n : 0;
}

/** GET single game by id. Positions array is normalized to GamePositionAnalysis[]. No cache so positions/analysis are always fresh. */
export async function getGame(id: number | string): Promise<GameDetailResponse> {
  const res = await fetch(`${BASE_URL}${ENDPOINTS.gameDetail(id)}`, {
    cache: "no-store",
  });
  const data = await handleResponse<GameDetailResponse & { positions?: unknown[] }>(res);
  let positions: GamePositionAnalysis[] | undefined;
  if (data.positions && Array.isArray(data.positions)) {
    positions = data.positions.map((p) =>
      normalizeGamePosition(typeof p === "object" && p !== null ? (p as unknown as Record<string, unknown>) : {})
    );
  } else {
    positions = undefined;
  }
  return { ...data, positions };
}

/** POST run engine analysis on a game. Backend must have STOCKFISH_PATH set. */
export async function analyzeGame(gameId: number | string): Promise<{
  game_id: number;
  total_positions_seen: number;
  analyses_created: number;
  analyses_skipped: number;
  depth: number;
  message?: string;
}> {
  const res = await fetch(`${BASE_URL}${ENDPOINTS.analyzeGame(gameId)}`, {
    method: "POST",
  });
  return handleResponse(res);
}

/**
 * GET opening stats for a position (FEN or comma-separated UCI from start).
 * Prefer `positions[].opening_data` from `getGame` when viewing a saved game to avoid extra requests.
 */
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

/** GET pawn-structure classification + teaching excerpts for a FEN. */
export async function getPawnStructureByPosition(
  position: string,
  query?: string | null,
): Promise<PawnStructureAnalyze | null> {
  const params = new URLSearchParams({ position });
  if (query?.trim()) params.set("query", query.trim());
  try {
    const res = await fetch(`${BASE_URL}${ENDPOINTS.structureAnalyze}?${params}`, {
      cache: "no-store",
    });
    if (!res.ok) return null;
    return (await handleResponse<PawnStructureAnalyze>(res)) ?? null;
  } catch {
    return null;
  }
}

export async function getOpeningByPosition(position: string): Promise<OpeningInfo> {
  const encoded = encodeURIComponent(position);
  const res = await fetch(`${BASE_URL}${ENDPOINTS.opening}?position=${encoded}`, {
    cache: "no-store",
  });
  const data = await handleResponse<unknown>(res);
  return parseOpeningInfoPayload(data);
}

/** POST compute move quality tags (blunder/mistake/inaccuracy). Run after analysis. */
export async function tagMistakes(gameId: number | string): Promise<{
  game_id: number;
  positions_evaluated: number;
  tags_created: number;
  tags_skipped: number;
  message?: string;
}> {
  const res = await fetch(`${BASE_URL}${ENDPOINTS.tagMistakes(gameId)}`, {
    method: "POST",
  });
  return handleResponse(res);
}
