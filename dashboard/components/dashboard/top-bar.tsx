"use client";

import { cn } from "@/lib/utils";
import { price } from "@/lib/format";
import type { Snapshot, SourceStatus, TrackerSource } from "@/lib/types";

const DOT: Record<SourceStatus["state"], string> = {
  online: "bg-positive",
  degraded: "bg-muted-foreground",
  offline: "bg-negative",
};

export function TopBar({ data, kind, connected, onOpenSettings }: { data: Snapshot | null; kind: TrackerSource["kind"] | null; connected: boolean; onOpenSettings: () => void }) {
  const sources = data?.config.sources ?? [];
  const down = sources.filter((x) => x.state !== "online");
  const worst: SourceStatus["state"] = down.some((x) => x.state === "offline") ? "offline" : down.length ? "degraded" : "online";
  return (
    <header className="flex min-h-11 shrink-0 flex-wrap items-center gap-x-5 gap-y-1 border-b bg-card px-3 py-1.5 pt-[max(0.375rem,env(safe-area-inset-top))]">
      <div className="flex items-baseline gap-2">
        <h1 className="text-sm font-semibold tracking-[-0.01em]">Memecoin Tracker</h1>
      </div>


      <div className="ml-auto flex items-center gap-4 text-xs">
        {kind === "placeholder" && (
          <span className="rounded-sm border border-border-strong px-1.5 py-0.5 text-muted-foreground" title="The bot is not connected. Everything shown is generated sample data.">
            Placeholder data
          </span>
        )}
        {kind === "bot" && (
          <span className="flex items-center gap-1.5 text-muted-foreground">
            <span className={cn("size-1.5 rounded-full", connected ? "bg-positive" : "bg-negative")} />
            {connected ? "Live" : "Reconnecting…"}
          </span>
        )}
        <span className="hidden text-muted-foreground sm:inline">
          SOL <span className="num text-foreground">{price(data?.solUsd)}</span>
        </span>
        <button type="button" onClick={onOpenSettings} className="flex h-7 items-center gap-1.5 rounded-sm border px-2 text-muted-foreground outline-none transition-colors duration-100 select-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring max-xl:h-9 max-xl:px-3">
          {sources.length > 0 && <span className={cn("size-1.5 rounded-full", DOT[worst])} />}
          Settings
          {down.length > 0 && <span className="sr-only">, {down.length} {down.length === 1 ? "source needs" : "sources need"} attention</span>}
        </button>
      </div>
    </header>
  );
}
