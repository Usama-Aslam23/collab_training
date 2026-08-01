"use client";

import { useEffect, useRef, useState } from "react";
import { analyzeFen } from "@/lib/analyze-fen";

/** Shallow depth for responsive coach-board analysis (full games use backend default). */
export const COACH_LIVE_DEPTH = 10;

export type LiveStockfishEval = {
  eval_cp: number | null;
  mate_score: number | null;
  best_move_uci: string | null;
  best_move_san: string | null;
};

export function useLiveStockfish(
  fen: string,
  opts?: { enabled?: boolean; depth?: number; debounceMs?: number },
) {
  const enabled = opts?.enabled !== false;
  const depth = opts?.depth ?? COACH_LIVE_DEPTH;
  const debounceMs = opts?.debounceMs ?? 200;

  const [eval_, setEval] = useState<LiveStockfishEval | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (!enabled || !fen.trim()) {
      setEval(null);
      setLoading(false);
      setError(null);
      return;
    }

    abortRef.current?.abort();
    const ac = new AbortController();
    abortRef.current = ac;
    setLoading(true);
    setError(null);

    const t = window.setTimeout(() => {
      void analyzeFen(fen, { depth, signal: ac.signal })
        .then((r) => {
          if (ac.signal.aborted) return;
          setEval({
            eval_cp: r.eval_cp,
            mate_score: r.mate_score,
            best_move_uci: r.best_move_uci,
            best_move_san: r.best_move_san,
          });
        })
        .catch((e: unknown) => {
          if (ac.signal.aborted) return;
          setEval(null);
          setError(e instanceof Error ? e.message : "Stockfish unavailable");
        })
        .finally(() => {
          if (!ac.signal.aborted) setLoading(false);
        });
    }, debounceMs);

    return () => {
      clearTimeout(t);
      ac.abort();
    };
  }, [fen, enabled, depth, debounceMs]);

  return { eval: eval_, loading, error };
}
