"use client";

import { useCallback, useId, useMemo, useRef, useState } from "react";
import type { GamePositionAnalysis } from "@/lib/analysis-types";
import {
  evalGraphPointsFromPositions,
  evalGraphYDomain,
  type EvalGraphPoint,
} from "@/lib/eval-graph";
import { TAG_COLOR } from "@/lib/insights-display";
import { plyToMoveNumber } from "@/lib/move-numbers";

type Props = {
  positions: GamePositionAnalysis[];
  maxPly: number;
  selectedPly: number;
  onSelectPly: (ply: number) => void;
};

const W = 640;
const H = 112;
const PAD = { top: 8, right: 8, bottom: 22, left: 36 };

function xForPly(ply: number, maxPly: number, innerW: number): number {
  if (maxPly <= 0) return PAD.left;
  return PAD.left + (ply / maxPly) * innerW;
}

function yForPawns(pawns: number, domain: number, innerH: number): number {
  const mid = PAD.top + innerH / 2;
  const scale = innerH / (2 * domain);
  return mid - pawns * scale;
}

function buildSegments(points: EvalGraphPoint[], maxPly: number, domain: number): string[] {
  const innerW = W - PAD.left - PAD.right;
  const innerH = H - PAD.top - PAD.bottom;
  const paths: string[] = [];
  let segment: EvalGraphPoint[] = [];

  const flush = () => {
    if (segment.length < 2) {
      segment = [];
      return;
    }
    const d = segment
      .map((p, i) => {
        const x = xForPly(p.ply, maxPly, innerW);
        const y = yForPawns(p.pawns, domain, innerH);
        return `${i === 0 ? "M" : "L"} ${x.toFixed(2)} ${y.toFixed(2)}`;
      })
      .join(" ");
    paths.push(d);
    segment = [];
  };

  for (let ply = 0; ply <= maxPly; ply++) {
    const pt = points.find((p) => p.ply === ply);
    if (pt) segment.push(pt);
    else flush();
  }
  flush();
  return paths;
}

function buildAreaPath(points: EvalGraphPoint[], maxPly: number, domain: number): string | null {
  if (points.length < 2) return null;
  const innerW = W - PAD.left - PAD.right;
  const innerH = H - PAD.top - PAD.bottom;
  const mid = PAD.top + innerH / 2;

  const line = points
    .map((p, i) => {
      const x = xForPly(p.ply, maxPly, innerW);
      const y = yForPawns(p.pawns, domain, innerH);
      return `${i === 0 ? "M" : "L"} ${x.toFixed(2)} ${y.toFixed(2)}`;
    })
    .join(" ");

  const last = points[points.length - 1]!;
  const first = points[0]!;
  const xEnd = xForPly(last.ply, maxPly, innerW);
  const xStart = xForPly(first.ply, maxPly, innerW);
  return `${line} L ${xEnd.toFixed(2)} ${mid.toFixed(2)} L ${xStart.toFixed(2)} ${mid.toFixed(2)} Z`;
}

export function GameEvalGraph({ positions, maxPly, selectedPly, onSelectPly }: Props) {
  const svgRef = useRef<SVGSVGElement>(null);
  const clipId = useId();
  const [hoverPly, setHoverPly] = useState<number | null>(null);

  const points = useMemo(() => evalGraphPointsFromPositions(positions), [positions]);
  const domain = useMemo(() => evalGraphYDomain(points), [points]);
  const linePaths = useMemo(() => buildSegments(points, maxPly, domain), [points, maxPly, domain]);
  const areaPath = useMemo(() => buildAreaPath(points, maxPly, domain), [points, maxPly, domain]);

  const innerW = W - PAD.left - PAD.right;
  const innerH = H - PAD.top - PAD.bottom;
  const midY = PAD.top + innerH / 2;

  const tickMoves = useMemo(() => {
    const lastMove = plyToMoveNumber(maxPly) ?? 1;
    const ticks: number[] = [1];
    if (lastMove > 20) ticks.push(Math.floor(lastMove / 4), Math.floor(lastMove / 2), Math.floor((3 * lastMove) / 4));
    else if (lastMove > 4) ticks.push(Math.ceil(lastMove / 2));
    if (lastMove > 1 && !ticks.includes(lastMove)) ticks.push(lastMove);
    return [...new Set(ticks)].sort((a, b) => a - b);
  }, [maxPly]);

  const markerPoints = useMemo(
    () =>
      points.filter(
        (p) => p.tag === "blunder" || p.tag === "mistake" || p.tag === "inaccuracy",
      ),
    [points],
  );

  const activePly = hoverPly ?? selectedPly;
  const activePoint = points.find((p) => p.ply === activePly);

  const plyFromClientX = useCallback(
    (clientX: number) => {
      const svg = svgRef.current;
      if (!svg || maxPly <= 0) return 0;
      const rect = svg.getBoundingClientRect();
      const rel = (clientX - rect.left) / rect.width;
      const x = rel * W;
      const innerX = Math.max(0, Math.min(innerW, x - PAD.left));
      return Math.round((innerX / innerW) * maxPly);
    },
    [innerW, maxPly],
  );

  const onPointer = useCallback(
    (clientX: number) => {
      const ply = plyFromClientX(clientX);
      setHoverPly(ply);
    },
    [plyFromClientX],
  );

  if (maxPly <= 0 || points.length === 0) {
    return (
      <p className="text-sm" style={{ color: "var(--text-muted)" }}>
        No engine evaluations yet — run analysis to see the eval graph.
      </p>
    );
  }

  return (
    <div className="w-full">
      <div className="mb-2 flex items-baseline justify-between gap-2">
        <h3 className="text-sm font-semibold">Evaluation</h3>
        {activePoint ? (
          <span className="text-xs tabular-nums" style={{ color: "var(--text-muted)" }}>
            {plyToMoveNumber(activePoint.ply) != null
              ? `Move ${plyToMoveNumber(activePoint.ply)} · `
              : ""}
            {activePoint.pawns > 0 ? "+" : ""}
            {activePoint.pawns.toFixed(1)}
          </span>
        ) : null}
      </div>
      <div
        className="trainer-card w-full overflow-hidden rounded-lg border p-2"
        style={{ borderColor: "var(--border)", touchAction: "none" }}
      >
        <svg
          ref={svgRef}
          viewBox={`0 0 ${W} ${H}`}
          className="block h-auto w-full cursor-crosshair select-none"
          role="img"
          aria-label="Engine evaluation by move"
          onMouseMove={(e) => onPointer(e.clientX)}
          onMouseLeave={() => setHoverPly(null)}
          onClick={(e) => onSelectPly(plyFromClientX(e.clientX))}
        >
          <defs>
            <clipPath id={clipId}>
              <rect x={PAD.left} y={PAD.top} width={innerW} height={innerH} />
            </clipPath>
          </defs>

          {/* Y-axis labels */}
          <text x={4} y={PAD.top + 4} fontSize={9} fill="var(--text-muted)">
            +{domain}
          </text>
          <text x={4} y={midY + 3} fontSize={9} fill="var(--text-muted)">
            0
          </text>
          <text x={4} y={PAD.top + innerH} fontSize={9} fill="var(--text-muted)">
            −{domain}
          </text>

          <g clipPath={`url(#${clipId})`}>
            {/* Zero line */}
            <line
              x1={PAD.left}
              y1={midY}
              x2={PAD.left + innerW}
              y2={midY}
              stroke="var(--border)"
              strokeWidth={1}
            />

            {areaPath ? (
              <path d={areaPath} fill="var(--accent)" fillOpacity={0.12} stroke="none" />
            ) : null}

            {linePaths.map((d, i) => (
              <path
                key={i}
                d={d}
                fill="none"
                stroke="var(--accent)"
                strokeWidth={2}
                strokeLinejoin="round"
                strokeLinecap="round"
              />
            ))}

            {markerPoints.map((p) => {
              const x = xForPly(p.ply, maxPly, innerW);
              const y = yForPawns(p.pawns, domain, innerH);
              const color = p.tag && TAG_COLOR[p.tag] ? TAG_COLOR[p.tag] : "var(--warn)";
              return (
                <circle
                  key={p.ply}
                  cx={x}
                  cy={y}
                  r={3.5}
                  fill={color}
                  stroke="var(--bg-elevated)"
                  strokeWidth={1}
                />
              );
            })}
          </g>

          {/* Current / hover ply */}
          {activePly >= 0 ? (
            <line
              x1={xForPly(activePly, maxPly, innerW)}
              y1={PAD.top}
              x2={xForPly(activePly, maxPly, innerW)}
              y2={PAD.top + innerH}
              stroke="var(--text)"
              strokeWidth={1}
              strokeOpacity={0.35}
              pointerEvents="none"
            />
          ) : null}

          {tickMoves.map((move) => {
            const ply = move * 2;
            const x = xForPly(Math.min(ply, maxPly), maxPly, innerW);
            return (
              <g key={move}>
                <line
                  x1={x}
                  y1={PAD.top + innerH}
                  x2={x}
                  y2={PAD.top + innerH + 4}
                  stroke="var(--border)"
                  strokeWidth={1}
                />
                <text
                  x={x}
                  y={H - 4}
                  textAnchor="middle"
                  fontSize={9}
                  fill="var(--text-muted)"
                >
                  {move}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
      <p className="mt-1 text-xs" style={{ color: "var(--text-muted)" }}>
        White advantage above · click or hover to jump
      </p>
    </div>
  );
}
