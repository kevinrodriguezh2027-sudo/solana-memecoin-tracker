"use client";

import { OctagonAlert, Power, ShieldCheck } from "lucide-react";
import { cn } from "@/lib/utils";
import { price } from "@/lib/format";
import type { TradingStats } from "@/hooks/use-trading";
import type { Snapshot, SourceStatus, TrackerSource } from "@/lib/types";

const DOT: Record<SourceStatus["state"], string> = {
  online: "bg-positive",
  degraded: "bg-muted-foreground",
  offline: "bg-negative",
};

interface Props {
  data: Snapshot | null;
  kind: TrackerSource["kind"] | null;
  connected: boolean;
  stats: TradingStats;
  liveApi: boolean;
  onToggleKillSwitch: () => void;
  onOpenSettings: () => void;
}

export function TopBar({
  data,
  kind,
  connected,
  stats,
  liveApi,
  onToggleKillSwitch,
  onOpenSettings,
}: Props) {
  const sources = data?.config.sources ?? [];
  const down = sources.filter((x) => x.state !== "online");
  const worst: SourceStatus["state"] = down.some((x) => x.state === "offline")
    ? "offline"
    : down.length
      ? "degraded"
      : "online";

  return (
    <header className="flex min-h-12 shrink-0 flex-wrap items-center gap-x-4 gap-y-1.5 border-b bg-card px-3.5 py-1.5 pt-[max(0.375rem,env(safe-area-inset-top))]">
      {/* Brand mark */}
      <div className="flex items-center gap-2.5">
        <span className="inline-flex size-6 items-center justify-center rounded-sm border border-border-strong bg-surface-raised font-mono text-[11px] font-bold text-highlight">
          S
        </span>
        <div className="flex items-baseline gap-2">
          <h1 className="text-sm font-semibold tracking-[-0.02em] text-foreground">SOLANA ALPHA</h1>
          <span className="hidden font-mono text-[10px] tracking-wider text-faint sm:inline">
            ANTI-RUG · KOL WATCHDOG
          </span>
        </div>
      </div>

      {/* Engine mode + live status */}
      <div className="flex items-center gap-2">
        <span
          className={cn(
            "inline-flex items-center gap-1.5 rounded-sm border px-2 py-0.5 font-mono text-[10px] font-medium",
            stats.mode === "live"
              ? "border-negative/50 bg-negative-soft text-negative-text"
              : "border-highlight/30 bg-highlight-soft text-highlight",
          )}
        >
          <span
            className={cn(
              "size-1.5 rounded-full",
              liveApi || (kind === "bot" && connected) ? "bg-positive" : "bg-highlight",
            )}
          />
          {stats.mode === "live" ? "LIVE EXECUTION" : "PAPER ENGINE"}
        </span>

        {stats.armed_kol_watches > 0 && (
          <span className="hidden items-center gap-1 rounded-sm border border-positive/30 bg-positive-soft px-2 py-0.5 font-mono text-[10px] text-positive md:inline-flex">
            <ShieldCheck className="size-3" strokeWidth={2} />
            {stats.armed_kol_watches} KOL GUARDED
          </span>
        )}
      </div>

      {/* Right controls */}
      <div className="ml-auto flex items-center gap-3 text-xs">
        <span className="hidden text-muted-foreground sm:inline">
          SOL <span className="num font-medium text-foreground">{price(data?.solUsd)}</span>
        </span>

        <button
          type="button"
          onClick={onToggleKillSwitch}
          aria-pressed={!stats.kill_switch}
          className={cn(
            "inline-flex h-7 items-center gap-1.5 rounded-sm border px-2.5 font-mono text-[10.5px] font-semibold transition-colors",
            stats.kill_switch
              ? "border-negative/60 bg-negative-soft text-negative-text hover:bg-negative hover:text-background"
              : "border-positive/50 bg-positive-soft text-positive hover:bg-positive hover:text-background",
          )}
        >
          {stats.kill_switch ? (
            <>
              <OctagonAlert className="size-3" strokeWidth={2} />
              BOT OFF
            </>
          ) : (
            <>
              <Power className="size-3" strokeWidth={2} />
              BOT ON
            </>
          )}
        </button>

        <button
          type="button"
          onClick={onOpenSettings}
          className="flex h-7 items-center gap-1.5 rounded-sm border border-border-strong bg-surface-raised px-2.5 text-muted-foreground transition-colors hover:text-foreground"
        >
          {sources.length > 0 && <span className={cn("size-1.5 rounded-full", DOT[worst])} />}
          Settings
        </button>
      </div>
    </header>
  );
}
