"use client";

import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { clock, count, price } from "@/lib/format";
import type { Snapshot, SourceStatus, TrackerSource } from "@/lib/types";

const DOT: Record<SourceStatus["state"], string> = {
  online: "bg-positive",
  degraded: "bg-muted-foreground",
  offline: "bg-negative",
};
const STATE_LABEL: Record<SourceStatus["state"], string> = { online: "Online", degraded: "Needs attention", offline: "Offline" };

export function TopBar({ data, kind, connected, now }: { data: Snapshot | null; kind: TrackerSource["kind"] | null; connected: boolean; now: number }) {
  return (
    <header className="flex min-h-11 shrink-0 flex-wrap items-center gap-x-5 gap-y-1 border-b bg-card px-3 py-1.5 pt-[max(0.375rem,env(safe-area-inset-top))]">
      <div className="flex items-baseline gap-2">
        <h1 className="text-sm font-semibold tracking-[-0.01em]">Memecoin Tracker</h1>
        <span className="label">Solana</span>
      </div>

      <ul className="flex flex-wrap items-center gap-x-4 gap-y-1" aria-label="Data sources">
        {data?.config.sources.map((s) => (
          <li key={s.id}>
            <Tooltip>
              <TooltipTrigger render={<button type="button" className="flex items-center gap-1.5 rounded-sm text-xs text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring" />}>
                <span className={cn("size-1.5 rounded-full", DOT[s.state])} />
                {s.label}
                <span className="sr-only">: {STATE_LABEL[s.state]}</span>
              </TooltipTrigger>
              <TooltipContent>
                {STATE_LABEL[s.state]}. {s.detail}
              </TooltipContent>
            </Tooltip>
          </li>
        ))}
      </ul>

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
        <time className="num text-muted-foreground" suppressHydrationWarning>{clock(now)}</time>
      </div>
    </header>
  );
}

export function StatStrip({ data }: { data: Snapshot | null }) {
  const t = data?.tokens ?? [];
  const stats: { label: string; value: string; tone?: string }[] = [
    { label: "Scanned", value: data ? count(t.length) : "–" },
    { label: "Passed", value: data ? count(t.filter((x) => x.status === "passed").length) : "–", tone: "text-positive" },
    { label: "Deferred", value: data ? count(t.filter((x) => x.status === "deferred").length) : "–" },
    { label: "Rejected", value: data ? count(t.filter((x) => x.status === "rejected").length) : "–", tone: "text-negative-text" },
    { label: "Whale trades", value: data ? count(data.trades.length) : "–" },
    { label: "Posts matched", value: data ? count(data.posts.filter((p) => p.matchedHandle || p.matchedKeywords.length > 0).length) : "–" },
    { label: "Alerts sent", value: data ? count(data.alerts.filter((a) => a.delivered).length) : "–" },
  ];
  return (
    <dl className="grid shrink-0 grid-cols-4 gap-px overflow-hidden rounded-md border bg-border sm:grid-cols-7 max-sm:[&>div:nth-child(n+5)]:hidden">
      {stats.map((s) => (
        <div key={s.label} className="bg-card px-3 py-2">
          <dt className="label truncate">{s.label}</dt>
          <dd className={cn("num mt-1 text-base leading-none font-medium", s.tone)}>{s.value}</dd>
        </div>
      ))}
    </dl>
  );
}
