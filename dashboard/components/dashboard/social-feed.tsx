"use client";

import { useMemo, useState } from "react";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";
import { duration, shortAddr } from "@/lib/format";
import type { SocialPost } from "@/lib/types";
import { Avatar, CopyButton, EmptyState, ExtLink, Panel, Segmented, SkeletonRows, Tag } from "./primitives";

type Mode = "all" | "matched";

export function SocialFeed({ posts, now, onSelectMint, className }: {
  posts: SocialPost[] | null; now: number; onSelectMint: (mint: string) => void; className?: string;
}) {
  const [mode, setMode] = useState<Mode>("all");
  const [query, setQuery] = useState("");

  const matched = (p: SocialPost) => p.matchedHandle || p.matchedKeywords.length > 0;
  const shown = useMemo(() => {
    const q = query.trim().toLowerCase().replace(/^@/, "");
    return (posts ?? []).filter((p) => (mode === "all" || matched(p)) && (!q || p.handle.toLowerCase().includes(q) || p.text.toLowerCase().includes(q)));
  }, [posts, mode, query]);

  return (
    <Panel
      title="Social feed"
      count={posts ? shown.length : undefined}
      className={className}
      actions={<span className="text-[0.6875rem] text-faint">J7Tracker</span>}
      toolbar={
        <>
          <Segmented label="Post filter" value={mode} onChange={setMode} options={[{ value: "all", label: "All" }, { value: "matched", label: "Matched", count: posts?.filter(matched).length }]} />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Handle or keyword"
            aria-label="Filter posts by handle or keyword"
            className="h-7 min-w-28 flex-1 text-base md:text-xs max-xl:h-9"
          />
        </>
      }
    >
      {!posts ? <SkeletonRows rows={8} avatar /> : shown.length === 0 ? (
        posts.length === 0
          ? <EmptyState title="No posts yet" hint="Posts appear here once the bot is connected to J7Tracker." />
          : <EmptyState title="No posts match" hint="Clear the search or switch to All." />
      ) : (
        <ul className="divide-y">
          {shown.map((p) => {
            const isMatch = matched(p);
            const author = p.handle ? `@${p.handle}` : "Unknown author";
            return (
              <li key={p.id} className={cn("row-enter relative flex gap-2.5 px-3 py-2.5", isMatch && "bg-highlight-soft before:absolute before:inset-y-0 before:left-0 before:w-0.5 before:bg-highlight")}>
                <Avatar name={p.displayName || p.handle} src={p.avatarUrl} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-baseline gap-1.5">
                    {p.displayName && <span className="min-w-0 shrink truncate font-medium">{p.displayName}</span>}
                    <span className="min-w-0 shrink-[2] truncate text-muted-foreground" title={author}>{author}</span>
                    <ExtLink href={p.url} className="num ml-auto shrink-0 text-xs" title="Open post on X">
                      {duration(now - p.createdAt)}
                    </ExtLink>
                  </div>
                  {p.text
                    ? <p className="mt-0.5 line-clamp-6 whitespace-pre-line [overflow-wrap:anywhere]">{p.text.replace(/\n{3,}/g, "\n\n")}</p>
                    : <p className="mt-0.5 text-muted-foreground">No text in this post.</p>}
                  {(isMatch || p.contractAddresses.length > 0) && (
                    <div className="mt-1.5 flex flex-wrap items-center gap-1">
                      {p.matchedHandle && <Tag tone="highlight">Watched</Tag>}
                      {p.matchedKeywords.map((k) => <Tag key={k} tone="highlight">{k}</Tag>)}
                      {p.contractAddresses.map((ca) => (
                        <span key={ca} className="inline-flex items-center gap-0.5">
                          <button
                            type="button"
                            onClick={() => onSelectMint(ca)}
                            title={`Open token ${ca}`}
                            className="num relative inline-flex h-[1.125rem] items-center rounded-sm border border-border-strong px-1 text-[0.6875rem] text-foreground outline-none transition-colors duration-100 after:absolute after:-inset-y-2 after:inset-x-0 hover:bg-secondary focus-visible:ring-2 focus-visible:ring-ring"
                          >
                            CA {shortAddr(ca)}
                          </button>
                          <CopyButton value={ca} label="Copy contract address" />
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </Panel>
  );
}
