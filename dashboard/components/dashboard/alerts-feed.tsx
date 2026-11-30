"use client";

import { useState } from "react";
import { clock } from "@/lib/format";
import type { Alert, AlertType } from "@/lib/types";
import { EmptyState, Panel, Segmented, SkeletonRows, Tag } from "./primitives";

type Filter = "all" | AlertType;
const TYPE_LABEL: Record<AlertType, string> = { token: "Token", whale: "Whale", social: "Social", system: "System" };

export function AlertsFeed({ alerts, onSelectMint, className }: { alerts: Alert[] | null; onSelectMint: (mint: string) => void; className?: string }) {
  const [filter, setFilter] = useState<Filter>("all");
  const shown = (alerts ?? []).filter((a) => filter === "all" || a.type === filter);

  return (
    <Panel
      title="Alerts"
      count={alerts ? shown.length : undefined}
      className={className}
      actions={<span className="text-[0.6875rem] text-faint">Telegram mirror</span>}
      toolbar={
        <Segmented label="Alert type" value={filter} onChange={setFilter} options={[
          { value: "all", label: "All" }, { value: "token", label: "Token" }, { value: "whale", label: "Whale" },
          { value: "social", label: "Social" }, { value: "system", label: "System" },
        ]} />
      }
    >
      {!alerts ? <SkeletonRows rows={6} /> : shown.length === 0 ? (
        alerts.length === 0
          ? <EmptyState title="No alerts sent yet" hint="Every alert the bot sends to Telegram is listed here." />
          : <EmptyState title={`No ${TYPE_LABEL[filter as AlertType].toLowerCase()} alerts yet`} />
      ) : (
        <ul className="divide-y">
          {shown.map((a) => {
            const body = (
              <>
                <div className="flex items-center gap-1.5">
                  <Tag>{TYPE_LABEL[a.type]}</Tag>
                  <span className="min-w-0 truncate font-medium" title={a.title}>{a.title}</span>
                  <time className="num ml-auto shrink-0 text-xs text-muted-foreground">{clock(a.ts)}</time>
                </div>
                <p className="mt-0.5 line-clamp-2 text-xs text-muted-foreground [overflow-wrap:anywhere]">{a.body}</p>
                {!a.delivered && <p className="mt-1 text-xs text-negative-text">Not delivered to Telegram</p>}
              </>
            );
            return (
              <li key={a.id} className="row-enter">
                {a.mint ? (
                  <button type="button" onClick={() => onSelectMint(a.mint!)} className="block w-full px-3 py-2 text-left outline-none transition-colors duration-100 hover:bg-surface-raised focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset">
                    {body}
                  </button>
                ) : <div className="px-3 py-2">{body}</div>}
              </li>
            );
          })}
        </ul>
      )}
    </Panel>
  );
}
