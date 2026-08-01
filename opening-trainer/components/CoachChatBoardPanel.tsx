"use client";

import { CoachChatGameBoard } from "@/components/CoachChatGameBoard";
import { CoachChatLineBoard } from "@/components/CoachChatLineBoard";
import type { CoachBoardAttachment } from "@/lib/chat-api";

type Props = {
  boards: CoachBoardAttachment[];
  clientId: string;
};

export function CoachChatBoardPanel({ boards, clientId }: Props) {
  if (!boards.length) return null;

  return (
    <div className="coach-board-stack space-y-2">
      {boards.map((board) =>
        board.mode === "game" ? (
          <CoachChatGameBoard
            key={`game-${board.game_id}`}
            board={board}
            clientId={clientId}
          />
        ) : (
          <CoachChatLineBoard key={`line-${board.line_id}`} board={board} />
        ),
      )}
    </div>
  );
}
