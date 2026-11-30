"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { useNow, usePinned, useTracker } from "@/hooks/use-tracker";
import { AlertsFeed } from "./alerts-feed";
import { SettingsSheet } from "./config-overview";
import { Segmented } from "./primitives";
import { SocialFeed } from "./social-feed";
import { TokenDetail } from "./token-detail";
import { TokenTable } from "./token-table";
import { TopBar } from "./top-bar";
import { WhaleActivity } from "./whale-activity";

const VIEWS = [
  { id: "tokens", label: "Tokens" },
  { id: "whales", label: "Whales" },
  { id: "social", label: "Social" },
  { id: "alerts", label: "Alerts" },
] as const;
type View = (typeof VIEWS)[number]["id"];
type Side = "social" | "alerts";

export function Dashboard() {
  const tracker = useTracker();
  const { pinned, toggle } = usePinned();
  const now = useNow(1000);
  const [selected, setSelected] = useState<string | null>(null);
  const [view, setView] = useState<View>("tokens");
  const [side, setSide] = useState<Side>("social");
  const [settingsOpen, setSettingsOpen] = useState(false);

  const data = tracker.data;
  const selectedToken = data?.tokens.find((t) => t.mint === selected) ?? null;
  // Below xl one panel is on screen, picked in the bottom nav. From xl up: tokens and whales on the
  // left, and one side panel that switches between social and alerts.
  const show = (v: View) => (view === v ? "flex" : "hidden xl:flex");
  const pick = (v: View) => {
    setView(v);
    if (v === "social" || v === "alerts") setSide(v);
  };
  const sideHeading = (title: string) => (
    <>
      <h2 className="label text-foreground xl:hidden">{title}</h2>
      <div className="-ml-1.5 max-xl:hidden">
        <Segmented label="Side panel" value={side} onChange={setSide} options={[{ value: "social", label: "Social" }, { value: "alerts", label: "Alerts" }]} />
      </div>
    </>
  );

  return (
    <div className="flex h-dvh flex-col overflow-hidden">
      <TopBar data={data} kind={tracker.kind} connected={tracker.connected} onOpenSettings={() => setSettingsOpen(true)} />

      {tracker.phase === "error" ? (
        <main className="flex flex-1 flex-col items-center justify-center gap-3 p-6 text-center">
          <h2 className="text-sm font-semibold">Can’t reach the tracker</h2>
          <p className="max-w-[46ch] text-pretty text-muted-foreground">{tracker.error}. Check that the bot is running and that NEXT_PUBLIC_TRACKER_API points at it.</p>
          <Button onClick={tracker.retry} size="sm">Try again</Button>
        </main>
      ) : (
        <main className="flex min-h-0 flex-1 flex-col gap-2 p-2 pl-[max(0.5rem,env(safe-area-inset-left))] pr-[max(0.5rem,env(safe-area-inset-right))] xl:grid xl:grid-cols-[minmax(0,1fr)_24rem] xl:gap-3 xl:p-3">
          <div className={cn("min-h-0 min-w-0 flex-col gap-2 max-xl:flex-1 xl:flex xl:gap-3", view === "tokens" || view === "whales" ? "flex" : "hidden")}>
            <TokenTable tokens={data?.tokens ?? null} now={now} pinned={pinned} onTogglePin={toggle} onSelect={setSelected} selected={selected} className={cn(show("tokens"), "flex-[3]")} />
            <WhaleActivity trades={data?.trades ?? null} now={now} onSelectMint={setSelected} className={cn(show("whales"), "flex-[2]")} />
          </div>
          {side === "social" ? (
            <SocialFeed posts={data?.posts ?? null} now={now} onSelectMint={setSelected} heading={sideHeading("Social feed")} className={cn(show("social"), "max-xl:flex-1")} />
          ) : (
            <AlertsFeed alerts={data?.alerts ?? null} onSelectMint={setSelected} heading={sideHeading("Alerts")} className={cn(show("alerts"), "max-xl:flex-1")} />
          )}
        </main>
      )}

      <nav aria-label="Sections" className="grid shrink-0 grid-cols-4 border-t bg-card pb-[env(safe-area-inset-bottom)] xl:hidden">
        {VIEWS.map((v) => (
          <button
            key={v.id}
            type="button"
            aria-current={view === v.id ? "page" : undefined}
            onClick={() => pick(v.id)}
            className={cn("h-12 text-xs text-muted-foreground outline-none transition-colors duration-100 select-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset", view === v.id && "bg-surface-raised font-medium text-foreground")}
          >
            {v.label}
          </button>
        ))}
      </nav>

      <TokenDetail token={selectedToken} posts={data?.posts ?? []} now={now} pinned={!!selected && pinned.includes(selected)} onTogglePin={() => selected && toggle(selected)} onClose={() => setSelected(null)} />
      <SettingsSheet open={settingsOpen} onClose={() => setSettingsOpen(false)} config={data?.config ?? null} />
    </div>
  );
}
