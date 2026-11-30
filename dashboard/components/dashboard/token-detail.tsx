"use client";

import { useId, type ReactNode } from "react";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { cn } from "@/lib/utils";
import { amount, count, duration, links, pct, price, shortAddr, signedPct, usd, checkLabel, plainReason } from "@/lib/format";
import type { SocialPost, Token } from "@/lib/types";
import { AuthorityMark, CopyButton, ExtLink, PinButton, StatusBadge, TokenLinks } from "./primitives";

function Section({ title, aside, children }: { title: string; aside?: ReactNode; children: ReactNode }) {
  return (
    <section className="border-t px-4 py-3">
      <div className="mb-2 flex items-baseline justify-between gap-3">
        <h3 className="label">{title}</h3>
        {aside && <span className="num text-xs text-muted-foreground">{aside}</span>}
      </div>
      {children}
    </section>
  );
}

function Metric({ label, value, tone }: { label: string; value: string; tone?: string }) {
  return (
    <div className="min-w-0 bg-card px-3 py-2">
      <dt className="label truncate">{label}</dt>
      <dd className={cn("num mt-1 truncate text-sm", tone)} title={value}>{value}</dd>
    </div>
  );
}

function PriceChart({ values }: { values: number[] }) {
  const id = useId();
  if (values.length < 2) return <p className="py-6 text-center text-muted-foreground">No price history yet.</p>;
  const W = 480, H = 120;
  const min = Math.min(...values), max = Math.max(...values);
  const span = max - min || 1;
  const pts = values.map((v, i) => [(i / (values.length - 1)) * W, H - 4 - ((v - min) / span) * (H - 8)] as const);
  const line = pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  const up = values[values.length - 1] >= values[0];
  const stroke = up ? "var(--positive)" : "var(--negative)";
  return (
    <div>
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="h-28 w-full" role="img" aria-label={`Price over the last hour, ${up ? "up" : "down"}`}>
        <defs>
          <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor={stroke} stopOpacity="0.22" />
            <stop offset="1" stopColor={stroke} stopOpacity="0" />
          </linearGradient>
        </defs>
        {[0.25, 0.5, 0.75].map((f) => <line key={f} x1="0" x2={W} y1={H * f} y2={H * f} stroke="var(--border)" strokeWidth="1" vectorEffect="non-scaling-stroke" />)}
        <polygon points={`0,${H} ${line} ${W},${H}`} fill={`url(#${id})`} />
        <polyline points={line} fill="none" stroke={stroke} strokeWidth="1.5" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
      </svg>
      <div className="num mt-1 flex justify-between text-xs text-muted-foreground">
        <span>Low {price(min)}</span>
        <span>High {price(max)}</span>
      </div>
    </div>
  );
}

export function TokenDetail({ token, posts, now, pinned, onTogglePin, onClose }: {
  token: Token | null; posts: SocialPost[]; now: number; pinned: boolean; onTogglePin: () => void; onClose: () => void;
}) {
  const mentions = token ? posts.filter((p) => p.contractAddresses.includes(token.mint) || (token.symbol.length > 1 && p.text.toLowerCase().includes(`$${token.symbol.toLowerCase()}`))).slice(0, 8) : [];
  const change = token?.priceChangeH1 ?? null;
  const maxHolder = token ? Math.max(...token.holders.map((h) => h.pct), 0.0001) : 1;

  return (
    <Sheet open={!!token} onOpenChange={(open) => { if (!open) onClose(); }}>
      <SheetContent side="right" className="w-full gap-0 overflow-hidden border-border-strong bg-card p-0 data-[side=right]:w-full data-[side=right]:sm:max-w-[34rem]">
        {token && (
          <div className="scroll-thin flex h-full flex-col overflow-y-auto pb-[env(safe-area-inset-bottom)] text-[0.8125rem]">
            <header className="px-4 pt-4 pb-3 pr-12">
              <div className="flex items-center gap-2">
                <PinButton pinned={pinned} onToggle={onTogglePin} symbol={token.symbol} />
                <SheetTitle className="min-w-0 truncate text-base font-semibold tracking-[-0.01em]" title={token.symbol}>{token.symbol}</SheetTitle>
                <StatusBadge status={token.status} />
              </div>
              <SheetDescription className="mt-0.5 text-[0.8125rem] text-muted-foreground [overflow-wrap:anywhere]">
                {token.name || "Unnamed token"} · found via {token.source}
              </SheetDescription>
              <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1">
                <span className="inline-flex min-w-0 items-center gap-1">
                  <span className="num truncate text-xs text-muted-foreground" title={token.mint}>{shortAddr(token.mint, 8, 8)}</span>
                  <CopyButton value={token.mint} label="Copy mint address" />
                </span>
                <TokenLinks mint={token.mint} />
              </div>
              {token.reason && (
                <p className={cn("mt-2 rounded-sm border px-2 py-1.5 text-xs [overflow-wrap:anywhere]", token.status === "rejected" ? "border-negative/40 bg-negative-soft text-negative-text" : "border-border-strong text-muted-foreground")}>
                  {plainReason(token.reason)}
                </p>
              )}
            </header>

            <dl className="grid grid-cols-2 gap-px border-y bg-border sm:grid-cols-4">
              <Metric label="Price" value={price(token.priceUsd)} />
              <Metric label="1h change" value={signedPct(change)} tone={change === null ? undefined : change >= 0 ? "text-positive" : "text-negative-text"} />
              <Metric label="Liquidity" value={usd(token.liquidityUsd)} />
              <Metric label="Market cap" value={usd(token.marketCapUsd)} />
              <Metric label="Volume 1h" value={usd(token.volumeH1)} />
              <Metric label="Buys / sells 1h" value={`${count(token.buysH1)} / ${count(token.sellsH1)}`} />
              <Metric label="Pair age" value={duration(token.pairCreatedAt === null ? null : now - token.pairCreatedAt)} />
              <Metric label="Top 10 holders" value={pct(token.top10Pct)} />
            </dl>

            <section className="px-4 py-3">
              <div className="mb-2 flex items-baseline justify-between"><h3 className="label">Price, last hour</h3></div>
              <PriceChart values={token.priceSeries} />
            </section>

            <Section title="Filter checks" aside={token.checks.length ? `${token.checks.filter((c) => c.passed).length}/${token.checks.length} passed` : undefined}>
              {token.checks.length === 0 ? <p className="text-muted-foreground">No checks have run yet.</p> : (
                <ul className="space-y-1">
                  {token.checks.map((c) => (
                    <li key={c.name} className="flex items-baseline gap-2">
                      <span aria-hidden className={cn("w-3 shrink-0 text-center", c.passed ? "text-positive" : "text-negative-text")}>{c.passed ? "✓" : "✕"}</span>
                      <span className="sr-only">{c.passed ? "Passed" : "Failed"}:</span>
                      <span className="shrink-0 text-xs">{checkLabel(c.name)}</span>
                      <span className="ml-auto min-w-0 text-right text-xs text-muted-foreground [overflow-wrap:anywhere]">{c.detail}</span>
                    </li>
                  ))}
                </ul>
              )}
              <div className="mt-2 flex gap-1">
                <AuthorityMark label="Mint" revoked={token.mintAuthorityRevoked} />
                <AuthorityMark label="Freeze" revoked={token.freezeAuthorityRevoked} />
              </div>
            </Section>

            <Section title="Holder distribution" aside={token.holders.length ? `Top 10 hold ${pct(token.top10Pct)}` : undefined}>
              {token.holders.length === 0 ? <p className="text-muted-foreground">Holder data is not available yet.</p> : (
                <ol className="space-y-1">
                  {token.holders.map((h, i) => (
                    <li key={h.address} className="grid grid-cols-[1.25rem_6.5rem_1fr_3rem] items-center gap-2">
                      <span className="num text-xs text-faint">{i + 1}</span>
                      <ExtLink href={links.solscanAccount(h.address)} className="num truncate text-xs" title={h.address}>{h.label ?? shortAddr(h.address)}</ExtLink>
                      <span className="h-1.5 overflow-hidden rounded-full bg-secondary"><span className="block h-full rounded-full bg-muted-foreground" style={{ width: `${(h.pct / maxHolder) * 100}%` }} /></span>
                      <span className="num text-right text-xs">{pct(h.pct)}</span>
                    </li>
                  ))}
                </ol>
              )}
            </Section>

            <Section title="Recent transactions">
              {token.trades.length === 0 ? <p className="text-muted-foreground">No transactions seen yet.</p> : (
                <ul className="divide-y">
                  {token.trades.map((t) => (
                    <li key={t.signature} className="grid grid-cols-[2.5rem_1fr_auto_3rem_3rem] items-baseline gap-2 py-1">
                      <span className={cn("text-xs font-medium", t.side === "buy" ? "text-positive" : "text-negative-text")}>{t.side === "buy" ? "Buy" : "Sell"}</span>
                      <ExtLink href={links.solscanAccount(t.wallet)} className="num truncate text-xs" title={t.wallet}>{shortAddr(t.wallet)}</ExtLink>
                      <span className="num text-right text-xs">{amount(t.sol)} SOL</span>
                      <span className="num text-right text-xs text-muted-foreground">{duration(now - t.ts)}</span>
                      <ExtLink href={links.solscanTx(t.signature)} className="text-right text-xs" title="Open transaction on Solscan">Tx</ExtLink>
                    </li>
                  ))}
                </ul>
              )}
            </Section>

            <Section title="Social mentions" aside={mentions.length ? String(mentions.length) : undefined}>
              {mentions.length === 0 ? <p className="text-muted-foreground">No posts mention this token yet.</p> : (
                <ul className="space-y-2">
                  {mentions.map((p) => (
                    <li key={p.id}>
                      <div className="flex items-baseline gap-2">
                        <span className="min-w-0 truncate font-medium">{p.handle ? `@${p.handle}` : "Unknown author"}</span>
                        <ExtLink href={p.url} className="num ml-auto shrink-0 text-xs" title="Open post on X">{duration(now - p.createdAt)}</ExtLink>
                      </div>
                      <p className="line-clamp-3 text-xs text-muted-foreground [overflow-wrap:anywhere]">{p.text}</p>
                    </li>
                  ))}
                </ul>
              )}
            </Section>
          </div>
        )}
      </SheetContent>
    </Sheet>
  );
}
