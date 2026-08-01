/** URL-synced filters for the Insights page. */

export type InsightsFilters = {
  limit: number;
  timeClass: string;
  source: string;
  since: string;
  until: string;
  opening: string;
  structureId: string;
};

export const DEFAULT_INSIGHTS_FILTERS: InsightsFilters = {
  limit: 100,
  timeClass: "",
  source: "",
  since: "",
  until: "",
  opening: "",
  structureId: "",
};

const LIMIT_OPTIONS = [50, 100, 200, 500] as const;

export function isValidLimit(n: number): boolean {
  return LIMIT_OPTIONS.includes(n as (typeof LIMIT_OPTIONS)[number]);
}

export function parseInsightsSearchParams(params: URLSearchParams): InsightsFilters {
  const rawLimit = parseInt(params.get("limit") ?? "100", 10);
  return {
    limit: isValidLimit(rawLimit) ? rawLimit : 100,
    timeClass: params.get("time_class") ?? "",
    source: params.get("source") ?? "",
    since: params.get("since") ?? "",
    until: params.get("until") ?? "",
    opening: params.get("opening") ?? "",
    structureId: params.get("structure") ?? "",
  };
}

export function insightsFiltersToSearchParams(filters: InsightsFilters): URLSearchParams {
  const p = new URLSearchParams();
  p.set("limit", String(filters.limit));
  if (filters.timeClass) p.set("time_class", filters.timeClass);
  if (filters.source) p.set("source", filters.source);
  if (filters.since) p.set("since", filters.since);
  if (filters.until) p.set("until", filters.until);
  if (filters.opening) p.set("opening", filters.opening);
  if (filters.structureId) p.set("structure", filters.structureId);
  return p;
}

export function scopeLabel(filters: InsightsFilters): string {
  const parts: string[] = [];
  if (filters.timeClass) {
    parts.push(filters.timeClass.charAt(0).toUpperCase() + filters.timeClass.slice(1));
  }
  if (filters.opening) parts.push(`opening ~${filters.opening}`);
  parts.push(`last ${filters.limit} analyzed games`);
  return parts.join(" · ");
}

export function filtersToQuerySpec(filters: InsightsFilters) {
  const queryFilters: Record<string, string> = {};
  if (filters.timeClass) queryFilters.time_class = filters.timeClass;
  if (filters.source) queryFilters.source = filters.source;
  if (filters.since) queryFilters.since = filters.since;
  if (filters.until) queryFilters.until = filters.until;
  if (filters.opening) queryFilters.opening = filters.opening;
  if (filters.structureId) queryFilters.structure_id = filters.structureId;

  return {
    filters: queryFilters,
    limit: filters.limit,
    min_games: 3,
    split_by_color: true,
    group_by: ["opening", "variation", "structure", "opening_tree"],
    include: ["performance", "study_queue", "player_report"],
    row_limit: 30,
    scope_label: scopeLabel(filters),
  };
}

export { LIMIT_OPTIONS };
