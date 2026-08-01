import type { LineStep, OpeningState, StudyMode } from "./api";
import type { PrepTreeRoot } from "./prep-tree";

const base = () => {
  const env = process.env.NEXT_PUBLIC_API_BASE?.trim();
  if (env) return env.replace(/\/$/, "");
  return "/opening-api";
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (init?.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(`${base()}${path}`, { ...init, headers, cache: "no-store" });
  if (!res.ok) {
    let detail = `Request failed: ${res.status}`;
    try {
      const j = (await res.json()) as { detail?: string };
      if (j.detail) detail = j.detail;
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export type PrepLineSummary = {
  id: string;
  name: string;
  side: string;
  move_count: number;
  branch_count: number;
  tags: string[];
  mastery: number;
  updated_at: string | null;
};

export type PrepProgressRecord = {
  prep_line_id: string;
  mastery: number;
  times_completed: number;
  times_failed: number;
  current_streak: number;
  next_review_at: string | null;
  last_studied_at: string | null;
};

export type PrepLineDetail = {
  id: string;
  name: string;
  side: string;
  moves_san: string[];
  steps: LineStep[];
  tree: PrepTreeRoot | null;
  starting_fen: string | null;
  notes: string;
  tags: string[];
  created_at: string | null;
  updated_at: string | null;
  progress: PrepProgressRecord | null;
};

export function fetchPrepLines(clientId: string, q?: string): Promise<PrepLineSummary[]> {
  const params = new URLSearchParams({ client_id: clientId });
  if (q) params.set("q", q);
  return request(`/api/prep/lines?${params}`);
}

export function fetchPrepLine(clientId: string, lineId: string): Promise<PrepLineDetail> {
  const params = new URLSearchParams({ client_id: clientId });
  return request(`/api/prep/lines/${lineId}?${params}`);
}

export function createPrepLine(
  clientId: string,
  body: {
    name: string;
    side: string;
    tree?: PrepTreeRoot;
    steps?: LineStep[];
    moves_san?: string[];
    starting_fen?: string | null;
    notes?: string;
    tags?: string[];
  },
): Promise<PrepLineDetail> {
  return request("/api/prep/lines", {
    method: "POST",
    body: JSON.stringify({ client_id: clientId, ...body }),
  });
}

export function updatePrepLine(
  clientId: string,
  lineId: string,
  body: {
    name?: string;
    side?: string;
    tree?: PrepTreeRoot;
    steps?: LineStep[];
    moves_san?: string[];
    starting_fen?: string | null;
    notes?: string;
    tags?: string[];
  },
): Promise<PrepLineDetail> {
  return request(`/api/prep/lines/${lineId}`, {
    method: "PATCH",
    body: JSON.stringify({ client_id: clientId, ...body }),
  });
}

export function deletePrepLine(clientId: string, lineId: string): Promise<{ status: string }> {
  const params = new URLSearchParams({ client_id: clientId });
  return request(`/api/prep/lines/${lineId}?${params}`, { method: "DELETE" });
}

export function importPrepPgn(
  clientId: string,
  pgn: string,
  opts?: { name?: string; side?: string; notes?: string; tags?: string[] },
): Promise<{ line: PrepLineDetail }> {
  return request("/api/prep/pgn/import", {
    method: "POST",
    body: JSON.stringify({
      client_id: clientId,
      pgn,
      name: opts?.name ?? "Imported prep line",
      side: opts?.side ?? "white",
      notes: opts?.notes ?? "",
      tags: opts?.tags ?? [],
    }),
  });
}

export async function exportPrepPgn(clientId: string, lineId: string): Promise<string> {
  const params = new URLSearchParams({ client_id: clientId });
  const res = await fetch(`${base()}/api/prep/lines/${lineId}/export.pgn?${params}`, {
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`Export failed: ${res.status}`);
  return res.text();
}

export function postPrepOpeningState(
  clientId: string,
  lineId: string,
  playedSan: string[],
  opts?: {
    mode?: StudyMode;
    start_at_index?: number;
    max_plies?: number;
    opponent_pick?: "first" | "random";
    target_path?: string[];
  },
): Promise<OpeningState> {
  return request(`/api/prep/lines/${lineId}/state`, {
    method: "POST",
    body: JSON.stringify({
      client_id: clientId,
      played_san: playedSan,
      mode: opts?.mode ?? "learn",
      start_at_index: opts?.start_at_index,
      max_plies: opts?.max_plies,
      opponent_pick: opts?.opponent_pick ?? "first",
      target_path: opts?.target_path ?? null,
    }),
  });
}

export type PrepVariationSummary = {
  path: string[];
  label: string;
  start_path: string[];
  is_main: boolean;
};

export function fetchPrepVariations(
  clientId: string,
  lineId: string,
): Promise<PrepVariationSummary[]> {
  const params = new URLSearchParams({ client_id: clientId });
  return request(`/api/prep/lines/${lineId}/variations?${params}`);
}

export function updatePrepProgress(
  clientId: string,
  prepLineId: string,
  body: {
    completed?: boolean;
    failed?: boolean;
    step_index?: number;
    step_correct?: boolean;
  },
): Promise<PrepProgressRecord> {
  return request("/api/prep/progress", {
    method: "POST",
    body: JSON.stringify({ client_id: clientId, prep_line_id: prepLineId, ...body }),
  });
}
