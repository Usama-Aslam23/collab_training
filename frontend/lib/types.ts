export interface ExternalProfile {
  provider: string;
  username: string;
  provider_user_id: string | null;
  title: string | null;
  rating: number | null;
  profile_url: string;
}

export interface ConnectedAccount {
  id: number;
  user_id: number;
  provider: string;
  provider_username: string;
  provider_user_id: string | null;
  is_active: boolean;
  last_synced_at: string | null;
  created_at: string;
}

export interface SyncGamesResponse {
  account_id: number;
  fetched: number;
  imported: number;
  skipped: number;
  failed: number;
}

/** PGN import request body sent to backend */
export interface PGNImportRequest {
  user_id: number;
  source: string;
  pgn: string;
}

/** PGN import response from backend (adjust fields to match your API) */
export interface PGNImportResponse {
  id?: number;
  message?: string;
  game_id?: number;
  [key: string]: unknown;
}

/** Game list item (summary) */
export interface GameSummary {
  id: number;
  white_player?: string;
  black_player?: string;
  result?: string;
  source?: string;
  played_at?: string | null;
  [key: string]: unknown;
}

/** Move quality tag from backend */
export type MoveTagType = "inaccuracy" | "mistake" | "blunder" | null;

/** Lichess explorer–style opening name (ECO + human name) */
export interface OpeningNameInfo {
  name: string;
  eco: string;
}

/** One continuation from the current position in opening stats */
export interface OpeningMoveInfo {
  uci: string;
  san: string;
  /** 0–1, share of games from this position */
  popularity: number;
  /** 0–1, expected score for side to move after this move */
  winrate: number;
}

/** Opening book row on a position (`GET /api/games/{id}` or `GET /api/opening`) */
export interface OpeningInfo {
  opening: OpeningNameInfo;
  moves: OpeningMoveInfo[];
  /** JSON from API uses camelCase `isBook` */
  isBook: boolean;
}

/**
 * ChessGrammar-derived tactical motif (stable contract from `GET /api/games/{id}`).
 * Describes the position before the played move; the array is attached to that move’s row.
 */
export interface VerifiedTacticalMotif {
  /** ChessGrammar pattern name */
  motif: string;
  /** Trigger move (UCI) */
  associated_move_uci: string;
  /** Principal variation when available; may mirror the trigger */
  pv_line_uci: string;
  /** Backend-combined score, 0–1 */
  confidence: number;
  eval_impact_cp: number | null;
  eval_impact_mate_plies: number | null;
  engine_confirmed: boolean;
  model_agreed: boolean;
  model_probability: number | null;
  /** Confirmation level (e.g. 1 vs 2) */
  tier: number;
}

/** Single position in analysis (backend payload shape) */
export interface GamePositionAnalysis {
  ply_number: number;
  move_san?: string | null;
  move_uci?: string | null;
  side_to_move: string;
  position_id: number;
  fen: string;
  eval_cp?: number | null;
  mate_score?: number | null;
  best_move_uci?: string | null;
  best_move_san?: string | null;
  /** Move quality tag */
  tag_type?: MoveTagType;
  /** Centipawn loss for this move */
  cp_loss?: number | null;
  /** Engine-verified tactical themes for this position */
  themes?: VerifiedTacticalMotif[];
  /** Lichess-based opening stats when game detail enrichment ran (early plies only); omit/null otherwise */
  opening_data?: OpeningInfo | null;
}

/** Full game detail API response */
export interface GameDetailResponse {
  id: number;
  white_player?: string;
  black_player?: string;
  result?: string;
  source?: string;
  time_control?: string | null;
  opening_name?: string | null;
  played_at?: string | null;
  raw_pgn?: string;
  positions?: GamePositionAnalysis[];
  [key: string]: unknown;
}

/** Full game detail (alias for backward compatibility) */
export type GameDetail = GameDetailResponse;
