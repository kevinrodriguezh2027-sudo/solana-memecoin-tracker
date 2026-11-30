// Data contract between the dashboard and the Python tracker bot.
// The bot API should return a `Snapshot` and push `TrackerEvent`s; see README.

export type TokenStatus = "passed" | "deferred" | "rejected";

export interface Check {
  name: string;
  passed: boolean;
  detail: string;
}

export interface Holder {
  address: string;
  label?: string;
  pct: number;
}

export interface TokenTrade {
  signature: string;
  side: "buy" | "sell";
  wallet: string;
  sol: number;
  ts: number;
}

export interface Token {
  mint: string;
  symbol: string;
  name: string;
  status: TokenStatus;
  /** Why it was rejected or deferred. */
  reason?: string;
  /** Where the bot found it, e.g. "dexscreener/token-profiles", "helius/PumpSwap". */
  source: string;
  discoveredAt: number;
  pairCreatedAt: number | null;
  priceUsd: number | null;
  priceChangeH1: number | null;
  liquidityUsd: number | null;
  volumeH1: number | null;
  marketCapUsd: number | null;
  buysH1: number | null;
  sellsH1: number | null;
  top10Pct: number | null;
  /** null = not checked yet */
  mintAuthorityRevoked: boolean | null;
  freezeAuthorityRevoked: boolean | null;
  checks: Check[];
  priceSeries: number[];
  holders: Holder[];
  trades: TokenTrade[];
}

export interface SocialPost {
  id: string;
  event: "tweet" | "tweet_update" | "external_message";
  handle: string;
  displayName: string;
  avatarUrl?: string;
  text: string;
  createdAt: number;
  url: string;
  matchedHandle: boolean;
  matchedKeywords: string[];
  contractAddresses: string[];
}

export interface WhaleTrade {
  id: string;
  wallet: string;
  label: string;
  side: "buy" | "sell";
  mint: string;
  symbol: string;
  tokenAmount: number;
  sol: number;
  usd: number | null;
  ts: number;
  signature: string;
}

export type AlertType = "token" | "whale" | "social" | "system";

export interface Alert {
  id: string;
  type: AlertType;
  title: string;
  body: string;
  ts: number;
  mint?: string;
  /** false when Telegram delivery failed or is not configured */
  delivered: boolean;
}

export interface SourceStatus {
  id: "dexscreener" | "helius" | "wallets" | "j7" | "telegram";
  label: string;
  state: "online" | "degraded" | "offline";
  detail: string;
}

export interface TrackerConfig {
  filters: {
    minLiquidityUsd: number;
    maxTop10Pct: number;
    minAgeMin: number;
    maxAgeMin: number;
    minVolumeH1Usd: number;
    minTxnsH1: number;
    requireMintRevoked: boolean;
    requireFreezeRevoked: boolean;
  };
  wallets: { address: string; label: string }[];
  handles: string[];
  keywords: string[];
  sources: SourceStatus[];
}

export interface Snapshot {
  tokens: Token[];
  posts: SocialPost[];
  trades: WhaleTrade[];
  alerts: Alert[];
  config: TrackerConfig;
  solUsd: number | null;
}

export type TrackerEvent =
  | { type: "token"; payload: Token }
  | { type: "post"; payload: SocialPost }
  | { type: "trade"; payload: WhaleTrade }
  | { type: "alert"; payload: Alert };

export interface TrackerSource {
  readonly kind: "placeholder" | "bot";
  snapshot(): Promise<Snapshot>;
  /** Push live events; returns an unsubscribe function. */
  subscribe(onEvent: (e: TrackerEvent) => void, onStatus: (connected: boolean) => void): () => void;
}
