"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { Check, Copy, Star } from "lucide-react";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { links, shortAddr } from "@/lib/format";
import type { TokenStatus } from "@/lib/types";

export function Panel({ title, heading, count, actions, toolbar, className, children }: {
  title: string; heading?: ReactNode; count?: number | string; actions?: ReactNode; toolbar?: ReactNode; className?: string; children: ReactNode;
}) {
  return (
    <section aria-label={title} className={cn("flex min-h-0 min-w-0 flex-col rounded-md border bg-card", className)}>
      <header className="flex h-9 shrink-0 items-center gap-2 border-b px-3">
        {heading ?? <h2 className="label text-foreground">{title}</h2>}
        {count !== undefined && <span className="num text-[0.6875rem] text-muted-foreground">{count}</span>}
        <div className="ml-auto flex items-center gap-1">{actions}</div>
      </header>
      {toolbar && <div className="flex shrink-0 flex-wrap items-center gap-2 border-b px-3 py-2">{toolbar}</div>}
      <div className="scroll-thin relative min-h-0 flex-1 overflow-auto">{children}</div>
    </section>
  );
}

export function SkeletonRows({ rows = 6, avatar = false }: { rows?: number; avatar?: boolean }) {
  return (
    <div aria-hidden className="divide-y">
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="flex items-center gap-3 px-3 py-2.5">
          {avatar && <Skeleton className="size-7 shrink-0 rounded-full" />}
          <div className="flex-1 space-y-1.5">
            <Skeleton className="h-3" style={{ width: `${38 + ((i * 17) % 40)}%` }} />
            <Skeleton className="h-2.5" style={{ width: `${60 + ((i * 11) % 30)}%` }} />
          </div>
          <Skeleton className="h-3 w-10" />
        </div>
      ))}
    </div>
  );
}

export function EmptyState({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className="flex h-full min-h-28 flex-col items-center justify-center gap-1 px-6 py-8 text-center">
      <p className="text-foreground">{title}</p>
      {hint && <p className="max-w-[40ch] text-pretty text-muted-foreground">{hint}</p>}
    </div>
  );
}

export function Segmented<T extends string>({ value, onChange, options, label }: {
  value: T; onChange: (v: T) => void; options: { value: T; label: string; count?: number }[]; label: string;
}) {
  return (
    <div role="group" aria-label={label} className="flex max-w-full overflow-x-auto rounded-sm border bg-background p-0.5 [scrollbar-width:none]">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          aria-pressed={value === o.value}
          onClick={() => onChange(o.value)}
          className={cn(
            "flex h-6 shrink-0 items-center gap-1.5 rounded-[3px] px-2 text-xs whitespace-nowrap text-muted-foreground outline-none transition-colors duration-100 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring max-xl:h-8 max-xl:px-3",
            value === o.value && "bg-secondary text-foreground",
          )}
        >
          {o.label}
          {o.count !== undefined && <span className="num text-[0.6875rem] text-faint">{o.count}</span>}
        </button>
      ))}
    </div>
  );
}

const STATUS: Record<TokenStatus, { label: string; className: string }> = {
  passed: { label: "Passed", className: "border-positive/40 bg-positive-soft text-positive" },
  deferred: { label: "Deferred", className: "border-border-strong bg-muted text-muted-foreground" },
  rejected: { label: "Rejected", className: "border-negative/40 bg-negative-soft text-negative-text" },
};

export function StatusBadge({ status }: { status: TokenStatus }) {
  const s = STATUS[status];
  return (
    <span className={cn("inline-flex h-5 shrink-0 items-center rounded-sm border px-1.5 text-[0.6875rem] font-medium whitespace-nowrap", s.className)}>
      {s.label}
    </span>
  );
}

export function Tag({ children, tone = "neutral", className }: { children: ReactNode; tone?: "neutral" | "highlight" | "positive" | "negative"; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex h-[1.125rem] max-w-full shrink-0 items-center rounded-sm border px-1 text-[0.6875rem] whitespace-nowrap",
        tone === "neutral" && "border-border-strong text-muted-foreground",
        tone === "highlight" && "border-highlight/40 bg-highlight-soft text-highlight",
        tone === "positive" && "border-positive/40 bg-positive-soft text-positive",
        tone === "negative" && "border-negative/40 bg-negative-soft text-negative-text",
        className,
      )}
    >
      <span className="truncate">{children}</span>
    </span>
  );
}

export function CopyButton({ value, label, className }: { value: string; label: string; className?: string }) {
  const [copied, setCopied] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);
  return (
    <button
      type="button"
      aria-label={copied ? "Copied" : label}
      title={copied ? "Copied" : label}
      onClick={(e) => {
        e.stopPropagation();
        navigator.clipboard?.writeText(value).then(() => {
          setCopied(true);
          if (timer.current) clearTimeout(timer.current);
          timer.current = setTimeout(() => setCopied(false), 1400);
        }, () => {});
      }}
      className={cn(
        "relative inline-flex size-5 shrink-0 items-center justify-center rounded-sm text-faint outline-none transition-[color,transform] duration-100 after:absolute after:-inset-2 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring active:scale-[0.92]",
        copied && "text-positive hover:text-positive",
        className,
      )}
    >
      {copied ? <Check className="size-3" /> : <Copy className="size-3" />}
    </button>
  );
}

export function Address({ value, label = "Copy address", className }: { value: string; label?: string; className?: string }) {
  return (
    <span className={cn("inline-flex min-w-0 items-center gap-1", className)}>
      <span className="num text-xs text-muted-foreground" title={value}>{shortAddr(value)}</span>
      <CopyButton value={value} label={label} />
    </span>
  );
}

export function PinButton({ pinned, onToggle, symbol }: { pinned: boolean; onToggle: () => void; symbol: string }) {
  return (
    <button
      type="button"
      aria-pressed={pinned}
      aria-label={pinned ? `Unpin ${symbol}` : `Pin ${symbol}`}
      title={pinned ? "Unpin" : "Pin to watchlist"}
      onClick={(e) => { e.stopPropagation(); onToggle(); }}
      className={cn(
        "relative inline-flex size-6 shrink-0 items-center justify-center rounded-sm text-faint outline-none transition-[color,transform] duration-100 after:absolute after:-inset-1.5 hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring active:scale-[0.92]",
        pinned && "text-foreground",
      )}
    >
      <Star className="size-3.5" fill={pinned ? "currentColor" : "none"} />
    </button>
  );
}

export function ExtLink({ href, children, className, title }: { href: string; children: ReactNode; className?: string; title?: string }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer noopener"
      title={title}
      onClick={(e) => e.stopPropagation()}
      className={cn("rounded-sm text-muted-foreground underline-offset-2 outline-none transition-colors duration-100 hover:text-foreground hover:underline focus-visible:ring-2 focus-visible:ring-ring", className)}
    >
      {children}
    </a>
  );
}

export function TokenLinks({ mint, className }: { mint: string; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2 text-xs", className)}>
      <ExtLink href={links.dexscreener(mint)} title="Open on DexScreener">DEX</ExtLink>
      <ExtLink href={links.birdeye(mint)} title="Open on Birdeye">BE</ExtLink>
      <ExtLink href={links.solscanToken(mint)} title="Open on Solscan">SCAN</ExtLink>
    </span>
  );
}

function initials(name: string): string {
  const seg = typeof Intl.Segmenter === "function" ? new Intl.Segmenter() : null;
  const first = (w: string) => (seg ? [...seg.segment(w)][0]?.segment : w[0]) ?? "";
  const words = name.replace(/^@/, "").split(/[\s_.-]+/).filter((w) => /[\p{L}\p{N}]/u.test(w));
  if (!words.length) return "?";
  return (first(words[0]) + (words.length > 1 ? first(words[words.length - 1]) : "")).toUpperCase();
}

export function Avatar({ name, src }: { name: string; src?: string }) {
  const [failed, setFailed] = useState(false);
  return (
    <span aria-hidden className="flex size-7 shrink-0 items-center justify-center overflow-hidden rounded-full border bg-secondary text-[0.625rem] font-medium text-muted-foreground">
      {src && !failed ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={src} alt="" className="size-full object-cover" onError={() => setFailed(true)} />
      ) : initials(name)}
    </span>
  );
}

export function Sparkline({ values, width = 64, height = 20, className }: { values: number[]; width?: number; height?: number; className?: string }) {
  if (values.length < 2) return <span className={cn("inline-block text-faint", className)} style={{ width }}>–</span>;
  const min = Math.min(...values);
  const span = Math.max(...values) - min || 1;
  const pts = values.map((v, i) => `${((i / (values.length - 1)) * width).toFixed(1)},${(height - 1 - ((v - min) / span) * (height - 2)).toFixed(1)}`).join(" ");
  const up = values[values.length - 1] >= values[0];
  return (
    <svg aria-hidden width={width} height={height} viewBox={`0 0 ${width} ${height}`} className={cn("shrink-0", className)}>
      <polyline points={pts} fill="none" strokeWidth="1.25" strokeLinejoin="round" stroke={up ? "var(--positive)" : "var(--negative)"} />
    </svg>
  );
}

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
