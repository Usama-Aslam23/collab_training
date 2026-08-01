/** Types matching chessapp `GET /api/games/{id}` analysis payloads. */

export type MoveTagType = "blunder" | "mistake" | "inaccuracy" | "good" | "best" | "book";

export type VerifiedTacticalMotif = {
  motif: string;
  associated_move_uci: string;
  pv_line_uci: string;
  confidence: number;
  eval_impact_cp: number | null;
  eval_impact_mate_plies: number | null;
  engine_confirmed: boolean;
  model_agreed: boolean;
  model_probability: number | null;
  tier: number;
  source?: string;
};

export type LichessOpeningMove = {
  uci: string;
  san: string;
  popularity: number;
  winrate: number;
};

export type OpeningInfo = {
  opening: { name: string; eco: string };
  moves: LichessOpeningMove[];
  isBook: boolean;
};

export type GamePhase = "opening" | "middlegame" | "endgame";

export type GamePositionAnalysis = {
  ply_number: number;
  move_number?: number | null;
  move_san?: string | null;
  move_uci?: string | null;
  side_to_move: string;
  position_id: number;
  fen: string;
  eval_cp?: number | null;
  mate_score?: number | null;
  best_move_uci?: string | null;
  best_move_san?: string | null;
  tag_type?: MoveTagType | null;
  cp_loss?: number | null;
  phase?: GamePhase | null;
  themes?: VerifiedTacticalMotif[];
  opening_data?: OpeningInfo | null;
};

export type GameInsights = {
  opening: {
    name: string;
    eco: string;
    book_exit_move: number | null;
    book_exit_san: string | null;
    book_exit_class: string | null;
    variation_line_san: string[];
    classification_source?: string | null;
  };
  phases: {
    opening_end_move: number;
    middlegame_start_move?: number | null;
    endgame_start_move: number | null;
    opening_end_eval_cp?: number | null;
    segments: { phase: GamePhase; from_move: number; to_move: number }[];
  };
  mistakes: { blunders: number; mistakes: number; inaccuracies: number };
  accuracy: { white: number | null; black: number | null; overall: number | null };
  tactical_motifs?: {
    top_motifs: { motif: string; count: number }[];
    themed_move_count: number;
    highlights: { move: number; san: string | null; tag_type: string | null; motifs: string[] }[];
  };
};

export type GameDetailResponse = {
  id: number;
  white_player?: string;
  black_player?: string;
  result?: string;
  source?: string;
  time_control?: string | null;
  opening_name?: string | null;
  played_at?: string | null;
  raw_pgn?: string;
  insights_status?: string;
  insights?: GameInsights | null;
  positions?: GamePositionAnalysis[];
};

export type GameStockfishAnalysisResponse = {
  status: "pending" | "running" | "ready" | "error";
  analysis_run_id?: number | null;
  detail: GameDetailResponse | null;
  message?: string | null;
};

export type AnalysisRunDetailResponse = {
  id: number;
  imported_game_id: number;
  status: string;
  error: string | null;
  detail: GameDetailResponse | null;
};
