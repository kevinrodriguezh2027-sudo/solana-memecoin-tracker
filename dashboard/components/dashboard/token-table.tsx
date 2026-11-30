"use client";

import { useMemo, useState } from "react";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";
import { duration, pct, usd } from "@/lib/format";
import type { Token, TokenStatus } from "@/lib/types";
import { Address, EmptyState, Panel, PinButton, Segmented, SkeletonRows, StatusBadge, TokenLinks } from "./primitives";

type Filter = "all" | TokenStatus;

export function AuthorityMark({ label, revoked }: { label: string; revoked: boolean | null }) {
  const text = revoked === null ? "not checked" : revoked ? "revoked" : "active";
  return (
    <span
      title={`${label} authority: ${text}`}
      className={cn("inline-flex h-[1.125rem] items-center gap-1 rounded-sm border px-1 text-[0.6875rem] whitespace-nowrap",
        revoked === null && "border-border-strong text-faint",
        revoked === true && "border-positive/40 text-positive",
        revoked === false && "border-negative/40 bg-negative-soft text-negative-text")}
    >
      {label[0]}
      <span aria-hidden>{revoked === null ? "–" : revoked ? "✓" : "✕"}</span>
      <span className="sr-only">{label} authority {text}</span>
    </span>
  );
}

const TH = "label sticky top-0 z-10 bg-card px-2 py-2 text-left font-medium whitespace-nowrap first:pl-3 last:pr-3";
const TD = "px-2 py-1.5 align-middle first:pl-3 last:pr-3";

export function TokenTable({ tokens, now, pinned, onTogglePin, onSelect, selected, className }: {
  tokens: Token[] | null; now: number; pinned: string[]; onTogglePin: (mint: string) => void; onSelect: (mint: string) => void;
  selected: string | null; className?: string;
}) {
  const [filter, setFilter] = useState<Filter>("all");
  const [query, setQuery] = useState("");

  const counts = useMemo(() => {
    const c = { passed: 0, deferred: 0, rejected: 0 };
    tokens?.forEach((t) => c[t.status]++);
    return c;
  }, [tokens]);

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (tokens ?? []).filter((t) => (filter === "all" || t.status === filter) && (!q || t.symbol.toLowerCase().includes(q) || t.name.toLowerCase().includes(q) || t.mint.toLowerCase().includes(q)));
  }, [tokens, filter, query]);

  return (
    <Panel
      title="Token discoveries"
      count={tokens ? shown.length : undefined}
      className={className}
      toolbar={
        <>
          <Segmented label="Token status" value={filter} onChange={setFilter} options={[
            { value: "all", label: "All" },
            { value: "passed", label: "Passed", count: tokens ? counts.passed : undefined },
            { value: "deferred", label: "Deferred", count: tokens ? counts.deferred : undefined },
            { value: "rejected", label: "Rejected", count: tokens ? counts.rejected : undefined },
          ]} />
          <Input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Ticker, name or mint" aria-label="Search tokens" className="h-7 min-w-32 flex-1 text-base md:text-xs xl:max-w-56 xl:ml-auto max-xl:h-9" />
        </>
      }
    >
      {!tokens ? <SkeletonRows rows={9} /> : shown.length === 0 ? (
        tokens.length === 0
          ? <EmptyState title="No tokens discovered yet" hint="New pairs from DexScreener and Helius show up here as the bot evaluates them." />
          : <EmptyState title="No tokens match" hint="Clear the search or pick another status." />
      ) : (
        <table className="w-full min-w-[46rem] border-separate border-spacing-0">
          <thead>
            <tr className="[&>th]:border-b">
              <th className={cn(TH, "w-8")}><span className="sr-only">Pin</span></th>
              <th className={TH}>Token</th>
              <th className={TH}>Status</th>
              <th className={cn(TH, "text-right")}>Age</th>
              <th className={cn(TH, "text-right")}>Liquidity</th>
              <th className={cn(TH, "text-right")}>Vol 1h</th>
              <th className={cn(TH, "text-right")}>Top 10</th>
              <th className={TH}>Authority</th>
              <th className={TH}>Links</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((t) => (
              <tr
                key={t.mint}
                onClick={() => onSelect(t.mint)}
                className={cn("row-enter cursor-pointer transition-colors duration-100 hover:bg-surface-raised [&>td]:border-b", selected === t.mint && "bg-surface-raised")}
              >
                <td className={TD}><PinButton pinned={pinned.includes(t.mint)} onToggle={() => onTogglePin(t.mint)} symbol={t.symbol} /></td>
                <td className={cn(TD, "max-w-52")}>
                  <button type="button" onClick={(e) => { e.stopPropagation(); onSelect(t.mint); }} className="block max-w-full rounded-sm text-left outline-none focus-visible:ring-2 focus-visible:ring-ring">
                    <span className="flex items-baseline gap-1.5">
                      <span className="truncate font-medium" title={t.symbol}>{t.symbol}</span>
                      <span className="min-w-0 shrink-[3] truncate text-xs text-muted-foreground" title={t.name}>{t.name}</span>
                    </span>
                  </button>
                  <Address value={t.mint} label={`Copy ${t.symbol} mint address`} />
                </td>
                <td className={cn(TD, "max-w-56")}>
                  <StatusBadge status={t.status} />
                  {t.reason && <p className="mt-0.5 truncate text-xs text-muted-foreground" title={t.reason}>{t.reason}</p>}
                </td>
                <td className={cn(TD, "num text-right whitespace-nowrap")}>{duration(t.pairCreatedAt === null ? null : now - t.pairCreatedAt)}</td>
                <td className={cn(TD, "num text-right")}>{usd(t.liquidityUsd)}</td>
                <td className={cn(TD, "num text-right")}>{usd(t.volumeH1)}</td>
                <td className={cn(TD, "num text-right")}>{pct(t.top10Pct)}</td>
                <td className={TD}>
                  <span className="flex gap-1">
                    <AuthorityMark label="Mint" revoked={t.mintAuthorityRevoked} />
                    <AuthorityMark label="Freeze" revoked={t.freezeAuthorityRevoked} />
                  </span>
                </td>
                <td className={TD}><TokenLinks mint={t.mint} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </Panel>
  );
}
