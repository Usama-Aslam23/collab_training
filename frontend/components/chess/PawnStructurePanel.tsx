"use client";

import { useEffect, useRef, useState } from "react";
import { getPawnStructureByPosition, type PawnStructureAnalyze } from "@/lib/api";

const cache = new Map<string, PawnStructureAnalyze | null>();

function cacheKey(fen: string, query: string | undefined): string {
  return `${fen}::${query ?? ""}`;
}

function excerptPreview(text: string, max = 520): string {
  const t = text.trim();
  if (t.length <= max) return t;
  return `${t.slice(0, max - 1)}…`;
}

interface PawnStructurePanelProps {
  fen: string;
  query?: string | null;
}

export default function PawnStructurePanel({ fen, query }: PawnStructurePanelProps) {
  const [data, setData] = useState<PawnStructureAnalyze | null | undefined>(undefined);
  const [err, setErr] = useState(false);
  const requestId = useRef(0);

  useEffect(() => {
    const key = cacheKey(fen, query ?? undefined);
    if (cache.has(key)) {
      setData(cache.get(key) ?? null);
      setErr(false);
      return;
    }

    let cancelled = false;
    const id = ++requestId.current;
    setErr(false);
    setData(undefined);

    void getPawnStructureByPosition(fen, query).then((payload) => {
      if (cancelled || id !== requestId.current) return;
      cache.set(key, payload);
      setData(payload);
      if (!payload) setErr(true);
    });

    return () => {
      cancelled = true;
    };
  }, [fen, query]);

  if (err) {
    return (
      <p style={{ fontSize: 12, color: "#666", marginTop: 12 }}>
        Pawn structure unavailable (API on port 8001).
      </p>
    );
  }

  if (data === undefined) {
    return (
      <p style={{ fontSize: 12, color: "#666", marginTop: 12 }}>
        Loading pawn structure…
      </p>
    );
  }

  if (!data || data.structure_count === 0) {
    return (
      <div style={{ marginTop: 12, fontSize: 12, color: "#666" }}>
        <div style={{ fontWeight: 600, marginBottom: 4, color: "#333" }}>Pawn structure</div>
        <div>No recognized pawn structure for this position.</div>
      </div>
    );
  }

  const primary = data.primary_structure;
  const top = data.structures[0];
  const excerpt =
    top?.theory_excerpt?.trim() ||
    data.structure_context_for_agent?.trim() ||
    null;

  return (
    <div style={{ marginTop: 12, paddingTop: 8, borderTop: "1px solid #ddd" }}>
      <div style={{ fontWeight: 600, marginBottom: 6 }}>Pawn structure</div>
      {(primary?.name || primary?.id) && (
        <div style={{ fontSize: 13, fontWeight: 600, marginBottom: 4 }}>
          {primary.name ?? primary.id}
          {top?.confidence != null ? (
            <span style={{ fontWeight: 400, color: "#666", marginLeft: 8, fontSize: 12 }}>
              {Math.round(top.confidence * 100)}% match
            </span>
          ) : null}
        </div>
      )}
      {data.structures.length > 1 && (
        <div style={{ fontSize: 12, color: "#666", marginBottom: 6 }}>
          Also:{" "}
          {data.structures
            .slice(1, 3)
            .map((s) => s.name ?? s.id)
            .filter(Boolean)
            .join(", ")}
        </div>
      )}
      {excerpt ? (
        <p style={{ fontSize: 12, lineHeight: 1.45, color: "#333", margin: 0 }}>
          {excerptPreview(excerpt)}
        </p>
      ) : null}
    </div>
  );
}
