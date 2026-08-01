import type { StudyQueueItem } from "./api";

export type InsightsStatRow = {
  games: number;
  record?: { win: number; draw: number; loss: number };
  score_pct?: number | null;
  win_pct?: number | null;
  avg_accuracy?: number | null;
  decided_games?: number;
};

export type InsightsVariationRow = InsightsStatRow & {
  variation: string;
  depth?: number;
  variation_label?: string | null;
  display_label?: string | null;
  is_main_line?: boolean;
  is_other_line?: boolean;
  is_other_variation?: boolean;
};

export type InsightsOpeningTreeRow = InsightsStatRow & {
  opening: string;
  variations?: InsightsVariationRow[];
};

export type InsightsStructureRow = InsightsStatRow & {
  structure_id: string;
  name: string;
};

export type InsightsMotifRow = {
  motif: string;
  count: number;
};

export type InsightsMotifsByStructure = {
  structure_id: string;
  name: string;
  motifs: InsightsMotifRow[];
};

export type InsightsColorSlice = {
  games_matched: number;
  skipped_no_snapshot?: number;
  overall?: InsightsStatRow;
  opening_tree?: InsightsOpeningTreeRow[];
  by_variation?: InsightsVariationRow[];
  by_structure?: InsightsStructureRow[];
  missed_motifs?: InsightsMotifRow[];
  motifs_by_structure?: InsightsMotifsByStructure[];
};

export type InsightsPlayerReport = {
  scope_label?: string;
  games_with_snapshot?: number;
  pending_snapshot?: number;
  study_queue?: StudyQueueItem[];
};

export type PlayerDataQueryResponse = {
  query_version?: number;
  spec_applied?: {
    scope_label?: string;
    limit?: number;
    filters?: Record<string, string | null>;
  };
  games_scanned?: number;
  slices?: {
    all?: InsightsColorSlice;
    white?: InsightsColorSlice;
    black?: InsightsColorSlice;
  };
  repertoire_by_color?: {
    white?: Record<string, unknown>;
    black?: Record<string, unknown>;
  };
  player_report?: InsightsPlayerReport;
  coach_brief?: Record<string, unknown>;
};
