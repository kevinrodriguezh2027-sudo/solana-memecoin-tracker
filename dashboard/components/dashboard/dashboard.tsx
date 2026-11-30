"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { useNow, usePinned, useTracker } from "@/hooks/use-tracker";
import { AlertsFeed } from "./alerts-feed";
import { ConfigOverview } from "./config-overview";
import { SocialFeed } from "./social-feed";
import { TokenDetail } from "./token-detail";
import { TokenTable } from "./token-table";
import { StatStrip, TopBar } from "./top-bar";
import { Watchlist } from "./watchlist";
import { WhaleActivity } from "./whale-activity";

const VIEWS = [
  { id: "tokens", label: "Tokens" },
  { id: "social", label: "Social" },
  { id: "whales", label: "Whales" },
  { id: "alerts", label: "Alerts" },
  { id: "config", label: "Config" },
] as const;
type View = (typeof VIEWS)[number]["id"];

export function Dashboard() {
  const tracker = useTracker();
  const { pinned, toggle } = usePinned();
  const now = useNow(1000);
  const [selected, setSelected] = useState<string | null>(null);
  const [view, setView] = useState<View>("tokens");

  const data = tracker.data;
  const selectedToken = data?.tokens.find((t) => t.mint === selected) ?? null;
  // Below xl only one panel is on screen; from xl up every panel is visible.
  const show = (v: View) => (view === v ? "flex" : "hidden xl:flex");

  return (
    <div className="flex h-dvh flex-col overflow-hidden">
      <TopBar data={data} kind={tracker.kind} connected={tracker.connected} now={now} />

      {tracker.phase === "error" ? (
        <main className="flex flex-1 flex-col items-center justify-center gap-3 p-6 text-center">
          <h2 className="text-sm font-semibold">Can’t reach the tracker</h2>
          <p className="max-w-[46ch] text-pretty text-muted-foreground">{tracker.error}. Check that the bot is running and that NEXT_PUBLIC_TRACKER_API points at it.</p>
          <Button onClick={tracker.retry} size="sm">Try again</Button>
        </main>
      ) : (
        <main className="flex min-h-0 flex-1 flex-col gap-2 p-2 pl-[max(0.5rem,env(safe-area-inset-left))] pr-[max(0.5rem,env(safe-area-inset-right))]">
          <StatStrip data={data} />
          <div className="flex min-h-0 flex-1 flex-col gap-2 xl:grid xl:grid-cols-[20rem_minmax(0,1fr)_21rem]">
            <SocialFeed posts={data?.posts ?? null} now={now} onSelectMint={setSelected} className={cn(show("social"), "max-xl:flex-1")} />
            <div className={cn("min-h-0 min-w-0 flex-col gap-2 max-xl:flex-1 xl:flex", view === "tokens" || view === "whales" ? "flex" : "hidden")}>
              <TokenTable tokens={data?.tokens ?? null} now={now} pinned={pinned} onTogglePin={toggle} onSelect={setSelected} selected={selected} className={cn(show("tokens"), "flex-[3]")} />
              <WhaleActivity trades={data?.trades ?? null} now={now} onSelectMint={setSelected} className={cn(show("whales"), "flex-[2]")} />
            </div>
            <div
              className={cn(
                "min-h-0 min-w-0 flex-col gap-2 xl:flex",
                view === "alerts" || view === "config" ? "flex max-xl:flex-1" : view === "tokens" && pinned.length > 0 ? "flex max-xl:max-h-[32%] max-xl:shrink-0" : "hidden",
              )}
            >
              <Watchlist tokens={data?.tokens ?? null} pinned={pinned} onTogglePin={toggle} onSelect={setSelected} selected={selected} className={cn(show("tokens"), "xl:max-h-[30%] xl:shrink-0")} />
              <AlertsFeed alerts={data?.alerts ?? null} onSelectMint={setSelected} className={cn(show("alerts"), "flex-[3]")} />
              <ConfigOverview config={data?.config ?? null} className={cn(show("config"), "flex-[2]")} />
            </div>
          </div>
        </main>
      )}

      <nav aria-label="Sections" className="grid shrink-0 grid-cols-5 border-t bg-card pb-[env(safe-area-inset-bottom)] xl:hidden">
        {VIEWS.map((v) => (
          <button
            key={v.id}
            type="button"
            aria-current={view === v.id ? "page" : undefined}
            onClick={() => setView(v.id)}
            className={cn("h-12 text-xs text-muted-foreground outline-none transition-colors duration-100 select-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset", view === v.id && "bg-surface-raised font-medium text-foreground")}
          >
            {v.label}
          </button>
        ))}
      </nav>

      <TokenDetail token={selectedToken} posts={data?.posts ?? []} now={now} pinned={!!selected && pinned.includes(selected)} onTogglePin={() => selected && toggle(selected)} onClose={() => setSelected(null)} />
    </div>
  );
}
