"use client";

import { useState } from "react";
import { AlertTriangle, Eye, Layers, ReceiptText, Zap } from "lucide-react";
import { cn } from "@/lib/utils";
import type { KolWatchItem, TradingFill, TradingPosition } from "@/hooks/use-trading";
import { Segmented } from "./primitives";

type Tab = "positions" | "fills" | "kol";

interface Props {
  positions: TradingPosition[];
  trades: TradingFill[];
  kolWatches: KolWatchItem[];
  busyMint: string | null;
  actionError?: string | null;
  onClearError?: () => void;
  onLiquidate: (mint: string) => void;
  onSelectMint: (mint: string) => void;
  className?: string;
}

export function TradingBook({
  positions,
  trades,
  kolWatches,
  busyMint,
  actionError,
  onClearError,
  onLiquidate,
  onSelectMint,
  className,
}: Props) {
  const [tab, setTab] = useState<Tab>("positions");
  const openPos = positions.filter((p) => p.status === "open");

  return (
    <section className={cn("flex min-h-0 flex-col rounded-md border bg-card", className)}>
      <header className="flex shrink-0 items-center justify-between gap-2 border-b px-3 py-2">
        <div className="flex items-center gap-2">
          <span className="label text-foreground">Book</span>
          {kolWatches.length > 0 && (
            <span className="inline-flex items-center gap-1 rounded-sm bg-positive-soft px-1.5 py-0.5 font-mono text-[10px] text-positive">
              <Eye className="size-2.5" strokeWidth={2} />
              {kolWatches.length} KOL ARMED
            </span>
          )}
        </div>
        <Segmented
          label="Trading book"
          value={tab}
          onChange={setTab}
          options={[
            { value: "positions", label: `Open (${openPos.length})` },
            { value: "fills", label: `Fills (${trades.length})` },
            { value: "kol", label: `KOL (${kolWatches.length})` },
          ]}
        />
      </header>

      {actionError && (
        <div className="flex items-center justify-between gap-2 border-b border-negative/40 bg-negative-soft px-3 py-1.5 text-[11px] text-negative-text">
          <span className="truncate">{actionError}</span>
          {onClearError && (
            <button type="button" onClick={onClearError} className="shrink-0 font-mono text-[10px] underline">
              Dismiss
            </button>
          )}
        </div>
      )}

      <div className="scroll-thin min-h-0 flex-1 overflow-y-auto">
        {tab === "positions" && (
          openPos.length === 0 ? (
            <EmptyState icon={<Layers className="size-4" />} title="Flat — no open positions" hint="Passing alpha signals open automatically." />
          ) : (
            <div className="divide-y">
              {openPos.map((pos) => {
                const pnlPct =
                  pos.entry_price_usd > 0
                    ? (pos.current_price_usd / pos.entry_price_usd - 1) * 100
                    : 0;
                const liveValSol =
                  pos.entry_price_usd > 0
                    ? pos.remaining_cost_sol * (pos.current_price_usd / pos.entry_price_usd)
                    : pos.remaining_cost_sol;
                const totalPnlSol = pos.realized_sol + liveValSol - pos.entry_sol;
                const up = totalPnlSol >= 0;
                const isBusy = busyMint === pos.mint;

                return (
                  <div
                    key={pos.mint}
                    className="flex items-center justify-between gap-2 px-3 py-2.5 transition-colors hover:bg-surface-raised/60"
                  >
                    <button
                      type="button"
                      onClick={() => onSelectMint(pos.mint)}
                      className="min-w-0 flex-1 text-left"
                    >
                      <div className="flex items-center gap-1.5">
                        <span className="font-mono text-xs font-semibold text-foreground">{pos.symbol}</span>
                        <span
                          className={cn(
                            "rounded-sm px-1.5 py-0.5 font-mono text-[9.5px] font-medium",
                            pos.strategy === "HOLD"
                              ? "bg-highlight-soft text-highlight"
                              : "bg-surface-raised text-muted-foreground",
                          )}
                        >
                          {pos.strategy}
                        </span>
                        <span className="num text-[10px] text-faint">α {pos.alpha_score.toFixed(0)}</span>
                        {Boolean(pos.tp1_hit) && (
                          <span className="rounded-sm bg-positive-soft px-1 py-0.5 font-mono text-[9px] text-positive">
                            TP1
                          </span>
                        )}
                      </div>
                      <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
                        <span className="num">{pos.entry_sol.toFixed(2)} SOL</span>
                        {pos.kol_handle && (
                          <span className="inline-flex items-center gap-1 text-[10.5px] text-highlight">
                            <Eye className="size-2.5" strokeWidth={2} />@{pos.kol_handle}
                          </span>
                        )}
                      </div>
                    </button>

                    <div className="flex items-center gap-2.5">
                      <div className="text-right">
                        <div className={cn("num text-xs font-semibold", up ? "text-positive" : "text-negative-text")}>
                          {totalPnlSol >= 0 ? "+" : ""}{totalPnlSol.toFixed(3)} SOL
                        </div>
                        <div className={cn("num text-[10px]", pnlPct >= 0 ? "text-positive" : "text-negative-text")}>
                          {pnlPct >= 0 ? "+" : ""}{pnlPct.toFixed(1)}%
                        </div>
                      </div>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => onLiquidate(pos.mint)}
                        title="Emergency 100% market sell"
                        className="inline-flex h-7 items-center gap-1 rounded-sm border border-negative/40 bg-negative-soft px-2 font-mono text-[10px] font-medium text-negative-text transition-colors hover:bg-negative hover:text-background disabled:opacity-50"
                      >
                        <Zap className="size-3" strokeWidth={2} />
                        {isBusy ? "…" : "SELL"}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )
        )}

        {tab === "fills" && (
          trades.length === 0 ? (
            <EmptyState icon={<ReceiptText className="size-4" />} title="No fills yet" hint="Executed paper and live trades appear here." />
          ) : (
            <div className="divide-y">
              {trades.map((t) => {
                const up = (t.pnl_sol ?? 0) >= 0;
                return (
                  <div key={t.id} className="flex items-start justify-between gap-2 px-3 py-2">
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center gap-1.5">
                        <span
                          className={cn(
                            "rounded-sm px-1 py-0.5 font-mono text-[9.5px] font-semibold",
                            t.side === "BUY" ? "bg-positive-soft text-positive" : "bg-negative-soft text-negative-text",
                          )}
                        >
                          {t.side}
                        </span>
                        <span className="font-mono text-xs font-semibold text-foreground">{t.symbol}</span>
                        <span className="num text-[10px] text-faint">{t.sol_amount.toFixed(3)} SOL</span>
                      </div>
                      <p className="mt-0.5 truncate text-[11px] text-muted-foreground" title={t.reason}>
                        {t.reason}
                      </p>
                    </div>
                    {t.pnl_sol !== null && (
                      <div className="shrink-0 text-right">
                        <div className={cn("num text-xs font-semibold", up ? "text-positive" : "text-negative-text")}>
                          {t.pnl_sol >= 0 ? "+" : ""}{t.pnl_sol.toFixed(3)} SOL
                        </div>
                        {t.pnl_pct !== null && (
                          <div className={cn("num text-[10px]", up ? "text-positive" : "text-negative-text")}>
                            {t.pnl_pct >= 0 ? "+" : ""}{t.pnl_pct.toFixed(1)}%
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )
        )}

        {tab === "kol" && (
          kolWatches.length === 0 ? (
            <EmptyState
              icon={<Eye className="size-4" />}
              title="No active KOL watches"
              hint="Arms automatically when a held token is promoted by a KOL. Deletes liquidate 100% instantly."
            />
          ) : (
            <div className="divide-y">
              {kolWatches.map((w) => (
                <div key={`${w.tweet_id}-${w.mint}`} className="flex items-center justify-between gap-2 px-3 py-2.5">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5">
                      <span className="size-1.5 rounded-full bg-positive" />
                      <span className="font-mono text-xs font-medium text-foreground">@{w.handle}</span>
                      <span className="num text-[10px] text-faint">#{w.tweet_id.slice(-6)}</span>
                    </div>
                    <div className="mt-0.5 flex items-center gap-2 text-[10.5px] text-muted-foreground">
                      <span className="inline-flex items-center gap-1 text-negative-text">
                        <AlertTriangle className="size-2.5" /> Auto-liquidates on delete
                      </span>
                    </div>
                  </div>
                  <a
                    href={w.url}
                    target="_blank"
                    rel="noreferrer"
                    className="rounded-sm border bg-surface-raised px-2 py-1 font-mono text-[10px] text-muted-foreground hover:text-foreground"
                  >
                    Tweet
                  </a>
                </div>
              ))}
            </div>
          )
        )}
      </div>
    </section>
  );
}

function EmptyState({ icon, title, hint }: { icon: React.ReactNode; title: string; hint: string }) {
  return (
    <div className="flex h-full min-h-[140px] flex-col items-center justify-center gap-1.5 p-4 text-center text-muted-foreground">
      <div className="text-faint">{icon}</div>
      <div className="text-xs font-medium text-foreground">{title}</div>
      <div className="max-w-[30ch] text-[11px] text-faint">{hint}</div>
    </div>
  );
}
