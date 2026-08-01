"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { CoachBoardPicker } from "@/components/CoachBoardPicker";
import { CoachChatHistory } from "@/components/CoachChatHistory";
import { CoachChatSideBoard } from "@/components/CoachChatSideBoard";
import { CoachMessageMarkdown } from "@/components/CoachMessageMarkdown";
import {
  collectBoardSources,
  newestBoardSourceId,
  type CoachBoardSource,
} from "@/lib/coach-board-catalog";
import {
  boardContextIsMeaningful,
  defaultSetupBoard,
  isSetupBoardActive,
  setupBoardContext,
  shouldAttachSetupBoardContext,
  type SetupBoardState,
} from "@/lib/coach-setup-board";
import type { BoardContext, BoardContextProvider } from "@/lib/chat-api";
import {
  deleteCoachSession,
  fetchCoachSession,
  getStoredSessionId,
  listCoachSessions,
  sendCoachChat,
  setStoredSessionId,
  type ChatMessage,
  type OpeningTheoryHit,
  type ChatSessionSummary,
  type ChatToolCall,
} from "@/lib/chat-api";
import { useStudyClientId } from "@/lib/use-study-client-id";

const STARTERS = [
  "Set up a position on the board, then ask what I should play here.",
  "Fetch my most recent Chess.com game and analyze it.",
  "Summarize my recent openings from synced games.",
  "What's in my study queue and top weaknesses?",
];

function ToolBadge({ call }: { call: ChatToolCall }) {
  return (
    <span
      className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium"
      style={{
        background: "color-mix(in srgb, var(--accent) 12%, var(--bg-elevated))",
        color: "var(--accent)",
      }}
    >
      <span aria-hidden>⚙</span>
      {call.name.replace(/^trainer_|^analyzer_/, "")}
    </span>
  );
}

function OpeningTheorySources({ hits }: { hits: OpeningTheoryHit[] }) {
  if (!hits.length) return null;
  return (
    <div
      className="rounded-2xl px-4 py-3 text-sm"
      style={{
        background: "var(--bg)",
        border: "1px solid var(--border)",
        color: "var(--text)",
      }}
    >
      <div className="mb-2 flex items-center justify-between">
        <div className="text-xs font-medium" style={{ color: "var(--text-muted)" }}>
          Sources (opening theory)
        </div>
        <div className="text-[11px]" style={{ color: "var(--text-muted)" }}>
          {hits.length} hit{hits.length === 1 ? "" : "s"}
        </div>
      </div>
      <div className="space-y-2">
        {hits.map((h, idx) => (
          <div
            key={`${h.id ?? "hit"}-${idx}`}
            className="rounded-xl px-3 py-2"
            style={{
              background: "color-mix(in srgb, var(--bg-elevated) 65%, var(--bg))",
              border: "1px solid color-mix(in srgb, var(--border) 70%, transparent)",
            }}
          >
            <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
              <div className="font-medium">
                {h.title ?? "Opening theory"}
                {h.eco_codes?.length ? (
                  <span className="ml-2 text-xs" style={{ color: "var(--text-muted)" }}>
                    {h.eco_codes.join(", ")}
                  </span>
                ) : null}
              </div>
              <div className="text-xs" style={{ color: "var(--text-muted)" }}>
                {(h.match_kind ?? "match").toUpperCase()}
                {typeof h.score === "number" ? ` · ${h.score.toFixed(2)}` : ""}
              </div>
            </div>
            {h.line ? (
              <div className="mt-1 text-xs leading-relaxed" style={{ color: "var(--text-muted)" }}>
                {Array.isArray(h.line) ? h.line.join(" ") : h.line}
              </div>
            ) : null}
            {h.also_reachable_via?.length ? (
              <div className="mt-1.5 text-xs" style={{ color: "var(--text-muted)" }}>
                <span className="font-medium">Also via: </span>
                {h.also_reachable_via.map((p) => p.title).join(" · ")}
              </div>
            ) : null}
            {h.parent_context ? (
              <div
                className="mt-1.5 line-clamp-3 text-xs leading-relaxed"
                style={{ color: "var(--text-muted)" }}
                title={h.parent_context}
              >
                {h.parent_context.replace(/\n+/g, " ").slice(0, 220)}
                {h.parent_context.length > 220 ? "…" : ""}
              </div>
            ) : null}
          </div>
        ))}
      </div>
    </div>
  );
}

export function ChessCoachChat() {
  const clientId = useStudyClientId();
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [sessions, setSessions] = useState<ChatSessionSummary[]>([]);
  const [sessionsLoading, setSessionsLoading] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastTools, setLastTools] = useState<ChatToolCall[]>([]);
  const [activeBoardId, setActiveBoardId] = useState<string | null>(null);
  const [setupBoard, setSetupBoard] = useState<SetupBoardState>(defaultSetupBoard);
  const [boardOrientation, setBoardOrientation] = useState<"white" | "black">("white");
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const boardContextProviderRef = useRef<BoardContextProvider | null>(null);

  const boardSources = useMemo(() => collectBoardSources(messages), [messages]);

  const refreshSessions = useCallback(async () => {
    if (!clientId) return;
    setSessionsLoading(true);
    try {
      const list = await listCoachSessions(clientId);
      setSessions(list);
    } catch {
      /* keep prior list */
    } finally {
      setSessionsLoading(false);
    }
  }, [clientId]);

  const loadSession = useCallback(
    async (id: string) => {
      if (!clientId) return;
      setError(null);
      setLastTools([]);
      try {
        const detail = await fetchCoachSession(clientId, id);
        setSessionId(detail.id);
        setStoredSessionId(clientId, detail.id);
        setMessages(detail.messages);
        const sources = collectBoardSources(detail.messages);
        setActiveBoardId(newestBoardSourceId(sources));
      } catch (e: unknown) {
        setError(e instanceof Error ? e.message : "Could not load chat");
      }
    },
    [clientId],
  );

  useEffect(() => {
    if (!clientId) return;
    void refreshSessions();
    const stored = getStoredSessionId(clientId);
    if (stored) {
      void loadSession(stored);
    } else {
      setSessionId(null);
      setMessages([]);
    }
  }, [clientId, loadSession, refreshSessions]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  const startNewChat = useCallback(() => {
    if (!clientId) return;
    setSessionId(null);
    setStoredSessionId(clientId, null);
    setMessages([]);
    setInput("");
    setError(null);
    setLastTools([]);
    setActiveBoardId(null);
    setSetupBoard(defaultSetupBoard());
    inputRef.current?.focus();
  }, [clientId]);

  const attachSetupContext = isSetupBoardActive(activeBoardId);

  const resolveBoardContext = useCallback((): BoardContext | undefined => {
    const fromSide = boardContextProviderRef.current?.();
    if (fromSide?.fen && boardContextIsMeaningful(fromSide.fen, fromSide.moves_san ?? [])) {
      return fromSide;
    }
    if (attachSetupContext && shouldAttachSetupBoardContext(setupBoard)) {
      return setupBoardContext(setupBoard);
    }
    return undefined;
  }, [attachSetupContext, setupBoard]);

  const handleDeleteSession = useCallback(
    async (id: string) => {
      if (!clientId) return;
      try {
        await deleteCoachSession(clientId, id);
        if (sessionId === id) startNewChat();
        await refreshSessions();
      } catch (e: unknown) {
        setError(e instanceof Error ? e.message : "Could not delete chat");
      }
    },
    [clientId, refreshSessions, sessionId, startNewChat],
  );

  const send = useCallback(
    async (text: string) => {
      const trimmed = text.trim();
      if (!trimmed || loading) return;
      if (!clientId) {
        setError("No study profile yet. Open any course page once, then try again.");
        return;
      }

      const boardContext = resolveBoardContext();
      const userMsg: ChatMessage = {
        role: "user",
        content: trimmed,
        ...(boardContext ? { board_context: boardContext } : {}),
      };
      const next = [...messages, userMsg];
      setMessages(next);
      setInput("");
      setError(null);
      setLoading(true);
      setLastTools([]);

      try {
        const res = await sendCoachChat(clientId, next, sessionId);
        setSessionId(res.session_id);
        setMessages([
          ...next,
          {
            ...res.message,
            boards: res.boards?.length ? res.boards : undefined,
            tool_calls: res.tool_calls?.length ? res.tool_calls : undefined,
            opening_theory_hits: res.opening_theory_hits?.length
              ? res.opening_theory_hits
              : undefined,
          },
        ]);
        setLastTools(res.tool_calls);
        if (res.boards?.length && !attachSetupContext) {
          const appended = collectBoardSources([
            ...next,
            {
              ...res.message,
              boards: res.boards,
            },
          ]);
          const newest = newestBoardSourceId(appended);
          if (newest) setActiveBoardId(newest);
        }
        await refreshSessions();
      } catch (e: unknown) {
        setError(e instanceof Error ? e.message : "Chat request failed");
        setMessages(messages);
      } finally {
        setLoading(false);
        inputRef.current?.focus();
      }
    },
    [attachSetupContext, clientId, loading, messages, refreshSessions, resolveBoardContext, sessionId],
  );

  const onSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void send(input);
  };

  const onKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void send(input);
    }
  };

  const boardsForMessage = useCallback(
    (messageIndex: number): CoachBoardSource[] =>
      boardSources.filter((s) => s.messageIndex === messageIndex),
    [boardSources],
  );

  return (
    <div className="trainer-animate-in mx-auto flex h-[calc(100vh-4.25rem)] max-w-[96rem] flex-col px-4 py-6">
      <header className="mb-4 shrink-0">
        <h1 className="text-2xl font-bold tracking-tight">Chess Coach</h1>
        <p className="mt-1 text-sm" style={{ color: "var(--text-muted)" }}>
          Ask about your games, openings, and study plan. Select a game or line in chat to explore on
          the board with Stockfish.
        </p>
      </header>

      <div
        className="trainer-card flex min-h-0 flex-1 overflow-hidden"
        style={{ padding: 0 }}
      >
        <CoachChatHistory
          sessions={sessions}
          activeId={sessionId}
          loading={sessionsLoading}
          onSelect={(id) => void loadSession(id)}
          onNew={startNewChat}
          onDelete={(id) => void handleDeleteSession(id)}
        />

        <div className="flex min-h-0 min-w-0 flex-1">
        <div className="flex min-h-0 min-w-0 flex-1 flex-col">
          <div className="flex-1 space-y-4 overflow-y-auto p-4">
            {messages.length === 0 && !loading ? (
              <div className="space-y-4 py-6 text-center">
                <p className="text-sm" style={{ color: "var(--text-muted)" }}>
                  Try a question below, or pick a starter.
                </p>
                <div className="flex flex-wrap justify-center gap-2">
                  {STARTERS.map((s) => (
                    <button
                      key={s}
                      type="button"
                      className="trainer-btn trainer-btn--ghost max-w-xs text-left text-xs"
                      onClick={() => void send(s)}
                      disabled={!clientId}
                    >
                      {s}
                    </button>
                  ))}
                </div>
              </div>
            ) : null}

            {messages.map((m, i) => (
              <div
                key={`${sessionId ?? "new"}-${i}-${m.role}`}
                className={`flex w-full min-w-0 ${m.role === "user" ? "justify-end" : "justify-start"}`}
              >
                {m.role === "assistant" ? (
                  <div className="w-full min-w-0 max-w-[42rem] space-y-3">
                    <div
                      className="rounded-2xl px-4 py-3"
                      style={{
                        background: "var(--bg-elevated)",
                        border: "1px solid var(--border)",
                        color: "var(--text)",
                        boxShadow: "0 1px 2px rgba(26, 31, 46, 0.04)",
                      }}
                    >
                      <CoachMessageMarkdown content={m.content} />
                    </div>
                    {m.opening_theory_hits?.length ? (
                      <OpeningTheorySources hits={m.opening_theory_hits} />
                    ) : null}
                    {boardsForMessage(i).length > 0 ? (
                      <CoachBoardPicker
                        sources={boardsForMessage(i)}
                        activeId={activeBoardId}
                        onSelect={setActiveBoardId}
                      />
                    ) : null}
                  </div>
                ) : (
                  <div
                    className="max-w-[88%] rounded-2xl px-4 py-3"
                    style={{ background: "var(--accent)", color: "#fff" }}
                  >
                    <p className="text-sm leading-relaxed whitespace-pre-wrap">{m.content}</p>
                    {m.board_context ? (
                      <p className="mt-1.5 text-xs opacity-80">Included board position</p>
                    ) : null}
                  </div>
                )}
              </div>
            ))}

            {loading ? (
              <div className="flex justify-start">
                <div
                  className="rounded-2xl px-4 py-3 text-sm"
                  style={{
                    background: "var(--bg)",
                    border: "1px solid var(--border)",
                    color: "var(--text-muted)",
                  }}
                >
                  <span className="inline-flex items-center gap-2">
                    <span className="inline-block h-2 w-2 animate-pulse rounded-full bg-[var(--accent)]" />
                    Checking your data…
                  </span>
                </div>
              </div>
            ) : null}

            {lastTools.length > 0 && !loading ? (
              <div className="flex flex-wrap gap-1.5 px-1">
                {lastTools.map((t, i) => (
                  <ToolBadge key={`${t.name}-${i}`} call={t} />
                ))}
              </div>
            ) : null}

            <div ref={bottomRef} />
          </div>

          {error ? (
            <p
              className="shrink-0 border-t px-4 py-2 text-sm"
              style={{
                borderColor: "var(--border)",
                color: "var(--danger)",
                background: "var(--danger-dim)",
              }}
            >
              {error}
            </p>
          ) : null}

          <form
            onSubmit={onSubmit}
            className="shrink-0 border-t p-3"
            style={{ borderColor: "var(--border)" }}
          >
            <div className="flex gap-2">
              <textarea
                ref={inputRef}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={onKeyDown}
                rows={2}
                placeholder={
                  !clientId
                    ? "Loading your profile…"
                    : resolveBoardContext()
                      ? "What should the plan be in this position?"
                      : "Ask about your games, openings, or study plan…"
                }
                disabled={loading || !clientId}
                className="min-h-12 flex-1 resize-none rounded-xl border px-3 py-2 text-sm outline-none focus:ring-2"
                style={{
                  borderColor: "var(--border)",
                  background: "var(--bg)",
                  color: "var(--text)",
                }}
              />
              <button
                type="submit"
                className="trainer-btn trainer-btn--primary self-end"
                disabled={loading || !clientId || !input.trim()}
              >
                Send
              </button>
            </div>
          </form>
        </div>

        {clientId ? (
          <CoachChatSideBoard
            sources={boardSources}
            activeId={activeBoardId}
            onSelect={setActiveBoardId}
            clientId={clientId}
            setup={setupBoard}
            onSetupChange={setSetupBoard}
            boardOrientation={boardOrientation}
            onFlipBoard={() =>
              setBoardOrientation((o) => (o === "white" ? "black" : "white"))
            }
            onBoardContextProvider={(fn) => {
              boardContextProviderRef.current = fn;
            }}
          />
        ) : null}
        </div>
      </div>
    </div>
  );
}
