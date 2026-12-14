import type { Snapshot, TrackerEvent, TrackerSource } from "./types";

/**
 * Reads from the Python tracker once it exposes an HTTP API.
 *
 *   GET {base}/api/snapshot           -> Snapshot
 *   GET {base}/api/events?since={ms}  -> TrackerEvent[]
 *
 * Polling keeps this working behind any host. To move to Socket.IO, replace the
 * interval in `subscribe` with a socket that calls `onEvent` for each message.
 */
export class BotSource implements TrackerSource {
  readonly kind = "bot" as const;
  private since = Date.now();

  constructor(private base: string, private pollMs = 3000) {
    this.base = base.replace(/\/+$/, "");
  }

  private async get<T>(path: string): Promise<T> {
    const tok =
      typeof window !== "undefined"
        ? window.sessionStorage.getItem("trading_api_token")?.trim()
        : undefined;
    const headers: Record<string, string> = tok ? { Authorization: `Bearer ${tok}` } : {};
    const res = await fetch(`${this.base}${path}`, { cache: "no-store", headers });
    if (!res.ok) throw new Error(`Tracker API returned ${res.status}`);
    return (await res.json()) as T;
  }

  async snapshot(): Promise<Snapshot> {
    const snap = await this.get<Snapshot>("/api/snapshot");
    this.since = Date.now();
    return snap;
  }

  subscribe(onEvent: (e: TrackerEvent) => void, onStatus: (connected: boolean) => void): () => void {
    let stopped = false;
    const tick = async () => {
      try {
        const asked = Date.now();
        const events = await this.get<TrackerEvent[]>(`/api/events?since=${this.since}`);
        this.since = asked;
        if (stopped) return;
        onStatus(true);
        events.forEach(onEvent);
      } catch {
        if (!stopped) onStatus(false);
      }
    };
    const timer = setInterval(tick, this.pollMs);
    return () => {
      stopped = true;
      clearInterval(timer);
    };
  }
}
