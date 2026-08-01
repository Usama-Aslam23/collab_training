"use client";

import { useEffect, useRef, useState } from "react";
import { fetchPawnStructure, type PawnStructureAnalyze } from "@/lib/analysis-api";

const cache = new Map<string, PawnStructureAnalyze | null>();

function cacheKey(fen: string, query: string | undefined): string {
  return `${fen}::${query ?? ""}`;
}

function excerptPreview(text: string, max = 520): string {
  const t = text.trim();
  if (t.length <= max) return t;
  return `${t.slice(0, max - 1)}…`;
}

type Props = {
  fen: string;
  /** Focus for structure RAG (e.g. middlegame plans). */
  query?: string | null;
  title?: string;
};

export function PawnStructurePanel({ fen, query, title = "Pawn structure" }: Props) {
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

    void fetchPawnStructure(fen, query).then((payload) => {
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
      <p className="text-xs" style={{ color: "var(--text-muted)" }}>
        Pawn structure unavailable (start platform API on port 8000).
      </p>
    );
  }

  if (data === undefined) {
    return (
      <p className="text-xs" style={{ color: "var(--text-muted)" }}>
        Loading pawn structure…
      </p>
    );
  }

  if (!data || data.structure_count === 0) {
    return (
      <div className="space-y-1 text-xs" style={{ color: "var(--text-muted)" }}>
        <p className="text-xs font-semibold uppercase tracking-wide">{title}</p>
        <p>No recognized pawn structure for this position.</p>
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
    <div className="space-y-2 text-sm">
      <p className="text-xs font-semibold uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
        {title}
      </p>
      {primary?.name || primary?.id ? (
        <p className="font-medium">
          {primary.name ?? primary.id}
          {top?.confidence != null ? (
            <span className="ml-2 text-xs font-normal" style={{ color: "var(--text-muted)" }}>
              {Math.round(top.confidence * 100)}% match
            </span>
          ) : null}
        </p>
      ) : null}
      {data.structures.length > 1 ? (
        <p className="text-xs" style={{ color: "var(--text-muted)" }}>
          Also:{" "}
          {data.structures
            .slice(1, 3)
            .map((s) => s.name ?? s.id)
            .filter(Boolean)
            .join(", ")}
        </p>
      ) : null}
      {excerpt ? (
        <p className="text-xs leading-relaxed" style={{ color: "var(--text)" }}>
          {excerptPreview(excerpt)}
        </p>
      ) : null}
    </div>
  );
}
