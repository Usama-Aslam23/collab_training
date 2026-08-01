"use client";

import { cpToBarPercent, formatEvalCp, formatMate, mateToBarPercent } from "../eval";

export type EvalBarProps = {
  evalCp?: number | null;
  mateScore?: number | null;
  height?: number;
  missing?: boolean;
  className?: string;
};

export function EvalBar({
  evalCp,
  mateScore,
  height = 400,
  missing = false,
  className = "",
}: EvalBarProps) {
  const hasMate = mateScore != null && mateScore !== 0;
  const hasCp = evalCp != null && !hasMate;

  let percent = 50;
  let label: string;
  if (hasMate) {
    percent = mateToBarPercent(mateScore!);
    label = formatMate(mateScore!);
  } else if (hasCp) {
    percent = cpToBarPercent(evalCp!);
    label = formatEvalCp(evalCp!);
  } else if (missing) {
    label = "—";
  } else {
    label = "0.0";
  }

  const blackFlex = 100 - percent;
  const wrapClass = className ? `chess-eval-wrap ${className}` : "chess-eval-wrap";

  return (
    <div
      className={wrapClass}
      style={{ display: "flex", flexDirection: "column", alignItems: "center", flexShrink: 0 }}
    >
      <div
        className="chess-eval-bar"
        style={{ height, display: "flex", flexDirection: "column", overflow: "hidden" }}
        title={missing ? "No engine eval for this position" : label}
      >
        <div className="chess-eval-bar__black" style={{ flex: `${blackFlex} 1 0` }} />
        <div className="chess-eval-bar__white" style={{ flex: `${percent} 1 0` }} />
      </div>
      <span
        className="chess-eval-bar__caption"
        style={{ color: missing ? "var(--chess-eval-caption-muted, #888)" : undefined }}
      >
        {label}
      </span>
    </div>
  );
}
