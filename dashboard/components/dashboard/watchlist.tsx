"use client";

import { cn } from "@/lib/utils";
import { price, signedPct, usd } from "@/lib/format";
import type { Token } from "@/lib/types";
import { EmptyState, Panel, PinButton, SkeletonRows, Sparkline } from "./primitives";

export function Watchlist({ tokens, pinned, onTogglePin, onSelect, selected, className }: {
  tokens: Token[] | null; pinned: string[]; onTogglePin: (mint: string) => void; onSelect: (mint: string) => void; selected: string | null; className?: string;
}) {
  const rows = tokens ? pinned.map((m) => tokens.find((t) => t.mint === m)).filter((t): t is Token => !!t) : [];
  return (
    <Panel title="Watchlist" count={tokens ? rows.length : undefined} className={className}>
      {!tokens ? <SkeletonRows rows={3} /> : rows.length === 0 ? (
        <EmptyState title="Nothing pinned" hint="Use the star on a token to keep it here." />
      ) : (
        <ul className="divide-y">
          {rows.map((t) => {
            const change = t.priceChangeH1;
            return (
              <li key={t.mint} className={cn("flex items-center gap-1 pl-2 pr-3 transition-colors duration-100 hover:bg-surface-raised", selected === t.mint && "bg-surface-raised")}>
                <PinButton pinned onToggle={() => onTogglePin(t.mint)} symbol={t.symbol} />
                <button type="button" onClick={() => onSelect(t.mint)} className="flex min-w-0 flex-1 items-center gap-3 py-2 text-left outline-none focus-visible:ring-2 focus-visible:ring-ring">
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-medium" title={t.symbol}>{t.symbol}</span>
                    <span className="num block text-xs text-muted-foreground">{usd(t.liquidityUsd)} liq</span>
                  </span>
                  <Sparkline values={t.priceSeries} />
                  <span className="shrink-0 text-right">
                    <span className="num block">{price(t.priceUsd)}</span>
                    <span className={cn("num block text-xs", change === null ? "text-muted-foreground" : change >= 0 ? "text-positive" : "text-negative-text")}>{signedPct(change)}</span>
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </Panel>
  );
}
