"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { InsightsFilterBar } from "@/components/insights/InsightsFilterBar";
import { InsightsStudyQueue } from "@/components/insights/InsightsStudyQueue";
import { InsightsSummaryCards } from "@/components/insights/InsightsSummaryCards";
import { MissedMotifsPanel } from "@/components/insights/MissedMotifsPanel";
import { OpeningTreeTable } from "@/components/insights/OpeningTreeTable";
import { StructuresTable } from "@/components/insights/StructuresTable";
import { fetchPlayerDataQuery, rebuildIntelligenceSnapshots } from "@/lib/api";
import {
  DEFAULT_INSIGHTS_FILTERS,
  filtersToQuerySpec,
  insightsFiltersToSearchParams,
  parseInsightsSearchParams,
  scopeLabel,
  type InsightsFilters,
} from "@/lib/insights-filters";
import type { InsightsColorSlice, PlayerDataQueryResponse } from "@/lib/insights-types";
import { useStudyClientId } from "@/lib/use-study-client-id";

type ColorTab = "white" | "black";

function ColorSection({
  label,
  slice,
}: {
  label: string;
  slice: InsightsColorSlice | undefined;
}) {
  if (!slice || slice.games_matched === 0) {
    return (
      <p className="text-sm" style={{ color: "var(--text-muted)" }}>
        No games as {label.toLowerCase()} in this window.
      </p>
    );
  }

  return (
    <div className="space-y-8">
      <section>
        <h3 className="mb-3 text-sm font-semibold uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
          Openings
        </h3>
        <OpeningTreeTable rows={slice.opening_tree ?? []} />
      </section>

      <section>
        <h3 className="mb-3 text-sm font-semibold uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
          Pawn structures
        </h3>
        <StructuresTable rows={slice.by_structure ?? []} />
      </section>

      <section>
        <h3 className="mb-3 text-sm font-semibold uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
          Missed tactical motifs
        </h3>
        <MissedMotifsPanel
          motifs={slice.missed_motifs ?? []}
          byStructure={slice.motifs_by_structure}
        />
      </section>
    </div>
  );
}

export default function InsightsPage() {
  const clientId = useStudyClientId();
  const router = useRouter();
  const searchParams = useSearchParams();

  const [draft, setDraft] = useState<InsightsFilters>(DEFAULT_INSIGHTS_FILTERS);
  const [applied, setApplied] = useState<InsightsFilters>(DEFAULT_INSIGHTS_FILTERS);
  const [data, setData] = useState<PlayerDataQueryResponse | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [rebuilding, setRebuilding] = useState(false);
  const [colorTab, setColorTab] = useState<ColorTab>("white");
  const [hydrated, setHydrated] = useState(false);

  useEffect(() => {
    const parsed = parseInsightsSearchParams(searchParams);
    setDraft(parsed);
    setApplied(parsed);
    setHydrated(true);
  }, [searchParams]);

  const load = useCallback(
    async (filters: InsightsFilters) => {
      if (!clientId) return;
      setLoading(true);
      setErr(null);
      try {
        const spec = filtersToQuerySpec(filters);
        const result = await fetchPlayerDataQuery(clientId, spec);
        setData(result);
      } catch (e: unknown) {
        setErr(e instanceof Error ? e.message : "Failed to load insights");
        setData(null);
      } finally {
        setLoading(false);
      }
    },
    [clientId],
  );

  useEffect(() => {
    if (!hydrated || !clientId) return;
    void load(applied);
  }, [hydrated, clientId, applied, load]);

  const applyFilters = () => {
    const params = insightsFiltersToSearchParams(draft);
    router.replace(`/insights?${params.toString()}`);
    setApplied(draft);
  };

  const onRebuild = async () => {
    if (!clientId) return;
    setRebuilding(true);
    try {
      await rebuildIntelligenceSnapshots(clientId, Math.min(applied.limit, 200));
      await load(applied);
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Snapshot rebuild failed");
    } finally {
      setRebuilding(false);
    }
  };

  const slices = data?.slices;
  const primary = slices?.all ?? slices?.white;
  const matched = primary?.games_matched ?? 0;
  const scanned = data?.games_scanned ?? 0;
  const pending = data?.player_report?.pending_snapshot ?? 0;
  const studyQueue = data?.player_report?.study_queue ?? [];
  const displayScope =
    data?.spec_applied?.scope_label ?? scopeLabel(applied);

  const whiteSlice = slices?.white;
  const blackSlice = slices?.black;

  const tabSlice = useMemo(
    () => (colorTab === "white" ? whiteSlice : blackSlice),
    [colorTab, whiteSlice, blackSlice],
  );

  return (
    <div className="trainer-animate-in mx-auto max-w-5xl px-4 py-10">
      <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Insights</h1>
          <p className="mt-1 text-sm" style={{ color: "var(--text-muted)" }}>
            Library stats from analyzed games — filter, drill into openings, structures, and motifs.
          </p>
        </div>
        <Link href="/games" className="trainer-btn trainer-btn--ghost text-sm">
          Manage games →
        </Link>
      </div>

      <InsightsFilterBar
        draft={draft}
        onChange={setDraft}
        onApply={applyFilters}
        loading={loading}
      />

      {err ? (
        <p className="trainer-card mt-4 px-4 py-3 text-sm" style={{ color: "var(--danger)" }}>
          {err}
        </p>
      ) : null}

      {loading && !data ? (
        <p className="mt-8 text-sm" style={{ color: "var(--text-muted)" }}>
          Loading insights…
        </p>
      ) : null}

      {data ? (
        <div className="mt-6 space-y-8">
          <InsightsSummaryCards
            scopeLabel={displayScope}
            matched={matched}
            scanned={scanned}
            pendingSnapshots={pending}
            overall={primary?.overall}
            onRebuild={pending > 0 ? onRebuild : undefined}
            rebuilding={rebuilding}
          />

          {matched === 0 ? (
            <div className="trainer-card px-4 py-8 text-center text-sm" style={{ color: "var(--text-muted)" }}>
              No games match these filters.{" "}
              <Link href="/games" style={{ color: "var(--accent)" }}>
                Sync and analyze games
              </Link>{" "}
              or loosen filters above.
            </div>
          ) : (
            <>
              <div className="flex gap-2 border-b" style={{ borderColor: "var(--border)" }}>
                {(["white", "black"] as const).map((tab) => {
                  const slice = tab === "white" ? whiteSlice : blackSlice;
                  const n = slice?.games_matched ?? 0;
                  const active = colorTab === tab;
                  return (
                    <button
                      key={tab}
                      type="button"
                      className="px-4 py-2 text-sm font-medium capitalize"
                      style={{
                        color: active ? "var(--accent)" : "var(--text-muted)",
                        borderBottom: active ? "2px solid var(--accent)" : "2px solid transparent",
                        marginBottom: -1,
                      }}
                      onClick={() => setColorTab(tab)}
                    >
                      As {tab}{" "}
                      <span className="tabular-nums" style={{ color: "var(--text-muted)" }}>
                        ({n})
                      </span>
                    </button>
                  );
                })}
              </div>

              <ColorSection label={colorTab} slice={tabSlice} />
            </>
          )}

          <section>
            <h2 className="mb-3 text-lg font-semibold">Study queue</h2>
            <p className="mb-4 text-sm" style={{ color: "var(--text-muted)" }}>
              Critical moments and repertoire gaps from this window.
            </p>
            <InsightsStudyQueue items={studyQueue} />
          </section>
        </div>
      ) : null}

      {!clientId ? (
        <p className="mt-8 text-sm" style={{ color: "var(--text-muted)" }}>
          Waiting for client id…
        </p>
      ) : null}
    </div>
  );
}
