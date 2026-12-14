"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { useNow, usePinned, useTracker } from "@/hooks/use-tracker";
import { useTrading } from "@/hooks/use-trading";
import { AlertsFeed } from "./alerts-feed";
import { SettingsSheet } from "./config-overview";
import { EquityCurvePanel } from "./equity-curve";
import { Segmented } from "./primitives";
import { SocialFeed } from "./social-feed";
import { TokenDetail } from "./token-detail";
import { TokenTable } from "./token-table";
import { TopBar } from "./top-bar";
import { TradingBook } from "./trading-book";
import { WhaleActivity } from "./whale-activity";

const VIEWS = [
  { id: "terminal", label: "Terminal" },
  { id: "scanner", label: "Scanner" },
  { id: "social", label: "KOLs" },
  { id: "whales", label: "Whales" },
  { id: "alerts", label: "Alerts" },
] as const;
type View = (typeof VIEWS)[number]["id"];
type Side = "social" | "whales" | "alerts";

export function Dashboard() {
  const tracker = useTracker();
  const trading = useTrading();
  const { pinned, toggle } = usePinned();
  const now = useNow(1000);
  const [selected, setSelected] = useState<string | null>(null);
  const [view, setView] = useState<View>("terminal");
  const [side, setSide] = useState<Side>("social");
  const [settingsOpen, setSettingsOpen] = useState(false);

  const data = tracker.data;
  const selectedToken = data?.tokens.find((t) => t.mint === selected) ?? null;

  const pick = (v: View) => {
    setView(v);
    if (v === "social" || v === "whales" || v === "alerts") setSide(v);
  };

  const sideHeading = (title: string) => (
    <>
      <h2 className="label text-foreground xl:hidden">{title}</h2>
      <div className="-ml-1.5 max-xl:hidden">
        <Segmented
          label="Side panel"
          value={side}
          onChange={setSide}
          options={[
            { value: "social", label: "KOLs" },
            { value: "whales", label: "Whales" },
            { value: "alerts", label: "Alerts" },
          ]}
        />
      </div>
    </>
  );

  return (
    <div className="flex h-dvh flex-col overflow-hidden bg-background">
      <TopBar
        data={data}
        kind={tracker.kind}
        connected={tracker.connected}
        stats={trading.data.stats}
        liveApi={trading.liveApi}
        onToggleKillSwitch={trading.toggleKillSwitch}
        onOpenSettings={() => setSettingsOpen(true)}
      />

      {trading.actionError && (
        <div
          role="alert"
          className="flex shrink-0 items-center justify-between gap-2 border-b border-negative/40 bg-negative-soft px-3.5 py-1.5 text-xs text-negative-text"
        >
          <span className="truncate">{trading.actionError}</span>
          <button type="button" onClick={trading.clearError} className="shrink-0 font-mono text-[10px] underline">
            Dismiss
          </button>
        </div>
      )}

      <main className="flex min-h-0 flex-1 flex-col gap-2.5 p-2.5 pl-[max(0.625rem,env(safe-area-inset-left))] pr-[max(0.625rem,env(safe-area-inset-right))] xl:grid xl:grid-cols-[minmax(0,1fr)_22.5rem] xl:gap-3 xl:p-3">
        {/* Left main terminal workspace */}
        <div
          className={cn(
            "min-h-0 min-w-0 flex-col gap-2.5 max-xl:flex-1 xl:flex xl:gap-3",
            view === "terminal" || view === "scanner" ? "flex" : "hidden",
          )}
        >
          {/* Top row: Account Balance Line Graph + Live Book (Positions / Fills / KOL Watchdog) */}
          <div
            className={cn(
              "grid shrink-0 grid-cols-1 gap-2.5 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)] xl:gap-3",
              view === "terminal" ? "grid" : "hidden xl:grid",
            )}
          >
            <EquityCurvePanel
              stats={trading.data.stats}
              curve={trading.data.equity_curve}
              solUsd={data?.solUsd ?? 200}
              liveApi={trading.liveApi}
            />
            <TradingBook
              positions={trading.data.positions}
              trades={trading.data.trades}
              kolWatches={trading.data.kol_watches}
              busyMint={trading.busyMint}
              actionError={trading.actionError}
              onClearError={trading.clearError}
              onLiquidate={trading.liquidate}
              onSelectMint={setSelected}
              className="max-h-[270px]"
            />
          </div>

          {/* Bottom row: Anti-Rug Scanner Table (front and center!) */}
          {tracker.phase === "error" ? (
            <div className="flex min-h-0 flex-1 flex-col items-center justify-center gap-2 rounded-md border bg-card p-6 text-center">
              <h2 className="text-xs font-semibold">Scanner feed unavailable</h2>
              <p className="max-w-[44ch] text-xs text-muted-foreground">{tracker.error}</p>
              <Button onClick={tracker.retry} size="sm">Retry scanner</Button>
            </div>
          ) : (
            <TokenTable
              tokens={data?.tokens ?? null}
              now={now}
              pinned={pinned}
              onTogglePin={toggle}
              onSelect={setSelected}
              selected={selected}
              className={cn(
                "min-h-0 flex-1",
                view === "scanner" ? "flex" : "hidden xl:flex",
              )}
            />
          )}
        </div>

        {/* Right rail: KOL Social Feed / Whale Buys / System Alerts */}
        <div className={cn("min-h-0 flex-col max-xl:flex-1", view === "social" || view === "whales" || view === "alerts" ? "flex" : "hidden xl:flex")}>
          {side === "social" ? (
            <SocialFeed
              posts={data?.posts ?? null}
              now={now}
              onSelectMint={setSelected}
              heading={sideHeading("KOL Social")}
              className="min-h-0 flex-1"
            />
          ) : side === "whales" ? (
            <WhaleActivity
              trades={data?.trades ?? null}
              now={now}
              onSelectMint={setSelected}
              heading={sideHeading("Whale trades")}
              className="min-h-0 flex-1"
            />
          ) : (
            <AlertsFeed
              alerts={data?.alerts ?? null}
              onSelectMint={setSelected}
              heading={sideHeading("Alerts")}
              className="min-h-0 flex-1"
            />
          )}
        </div>
      </main>

      {/* Mobile bottom nav */}
      <nav aria-label="Sections" className="grid shrink-0 grid-cols-5 border-t bg-card pb-[env(safe-area-inset-bottom)] xl:hidden">
        {VIEWS.map((v) => (
          <button
            key={v.id}
            type="button"
            aria-current={view === v.id ? "page" : undefined}
            onClick={() => pick(v.id)}
            className={cn(
              "h-12 text-xs text-muted-foreground outline-none transition-colors duration-100 select-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset",
              view === v.id && "bg-surface-raised font-medium text-foreground",
            )}
          >
            {v.label}
          </button>
        ))}
      </nav>

      <TokenDetail
        token={selectedToken}
        posts={data?.posts ?? []}
        now={now}
        pinned={!!selected && pinned.includes(selected)}
        onTogglePin={() => selected && toggle(selected)}
        onClose={() => setSelected(null)}
      />
      <SettingsSheet open={settingsOpen} onClose={() => setSettingsOpen(false)} config={data?.config ?? null} />
    </div>
  );
}
