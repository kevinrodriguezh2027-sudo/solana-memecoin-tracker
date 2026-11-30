import type {
  Alert, Check, Holder, Snapshot, SocialPost, Token, TokenStatus, TokenTrade, TrackerConfig, TrackerEvent,
  TrackerSource, WhaleTrade,
} from "./types";

// Placeholder data so the layout can be judged before the bot is connected.
// Addresses and signatures are random base58 strings, not real accounts.

const B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz";

function rng(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const NAMES: [string, string][] = [
  ["GRIND", "Grindset Frog"], ["MOGWAI", "Mogwai"], ["TICKR", "Ticker Tape"], ["BLOBBY", "Blobby"],
  ["SOLCAT", "Sol Cat"], ["WAGMO", "Wagmo"], ["PIXL", "Pixel Dog"], ["ORBIT", "Orbital Hamster"],
  ["NAPCAT", "Nap Cat"], ["DRIP", "Drip Lord"], ["FOMO", "Fomo Fox"], ["KEKW", "Kek Wizard"],
  ["BONKAI", "Bonk AI"], ["GIGA", "Giga Brain"], ["MOONR", "Moon Raccoon"], ["TURBO", "Turbo Toad"],
  ["JEET", "Jeet Slayer"], ["PUMPY", "Pumpy"], ["ZOOMR", "Zoomer Coin"], ["YEET", "Yeet Protocol"],
  ["SNEK", "Snek"], ["CHAD", "Chad Index"], ["LARP", "Larp Capital"], ["DEGEN", "Degen Duck"],
];

const HANDLES: [string, string][] = [
  ["alphacalls_sol", "Alpha Calls"], ["0xDeployer", "deployer.sol"], ["solwhale_watch", "Whale Watch"],
  ["pumpdotnews", "Pump News"], ["cryptokaleo_x", "Kaleo"], ["memescope", "Memescope"],
  ["gm_degens", "gm degens"], ["raydium_radar", "Raydium Radar"], ["onchain_lens", "Onchain Lens"],
  ["tradoor_ansem", "tradoor"],
];

const WALLET_LABELS = ["whale-1", "smart-money-7", "kol-ansem-alt", "sniper-03", "fund-desk", "insider-12"];
const KEYWORDS = ["deploy", "deployed", "ca", "launch", "launching", "live", "stealth", "ticker"];
const SOURCES = ["dexscreener/token-profiles", "dexscreener/token-boosts", "helius/PumpSwap", "helius/Raydium CPMM", "helius/Raydium AMM v4"];

const POST_TEMPLATES = [
  "$SYM just went live on Raydium. LP burned, mint revoked. CA: ADDR",
  "launching $SYM in 10 minutes, stealth, no presale. ticker locked",
  "dev deployed $SYM, already 400 holders. watching closely",
  "$SYM chart looking strong, whales accumulating on the dip",
  "new deploy from a wallet that did 3 runners last month. CA: ADDR",
  "$SYM is live. liquidity added, check the contract yourself first",
  "smart money rotating into $SYM. 6 tracked wallets in so far",
  "not financial advice but $SYM volume just 5x'd in an hour",
];

export const CONFIG: TrackerConfig = {
  filters: {
    minLiquidityUsd: 7500, maxTop10Pct: 30, minAgeMin: 5, maxAgeMin: 1440, minVolumeH1Usd: 5000, minTxnsH1: 50,
    requireMintRevoked: true, requireFreezeRevoked: true,
  },
  wallets: [],
  handles: HANDLES.slice(0, 6).map(([h]) => h),
  keywords: KEYWORDS,
  sources: [
    { id: "dexscreener", label: "DexScreener", state: "online", detail: "Polling 3 feeds every 30 s" },
    { id: "helius", label: "Helius", state: "online", detail: "Watching 3 programs" },
    { id: "wallets", label: "Wallets", state: "online", detail: "Polling 6 wallets every 30 s" },
    { id: "j7", label: "J7Tracker", state: "degraded", detail: "Token expires in 52 min" },
    { id: "telegram", label: "Telegram", state: "online", detail: "Last alert delivered" },
  ],
};

export class Generator {
  private r: () => number;
  private n = 0;
  readonly wallets: { address: string; label: string }[];

  constructor(seed = 20261130) {
    this.r = rng(seed);
    this.wallets = WALLET_LABELS.map((label) => ({ label, address: this.addr() }));
  }

  private pick<T>(xs: T[]): T {
    return xs[Math.floor(this.r() * xs.length)];
  }
  private between(lo: number, hi: number) {
    return lo + this.r() * (hi - lo);
  }
  addr(len = 44): string {
    let s = "";
    for (let i = 0; i < len; i++) s += B58[Math.floor(this.r() * B58.length)];
    return s;
  }
  private id(prefix: string) {
    return `${prefix}-${++this.n}`;
  }

  token(now: number, ageMs = this.between(4, 600) * 60_000, forced?: TokenStatus): Token {
    const [symbol, name] = this.pick(NAMES);
    const roll = this.r();
    const status: TokenStatus = forced ?? (roll < 0.38 ? "passed" : roll < 0.62 ? "deferred" : "rejected");
    const f = CONFIG.filters;
    let liquidity = this.between(9_000, 180_000);
    let volume = this.between(6_000, 420_000);
    let top10 = this.between(9, 28);
    let mintRevoked = true;
    let freezeRevoked = true;
    let reason: string | undefined;
    if (status === "deferred") {
      if (this.r() < 0.5) {
        liquidity = this.between(900, 7_000);
        reason = `liquidity: $${Math.round(liquidity).toLocaleString("en-US")} < min $7,500`;
      } else {
        volume = this.between(300, 4_800);
        reason = `volume_h1: $${Math.round(volume).toLocaleString("en-US")} < min $5,000`;
      }
    } else if (status === "rejected") {
      const kind = this.r();
      if (kind < 0.4) {
        mintRevoked = false;
        reason = `mint_authority: not revoked (${this.addr().slice(0, 8)}…)`;
      } else if (kind < 0.6) {
        freezeRevoked = false;
        reason = "freeze_authority: not revoked";
      } else {
        top10 = this.between(34, 81);
        reason = `top10_holders: ${top10.toFixed(1)}% > max ${f.maxTop10Pct}%`;
      }
    }
    const txns = Math.round(volume / this.between(40, 160)) + 12;
    const buys = Math.round(txns * this.between(0.42, 0.68));
    const priceUsd = this.between(0.000002, 0.004);
    const checks: Check[] = [
      { name: "liquidity", passed: liquidity >= f.minLiquidityUsd, detail: `$${Math.round(liquidity).toLocaleString("en-US")} (min $7,500)` },
      { name: "age", passed: true, detail: `${Math.round(ageMs / 60_000)}m (5m to 24h)` },
      { name: "volume_h1", passed: volume >= f.minVolumeH1Usd, detail: `$${Math.round(volume).toLocaleString("en-US")} (min $5,000)` },
      { name: "txns_h1", passed: true, detail: `${txns} (min 50)` },
      { name: "mint_authority", passed: mintRevoked, detail: mintRevoked ? "revoked" : "not revoked" },
      { name: "freeze_authority", passed: freezeRevoked, detail: freezeRevoked ? "revoked" : "not revoked" },
      { name: "top10_holders", passed: top10 <= f.maxTop10Pct, detail: `${top10.toFixed(1)}% (max ${f.maxTop10Pct}%)` },
    ];
    return {
      mint: this.addr(40) + "pump", symbol, name, status, reason, source: this.pick(SOURCES),
      discoveredAt: now - this.between(0, Math.min(ageMs, 3 * 3600_000)), pairCreatedAt: now - ageMs,
      priceUsd, priceChangeH1: this.between(-38, 140), liquidityUsd: liquidity, volumeH1: volume,
      marketCapUsd: priceUsd * 1e9, buysH1: buys, sellsH1: txns - buys, top10Pct: top10,
      mintAuthorityRevoked: mintRevoked, freezeAuthorityRevoked: freezeRevoked, checks,
      priceSeries: this.series(priceUsd), holders: this.holders(top10), trades: this.tokenTrades(now),
    };
  }

  private series(last: number): number[] {
    const out: number[] = [];
    let v = last * this.between(0.4, 0.9);
    for (let i = 0; i < 60; i++) {
      v *= 1 + (this.r() - 0.47) * 0.09;
      out.push(v);
    }
    out.push(last);
    return out;
  }

  private holders(top10: number): Holder[] {
    const weights = Array.from({ length: 10 }, (_, i) => 1 / (i + 1.6) + this.r() * 0.05);
    const sum = weights.reduce((a, b) => a + b, 0);
    return weights.map((w, i) => ({ address: this.addr(), pct: (w / sum) * top10, label: i === 0 && this.r() < 0.3 ? "dev" : undefined }));
  }

  private tokenTrades(now: number): TokenTrade[] {
    return Array.from({ length: 12 }, (_, i) => ({
      signature: this.addr(88), side: this.r() < 0.6 ? ("buy" as const) : ("sell" as const), wallet: this.addr(),
      sol: this.between(0.05, 24), ts: now - i * this.between(8_000, 90_000),
    }));
  }

  post(now: number, tokens: Token[]): SocialPost {
    const [handle, displayName] = this.pick(HANDLES);
    const token = tokens.length ? this.pick(tokens) : undefined;
    const tpl = this.pick(POST_TEMPLATES);
    const hasCa = tpl.includes("ADDR") && token;
    const text = tpl.replace("SYM", token?.symbol ?? "SOL").replace("ADDR", token?.mint ?? "");
    const words = text.toLowerCase().split(/[^a-z0-9$]+/);
    const id = String(1_860_000_000_000_000_000 + Math.floor(this.r() * 9e15));
    return {
      id, event: this.r() < 0.85 ? "tweet" : "external_message", handle, displayName, text, createdAt: now,
      url: `https://x.com/${handle}/status/${id}`, matchedHandle: CONFIG.handles.includes(handle),
      matchedKeywords: KEYWORDS.filter((k) => words.includes(k)), contractAddresses: hasCa ? [token.mint] : [],
    };
  }

  trade(now: number, tokens: Token[], solUsd: number): WhaleTrade {
    const w = this.pick(this.wallets);
    const token = this.pick(tokens);
    const sol = this.between(0.6, 85);
    return {
      id: this.id("trade"), wallet: w.address, label: w.label, side: this.r() < 0.72 ? "buy" : "sell", mint: token.mint,
      symbol: token.symbol, tokenAmount: (sol * solUsd) / (token.priceUsd ?? 0.001), sol, usd: sol * solUsd, ts: now,
      signature: this.addr(88),
    };
  }

  alertFor(e: TrackerEvent): Alert | null {
    if (e.type === "token" && e.payload.status === "passed") {
      const t = e.payload;
      return { id: this.id("alert"), type: "token", title: `${t.symbol} passed all filters`, body: `Liquidity $${Math.round(t.liquidityUsd ?? 0).toLocaleString("en-US")}, top 10 hold ${t.top10Pct?.toFixed(1)}%`, ts: t.discoveredAt, mint: t.mint, delivered: true };
    }
    if (e.type === "trade" && e.payload.side === "buy") {
      const t = e.payload;
      return { id: this.id("alert"), type: "whale", title: `${t.label} bought ${t.symbol}`, body: `${t.sol.toFixed(2)} SOL`, ts: t.ts, mint: t.mint, delivered: true };
    }
    if (e.type === "post" && (e.payload.matchedHandle || e.payload.matchedKeywords.length)) {
      const p = e.payload;
      return { id: this.id("alert"), type: "social", title: `@${p.handle}`, body: p.text, ts: p.createdAt, mint: p.contractAddresses[0], delivered: this.r() > 0.04 };
    }
    return null;
  }

  snapshot(now: number): Snapshot {
    const solUsd = 187.42;
    const tokens = Array.from({ length: 34 }, () => this.token(now)).sort((a, b) => b.discoveredAt - a.discoveredAt);
    const posts = Array.from({ length: 28 }, (_, i) => this.post(now - i * this.between(20_000, 140_000), tokens)).sort((a, b) => b.createdAt - a.createdAt);
    const trades = Array.from({ length: 22 }, (_, i) => this.trade(now - i * this.between(60_000, 420_000), tokens, solUsd)).sort((a, b) => b.ts - a.ts);
    const alerts: Alert[] = [
      ...tokens.map((t) => this.alertFor({ type: "token", payload: t })),
      ...trades.map((t) => this.alertFor({ type: "trade", payload: t })),
      ...posts.map((p) => this.alertFor({ type: "post", payload: p })),
      { id: this.id("alert"), type: "system" as const, title: "Tracker online", body: "Watching DexScreener, Helius pools, 6 wallets, J7Tracker", ts: now - 6 * 3600_000, delivered: true },
      { id: this.id("alert"), type: "system" as const, title: "J7 token expires soon", body: "Refresh failed. Paste a new J7_JWT into .env", ts: now - 8 * 60_000, delivered: true },
    ].filter((a): a is Alert => a !== null).sort((a, b) => b.ts - a.ts);
    return { tokens, posts, trades, alerts, config: { ...CONFIG, wallets: this.wallets }, solUsd };
  }
}

/** Long names, missing fields, huge and tiny numbers: what real feeds eventually send. */
export function worstCase(now: number): Snapshot {
  const g = new Generator(7);
  const base = g.snapshot(now);
  const t = base.tokens;
  t[0] = { ...t[0], symbol: "SUPERCALIFRAGILISTICEXPIALIDOCIOUS", name: "The Official Extremely Long Token Name That Never Ends Inu Classic 2.0 (Wormhole)", liquidityUsd: 1_284_000_000_000, volumeH1: 98_765_432_109, top10Pct: 100, reason: "top10_holders: 100.0% > max 30%; mint_authority: not revoked (9WzDXwBbmkg8ZTbNMqUxvQRAyrZzDsGYdLVL9zYtAWWM); freeze_authority: not revoked", status: "rejected" };
  t[1] = { ...t[1], symbol: "?", name: "", priceUsd: null, priceChangeH1: null, liquidityUsd: null, volumeH1: null, marketCapUsd: null, buysH1: null, sellsH1: null, top10Pct: null, mintAuthorityRevoked: null, freezeAuthorityRevoked: null, pairCreatedAt: null, checks: [], priceSeries: [], holders: [], trades: [], status: "deferred", reason: "pair: no Solana pair on DexScreener yet" };
  t[2] = { ...t[2], symbol: "🐸🚀💎", name: "ペペ・ザ・フロッグ 青蛙币 الضفدع", priceUsd: 0.00000000042, priceChangeH1: 48_210.7, liquidityUsd: 0, volumeH1: 0.4 };
  t[3] = { ...t[3], symbol: "A", name: "A", priceChangeH1: -99.9, priceSeries: [1, 1, 1, 1] };
  base.posts[0] = { ...base.posts[0], handle: "an_extremely_long_handle_that_x_would_never_allow_but_feeds_do", displayName: "Bartholomew Fitzgerald-Montgomery III 🧙‍♂️ (parody) (not affiliated)", text: "https://example.com/a/very/long/url/without/any/break/opportunities/at/all/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa <b>not bold</b> &amp; raw\n\n\nCA: " + t[0].mint + " " + t[2].mint + " " + t[3].mint, matchedKeywords: ["deploy", "deployed", "ca", "launch", "launching", "live", "stealth", "ticker"], contractAddresses: [t[0].mint, t[2].mint, t[3].mint] };
  base.posts[1] = { ...base.posts[1], handle: "", displayName: "", text: "", matchedHandle: false, matchedKeywords: [] };
  base.trades[0] = { ...base.trades[0], label: "a-wallet-label-somebody-typed-without-thinking-about-width", symbol: t[0].symbol, mint: t[0].mint, sol: 123_456.789, usd: 23_138_271.4, tokenAmount: 9.87e17 };
  base.trades[1] = { ...base.trades[1], label: "", usd: null, sol: 0.000001, tokenAmount: 0.5 };
  base.alerts[0] = { ...base.alerts[0], title: t[0].symbol + " passed all filters and this title keeps going", body: base.posts[0].text, delivered: false };
  base.config = { ...base.config, handles: Array.from({ length: 40 }, (_, i) => `watched_account_number_${i}`), keywords: [...base.config.keywords, "averyveryverylongkeywordwithoutspaces"], sources: base.config.sources.map((s, i) => (i === 1 ? { ...s, state: "offline" as const, detail: "HELIUS_API_KEY is not set" } : s)) };
  base.solUsd = null;
  return base;
}

export function emptySnapshot(): Snapshot {
  return { tokens: [], posts: [], trades: [], alerts: [], config: { ...CONFIG, wallets: [], handles: [], keywords: [] }, solUsd: null };
}

export type PlaceholderMode = "demo" | "worst" | "empty";

export class PlaceholderSource implements TrackerSource {
  readonly kind = "placeholder" as const;
  private gen = new Generator();
  private tokens: Token[] = [];

  constructor(private mode: PlaceholderMode = "demo") {}

  async snapshot(): Promise<Snapshot> {
    await new Promise((r) => setTimeout(r, 700));
    const now = Date.now();
    const snap = this.mode === "worst" ? worstCase(now) : this.mode === "empty" ? emptySnapshot() : this.gen.snapshot(now);
    this.tokens = snap.tokens;
    return snap;
  }

  subscribe(onEvent: (e: TrackerEvent) => void, onStatus: (connected: boolean) => void): () => void {
    onStatus(true);
    if (this.mode !== "demo") return () => {};
    const timer = setInterval(() => {
      if (document.hidden || !this.tokens.length) return;
      const now = Date.now();
      const roll = Math.random();
      let e: TrackerEvent;
      if (roll < 0.5) e = { type: "post", payload: this.gen.post(now, this.tokens) };
      else if (roll < 0.78) {
        const t = this.gen.token(now, 6 * 60_000 + Math.random() * 40 * 60_000);
        t.discoveredAt = now;
        this.tokens = [t, ...this.tokens].slice(0, 200);
        e = { type: "token", payload: t };
      } else e = { type: "trade", payload: this.gen.trade(now, this.tokens, 187.42) };
      onEvent(e);
      const alert = this.gen.alertFor(e);
      if (alert) onEvent({ type: "alert", payload: { ...alert, ts: now } });
    }, 2600);
    return () => clearInterval(timer);
  }
}
