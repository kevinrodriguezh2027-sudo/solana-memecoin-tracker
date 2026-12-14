"use client";

import { useId, useState } from "react";
import { cn } from "@/lib/utils";
import type { EquityPoint, TradingStats } from "@/hooks/use-trading";

interface Props {
  stats: TradingStats;
  curve: EquityPoint[];
  solUsd: number | null;
  liveApi: boolean;
  className?: string;
}

export function EquityCurvePanel({ stats, curve, solUsd, liveApi, className }: Props) {
  const gradId = useId().replace(/:/g, "");
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  const points = curve.length >= 2 ? curve : [
    { ts: 0, balance_sol: stats.starting_bankroll_sol, label: "Start" },
    { ts: 1, balance_sol: stats.starting_bankroll_sol + stats.total_pnl_sol, label: "Now" },
  ];

  const currentBal = stats.starting_bankroll_sol + stats.total_pnl_sol;
  const activePoint = hoverIdx !== null ? points[hoverIdx] : points[points.length - 1];
  const displayBal = activePoint?.balance_sol ?? currentBal;
  const deltaSol = displayBal - stats.starting_bankroll_sol;
  const deltaPct = stats.starting_bankroll_sol > 0 ? (deltaSol / stats.starting_bankroll_sol) * 100 : 0;
  const rising = deltaSol >= 0;

  const W = 560;
  const H = 136;
  const PAD_X = 8;
  const PAD_Y = 12;

  const values = points.map((p) => p.balance_sol);
  const rawMin = Math.min(...values, stats.starting_bankroll_sol);
  const rawMax = Math.max(...values, stats.starting_bankroll_sol);
  const pad = Math.max((rawMax - rawMin) * 0.18, 0.15);
  const min = rawMin - pad;
  const max = rawMax + pad;
  const span = max - min || 1;

  const xAt = (i: number) => PAD_X + (i / (points.length - 1)) * (W - PAD_X * 2);
  const yAt = (v: number) => PAD_Y + (1 - (v - min) / span) * (H - PAD_Y * 2);

  const linePath = points
    .map((p, i) => `${i === 0 ? "M" : "L"}${xAt(i).toFixed(1)},${yAt(p.balance_sol).toFixed(1)}`)
    .join(" ");
  const areaPath = `${linePath} L${xAt(points.length - 1).toFixed(1)},${H} L${xAt(0).toFixed(1)},${H} Z`;
  const baselineY = yAt(stats.starting_bankroll_sol);
  const stroke = rising ? "var(--positive)" : "var(--negative)";

  const activeIdx = hoverIdx !== null ? hoverIdx : points.length - 1;
  const activeX = xAt(activeIdx);
  const activeY = yAt(points[activeIdx]!.balance_sol);

  return (
    <section className={cn("flex flex-col rounded-md border bg-card", className)}>
      {/* Header row */}
      <div className="flex flex-wrap items-start justify-between gap-3 border-b px-3.5 py-2.5">
        <div>
          <div className="flex items-center gap-2">
            <span className="label">Account Balance</span>
            <span className="rounded-sm border bg-surface-raised px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">
              {stats.mode.toUpperCase()}
            </span>
            {!liveApi && (
              <span className="rounded-sm bg-highlight-soft px-1.5 py-0.5 font-mono text-[10px] text-highlight">
                SIMULATED
              </span>
            )}
          </div>
          <div className="mt-1 flex items-baseline gap-2.5">
            <span className="num text-2xl font-semibold tracking-tight text-foreground">
              {displayBal.toFixed(3)} <span className="text-sm font-normal text-muted-foreground">SOL</span>
            </span>
            <span className={cn("num text-xs font-medium", rising ? "text-positive" : "text-negative-text")}>
              {deltaSol >= 0 ? "+" : ""}{deltaSol.toFixed(3)} SOL ({deltaPct >= 0 ? "+" : ""}{deltaPct.toFixed(1)}%)
            </span>
            {solUsd && (
              <span className="num hidden text-xs text-faint sm:inline">
                ≈ ${(displayBal * solUsd).toLocaleString(undefined, { maximumFractionDigits: 0 })}
              </span>
            )}
          </div>
        </div>

        {/* Active hover point caption */}
        <div className="text-right">
          <div className="label">{hoverIdx !== null ? "Point" : "Live Mark"}</div>
          <div className="num mt-0.5 text-[11px] text-muted-foreground">{activePoint?.label}</div>
        </div>
      </div>

      {/* Smooth SVG Account Balance Line Graph */}
      <div className="relative px-2 pt-2 pb-1">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="h-[136px] w-full select-none overflow-visible"
          onMouseLeave={() => setHoverIdx(null)}
        >
          <defs>
            <linearGradient id={`eq-${gradId}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={stroke} stopOpacity="0.26" />
              <stop offset="100%" stopColor={stroke} stopOpacity="0" />
            </linearGradient>
          </defs>

          {/* Subtle horizontal reference grid */}
          {[0.25, 0.5, 0.75].map((r) => (
            <line
              key={r}
              x1={PAD_X}
              x2={W - PAD_X}
              y1={(PAD_Y + r * (H - PAD_Y * 2)).toFixed(1)}
              y2={(PAD_Y + r * (H - PAD_Y * 2)).toFixed(1)}
              stroke="var(--border)"
              strokeWidth="1"
            />
          ))}

          {/* Starting bankroll dashed reference */}
          <line
            x1={PAD_X}
            x2={W - PAD_X}
            y1={baselineY}
            y2={baselineY}
            stroke="var(--border-strong)"
            strokeDasharray="3 4"
            strokeWidth="1"
          />

          <path d={areaPath} fill={`url(#eq-${gradId})`} />
          <path
            d={linePath}
            fill="none"
            stroke={stroke}
            strokeWidth="1.75"
            strokeLinecap="round"
            strokeLinejoin="round"
          />

          {/* Crosshair + live dot */}
          <line x1={activeX} x2={activeX} y1={PAD_Y} y2={H - 2} stroke="var(--border-strong)" strokeWidth="1" strokeDasharray="2 3" />
          <circle cx={activeX} cy={activeY} r="3.5" fill={stroke} stroke="var(--card)" strokeWidth="1.5" />

          {/* Invisible hover columns for snappy point inspection */}
          {points.map((p, i) => {
            const segW = (W - PAD_X * 2) / Math.max(1, points.length - 1);
            return (
              <rect
                key={`${p.ts}-${i}`}
                x={Math.max(0, xAt(i) - segW / 2)}
                y={0}
                width={segW}
                height={H}
                fill="transparent"
                onMouseEnter={() => setHoverIdx(i)}
              />
            );
          })}
        </svg>
      </div>

      {/* ATHENS-style crisp 5-metric KPI strip */}
      <div className="grid grid-cols-2 divide-x divide-y border-t sm:grid-cols-5 sm:divide-y-0">
        <KpiCell
          label="Realized PnL"
          value={`${stats.realized_pnl_sol >= 0 ? "+" : ""}${stats.realized_pnl_sol.toFixed(3)} SOL`}
          tone={stats.realized_pnl_sol >= 0 ? "up" : "down"}
        />
        <KpiCell
          label="Unrealized"
          value={`${stats.unrealized_pnl_sol >= 0 ? "+" : ""}${stats.unrealized_pnl_sol.toFixed(3)} SOL`}
          tone={stats.unrealized_pnl_sol >= 0 ? "up" : "down"}
        />
        <KpiCell
          label="Win Rate"
          value={`${stats.win_rate_pct.toFixed(1)}%`}
          sub={`${stats.closed_positions} closed`}
        />
        <KpiCell
          label="Profit Factor"
          value={stats.profit_factor >= 99 ? "∞" : `${stats.profit_factor.toFixed(2)}x`}
          tone={stats.profit_factor >= 1.5 ? "up" : undefined}
        />
        <KpiCell
          label="24h PnL"
          value={`${stats.daily_pnl_sol >= 0 ? "+" : ""}${stats.daily_pnl_sol.toFixed(3)} SOL`}
          tone={stats.daily_pnl_sol >= 0 ? "up" : "down"}
        />
      </div>
    </section>
  );
}

function KpiCell({
  label,
  value,
  sub,
  tone,
}: {
  label: string;
  value: string;
  sub?: string;
  tone?: "up" | "down";
}) {
  return (
    <div className="px-3 py-2">
      <div className="label">{label}</div>
      <div
        className={cn(
          "num mt-0.5 text-xs font-semibold",
          tone === "up" ? "text-positive" : tone === "down" ? "text-negative-text" : "text-foreground",
        )}
      >
        {value}
      </div>
      {sub && <div className="num text-[10px] text-faint">{sub}</div>}
    </div>
  );
}
