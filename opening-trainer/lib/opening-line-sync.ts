import { Chess, type Square } from "chess.js";
import { postOpeningState, type OpeningState, type StudyMode } from "@/lib/api";

export type LineSyncView = {
  playedSan: string[];
  fen: string;
  finished: boolean;
  userToMove: boolean;
  comment: string | null;
  arrows: { from: string; to: string; color: string }[];
  acceptableMoves: string[];
};

type Promo = "q" | "r" | "b" | "n";

function hydrateResult(playedSan: string[], res: OpeningState): LineSyncView {
  return {
    playedSan,
    fen: res.fen!,
    finished: res.finished,
    userToMove: res.user_to_move,
    comment: res.comment,
    arrows: res.arrows ?? [],
    acceptableMoves: res.acceptable_moves ?? [],
  };
}

/** Replay line on the server until quiescent (opponent moves applied). */
export async function fetchLineSyncView(
  lineId: string,
  playedSan: string[],
  opts?: { mode?: StudyMode; start_at_index?: number; max_plies?: number },
): Promise<LineSyncView> {
  let played = [...playedSan];
  const requestOpts = {
    mode: opts?.mode ?? "learn",
    start_at_index: opts?.start_at_index,
    max_plies: opts?.max_plies,
  };

  for (let i = 0; i < 64; i++) {
    const res = await postOpeningState(lineId, played, requestOpts);
    if (!res.valid || !res.fen) {
      throw new Error(res.error ?? "Line does not match this variation.");
    }
    if (res.finished) {
      return {
        playedSan: played,
        fen: res.fen,
        finished: true,
        userToMove: false,
        comment: null,
        arrows: [],
        acceptableMoves: [],
      };
    }
    if (res.opponent_move_san) {
      played = [...played, res.opponent_move_san];
      if (res.user_to_move) {
        const sync = await postOpeningState(lineId, played, requestOpts);
        if (!sync.valid || !sync.fen) {
          throw new Error(sync.error ?? "Sync failed");
        }
        return hydrateResult(played, sync);
      }
      await new Promise((r) => setTimeout(r, 120));
      continue;
    }
    if (res.user_to_move) {
      return hydrateResult(played, res);
    }
    break;
  }

  const last = await postOpeningState(lineId, played, requestOpts);
  if (!last.valid || !last.fen) {
    throw new Error(last.error ?? "Sync failed");
  }
  return hydrateResult(played, last);
}

/** Map a drag/click to the book SAN expected by the server (handles Nbd2 vs Nb1d2). */
export function resolveBookSan(
  game: Chess,
  from: string,
  to: string,
  acceptable: string[],
  promotion?: Promo,
): string | null {
  if (!acceptable.length) return null;

  for (const san of acceptable) {
    const probe = new Chess(game.fen());
    try {
      const m = probe.move(san);
      if (m && m.from === from && m.to === to) return m.san;
    } catch {
      /* try next */
    }
  }

  const piece = game.get(from as Square);
  const needsPromo = piece?.type === "p" && (to[1] === "8" || to[1] === "1");
  try {
    const m = game.move({
      from: from as Square,
      to: to as Square,
      promotion: needsPromo ? (promotion ?? "q") : undefined,
    });
    if (m && acceptable.includes(m.san)) return m.san;
  } catch {
    /* illegal */
  }
  return null;
}
