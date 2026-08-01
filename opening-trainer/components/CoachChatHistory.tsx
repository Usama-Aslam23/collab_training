"use client";

import type { ChatSessionSummary } from "@/lib/chat-api";

type Props = {
  sessions: ChatSessionSummary[];
  activeId: string | null;
  loading: boolean;
  onSelect: (id: string) => void;
  onNew: () => void;
  onDelete: (id: string) => void;
};

function formatWhen(iso: string): string {
  try {
    const d = new Date(iso);
    const now = new Date();
    const sameDay =
      d.getFullYear() === now.getFullYear() &&
      d.getMonth() === now.getMonth() &&
      d.getDate() === now.getDate();
    if (sameDay) {
      return d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
    }
    return d.toLocaleDateString(undefined, { month: "short", day: "numeric" });
  } catch {
    return "";
  }
}

export function CoachChatHistory({
  sessions,
  activeId,
  loading,
  onSelect,
  onNew,
  onDelete,
}: Props) {
  return (
    <aside
      className="flex w-56 shrink-0 flex-col border-r"
      style={{ borderColor: "var(--border)", background: "var(--bg-elevated)" }}
    >
      <div
        className="flex items-center justify-between gap-2 border-b p-3"
        style={{ borderColor: "var(--border)" }}
      >
        <span className="text-xs font-semibold uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
          History
        </span>
        <button type="button" className="trainer-btn trainer-btn--primary text-xs" onClick={onNew}>
          New
        </button>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto p-2">
        {loading ? (
          <p className="px-2 py-4 text-xs" style={{ color: "var(--text-muted)" }}>
            Loading…
          </p>
        ) : sessions.length === 0 ? (
          <p className="px-2 py-4 text-xs leading-relaxed" style={{ color: "var(--text-muted)" }}>
            Past chats appear here after you send a message.
          </p>
        ) : (
          <ul className="space-y-1">
            {sessions.map((s) => {
              const active = s.id === activeId;
              return (
                <li key={s.id} className="group relative">
                  <button
                    type="button"
                    onClick={() => onSelect(s.id)}
                    className={`w-full rounded-lg px-2.5 py-2 text-left text-xs transition-colors ${
                      active ? "ring-1 ring-[var(--accent)]" : ""
                    }`}
                    style={{
                      background: active
                        ? "color-mix(in srgb, var(--accent) 12%, var(--bg))"
                        : "transparent",
                      color: "var(--text)",
                    }}
                  >
                    <span className="line-clamp-2 font-medium">{s.title}</span>
                    <span className="mt-0.5 block text-[10px]" style={{ color: "var(--text-muted)" }}>
                      {formatWhen(s.updated_at)} · {s.message_count} msgs
                    </span>
                  </button>
                  <button
                    type="button"
                    aria-label="Delete chat"
                    className="trainer-btn trainer-btn--ghost absolute right-1 top-1 hidden px-1.5 py-0.5 text-[10px] group-hover:inline-flex"
                    onClick={(e) => {
                      e.stopPropagation();
                      onDelete(s.id);
                    }}
                  >
                    ×
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </aside>
  );
}