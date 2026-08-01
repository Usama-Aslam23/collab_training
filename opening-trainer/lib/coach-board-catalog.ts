import type { ChatMessage, CoachBoardAttachment } from "@/lib/chat-api";

export type CoachBoardSource = {
  id: string;
  label: string;
  attachment: CoachBoardAttachment;
  messageIndex: number;
};

export function collectBoardSources(messages: ChatMessage[]): CoachBoardSource[] {
  const out: CoachBoardSource[] = [];
  messages.forEach((m, messageIndex) => {
    if (m.role !== "assistant" || !m.boards?.length) return;
    m.boards.forEach((attachment, boardIndex) => {
      const key =
        attachment.mode === "game"
          ? `game-${attachment.game_id}`
          : `line-${attachment.line_id}`;
      out.push({
        id: `${messageIndex}-${boardIndex}-${key}`,
        label: attachment.title,
        attachment,
        messageIndex,
      });
    });
  });
  return out;
}

export function newestBoardSourceId(sources: CoachBoardSource[]): string | null {
  if (!sources.length) return null;
  return sources[sources.length - 1]!.id;
}
