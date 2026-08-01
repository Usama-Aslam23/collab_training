"use client";

import { BoardNavigation } from "../../../opening-trainer/lib/chess-board/dist";

interface BoardControlsProps {
  selectedPly: number;
  maxPly: number;
  onChange: (ply: number) => void;
}

export default function BoardControls({ selectedPly, maxPly, onChange }: BoardControlsProps) {
  return (
    <BoardNavigation
      ply={selectedPly}
      maxPly={maxPly}
      onChange={onChange}
      label={`${selectedPly} / ${maxPly}`}
    />
  );
}
