/** Full-move number from half-move ply (ply 0 → null). */
export function plyToMoveNumber(ply: number): number | null {
  if (ply <= 0) return null;
  return Math.floor((ply + 1) / 2);
}

/** Ply at end of full-move N (for board navigation). */
export function moveNumberToPly(move: number): number {
  if (move < 1) return 0;
  return 2 * move;
}

/** Find ply for a full-move number (prefers end of that move). */
export function plyForMove(
  positions: { ply_number: number }[],
  move: number,
): number | undefined {
  const target = moveNumberToPly(move);
  const exact = positions.find((p) => p.ply_number === target);
  if (exact) return exact.ply_number;
  return positions.find((p) => plyToMoveNumber(p.ply_number) === move)?.ply_number;
}
