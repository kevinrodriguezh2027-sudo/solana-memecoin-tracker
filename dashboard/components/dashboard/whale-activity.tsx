"use client";

import { useState } from "react";
import { cn } from "@/lib/utils";
import { amount, duration, links, shortAddr, usd } from "@/lib/format";
import type { WhaleTrade } from "@/lib/types";
import { EmptyState, ExtLink, Panel, Segmented, SkeletonRows } from "./primitives";

type Side = "all" | "buy" | "sell";
const TH = "label sticky top-0 z-10 bg-card px-2 py-2 text-left font-medium whitespace-nowrap first:pl-3 last:pr-3";
const TD = "px-2 py-1.5 align-middle first:pl-3 last:pr-3";

export function WhaleActivity({ trades, now, onSelectMint, className }: {
  trades: WhaleTrade[] | null; now: number; onSelectMint: (mint: string) => void; className?: string;
}) {
  const [side, setSide] = useState<Side>("all");
  const shown = (trades ?? []).filter((t) => side === "all" || t.side === side);

  return (
    <Panel
      title="Smart money"
      count={trades ? shown.length : undefined}
      className={className}
      actions={<Segmented label="Trade side" value={side} onChange={setSide} options={[{ value: "all", label: "All" }, { value: "buy", label: "Buys" }, { value: "sell", label: "Sells" }]} />}
    >
      {!trades ? <SkeletonRows rows={6} /> : shown.length === 0 ? (
        trades.length === 0
          ? <EmptyState title="No wallet activity yet" hint="Add wallets under wallets.tracked in config.yaml to see their trades here." />
          : <EmptyState title={`No ${side}s in the recent trades`} />
      ) : (
        <table className="w-full min-w-[36rem] border-separate border-spacing-0">
          <thead>
            <tr className="[&>th]:border-b">
              <th className={TH}>Side</th>
              <th className={TH}>Wallet</th>
              <th className={TH}>Token</th>
              <th className={cn(TH, "text-right")}>Amount</th>
              <th className={cn(TH, "text-right")}>SOL</th>
              <th className={cn(TH, "text-right")}>USD</th>
              <th className={cn(TH, "text-right")}>Time</th>
              <th className={TH}>Tx</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((t) => (
              <tr key={t.id} className="row-enter [&>td]:border-b">
                <td className={cn(TD, "font-medium", t.side === "buy" ? "text-positive" : "text-negative-text")}>{t.side === "buy" ? "Buy" : "Sell"}</td>
                <td className={cn(TD, "max-w-40")}>
                  <ExtLink href={links.solscanAccount(t.wallet)} className="block truncate text-foreground" title={`${t.label || "Unlabelled wallet"} · ${t.wallet}`}>
                    {t.label || <span className="num">{shortAddr(t.wallet)}</span>}
                  </ExtLink>
                </td>
                <td className={cn(TD, "max-w-32")}>
                  <button type="button" onClick={() => onSelectMint(t.mint)} title={t.symbol} className="relative block max-w-full truncate rounded-sm font-medium outline-none after:absolute after:-inset-y-1.5 after:inset-x-0 hover:underline focus-visible:ring-2 focus-visible:ring-ring">
                    {t.symbol}
                  </button>
                </td>
                <td className={cn(TD, "num text-right text-muted-foreground")}>{amount(t.tokenAmount)}</td>
                <td className={cn(TD, "num text-right")}>{amount(t.sol)}</td>
                <td className={cn(TD, "num text-right text-muted-foreground")}>{usd(t.usd)}</td>
                <td className={cn(TD, "num text-right whitespace-nowrap text-muted-foreground")}>{duration(now - t.ts)}</td>
                <td className={TD}><ExtLink href={links.solscanTx(t.signature)} className="num text-xs" title="Open transaction on Solscan">{shortAddr(t.signature, 4, 4)}</ExtLink></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Panel>
  );
}
