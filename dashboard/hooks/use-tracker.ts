"use client";

import { useCallback, useEffect, useMemo, useReducer, useState } from "react";
import { BotSource } from "@/lib/bot-source";
import { PlaceholderSource, type PlaceholderMode } from "@/lib/mock";
import type { Snapshot, TrackerEvent, TrackerSource } from "@/lib/types";

const MAX_ROWS = 200;

type State =
  | { phase: "loading"; data: null; error: null }
  | { phase: "ready"; data: Snapshot; error: null }
  | { phase: "error"; data: null; error: string };

type Action = { type: "loaded"; data: Snapshot } | { type: "failed"; error: string } | { type: "event"; event: TrackerEvent } | { type: "reset" };

function prepend<T>(list: T[], item: T, key: (x: T) => string): T[] {
  const k = key(item);
  return [item, ...list.filter((x) => key(x) !== k)].slice(0, MAX_ROWS);
}

function reducer(state: State, action: Action): State {
  switch (action.type) {
    case "reset":
      return { phase: "loading", data: null, error: null };
    case "loaded":
      return { phase: "ready", data: action.data, error: null };
    case "failed":
      return { phase: "error", data: null, error: action.error };
    case "event": {
      if (state.phase !== "ready") return state;
      const d = state.data;
      const e = action.event;
      const data: Snapshot =
        e.type === "token" ? { ...d, tokens: prepend(d.tokens, e.payload, (t) => t.mint) }
        : e.type === "post" ? { ...d, posts: prepend(d.posts, e.payload, (p) => p.id) }
        : e.type === "trade" ? { ...d, trades: prepend(d.trades, e.payload, (t) => t.id) }
        : { ...d, alerts: prepend(d.alerts, e.payload, (a) => a.id) };
      return { phase: "ready", data, error: null };
    }
  }
}

function createSource(): TrackerSource {
  const mode = new URLSearchParams(window.location.search).get("data");
  if (mode === "worst" || mode === "empty" || mode === "demo") {
    return new PlaceholderSource(mode as PlaceholderMode);
  }
  const api = process.env.NEXT_PUBLIC_TRACKER_API?.trim();
  if (api) return new BotSource(api);
  // In local dev, Next.js proxies `/api/snapshot` and `/api/events` directly to the live Python bot on :8787.
  if (process.env.NODE_ENV === "development") return new BotSource("");
  return new PlaceholderSource("demo");
}

export function useTracker() {
  const [state, dispatch] = useReducer(reducer, { phase: "loading", data: null, error: null });
  const [connected, setConnected] = useState(false);
  const [kind, setKind] = useState<TrackerSource["kind"] | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const source = createSource();
    setKind(source.kind);
    let unsubscribe = () => {};
    let cancelled = false;
    dispatch({ type: "reset" });
    source.snapshot().then(
      (data) => {
        if (cancelled) return;
        dispatch({ type: "loaded", data });
        unsubscribe = source.subscribe((event) => dispatch({ type: "event", event }), setConnected);
      },
      (err: unknown) => {
        if (!cancelled) dispatch({ type: "failed", error: err instanceof Error ? err.message : "Could not reach the tracker" });
      },
    );
    return () => {
      cancelled = true;
      unsubscribe();
    };
  }, [attempt]);

  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  return useMemo(() => ({ ...state, connected, kind, retry }), [state, connected, kind, retry]);
}

const PIN_KEY = "tracker.pinned.v1";

export function usePinned() {
  const [pinned, setPinned] = useState<string[]>([]);

  useEffect(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(PIN_KEY) ?? "[]");
      if (Array.isArray(saved)) setPinned(saved.filter((x) => typeof x === "string"));
    } catch {}
  }, []);

  const toggle = useCallback((mint: string) => {
    setPinned((cur) => {
      const next = cur.includes(mint) ? cur.filter((m) => m !== mint) : [mint, ...cur];
      try {
        localStorage.setItem(PIN_KEY, JSON.stringify(next));
      } catch {}
      return next;
    });
  }, []);

  return { pinned, toggle };
}

/** Re-renders relative times without each row owning a timer. */
export function useNow(intervalMs = 5000) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), intervalMs);
    return () => clearInterval(t);
  }, [intervalMs]);
  return now;
}
