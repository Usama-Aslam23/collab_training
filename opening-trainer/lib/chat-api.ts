const base = () => {
  const env = process.env.NEXT_PUBLIC_API_BASE?.trim();
  if (env) return env.replace(/\/$/, "");
  return "/opening-api";
};

function chatEndpoints(): string[] {
  const urls: string[] = [];
  // Prefer Next.js rewrite in the browser (same origin, no CORS / LAN host issues).
  if (typeof window !== "undefined") {
    urls.push(base());
    const host = window.location.hostname;
    const direct = `http://${host}:8000`;
    if (!urls.includes(direct)) {
      urls.push(direct);
    }
  }
  const explicit = process.env.NEXT_PUBLIC_OPENING_API_URL?.trim();
  if (explicit) {
    const u = explicit.replace(/\/$/, "");
    if (!urls.includes(u)) urls.push(u);
  }
  if (!urls.includes(base())) {
    urls.push(base());
  }
  return urls;
}

async function chatFetch(path: string, init?: RequestInit): Promise<Response> {
  const endpoints = chatEndpoints();
  let lastError: unknown;
  for (const url of endpoints) {
    try {
      return await fetch(`${url}${path}`, { ...init, cache: "no-store" });
    } catch (e) {
      lastError = e;
    }
  }
  if (lastError instanceof Error) throw lastError;
  throw new Error(
    "Could not reach the platform API on port 8000. Start it with: cd platform && ./scripts/run-api.sh",
  );
}

export type ChatRole = "user" | "assistant";

export type GameBoardPosition = {
  ply: number;
  fen: string;
  san?: string | null;
  tag?: string | null;
  best_uci?: string | null;
  played_uci?: string | null;
  eval_cp?: number | null;
  mate_score?: number | null;
};

export type CoachGameBoard = {
  mode: "game";
  game_id: number;
  title: string;
  orientation: "white" | "black";
  pgn?: string | null;
  opening_name?: string | null;
  result?: string | null;
  positions?: GameBoardPosition[] | null;
  critical_plies?: number[] | null;
};

export type CoachLineBoard = {
  mode: "line";
  line_id: string;
  title: string;
  starting_fen: string;
  moves_san: string[];
  side: "white" | "black";
  interactive: boolean;
  played_count?: number | null;
};

export type CoachBoardAttachment = CoachGameBoard | CoachLineBoard;

export type BoardContext = {
  fen: string;
  moves_san?: string[];
  label?: string;
};

/** Latest coach side-board position for chat prefetch (setup / game / line). */
export type BoardContextProvider = () => BoardContext | undefined;

export type ChatMessage = {
  role: ChatRole;
  content: string;
  board_context?: BoardContext;
  boards?: CoachBoardAttachment[];
  tool_calls?: ChatToolCall[];
  opening_theory_hits?: OpeningTheoryHit[];
};

export type ChatToolCall = {
  name: string;
  status: string;
};

export type TranspositionPeer = {
  id: string;
  title: string;
};

export type OpeningTheoryHit = {
  id?: string | null;
  title?: string | null;
  eco_codes?: string[];
  match_kind?: string | null;
  score?: number | null;
  line?: string | string[] | null;
  source?: string | null;
  also_reachable_via?: TranspositionPeer[];
  parent_context?: string | null;
};

export type ChatResponse = {
  session_id: string;
  message: ChatMessage;
  tool_calls: ChatToolCall[];
  boards: CoachBoardAttachment[];
  opening_theory_hits?: OpeningTheoryHit[];
};

export type ChatSessionSummary = {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  message_count: number;
};

export type ChatSessionDetail = {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  messages: ChatMessage[];
};

const CHAT_TIMEOUT_MS = 5 * 60 * 1000;
const ACTIVE_SESSION_KEY = "coach_active_session_id";

export function getStoredSessionId(clientId: string): string | null {
  if (typeof window === "undefined") return null;
  try {
    return localStorage.getItem(`${ACTIVE_SESSION_KEY}:${clientId}`);
  } catch {
    return null;
  }
}

export function setStoredSessionId(clientId: string, sessionId: string | null) {
  if (typeof window === "undefined") return;
  try {
    const key = `${ACTIVE_SESSION_KEY}:${clientId}`;
    if (sessionId) localStorage.setItem(key, sessionId);
    else localStorage.removeItem(key);
  } catch {
    /* ignore */
  }
}

export async function listCoachSessions(clientId: string): Promise<ChatSessionSummary[]> {
  const res = await chatFetch(
    `/api/chat/sessions?client_id=${encodeURIComponent(clientId)}`,
  );
  if (!res.ok) throw new Error(`Could not load chat history (${res.status})`);
  const data = (await res.json()) as { sessions: ChatSessionSummary[] };
  return data.sessions;
}

export async function fetchCoachSession(
  clientId: string,
  sessionId: string,
): Promise<ChatSessionDetail> {
  const res = await chatFetch(
    `/api/chat/sessions/${encodeURIComponent(sessionId)}?client_id=${encodeURIComponent(clientId)}`,
  );
  if (!res.ok) throw new Error(`Could not load chat (${res.status})`);
  return res.json() as Promise<ChatSessionDetail>;
}

export async function deleteCoachSession(
  clientId: string,
  sessionId: string,
): Promise<void> {
  const res = await chatFetch(
    `/api/chat/sessions/${encodeURIComponent(sessionId)}?client_id=${encodeURIComponent(clientId)}`,
    { method: "DELETE" },
  );
  if (!res.ok && res.status !== 204) {
    throw new Error(`Could not delete chat (${res.status})`);
  }
}

export async function sendCoachChat(
  clientId: string,
  messages: ChatMessage[],
  sessionId?: string | null,
): Promise<ChatResponse> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), CHAT_TIMEOUT_MS);

  try {
    const res = await chatFetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        client_id: clientId,
        session_id: sessionId ?? undefined,
        messages: messages.map((m) => ({
          role: m.role,
          content: m.content,
          ...(m.board_context ? { board_context: m.board_context } : {}),
        })),
      }),
      signal: controller.signal,
    });

    if (!res.ok) {
      let detail = `Chat failed: ${res.status}`;
      try {
        const j = (await res.json()) as { detail?: string };
        if (j.detail) detail = j.detail;
      } catch {
        if (res.status === 502 || res.status === 504) {
          detail =
            "Coach request timed out. Try again, or ask about a game already in your library.";
        }
      }
      throw new Error(detail);
    }

    const data = (await res.json()) as ChatResponse;
    setStoredSessionId(clientId, data.session_id);
    return data;
  } catch (e: unknown) {
    if (e instanceof Error && e.name === "AbortError") {
      throw new Error(
        "Coach is still working but the request timed out. Try a simpler question or check the Games page.",
      );
    }
    if (e instanceof Error && e.message.startsWith("Chat failed:")) throw e;
    throw new Error(
      "Could not reach the platform API. Start it with: cd platform && ./scripts/run-api.sh (port 8000). Ensure OPENING_API_URL=http://127.0.0.1:8000 in opening-trainer/.env.local or remove NEXT_PUBLIC_OPENING_API_URL to use the /opening-api proxy.",
    );
  } finally {
    clearTimeout(timer);
  }
}
