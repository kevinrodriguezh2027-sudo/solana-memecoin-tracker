"use client";

import { useCallback, useEffect, useRef, useState } from "react";

export interface TradingStats {
  enabled: boolean;
  mode: "paper" | "live";
  kill_switch: boolean;
  starting_bankroll_sol: number;
  available_sol: number;
  open_positions: number;
  closed_positions: number;
  realized_pnl_sol: number;
  unrealized_pnl_sol: number;
  total_pnl_sol: number;
  win_rate_pct: number;
  profit_factor: number;
  daily_pnl_sol: number;
  armed_kol_watches: number;
}

export interface EquityPoint {
  ts: number;
  balance_sol: number;
  label: string;
}

export interface TradingPosition {
  mint: string;
  symbol: string;
  strategy: "SCALP" | "HOLD";
  mode: "paper" | "live";
  status: "open" | "closed";
  alpha_score: number;
  entry_sol: number;
  remaining_cost_sol: number;
  realized_sol: number;
  token_amount: number;
  initial_token_amount: number;
  entry_price_usd: number;
  current_price_usd: number;
  peak_price_usd: number;
  entry_liquidity_usd: number;
  tp1_hit: number | boolean;
  tp2_hit: number | boolean;
  opened_at: number;
  closed_at: number | null;
  close_reason: string | null;
  kol_handle: string | null;
  kol_tweet_id: string | null;
  kol_url: string | null;
}

export interface TradingFill {
  id: number;
  mint: string;
  symbol: string;
  side: "BUY" | "SELL";
  mode: "paper" | "live";
  strategy: "SCALP" | "HOLD";
  sol_amount: number;
  token_amount: number;
  price_usd: number | null;
  pnl_sol: number | null;
  pnl_pct: number | null;
  reason: string;
  tx_sig: string;
  ts: number;
}

export interface KolWatchItem {
  tweet_id: string;
  handle: string;
  url: string;
  mint: string;
  created_at: number;
  status: "active" | "deleted" | "unavailable";
  last_checked: number;
}

export interface TerminalPayload {
  stats: TradingStats;
  equity_curve: EquityPoint[];
  positions: TradingPosition[];
  trades: TradingFill[];
  kol_watches: KolWatchItem[];
}

const DEMO_TERMINAL: TerminalPayload = {
  stats: {
    enabled: true,
    mode: "paper",
    kill_switch: false,
    starting_bankroll_sol: 10.0,
    available_sol: 11.42,
    open_positions: 2,
    closed_positions: 6,
    realized_pnl_sol: 2.31,
    unrealized_pnl_sol: 0.56,
    total_pnl_sol: 2.87,
    win_rate_pct: 66.7,
    profit_factor: 3.12,
    daily_pnl_sol: 1.48,
    armed_kol_watches: 2,
  },
  equity_curve: [
    { ts: 1, balance_sol: 10.0, label: "Start" },
    { ts: 2, balance_sol: 10.34, label: "PEPE2 (+0.34 SOL)" },
    { ts: 3, balance_sol: 10.18, label: "RUGX (-0.16 SOL)" },
    { ts: 4, balance_sol: 10.92, label: "BONKAI (+0.74 SOL)" },
    { ts: 5, balance_sol: 11.45, label: "SOLCAT (+0.53 SOL)" },
    { ts: 6, balance_sol: 11.24, label: "SHILL (-0.21 SOL · KOL del)" },
    { ts: 7, balance_sol: 12.31, label: "NEURAL (+1.07 SOL)" },
    { ts: 8, balance_sol: 12.87, label: "Now (live mark)" },
  ],
  positions: [
    {
      mint: "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU",
      symbol: "NEURAL",
      strategy: "HOLD",
      mode: "paper",
      status: "open",
      alpha_score: 86.5,
      entry_sol: 0.85,
      remaining_cost_sol: 0.55,
      realized_sol: 0.49,
      token_amount: 420000,
      initial_token_amount: 650000,
      entry_price_usd: 0.00024,
      current_price_usd: 0.00041,
      peak_price_usd: 0.00044,
      entry_liquidity_usd: 64000,
      tp1_hit: true,
      tp2_hit: false,
      opened_at: Date.now() / 1000 - 1420,
      closed_at: null,
      close_reason: null,
      kol_handle: "ansem_watch",
      kol_tweet_id: "1902348811223344",
      kol_url: "https://x.com/ansem_watch/status/1902348811223344",
    },
    {
      mint: "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
      symbol: "KINETIC",
      strategy: "SCALP",
      mode: "paper",
      status: "open",
      alpha_score: 71.0,
      entry_sol: 0.42,
      remaining_cost_sol: 0.42,
      realized_sol: 0.0,
      token_amount: 910000,
      initial_token_amount: 910000,
      entry_price_usd: 0.000092,
      current_price_usd: 0.000112,
      peak_price_usd: 0.000116,
      entry_liquidity_usd: 29500,
      tp1_hit: false,
      tp2_hit: false,
      opened_at: Date.now() / 1000 - 380,
      closed_at: null,
      close_reason: null,
      kol_handle: "sol_alpha_kol",
      kol_tweet_id: "1902349988776655",
      kol_url: "https://x.com/sol_alpha_kol/status/1902349988776655",
    },
  ],
  trades: [
    {
      id: 12,
      mint: "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU",
      symbol: "NEURAL",
      side: "SELL",
      mode: "paper",
      strategy: "HOLD",
      sol_amount: 0.49,
      token_amount: 230000,
      price_usd: 0.00039,
      pnl_sol: 0.19,
      pnl_pct: 63.3,
      reason: "TP1 hit (+63.3% >= +60%)",
      tx_sig: "paper-sell-1797207100",
      ts: Date.now() / 1000 - 520,
    },
    {
      id: 11,
      mint: "SHILL99999999999999999999999999999999999999",
      symbol: "SHILL",
      side: "SELL",
      mode: "paper",
      strategy: "SCALP",
      sol_amount: 0.29,
      token_amount: 500000,
      price_usd: 0.00011,
      pnl_sol: -0.21,
      pnl_pct: -42.0,
      reason: "KOL @shill_dev deleted tweet 190230011 (live J7 event)",
      tx_sig: "paper-sell-1797206400",
      ts: Date.now() / 1000 - 2100,
    },
    {
      id: 10,
      mint: "SOLCAT8888888888888888888888888888888888888",
      symbol: "SOLCAT",
      side: "SELL",
      mode: "paper",
      strategy: "SCALP",
      sol_amount: 0.98,
      token_amount: 800000,
      price_usd: 0.00024,
      pnl_sol: 0.53,
      pnl_pct: 117.8,
      reason: "trailing stop (-10.2% from peak, trail 9.8%)",
      tx_sig: "paper-sell-1797205100",
      ts: Date.now() / 1000 - 4100,
    },
  ],
  kol_watches: [
    {
      tweet_id: "1902348811223344",
      handle: "ansem_watch",
      url: "https://x.com/ansem_watch/status/1902348811223344",
      mint: "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU",
      created_at: Date.now() / 1000 - 1420,
      status: "active",
      last_checked: Date.now() / 1000 - 2,
    },
    {
      tweet_id: "1902349988776655",
      handle: "sol_alpha_kol",
      url: "https://x.com/sol_alpha_kol/status/1902349988776655",
      mint: "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263",
      created_at: Date.now() / 1000 - 380,
      status: "active",
      last_checked: Date.now() / 1000 - 2,
    },
  ],
};

function apiBase(): string {
  const explicit = process.env.NEXT_PUBLIC_TRADING_API?.trim();
  if (explicit) {
    const clean = explicit.replace(/\/+$/, "");
    return clean.endsWith("/api") ? clean : `${clean}/api`;
  }
  return process.env.NODE_ENV === "development" ? "/bot-api" : "http://127.0.0.1:8787/api";
}

function authHeaders(): HeadersInit {
  if (typeof window === "undefined") return {};
  const tok = window.sessionStorage.getItem("trading_api_token")?.trim();
  return tok ? { Authorization: `Bearer ${tok}` } : {};
}

export function useTrading() {
  const [data, setData] = useState<TerminalPayload>(DEMO_TERMINAL);
  const [liveApi, setLiveApi] = useState(false);
  const [busyMint, setBusyMint] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const everConnected = useRef(false);

  const fetchTerminal = useCallback(async () => {
    try {
      const res = await fetch(`${apiBase()}/terminal`, {
        cache: "no-store",
        headers: authHeaders(),
      });
      if (!res.ok) throw new Error(`status ${res.status}`);
      const json = (await res.json()) as TerminalPayload;
      everConnected.current = true;
      setData(json);
      setLiveApi(true);
    } catch {
      setLiveApi(false);
    }
  }, []);

  useEffect(() => {
    fetchTerminal();
    const timer = setInterval(fetchTerminal, 3000);
    return () => clearInterval(timer);
  }, [fetchTerminal]);

  const liquidate = useCallback(
    async (mint: string) => {
      setBusyMint(mint);
      setActionError(null);
      try {
        if (liveApi || everConnected.current) {
          const res = await fetch(`${apiBase()}/liquidate/${mint}`, {
            method: "POST",
            headers: authHeaders(),
          });
          const body = await res.json().catch(() => ({}));
          if (!res.ok || body?.ok === false) {
            setActionError(body?.error || `Emergency sell rejected (HTTP ${res.status})`);
            return;
          }
          await fetchTerminal();
        } else {
          // Pure demo mode (never connected to a real backend): allow local preview testing
          setData((cur) => {
            const target = cur.positions.find((p) => p.mint === mint);
            if (!target) return cur;
            const pnl =
              target.entry_price_usd > 0
                ? target.remaining_cost_sol * (target.current_price_usd / target.entry_price_usd - 1)
                : 0;
            const closed: TradingPosition = {
              ...target,
              status: "closed",
              closed_at: Date.now() / 1000,
              close_reason: "manual panic liquidation",
              realized_sol: target.realized_sol + target.remaining_cost_sol + pnl,
              remaining_cost_sol: 0,
              token_amount: 0,
            };
            const fill: TradingFill = {
              id: Date.now(),
              mint: target.mint,
              symbol: target.symbol,
              side: "SELL",
              mode: target.mode,
              strategy: target.strategy,
              sol_amount: Math.max(0, target.remaining_cost_sol + pnl),
              token_amount: target.token_amount,
              price_usd: target.current_price_usd,
              pnl_sol: Number(pnl.toFixed(4)),
              pnl_pct: target.remaining_cost_sol > 0 ? Number(((pnl / target.remaining_cost_sol) * 100).toFixed(1)) : 0,
              reason: "manual panic liquidation",
              tx_sig: `paper-panic-${Date.now()}`,
              ts: Date.now() / 1000,
            };
            const nextOpen = cur.positions.filter((p) => p.status === "open" && p.mint !== mint);
            return {
              ...cur,
              stats: {
                ...cur.stats,
                open_positions: nextOpen.length,
                closed_positions: cur.stats.closed_positions + 1,
                armed_kol_watches: cur.kol_watches.filter((w) => w.mint !== mint).length,
              },
              positions: cur.positions.map((p) => (p.mint === mint ? closed : p)),
              trades: [fill, ...cur.trades],
              kol_watches: cur.kol_watches.filter((w) => w.mint !== mint),
            };
          });
        }
      } catch (e) {
        setActionError(e instanceof Error ? e.message : "Emergency sell request failed");
      } finally {
        setBusyMint(null);
      }
    },
    [liveApi, fetchTerminal],
  );

  const toggleKillSwitch = useCallback(async () => {
    setActionError(null);
    if (liveApi || everConnected.current) {
      try {
        const res = await fetch(`${apiBase()}/kill-switch`, {
          method: "POST",
          headers: authHeaders(),
        });
        const body = await res.json().catch(() => ({}));
        if (!res.ok || body?.ok === false) {
          setActionError(body?.error || `Bot toggle failed (HTTP ${res.status})`);
          return;
        }
        await fetchTerminal();
      } catch (e) {
        setActionError(e instanceof Error ? e.message : "Bot toggle request failed");
      }
    } else {
      setData((cur) => ({
        ...cur,
        stats: { ...cur.stats, kill_switch: !cur.stats.kill_switch },
      }));
    }
  }, [liveApi, fetchTerminal]);

  return { data, liveApi, busyMint, actionError, clearError: () => setActionError(null), liquidate, toggleKillSwitch };
}
