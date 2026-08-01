"use client";

import { useEffect, useState } from "react";
import { fetchLichessOpening, type LichessOpeningInfo } from "@/lib/analysis-api";

type Props = {
  fen: string;
  expectedSan?: string | null;
  /** When set, popular moves are clickable (e.g. prep line builder). */
  onPickMove?: (san: string) => void;
  title?: string;
};

export function LichessBookPanel({ fen, expectedSan, onPickMove, title = "Lichess explorer" }: Props) {
  const [data, setData] = useState<LichessOpeningInfo | null>(null);
  const [err, setErr] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setErr(false);
    void fetchLichessOpening(fen).then((d) => {
      if (cancelled) return;
      if (!d) setErr(true);
      else setData(d);
    });
    return () => {
      cancelled = true;
    };
  }, [fen]);

  if (err) {
    return (
      <p className="text-xs" style={{ color: "var(--text-muted)" }}>
        Lichess book unavailable (start platform API on port 8000).
      </p>
    );
  }

  if (!data) {
    return (
      <p className="text-xs" style={{ color: "var(--text-muted)" }}>
        Loading master stats…
      </p>
    );
  }

  const openingTitle = [data.opening.eco, data.opening.name].filter(Boolean).join(" · ");

  return (
    <div className="space-y-2 text-sm">
      <p className="text-xs font-semibold uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
        {title}
      </p>
      {openingTitle ? <p className="font-medium">{openingTitle}</p> : null}
      {expectedSan ? (
        <p className="text-xs" style={{ color: "var(--success)" }}>
          Your line: <span className="font-mono">{expectedSan}</span>
        </p>
      ) : null}
      {data.moves.length === 0 ? (
        <p className="text-xs" style={{ color: "var(--text-muted)" }}>
          No book data for this position.
        </p>
      ) : (
        <ul className="max-h-48 space-y-1 overflow-y-auto text-xs">
          {data.moves.slice(0, 10).map((m) => (
            <li key={m.uci}>
              {onPickMove ? (
                <button
                  type="button"
                  className="flex w-full justify-between rounded-md px-2 py-1.5 text-left transition hover:ring-1 hover:ring-[var(--accent)]"
                  style={{
                    background:
                      m.san === expectedSan ? "var(--success-dim)" : "var(--bg)",
                    color: "var(--text)",
                  }}
                  onClick={() => onPickMove(m.san)}
                >
                  <span className="font-mono font-medium">{m.san}</span>
                  <span style={{ color: "var(--text-muted)" }}>
                    {Math.round(m.popularity * 100)}% · {Math.round(m.winrate * 100)}%
                  </span>
                </button>
              ) : (
                <div
                  className="flex justify-between rounded-md px-2 py-1"
                  style={{
                    background:
                      m.san === expectedSan ? "var(--success-dim)" : "var(--bg)",
                    color: "var(--text)",
                  }}
                >
                  <span className="font-mono">{m.san}</span>
                  <span style={{ color: "var(--text-muted)" }}>
                    {Math.round(m.popularity * 100)}% · {Math.round(m.winrate * 100)}%
                  </span>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
