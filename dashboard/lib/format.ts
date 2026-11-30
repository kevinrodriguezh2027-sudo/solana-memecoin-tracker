const compact = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 });
const integer = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });

const DASH = "–";

function finite(n: number | null | undefined): n is number {
  return typeof n === "number" && Number.isFinite(n);
}

export function usd(n: number | null | undefined): string {
  if (!finite(n)) return DASH;
  if (Math.abs(n) < 1000) return `$${integer.format(n)}`;
  return `$${compact.format(n)}`;
}

export function price(n: number | null | undefined): string {
  if (!finite(n)) return DASH;
  if (n >= 1) return `$${n.toFixed(2)}`;
  if (n >= 0.01) return `$${n.toFixed(4)}`;
  // Sub-cent memecoin prices: keep 3 significant digits
  return `$${n.toPrecision(3).replace(/e-(\d+)/, (_, e) => `e-${e}`)}`;
}

export function pct(n: number | null | undefined, digits = 1): string {
  return finite(n) ? `${n.toFixed(digits)}%` : DASH;
}

export function signedPct(n: number | null | undefined): string {
  if (!finite(n)) return DASH;
  return `${n > 0 ? "+" : n < 0 ? "−" : ""}${Math.abs(n).toFixed(1)}%`;
}

export function amount(n: number | null | undefined): string {
  if (!finite(n)) return DASH;
  return Math.abs(n) < 1000 ? n.toLocaleString("en-US", { maximumFractionDigits: 2 }) : compact.format(n);
}

export function count(n: number | null | undefined): string {
  return finite(n) ? compact.format(n) : DASH;
}

/** "42s", "7m", "3h 12m", "2d" */
export function duration(ms: number | null | undefined): string {
  if (!finite(ms)) return DASH;
  const s = Math.max(0, Math.floor(ms / 1000));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m`;
  const h = Math.floor(m / 60);
  if (h < 24) return m % 60 ? `${h}h ${m % 60}m` : `${h}h`;
  return `${Math.floor(h / 24)}d`;
}

export function clock(ts: number): string {
  return new Date(ts).toLocaleTimeString("en-GB", { hour12: false });
}

export function shortAddr(addr: string, head = 4, tail = 4): string {
  return addr.length <= head + tail + 1 ? addr : `${addr.slice(0, head)}…${addr.slice(-tail)}`;
}

export const links = {
  dexscreener: (mint: string) => `https://dexscreener.com/solana/${mint}`,
  birdeye: (mint: string) => `https://birdeye.so/token/${mint}?chain=solana`,
  solscanToken: (mint: string) => `https://solscan.io/token/${mint}`,
  solscanTx: (sig: string) => `https://solscan.io/tx/${sig}`,
  solscanAccount: (addr: string) => `https://solscan.io/account/${addr}`,
};

const CHECK_LABEL: Record<string, string> = {
  liquidity: "Liquidity", age: "Age", volume_h1: "1h volume", txns_h1: "1h trades", mint_authority: "Mint authority",
  freeze_authority: "Freeze authority", top10_holders: "Top 10 holders", pair: "Pair",
};

/** Human label for a bot check name such as `top10_holders`. */
export function checkLabel(name: string): string {
  return CHECK_LABEL[name] ?? name.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
}

/** Turn the bot's reason string (`top10_holders: 74.6% > max 30%; ...`) into plain words. */
export function plainReason(reason: string): string {
  return reason
    .split(/;\s*/)
    .map((part) => {
      const m = part.match(/^([a-z0-9_]+):\s*(.*)$/);
      const text = (m ? (m[1] === "pair" ? m[2].replace(/^./, (c) => c.toUpperCase()) : `${checkLabel(m[1])} ${m[2]}`) : part).replace(/\s*\([^)]*\)/g, "");
      return text.replace(" > max ", ", limit ").replace(" < min ", ", needs ");
    })
    .join(" · ");
}
