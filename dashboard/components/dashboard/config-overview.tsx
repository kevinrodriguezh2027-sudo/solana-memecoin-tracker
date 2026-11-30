"use client";

import type { ReactNode } from "react";
import { cn } from "@/lib/utils";
import { shortAddr, usd, links } from "@/lib/format";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import type { SourceStatus, TrackerConfig } from "@/lib/types";
import { ExtLink, Panel, SkeletonRows, Tag } from "./primitives";

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-3 px-3 py-1.5">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="num text-right">{children}</dd>
    </div>
  );
}

function OnOff({ on }: { on: boolean }) {
  return (
    <span className={cn("inline-flex items-center gap-1.5", on ? "text-positive" : "text-muted-foreground")}>
      <span className={cn("size-1.5 rounded-full", on ? "bg-positive" : "bg-faint")} />
      {on ? "Required" : "Off"}
    </span>
  );
}

const DOT: Record<SourceStatus["state"], string> = { online: "bg-positive", degraded: "bg-muted-foreground", offline: "bg-negative" };
const STATE_LABEL: Record<SourceStatus["state"], string> = { online: "Online", degraded: "Needs attention", offline: "Offline" };

function Group({ title, count, children }: { title: string; count: number; children: ReactNode }) {
  return (
    <div className="border-t px-3 py-2 first:border-t-0">
      <h3 className="label mb-1.5">{title} <span className="num text-faint">{count}</span></h3>
      {children}
    </div>
  );
}

export function ConfigOverview({ config, className }: { config: TrackerConfig | null; className?: string }) {
  const f = config?.filters;
  return (
    <Panel title="Settings" className={className}>
      {!config || !f ? <SkeletonRows rows={6} /> : (
        <>
          <Group title="Sources" count={config.sources.length}>
            <ul className="space-y-1.5">
              {config.sources.map((x) => (
                <li key={x.id}>
                  <span className="flex items-baseline justify-between gap-3">
                    <span className="flex min-w-0 items-center gap-1.5"><span className={cn("size-1.5 shrink-0 rounded-full", DOT[x.state])} /><span className="truncate">{x.label}</span></span>
                    <span className={cn("shrink-0 text-xs", x.state === "offline" ? "text-negative-text" : "text-muted-foreground")}>{STATE_LABEL[x.state]}</span>
                  </span>
                  {x.state !== "online" && <p className="mt-0.5 pl-3 text-xs text-muted-foreground [overflow-wrap:anywhere]">{x.detail}</p>}
                </li>
              ))}
            </ul>
          </Group>
          <h3 className="label border-t px-3 pt-2">Token filters</h3>
          <dl className="py-1">
            <Row label="Min liquidity">{usd(f.minLiquidityUsd)}</Row>
            <Row label="Max top 10 holders">{f.maxTop10Pct}%</Row>
            <Row label="Pair age">{f.minAgeMin}m to {Math.round(f.maxAgeMin / 60)}h</Row>
            <Row label="Min volume 1h">{usd(f.minVolumeH1Usd)}</Row>
            <Row label="Min transactions 1h">{f.minTxnsH1}</Row>
            <Row label="Mint authority revoked"><OnOff on={f.requireMintRevoked} /></Row>
            <Row label="Freeze authority revoked"><OnOff on={f.requireFreezeRevoked} /></Row>
          </dl>
          <Group title="Watched wallets" count={config.wallets.length}>
            {config.wallets.length === 0 ? <p className="text-muted-foreground">None. Add them under wallets.tracked.</p> : (
              <ul className="space-y-1">
                {config.wallets.map((w) => (
                  <li key={w.address} className="flex items-baseline justify-between gap-3">
                    <span className="min-w-0 truncate" title={w.label}>{w.label || "Unlabelled"}</span>
                    <ExtLink href={links.solscanAccount(w.address)} className="num shrink-0 text-xs" title={w.address}>{shortAddr(w.address)}</ExtLink>
                  </li>
                ))}
              </ul>
            )}
          </Group>
          <Group title="Watched X accounts" count={config.handles.length}>
            {config.handles.length === 0 ? <p className="text-muted-foreground">None. Add them under social.filters.handles.</p> : (
              <div className="flex flex-wrap gap-1">{config.handles.map((h) => <Tag key={h}>@{h}</Tag>)}</div>
            )}
          </Group>
          <Group title="Keywords" count={config.keywords.length}>
            {config.keywords.length === 0 ? <p className="text-muted-foreground">None. Add them under social.filters.keywords.</p> : (
              <div className="flex flex-wrap gap-1">{config.keywords.map((k) => <Tag key={k}>{k}</Tag>)}</div>
            )}
          </Group>
        </>
      )}
    </Panel>
  );
}

export function SettingsSheet({ open, onClose, config }: { open: boolean; onClose: () => void; config: TrackerConfig | null }) {
  return (
    <Sheet open={open} onOpenChange={(o) => { if (!o) onClose(); }}>
      <SheetContent side="right" className="w-full gap-0 overflow-hidden border-border-strong bg-card p-0 data-[side=right]:w-full data-[side=right]:sm:max-w-[24rem]">
        <SheetTitle className="sr-only">Settings</SheetTitle>
        <SheetDescription className="sr-only">What the bot is watching and the filters it applies. Read only; edit config.yaml to change them.</SheetDescription>
        <ConfigOverview config={config} className="h-full rounded-none border-0 pb-[env(safe-area-inset-bottom)] text-[0.8125rem]" />
      </SheetContent>
    </Sheet>
  );
}
