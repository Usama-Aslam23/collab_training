import type { AnalysisRunDetailResponse, GameStockfishAnalysisResponse } from "./analysis-types";
import { getAdminKey } from "./admin-auth";

const base = () => {
  const env = process.env.NEXT_PUBLIC_API_BASE?.trim();
  if (env) return env.replace(/\/$/, "");
  return "/opening-api";
};

/** Turn FastAPI ``detail`` (string, object, or validation array) into display text. */
export function formatApiErrorDetail(detail: unknown, fallback: string): string {
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const parts = detail.map((item) => {
      if (typeof item === "string") return item;
      if (item && typeof item === "object") {
        const row = item as { msg?: string; loc?: unknown[] };
        const msg = typeof row.msg === "string" ? row.msg : JSON.stringify(item);
        const loc = Array.isArray(row.loc) ? row.loc.filter((x) => x !== "body").join(".") : "";
        return loc ? `${loc}: ${msg}` : msg;
      }
      return String(item);
    });
    return parts.filter(Boolean).join("; ") || fallback;
  }
  if (detail && typeof detail === "object") {
    const msg = (detail as { message?: string }).message;
    if (typeof msg === "string" && msg.trim()) return msg;
    try {
      return JSON.stringify(detail);
    } catch {
      return fallback;
    }
  }
  return fallback;
}

export function errorMessage(e: unknown, fallback: string): string {
  if (e instanceof Error) return e.message || fallback;
  if (typeof e === "string") return e;
  return fallback;
}

async function request<T>(
  path: string,
  init?: RequestInit & { admin?: boolean },
): Promise<T> {
  const headers = new Headers(init?.headers);
  if (init?.admin) {
    const key = getAdminKey();
    if (!key) throw new Error("Admin API key not set");
    headers.set("X-Admin-Key", key);
  }
  if (init?.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(`${base()}${path}`, { ...init, headers, cache: "no-store" });
  if (!res.ok) {
    let detail = `Request failed: ${res.status}`;
    try {
      const j = (await res.json()) as { detail?: unknown };
      if (j.detail != null) {
        detail = formatApiErrorDetail(j.detail, detail);
      }
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export type LineStep = {
  moves: string[];
  comment: string;
  arrows: { from: string; to: string; color: string }[];
  /** FEN before this step's move(s). */
  fen?: string | null;
};

export type CourseSummary = {
  id: string;
  title: string;
  description: string;
  side: string;
  tags: string[];
  difficulty: string;
  line_count: number;
  total_moves: number;
};

export type LineSummary = {
  id: string;
  name: string;
  move_count: number;
  sort_order: number;
  chapter: string;
  default_learn_depth: number | null;
};

export type CourseDetail = {
  id: string;
  title: string;
  description: string;
  side: string;
  tags: string[];
  difficulty: string;
  lines: LineSummary[];
};

export type LineDetail = {
  id: string;
  course_id: string;
  name: string;
  moves_san: string[];
  steps: LineStep[];
  starting_fen: string | null;
  notes: string;
  chapter: string;
  default_learn_depth: number | null;
  course_title: string;
  course_side: string;
};

export type StudyMode = "learn" | "review" | "read" | "practice";

export type OpeningState = {
  valid: boolean;
  fen: string | null;
  finished: boolean;
  user_to_move: boolean;
  opponent_move_san: string | null;
  expected_move_san: string | null;
  acceptable_moves: string[] | null;
  move_index: number;
  step_index: number;
  comment: string | null;
  arrows: { from: string; to: string; color: string }[];
  branch_options?: string[] | null;
  error: string | null;
};

export type ProgressRecord = {
  line_id: string;
  line_name: string;
  course_id: string;
  course_title: string;
  mastery: number;
  times_completed: number;
  times_failed: number;
  current_streak: number;
  next_review_at: string | null;
  last_studied_at: string | null;
};

export type ReviewItem = {
  line_id: string;
  line_name: string;
  course_id: string;
  course_title: string;
  mastery: number;
  next_review_at: string | null;
  weak_step_index: number | null;
};

export type StatsResponse = {
  client_id: string;
  courses_started: number;
  lines_studied: number;
  total_completions: number;
  average_mastery: number;
  due_for_review: number;
  weak_moves_due: number;
};

export type DashboardStats = {
  daily_goal_plies: number;
  today_plies: number;
  goal_met: boolean;
  goal_progress_pct: number;
  current_streak_days: number;
  week: { date: string; plies: number; lines_completed: number }[];
};

export type StudyQueueItem = {
  id: string;
  kind: string;
  priority: number;
  title: string;
  subtitle: string;
  href: string;
  action_label: string;
};

export type IntelligenceReport = {
  generated_at: string;
  games_analyzed: number;
  games_with_snapshot: number;
  pending_snapshot: number;
  mistake_totals: { blunder: number; mistake: number; inaccuracy: number };
  top_motifs: { motif: string; count: number }[];
  top_openings: { name: string; count: number }[];
  early_book_exit_games: number;
  insights: string[];
  study_queue: StudyQueueItem[];
};

export type ProfileResponse = {
  id: string;
  display_name: string;
  token: string;
  primary_client_id: string;
};

export type OpeningGap = {
  ply: number;
  move_number: number;
  played_san: string;
  book_moves: string[];
  reason: string;
  course_id: string | null;
  line_id: string | null;
  line_name: string | null;
  course_title: string | null;
};

export type ExternalProfile = {
  provider: string;
  username: string;
  provider_user_id: string | null;
  title: string | null;
  rating: number | null;
  profile_url: string;
};

export type PlatformAccount = {
  id: number;
  client_id: string;
  provider: string;
  provider_username: string;
  provider_user_id: string | null;
  profile_url: string | null;
  is_active: boolean;
  last_synced_at: string | null;
  created_at: string;
};

export type SyncGamesOptions = {
  max_games?: number;
  time_classes?: string[];
  since_date?: string | null;
  until_date?: string | null;
  incremental?: boolean;
  analyze_after_sync?: boolean;
};

export type SyncGamesResult = {
  account_id: number;
  fetched: number;
  imported: number;
  cached: number;
  failed: number;
};

export type ImportedGameSummary = {
  id: number;
  source: string;
  source_game_id: string;
  white_player: string;
  black_player: string;
  result: string;
  opening_name: string | null;
  time_class: string | null;
  time_control: string | null;
  played_at: string | null;
  analysis_run_id: number | null;
  analysis_complete: boolean;
  cached_at: string | null;
  created_at: string;
};

export type ImportedGameFilters = {
  limit?: number;
  source?: string;
  time_class?: string[];
  since_date?: string;
  until_date?: string;
};

export type ImportedGameDetail = ImportedGameSummary & {
  raw_pgn: string;
  provider_username: string | null;
};

export type OpeningGapAnalysis = {
  moves_played: number;
  final_fen: string | null;
  first_gap_ply: number | null;
  gaps: OpeningGap[];
  matched_line: {
    course_id: string;
    course_title: string;
    line_id: string;
    line_name: string;
    plies_matched: number;
  } | null;
  in_book_throughout: boolean;
};

export function fetchCourses(q?: string, tag?: string) {
  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (tag) params.set("tag", tag);
  const qs = params.toString();
  return request<CourseSummary[]>(`/api/courses${qs ? `?${qs}` : ""}`);
}

export function fetchCourseDetail(courseId: string) {
  return request<CourseDetail>(`/api/courses/${encodeURIComponent(courseId)}`);
}

export function fetchLineDetail(lineId: string) {
  return request<LineDetail>(`/api/lines/${encodeURIComponent(lineId)}`);
}

export function postOpeningState(
  lineId: string,
  playedSan: string[],
  opts?: { mode?: StudyMode; start_at_index?: number; max_plies?: number },
) {
  return request<OpeningState>("/api/opening/state", {
    method: "POST",
    body: JSON.stringify({
      line_id: lineId,
      played_san: playedSan,
      mode: opts?.mode === "practice" ? "learn" : (opts?.mode ?? "learn"),
      start_at_index: opts?.start_at_index ?? null,
      max_plies: opts?.max_plies ?? null,
    }),
  });
}

export function coursePgnExportUrl(courseId: string) {
  return `${base()}/api/courses/${encodeURIComponent(courseId)}/export.pgn`;
}

export function fetchProgress(clientId: string) {
  return request<ProgressRecord[]>(`/api/progress?client_id=${encodeURIComponent(clientId)}`);
}

export function updateProgress(
  clientId: string,
  lineId: string,
  payload: {
    completed?: boolean;
    failed?: boolean;
    step_index?: number;
    step_correct?: boolean;
  },
) {
  return request<ProgressRecord>("/api/progress", {
    method: "POST",
    body: JSON.stringify({ client_id: clientId, line_id: lineId, ...payload }),
  });
}

export function fetchReviewDue(clientId: string) {
  return request<ReviewItem[]>(`/api/review/due?client_id=${encodeURIComponent(clientId)}`);
}

export function fetchStats(clientId: string) {
  return request<StatsResponse>(`/api/stats?client_id=${encodeURIComponent(clientId)}`);
}

export function fetchDashboardStats(clientId: string) {
  return request<DashboardStats>(
    `/api/profile/dashboard?client_id=${encodeURIComponent(clientId)}`,
  );
}

export function updateDailyGoal(clientId: string, dailyGoalPlies: number) {
  return request<{ daily_goal_plies: number }>(
    `/api/profile/settings?client_id=${encodeURIComponent(clientId)}`,
    {
      method: "PATCH",
      body: JSON.stringify({ daily_goal_plies: dailyGoalPlies }),
    },
  );
}

export function fetchIntelligenceReport(clientId: string, limit = 20) {
  const params = new URLSearchParams({
    client_id: clientId,
    limit: String(limit),
  });
  return request<IntelligenceReport>(`/api/insights/players/me/report?${params}`);
}

export function rebuildIntelligenceSnapshots(clientId: string, limit = 30) {
  const params = new URLSearchParams({
    client_id: clientId,
    limit: String(limit),
  });
  return request<{ status: string; rebuilt: number; failed: number; message: string }>(
    `/api/insights/players/me/rebuild-snapshots?${params}`,
    { method: "POST" },
  );
}

export function fetchPlayerDataQuery(clientId: string, spec: Record<string, unknown>) {
  const params = new URLSearchParams({ client_id: clientId });
  return request<import("./insights-types").PlayerDataQueryResponse>(
    `/api/insights/players/me/query?${params}`,
    {
      method: "POST",
      body: JSON.stringify(spec),
    },
  );
}

export function fetchGameInsightSnapshot(clientId: string, importedGameId: number) {
  const params = new URLSearchParams({ client_id: clientId });
  return request<Record<string, unknown>>(
    `/api/insights/games/snapshots/${importedGameId}?${params}`,
  );
}

export function registerProfile(displayName: string, clientId: string) {
  return request<ProfileResponse>("/api/profile/register", {
    method: "POST",
    body: JSON.stringify({ display_name: displayName, client_id: clientId }),
  });
}

export function loginProfile(token: string, clientId: string) {
  return request<ProfileResponse>("/api/profile/login", {
    method: "POST",
    body: JSON.stringify({ token, client_id: clientId }),
  });
}

export function analyzePgn(pgn: string, userSide: "white" | "black", courseId?: string) {
  return request<OpeningGapAnalysis>("/api/opening/analyze-pgn", {
    method: "POST",
    body: JSON.stringify({ pgn, user_side: userSide, course_id: courseId ?? null }),
  });
}

function profileQs(clientId: string) {
  return `client_id=${encodeURIComponent(clientId)}`;
}

export function lookupPlatformProfile(provider: "lichess" | "chesscom", username: string) {
  const params = new URLSearchParams({ provider, username });
  return request<ExternalProfile>(`/api/games/platforms/lookup?${params}`);
}

export function listPlatformAccounts(clientId: string) {
  return request<{ accounts: PlatformAccount[] }>(
    `/api/games/platforms?${profileQs(clientId)}`,
  ).then((r) => r.accounts);
}

export function linkPlatformAccount(
  clientId: string,
  provider: "lichess" | "chesscom",
  username: string,
) {
  return request<PlatformAccount>(`/api/games/platforms?${profileQs(clientId)}`, {
    method: "POST",
    body: JSON.stringify({ provider, username }),
  });
}

export function unlinkPlatformAccount(clientId: string, accountId: number) {
  return request<void>(`/api/games/platforms/${accountId}?${profileQs(clientId)}`, {
    method: "DELETE",
  });
}

export function syncPlatformGames(
  clientId: string,
  accountId: number,
  options: SyncGamesOptions = {},
) {
  return request<SyncGamesResult>(
    `/api/games/platforms/${accountId}/sync?${profileQs(clientId)}`,
    {
      method: "POST",
      body: JSON.stringify({
        max_games: options.max_games ?? 20,
        time_classes: options.time_classes ?? ["blitz", "rapid", "daily"],
        since_date: options.since_date ?? null,
        until_date: options.until_date ?? null,
        incremental: options.incremental ?? false,
        analyze_after_sync: options.analyze_after_sync ?? true,
      }),
    },
  );
}

export function listImportedGames(clientId: string, filters: ImportedGameFilters = {}) {
  const params = new URLSearchParams({ client_id: clientId });
  if (filters.limit) params.set("limit", String(filters.limit));
  if (filters.source) params.set("source", filters.source);
  if (filters.time_class?.length) params.set("time_class", filters.time_class.join(","));
  if (filters.since_date) params.set("since_date", filters.since_date);
  if (filters.until_date) params.set("until_date", filters.until_date);
  return request<{ games: ImportedGameSummary[] }>(`/api/games?${params}`).then(
    (r) => r.games,
  );
}

export function fetchImportedGame(clientId: string, gameId: number) {
  return request<ImportedGameDetail>(
    `/api/games/${gameId}?${profileQs(clientId)}`,
  );
}

export function fetchImportedGameAnalysis(clientId: string, gameId: number) {
  return request<GameStockfishAnalysisResponse>(
    `/api/games/${gameId}/analysis?${profileQs(clientId)}`,
  );
}

export function fetchAnalysisRun(clientId: string, runId: number) {
  // client_id remains required for now (Phase 1 identity contract).
  return request<AnalysisRunDetailResponse>(
    `/api/analysis/runs/${runId}?${profileQs(clientId)}`,
  );
}

export function runImportedGameAnalysis(
  clientId: string,
  gameId: number,
  opts?: { rerun?: boolean },
) {
  const params = new URLSearchParams({ client_id: clientId });
  if (opts?.rerun) params.set("rerun", "true");
  return request<GameStockfishAnalysisResponse>(
    `/api/games/${gameId}/analyze?${params}`,
    { method: "POST" },
  );
}

export type AnalyzeBatchStatus = {
  status: string;
  total: number;
  completed: number;
  failed: number;
  current_game_ids: number[];
  current_run_ids: number[];
  errors: { game_id: number; run_id?: number; error: string }[];
};

export function fetchBatchAnalysisStatus(clientId: string) {
  const params = new URLSearchParams({ client_id: clientId });
  return request<AnalyzeBatchStatus>(`/api/games/analysis-batch?${params}`);
}

/** Clear stuck legacy in-memory batch state (v1). */
export function resetLegacyBatchAnalysis(clientId: string) {
  const params = new URLSearchParams({ client_id: clientId });
  return request<{ ok: boolean; status: string }>(
    `/api/games/analysis-batch/reset?${params}`,
    { method: "POST" },
  );
}

export type AnalysisJobV2Status = {
  job_id: number;
  client_id?: string;
  status: string;
  concurrency: number;
  total: number;
  completed: number;
  failed: number;
  running_game_ids?: number[];
  counts?: Record<string, number>;
};

export function fetchActiveAnalysisJobV2(clientId: string) {
  const params = new URLSearchParams({ client_id: clientId });
  return request<AnalysisJobV2Status | { job_id: null }>(
    `/api/v2/analysis/active?${params}`,
  );
}

export function fetchAnalysisJobV2(clientId: string, jobId: number) {
  const params = new URLSearchParams({ client_id: clientId });
  return request<AnalysisJobV2Status>(`/api/v2/analysis/jobs/${jobId}?${params}`);
}

export function enqueueAnalysisV2(
  clientId: string,
  opts?: {
    game_ids?: number[];
    limit?: number;
    rerun?: boolean;
    only_unanalyzed?: boolean;
    concurrency?: number;
  },
) {
  const params = new URLSearchParams({ client_id: clientId });
  return request<{ ok: boolean; queued: number; job_id: number | null; message: string }>(
    `/api/v2/analysis/enqueue?${params}`,
    {
      method: "POST",
      body: JSON.stringify({
        game_ids: opts?.game_ids ?? null,
        limit: opts?.limit ?? 20,
        rerun: opts?.rerun ?? false,
        only_unanalyzed: opts?.only_unanalyzed ?? true,
        concurrency: opts?.concurrency ?? 5,
      }),
    },
  );
}

/** @deprecated Use enqueueAnalysisV2 — legacy in-memory batch wedges on large queues. */
export function runBatchGameAnalysis(
  clientId: string,
  opts?: {
    game_ids?: number[];
    limit?: number;
    rerun?: boolean;
    only_unanalyzed?: boolean;
  },
) {
  const params = new URLSearchParams({ client_id: clientId });
  return request<{ status: string; queued: number; message: string }>(
    `/api/games/analyze-batch?${params}`,
    {
      method: "POST",
      body: JSON.stringify({
        game_ids: opts?.game_ids ?? null,
        limit: opts?.limit ?? 20,
        rerun: opts?.rerun ?? false,
        only_unanalyzed: opts?.only_unanalyzed ?? true,
      }),
    },
  );
}

// Admin
export function adminFetchCourses() {
  return request<CourseSummary[]>("/api/admin/courses", { admin: true });
}

export function adminFetchCourse(courseId: string) {
  return request<CourseDetail>(`/api/admin/courses/${encodeURIComponent(courseId)}`, {
    admin: true,
  });
}

export function adminCreateCourse(body: {
  id?: string;
  title: string;
  description?: string;
  side?: string;
  tags?: string[];
  difficulty?: string;
  published?: boolean;
}) {
  return request<CourseDetail>("/api/admin/courses", {
    method: "POST",
    admin: true,
    body: JSON.stringify(body),
  });
}

export function adminUpdateCourse(
  courseId: string,
  body: Partial<{
    title: string;
    description: string;
    side: string;
    tags: string[];
    difficulty: string;
    published: boolean;
  }>,
) {
  return request<CourseDetail>(`/api/admin/courses/${encodeURIComponent(courseId)}`, {
    method: "PATCH",
    admin: true,
    body: JSON.stringify(body),
  });
}

export function adminDeleteCourse(courseId: string) {
  return request<{ status: string }>(`/api/admin/courses/${encodeURIComponent(courseId)}`, {
    method: "DELETE",
    admin: true,
  });
}

export function adminFetchLine(lineId: string) {
  return request<LineDetail>(`/api/admin/lines/${encodeURIComponent(lineId)}`, { admin: true });
}

export function adminCreateLine(body: {
  id?: string;
  course_id: string;
  name: string;
  moves_san?: string[];
  steps?: LineStep[];
  starting_fen?: string | null;
  notes?: string;
  sort_order?: number;
  chapter?: string;
  default_learn_depth?: number | null;
}) {
  return request<LineDetail>("/api/admin/lines", {
    method: "POST",
    admin: true,
    body: JSON.stringify(body),
  });
}

export function adminUpdateLine(
  lineId: string,
  body: Partial<{
    name: string;
    moves_san: string[];
    steps: LineStep[];
    starting_fen: string | null;
    notes: string;
    sort_order: number;
    chapter: string;
    default_learn_depth: number | null;
  }>,
) {
  return request<LineDetail>(`/api/admin/lines/${encodeURIComponent(lineId)}`, {
    method: "PATCH",
    admin: true,
    body: JSON.stringify(body),
  });
}

export function adminDeleteLine(lineId: string) {
  return request<{ status: string }>(`/api/admin/lines/${encodeURIComponent(lineId)}`, {
    method: "DELETE",
    admin: true,
  });
}

export function adminImportPgn(pgn: string) {
  return request<{ moves_san: string[]; steps: LineStep[]; move_count: number }>(
    "/api/admin/pgn/import",
    {
      method: "POST",
      admin: true,
      body: JSON.stringify({ pgn }),
    },
  );
}

export function adminValidateMoves(payload: {
  moves_san?: string[];
  steps?: LineStep[];
  starting_fen?: string | null;
}) {
  return request<{ valid: boolean; error: string | null }>("/api/admin/moves/validate", {
    method: "POST",
    admin: true,
    body: JSON.stringify(payload),
  });
}

export function adminSeed() {
  return request<{ seeded: number }>("/api/admin/seed", { method: "POST", admin: true });
}
