"use client";

import type { ReactNode } from "react";
import { usePathname, useRouter } from "next/navigation";
import type { GameInsights, GamePhase, GamePositionAnalysis } from "@/lib/analysis-types";
import {
  PHASE_COLOR,
  PHASE_LABEL,
  TAG_COLOR,
  TAG_LABEL,
  formatMotifLabel,
  formatVariationLine,
  jumpMoveHref,
  openingStandingFromEval,
  phaseBoundaries,
  taggedMovesFromPositions,
} from "@/lib/insights-display";

type Props = {
  insights: GameInsights;
  insightsStatus?: string;
  positions?: GamePositionAnalysis[];
  /** From imported game metadata when insights lack an opening label (e.g. Chess.com sync). */
  openingFallback?: string | null;
  /** Linked platform username — used to pick which side's accuracy to highlight. */
  providerUsername?: string | null;
  whitePlayer?: string | null;
  blackPlayer?: string | null;
  onSelectMove?: (move: number) => void;
};

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="border-t pt-4 first:border-t-0 first:pt-0" style={{ borderColor: "var(--border)" }}>
      <h3 className="text-xs font-semibold uppercase tracking-wide" style={{ color: "var(--text-muted)" }}>
        {title}
      </h3>
      <div className="mt-2">{children}</div>
    </section>
  );
}

function PhaseTimeline({ segments }: { segments: { phase: GamePhase; from_move: number; to_move: number }[] }) {
  if (segments.length === 0) return null;
  const total = segments.reduce((s, seg) => s + Math.max(1, seg.to_move - seg.from_move + 1), 0);
  return (
    <div className="space-y-2">
      <div className="flex h-2 overflow-hidden rounded-full" style={{ background: "var(--border)" }}>
        {segments.map((seg) => {
          const span = Math.max(1, seg.to_move - seg.from_move + 1);
          const pct = (span / total) * 100;
          return (
            <div
              key={`${seg.phase}-${seg.from_move}`}
              title={`${PHASE_LABEL[seg.phase]}: moves ${seg.from_move}–${seg.to_move}`}
              style={{
                width: `${pct}%`,
                background: PHASE_COLOR[seg.phase],
                minWidth: seg.from_move === seg.to_move ? 4 : undefined,
              }}
            />
          );
        })}
      </div>
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs">
        {segments.map((seg) => (
          <li key={`${seg.phase}-${seg.from_move}`} className="flex items-center gap-1.5">
            <span
              className="inline-block h-2 w-2 shrink-0 rounded-full"
              style={{ background: PHASE_COLOR[seg.phase] }}
            />
            <span className="font-medium">{PHASE_LABEL[seg.phase]}</span>
            <span style={{ color: "var(--text-muted)" }}>
              moves {seg.from_move}–{seg.to_move}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function MoveLink({
  move,
  children,
  onSelectMove,
}: {
  move: number;
  children: ReactNode;
  onSelectMove?: (move: number) => void;
}) {
  const router = useRouter();
  const pathname = usePathname();

  if (onSelectMove) {
    return (
      <button
        type="button"
        className="text-left underline-offset-2 hover:underline"
        style={{ color: "var(--accent)" }}
        onClick={() => onSelectMove(move)}
      >
        {children}
      </button>
    );
  }

  return (
    <button
      type="button"
      className="text-left underline-offset-2 hover:underline"
      style={{ color: "var(--accent)" }}
      onClick={() => router.push(jumpMoveHref(pathname, move), { scroll: false })}
    >
      {children}
    </button>
  );
}

const EMPTY_PHASES: GameInsights["phases"] = {
  opening_end_move: 0,
  middlegame_start_move: null,
  endgame_start_move: null,
  opening_end_eval_cp: null,
  segments: [],
};

export function GameInsightsBar({
  insights,
  insightsStatus,
  positions = [],
  openingFallback,
  providerUsername,
  whitePlayer,
  blackPlayer,
  onSelectMove,
}: Props) {
  const { opening: openingInsight, mistakes, accuracy } = insights;
  const opening = {
    ...openingInsight,
    name: openingInsight.name || (openingFallback ?? "").trim() || openingInsight.name,
  };
  const phases = insights.phases ?? EMPTY_PHASES;
  const motifs = insights.tactical_motifs;
  const status = (insightsStatus || "").toLowerCase();
  const boundaries = phaseBoundaries({ ...insights, phases });
  const taggedMoves = taggedMovesFromPositions(positions);
  const variationText =
    opening.variation_line_san.length > 0 ? formatVariationLine(opening.variation_line_san) : null;

  const linked = (providerUsername || "").trim().toLowerCase();
  const userColor: "white" | "black" | null =
    linked && (whitePlayer || "").trim().toLowerCase() === linked
      ? "white"
      : linked && (blackPlayer || "").trim().toLowerCase() === linked
        ? "black"
        : null;
  const userAccuracy = userColor === "white" ? accuracy.white : userColor === "black" ? accuracy.black : null;
  const hasSideAccuracy = accuracy.white != null || accuracy.black != null;
  const openingStanding = openingStandingFromEval(boundaries.openingEndEvalCp, userColor);
  const openingStandingLabel =
    openingStanding === "equal"
      ? "Equal out of the opening"
      : openingStanding === "better"
        ? "Better out of the opening"
        : openingStanding === "worse"
          ? "Worse out of the opening"
          : null;
  const userEvalAtOpeningEnd =
    boundaries.openingEndEvalCp != null && userColor
      ? userColor === "white"
        ? boundaries.openingEndEvalCp
        : -boundaries.openingEndEvalCp
      : null;

  return (
    <div className="trainer-card mt-4 space-y-4 p-4 text-sm">
      {status === "processing" || status === "pending" ? (
        <p style={{ color: "var(--text-muted)" }}>Full game analysis in progress…</p>
      ) : status === "failed" ? (
        <p style={{ color: "var(--danger)" }}>Analysis failed. Try Re-analyze.</p>
      ) : status === "complete" ? (
        <p className="text-xs" style={{ color: "var(--text-muted)" }}>
          Game intelligence · insights v4
        </p>
      ) : null}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-lg border p-3" style={{ borderColor: "var(--border)", background: "var(--bg)" }}>
          <span className="text-xs uppercase" style={{ color: "var(--text-muted)" }}>
            Opening
          </span>
          {opening.name ? (
            <>
              <p className="mt-1 font-semibold leading-snug">
                {opening.name}
                {opening.eco ? (
                  <span className="font-normal" style={{ color: "var(--text-muted)" }}>
                    {" "}
                    ({opening.eco})
                  </span>
                ) : null}
              </p>
              {opening.book_exit_move != null ? (
                <p className="mt-1 text-xs" style={{ color: "var(--text-muted)" }}>
                  Left theory at move {opening.book_exit_move}
                  {opening.book_exit_san ? ` · ${opening.book_exit_san}` : ""}
                </p>
              ) : null}
              {boundaries.middlegameStart > 0 ? (
                <p className="mt-1 text-xs" style={{ color: "var(--text-muted)" }}>
                  Opening phase ends move {boundaries.openingEnd} · Middlegame from move{" "}
                  {boundaries.middlegameStart}
                </p>
              ) : null}
              {openingStandingLabel ? (
                <p className="mt-1 text-xs font-medium" style={{ color: "var(--text-muted)" }}>
                  {openingStandingLabel}
                  {userEvalAtOpeningEnd != null
                    ? ` (${userEvalAtOpeningEnd >= 0 ? "+" : ""}${userEvalAtOpeningEnd} cp)`
                    : null}
                </p>
              ) : null}
            </>
          ) : (
            <p className="mt-1" style={{ color: "var(--text-muted)" }}>
              —
            </p>
          )}
        </div>

        <div className="rounded-lg border p-3" style={{ borderColor: "var(--border)", background: "var(--bg)" }}>
          <span className="text-xs uppercase" style={{ color: "var(--text-muted)" }}>
            {userColor ? `Your accuracy (${userColor})` : "Accuracy"}
          </span>
          {userAccuracy != null ? (
            <>
              <p className="mt-1 text-2xl font-bold tabular-nums">{userAccuracy.toFixed(1)}%</p>
              <p className="text-xs tabular-nums" style={{ color: "var(--text-muted)" }}>
                White {accuracy.white != null ? `${accuracy.white.toFixed(1)}%` : "—"} · Black{" "}
                {accuracy.black != null ? `${accuracy.black.toFixed(1)}%` : "—"}
              </p>
            </>
          ) : hasSideAccuracy ? (
            <p className="mt-1 text-xs tabular-nums" style={{ color: "var(--text-muted)" }}>
              White {accuracy.white != null ? `${accuracy.white.toFixed(1)}%` : "—"} · Black{" "}
              {accuracy.black != null ? `${accuracy.black.toFixed(1)}%` : "—"}
            </p>
          ) : (
            <p className="mt-1" style={{ color: "var(--text-muted)" }}>
              —
            </p>
          )}
        </div>

        <div className="rounded-lg border p-3" style={{ borderColor: "var(--border)", background: "var(--bg)" }}>
          <span className="text-xs uppercase" style={{ color: "var(--text-muted)" }}>
            Mistakes
          </span>
          <p className="mt-1 tabular-nums">
            <span style={{ color: "var(--danger)" }}>{mistakes.blunders}</span>
            <span style={{ color: "var(--text-muted)" }}> blunders · </span>
            <span style={{ color: "#c2410c" }}>{mistakes.mistakes}</span>
            <span style={{ color: "var(--text-muted)" }}> mistakes · </span>
            <span style={{ color: "var(--warn)" }}>{mistakes.inaccuracies}</span>
            <span style={{ color: "var(--text-muted)" }}> inaccuracies</span>
          </p>
        </div>

        <div className="rounded-lg border p-3" style={{ borderColor: "var(--border)", background: "var(--bg)" }}>
          <span className="text-xs uppercase" style={{ color: "var(--text-muted)" }}>
            Tactical motifs
          </span>
          {motifs && motifs.themed_move_count > 0 ? (
            <>
              <p className="mt-1 font-semibold tabular-nums">{motifs.themed_move_count} themed moves</p>
              <p className="text-xs" style={{ color: "var(--text-muted)" }}>
                {motifs.top_motifs
                  .slice(0, 4)
                  .map((m) => `${formatMotifLabel(m.motif)} (${m.count}×)`)
                  .join(" · ")}
              </p>
            </>
          ) : (
            <p className="mt-1 text-xs" style={{ color: "var(--text-muted)" }}>
              None detected
            </p>
          )}
        </div>
      </div>

      {variationText ? (
        <Section title="Opening variation">
          <p className="font-mono text-xs leading-relaxed">{variationText}</p>
        </Section>
      ) : null}

      <Section title="Game phases">
        <p className="mb-2 text-xs" style={{ color: "var(--text-muted)" }}>
          Opening through move {boundaries.openingEnd} · Middlegame from move {boundaries.middlegameStart}
          {boundaries.endgameStart != null
            ? ` · Endgame from move ${boundaries.endgameStart}`
            : " · No endgame segment"}
        </p>
        <PhaseTimeline segments={phases.segments} />
      </Section>

      {taggedMoves.length > 0 ? (
        <Section title="Mistake moves">
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr style={{ color: "var(--text-muted)" }}>
                  <th className="py-1 pr-3 text-left font-medium">Move</th>
                  <th className="py-1 pr-3 text-left font-medium">SAN</th>
                  <th className="py-1 pr-3 text-left font-medium">Quality</th>
                  <th className="py-1 pr-3 text-left font-medium">Loss</th>
                  <th className="py-1 pr-3 text-left font-medium">Phase</th>
                  <th className="py-1 text-left font-medium">Motifs</th>
                </tr>
              </thead>
              <tbody>
                {taggedMoves.map((row) => (
                  <tr key={row.ply} className="border-t" style={{ borderColor: "var(--border)" }}>
                    <td className="py-1.5 pr-3 tabular-nums">
                      <MoveLink move={row.move} onSelectMove={onSelectMove}>
                        {row.move}
                      </MoveLink>
                    </td>
                    <td className="py-1.5 pr-3 font-medium">{row.san}</td>
                    <td
                      className="py-1.5 pr-3 font-semibold"
                      style={{ color: row.tag ? TAG_COLOR[row.tag] : "var(--text)" }}
                    >
                      {row.tag ? TAG_LABEL[row.tag] : "—"}
                    </td>
                    <td className="py-1.5 pr-3 tabular-nums" style={{ color: "var(--text-muted)" }}>
                      {row.cpLoss != null ? `${row.cpLoss} cp` : "—"}
                    </td>
                    <td className="py-1.5 pr-3 capitalize" style={{ color: "var(--text-muted)" }}>
                      {row.phase ?? "—"}
                    </td>
                    <td className="py-1.5" style={{ color: "var(--text-muted)" }}>
                      {row.motifs.length > 0 ? row.motifs.map(formatMotifLabel).join(", ") : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      ) : null}

      {motifs && (motifs.highlights.length > 0 || motifs.top_motifs.length > 0) ? (
        <Section title="Tactical highlights">
          {motifs.top_motifs.length > 0 ? (
            <div className="mb-3 flex flex-wrap gap-2">
              {motifs.top_motifs.map((m) => (
                <span
                  key={m.motif}
                  className="rounded-md border px-2 py-1 text-xs font-medium"
                  style={{ borderColor: "var(--border)", background: "var(--bg-elevated)" }}
                >
                  {formatMotifLabel(m.motif)} ×{m.count}
                </span>
              ))}
            </div>
          ) : null}
          {motifs.highlights.length > 0 ? (
            <ul className="space-y-2 text-xs">
              {motifs.highlights.map((h) => (
                <li
                  key={`${h.move}-${h.san}-${h.motifs.join()}`}
                  className="flex flex-wrap items-baseline gap-x-2 gap-y-1 rounded-md border px-2 py-1.5"
                  style={{ borderColor: "var(--border)" }}
                >
                  <MoveLink move={h.move} onSelectMove={onSelectMove}>
                    <span className="font-semibold">Move {h.move}</span>
                  </MoveLink>
                  {h.san ? <span className="font-medium">{h.san}</span> : null}
                  <span style={{ color: "var(--text-muted)" }}>
                    {h.motifs.map(formatMotifLabel).join(" · ")}
                  </span>
                  {h.tag_type ? (
                    <span
                      className="font-medium capitalize"
                      style={{ color: TAG_COLOR[h.tag_type] ?? "var(--text)" }}
                    >
                      {h.tag_type}
                    </span>
                  ) : null}
                </li>
              ))}
            </ul>
          ) : null}
        </Section>
      ) : status === "complete" ? (
        <p className="text-xs" style={{ color: "var(--text-muted)" }}>
          No tactical motifs detected. Run analysis once to extract motifs (cached afterward).
        </p>
      ) : null}
    </div>
  );
}
