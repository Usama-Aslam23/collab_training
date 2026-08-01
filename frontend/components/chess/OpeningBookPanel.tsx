"use client";

import { useEffect, useRef, useState } from "react";
import type { OpeningInfo } from "@/lib/types";
import { getOpeningByPosition } from "@/lib/api";

const POP_TOOLTIP =
  "Share of master / Lichess games from this position that continued with this move.";
const WIN_TOOLTIP =
  "Expected score for the side to move after this move (wins + half draws), from those games.";

const MAX_MOVES_SHOWN = 14;
/** Match backend `OPENING_MAX_PLY_NUMBER` — only enrich / fetch opening for plies below this. */
export const OPENING_MAX_PLY = 24;

function pct01(x: number): string {
  return `${Math.round(clamp01(x) * 100)}%`;
}

function clamp01(n: number): number {
  if (!Number.isFinite(n)) return 0;
  return Math.max(0, Math.min(1, n));
}

function hasUsefulOpeningContent(data: OpeningInfo): boolean {
  const o = data.opening;
  return Boolean((o?.name && o.name.trim()) || (o?.eco && o.eco.trim()) || (data.moves && data.moves.length > 0));
}

const fetchedByFen = new Map<string, OpeningInfo>();

interface OpeningBookPanelProps {
  /** From `positions[ply].opening_data` when the server attached Lichess stats. */
  opening_data?: OpeningInfo | null;
  /** Full positions array, used to compute the last known book opening past the window. */
  positions?: Array<{ ply_number: number; opening_data?: OpeningInfo | null }> | null;
  fen: string;
  ply: number;
}

function openingTitle(data: OpeningInfo): string {
  const { opening } = data;
  const titleParts = [opening.eco?.trim(), opening.name?.trim()].filter(Boolean);
  return titleParts.join(" · ") || "Opening";
}

function findLastKnownBook(
  positions: Array<{ ply_number: number; opening_data?: OpeningInfo | null }>,
): { ply: number; data: OpeningInfo } | null {
  // Walk from the end to find the most recent position with useful opening info.
  for (let i = positions.length - 1; i >= 0; i--) {
    const p = positions[i];
    const d = p?.opening_data;
    if (d && hasUsefulOpeningContent(d)) {
      return { ply: p.ply_number, data: d };
    }
  }
  return null;
}

export default function OpeningBookPanel({ opening_data, positions, fen, ply }: OpeningBookPanelProps) {
  const [fetched, setFetched] = useState<OpeningInfo | null | undefined>(undefined);
  const [fetchError, setFetchError] = useState(false);
  const requestId = useRef(0);

  const inOpeningWindow = ply < OPENING_MAX_PLY;

  const resolved: OpeningInfo | null | undefined =
    opening_data !== undefined ? opening_data : fetched;

  useEffect(() => {
    setFetchError(false);
    if (opening_data !== undefined) {
      setFetched(undefined);
      return;
    }
    if (!inOpeningWindow || !fen.trim()) {
      setFetched(undefined);
      return;
    }

    const cached = fetchedByFen.get(fen);
    if (cached) {
      setFetched(cached);
      return;
    }

    const id = ++requestId.current;
    const timer = window.setTimeout(() => {
      getOpeningByPosition(fen)
        .then((info) => {
          if (requestId.current !== id) return;
          if (hasUsefulOpeningContent(info)) {
            fetchedByFen.set(fen, info);
          }
          setFetched(info);
        })
        .catch(() => {
          if (requestId.current !== id) return;
          setFetchError(true);
          setFetched(null);
        });
    }, 350);

    return () => {
      window.clearTimeout(timer);
    };
  }, [opening_data, fen, inOpeningWindow]);

  const showLoading =
    opening_data === undefined && inOpeningWindow && fetched === undefined && !fetchError;

  const body = () => {
    if (!inOpeningWindow) {
      const last =
        positions && Array.isArray(positions) && positions.length > 0 ? findLastKnownBook(positions) : null;
      return (
        <div style={{ fontSize: 12, color: "#666", lineHeight: 1.45 }}>
          <p style={{ margin: 0 }}>
            Opening explorer is only used for the first {OPENING_MAX_PLY} half-moves (this position is past that
            window).
          </p>
          {last ? (
            <p style={{ margin: "8px 0 0 0" }}>
              Last known book opening was at ply <strong>{last.ply}</strong>:{" "}
              <span style={{ color: "#333", fontWeight: 600 }}>{openingTitle(last.data)}</span>
            </p>
          ) : null}
        </div>
      );
    }

    if (opening_data === null) {
      return (
        <p style={{ margin: 0, fontSize: 12, color: "#666", lineHeight: 1.45 }}>
          The server did not attach opening stats for this position (enrichment may be off, or the Lichess token is
          missing). Set <code style={{ fontSize: 11 }}>LICHESS_TOKEN</code> in the API <code style={{ fontSize: 11 }}>.env</code>{" "}
          and reload the game.
        </p>
      );
    }

    if (showLoading) {
      return <p style={{ margin: 0, fontSize: 12, color: "#666" }}>Loading opening stats…</p>;
    }

    if (fetchError) {
      return (
        <p style={{ margin: 0, fontSize: 12, color: "#c62828", lineHeight: 1.45 }}>
          Could not load opening stats. Check that the API is running and CORS allows this origin.
        </p>
      );
    }

    const data = resolved;
    if (data === undefined || data === null) {
      return (
        <p style={{ margin: 0, fontSize: 12, color: "#666", lineHeight: 1.45 }}>
          No opening book data for this position. The Lichess explorer requires a personal API token on the server (
          <code style={{ fontSize: 11 }}>LICHESS_TOKEN</code>).
        </p>
      );
    }

    if (!hasUsefulOpeningContent(data)) {
      return (
        <p style={{ margin: 0, fontSize: 12, color: "#666", lineHeight: 1.45 }}>
          Opening explorer returned no moves for this FEN (novelty, unsupported variant, or empty cache).
        </p>
      );
    }

    const { moves, isBook } = data;
    const title = openingTitle(data);
    const rows = moves.slice(0, MAX_MOVES_SHOWN);

    return (
      <>
        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", marginBottom: 8 }}>
          {isBook && (
            <span
              style={{
                fontSize: 11,
                fontWeight: 600,
                textTransform: "uppercase",
                letterSpacing: "0.04em",
                color: "#5d4037",
                background: "#efebe9",
                border: "1px solid #d7ccc8",
                borderRadius: 4,
                padding: "2px 6px",
              }}
              title="Position resembles established book lines in the explorer data."
            >
              Book
            </span>
          )}
        </div>
        <div style={{ fontSize: 13, color: "#333", marginBottom: 10, lineHeight: 1.35 }}>{title}</div>

        {rows.length === 0 ? (
          <p style={{ margin: 0, fontSize: 12, color: "#666" }}>No continuation statistics.</p>
        ) : (
          <div style={{ overflowX: "auto" }}>
            <table
              style={{
                width: "100%",
                borderCollapse: "collapse",
                fontSize: 12,
                background: "#fff",
                border: "1px solid #e0e0e0",
                borderRadius: 4,
              }}
            >
              <thead>
                <tr style={{ background: "#fafafa", color: "#555", textAlign: "left" }}>
                  <th style={{ padding: "6px 8px", fontWeight: 600 }}>Move</th>
                  <th style={{ padding: "6px 8px", fontWeight: 600 }}>
                    <abbr title={POP_TOOLTIP} style={{ cursor: "help", textDecoration: "underline dotted" }}>
                      Pop.
                    </abbr>
                  </th>
                  <th style={{ padding: "6px 8px", fontWeight: 600 }}>
                    <abbr title={WIN_TOOLTIP} style={{ cursor: "help", textDecoration: "underline dotted" }}>
                      Win%
                    </abbr>
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map((m) => (
                  <tr key={m.uci || m.san} style={{ borderTop: "1px solid #eee" }}>
                    <td style={{ padding: "5px 8px", fontWeight: 500 }}>
                      <span title={m.uci || undefined}>{m.san || m.uci}</span>
                    </td>
                    <td style={{ padding: "5px 8px", color: "#444" }} title={POP_TOOLTIP}>
                      {pct01(m.popularity)}
                    </td>
                    <td style={{ padding: "5px 8px", color: "#444" }} title={WIN_TOOLTIP}>
                      {pct01(m.winrate)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </>
    );
  };

  return (
    <div
      style={{
        marginTop: 14,
        paddingTop: 12,
        borderTop: "1px solid #ddd",
      }}
    >
      <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 8 }}>Opening book</div>
      {body()}
    </div>
  );
}
