# Solana memecoin tracker

Monitors Solana memecoins and sends Telegram alerts. It **does not trade and never needs a private key**.

- **Discovery**: polls DexScreener's latest token feeds and streams new pools (Raydium AMM v4, Raydium CPMM, PumpSwap) through a Helius websocket.
- **Filters**: revoked mint and freeze authority, risky Token-2022 extensions, liquidity, top-10 holder share, pair age, 1h volume and transaction count. Every decision is logged with its reason.
- **Wallet watcher**: tracks "smart money" wallets and alerts when they buy, by RPC polling or Helius webhooks.
- **J7Tracker feed**: streams posts from J7Tracker's Socket.IO feed and alerts on watched X handles or keywords. Contract addresses in a post are run through the same filters.

## Setup

Needs Python 3.10+.

```bash
git clone https://github.com/kevinrodriguezh2027-sudo/solana-memecoin-tracker
cd solana-memecoin-tracker
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Fill in `.env`:

| Variable | Where to get it | Needed for |
| --- | --- | --- |
| `HELIUS_API_KEY` | Free account at [dashboard.helius.dev](https://dashboard.helius.dev) | New-pool websocket and RPC. Without it the public RPC is used, which rate-limits holder lookups heavily. |
| `TELEGRAM_BOT_TOKEN` | Message [@BotFather](https://t.me/BotFather), send `/newbot` | Alerts |
| `TELEGRAM_CHAT_ID` | Message your bot once, open `https://api.telegram.org/bot<TOKEN>/getUpdates`, copy `message.chat.id` | Alerts |
| `J7_JWT` | Your J7Tracker session token | Social feed |
| `SOLANA_RPC_URL` | Optional, overrides Helius | |
| `HELIUS_WEBHOOK_AUTH` | Optional secret, also set on the Helius webhook | Webhook mode |

Without Telegram credentials, alerts are written to the log only.

## Running

```bash
python -m tracker --test-telegram    # check Telegram works
python -m tracker                    # run continuously
python -m tracker -v                 # also log every individual check
python -m tracker --check <MINT>     # run the filters on one token
python -m tracker --once             # one DexScreener pass, then exit
```

Logs go to the console and `logs/tracker.log`. Seen tokens, wallet transactions and posts are stored in `data/state.db`, so a restart doesn't repeat alerts.

```
REJECT PEPE2 (7xK...pump) from dexscreener/token-profiles: mint_authority: not revoked (9Wz...)
DEFER  CAT (4hF...pump) from helius/PumpSwap: liquidity: $3,120 < min $7,500; age: 1.2m < min 5m
ACCEPT DOGWIF (Ab3...pump) from helius/Raydium CPMM: liquidity=$18,400, age=12.0m, ...
```

## Configuration

Non-secret settings live in [`config.yaml`](config.yaml). Unknown keys are an error.

### Filters

| Key | Default | Meaning |
| --- | --- | --- |
| `require_mint_authority_revoked` | `true` | Reject if more supply can be minted |
| `require_freeze_authority_revoked` | `true` | Reject if holders can be frozen |
| `reject_token2022_extensions` | 4 extensions | Reject Token-2022 mints using these |
| `min_liquidity_usd` / `max_liquidity_usd` | `7500` / none | Liquidity of the deepest pair |
| `max_top10_holders_pct` | `30` | Supply share of the 10 largest wallets |
| `exclude_holder_owners` | Raydium authorities, burn | Not counted as holders. Pair addresses are excluded automatically. |
| `min_age_minutes` / `max_age_minutes` | `5` / `1440` | Pair age |
| `min_volume_h1_usd` / `min_txns_h1` | `5000` / `50` | Last-hour activity |
| `min_liquidity_to_fdv` | `0.05` | Liquidity as a share of fully diluted value |
| `max_volume_to_liquidity_h1` | `20` | 1h volume divided by liquidity; far above the pool size is usually wash trading |
| `rugcheck.max_risk_score` | `40` | [RugCheck](https://rugcheck.xyz) score, 0 to 100, lower is safer |
| `rugcheck.min_lp_locked_pct` | `95` | LP burned or locked in the deepest market |
| `rugcheck.max_creator_pct` | `3` | Supply the deployer still holds |
| `rugcheck.max_insider_pct` | `10` | Supply held by linked (bundled) wallet networks |
| `rugcheck.reject_danger_flags` | `true` | Reject on any RugCheck "danger" risk |
| `recheck_interval_sec` / `max_rechecks` | `120` / `10` | Re-check schedule for deferred tokens |

Tokens that fail liquidity, age or volume are **deferred** and re-checked, since new tokens often pass a few minutes later. Authority and holder failures are rejected at once. Market checks use free DexScreener data and run first; RugCheck and RPC calls are only made for tokens that pass them. A token with no RugCheck report, or an unknown LP lock or dev balance, is deferred and never passed. For smart-wallet buys and contract addresses in posts the rug checks always run, and the alert carries a one-line verdict with the most serious reason.

These checks remove the common rug patterns. They cannot prove a token is safe.

### Discovery

- `discovery.dexscreener`: DexScreener has no public "new pairs" endpoint, so its latest token-profile, boost and community-takeover feeds are polled.
- `discovery.helius_ws`: subscribes to program logs and reads each pool-creation transaction to get the new mint. The pump.fun bonding-curve program is included but commented out because of its volume.

### Smart-money wallets

```yaml
wallets:
  tracked:
    - address: <wallet address>
      label: whale-1
```

- `mode: poll` checks each wallet's recent signatures every `poll_interval_sec`. The first run records history without alerting.
- `mode: webhook` runs an HTTP server. In Helius, create a **raw** webhook for the same wallets pointing at `https://<your-host>/helius`, with the auth header set to `HELIUS_WEBHOOK_AUTH`.

A buy is the wallet gaining a token while spending SOL, wSOL, USDC or USDT. `min_buy_sol` drops small buys.

### J7Tracker feed

```yaml
social:
  filters:
    handles: [someaccount]
    keywords: [deploy, ca, launching, live]
    mode: any        # any = handle OR keyword, all = handle AND keyword
```

- Connects over websocket to the first host in `social.j7.hosts`, emits `user_connected` with the JWT, and listens for `tweet`, `tweet_update` and `external_message`.
- Keywords match whole words, ignoring case: `ca` matches "CA:" but not "cat".
- Posts are deduplicated by ID, and retweets are ignored by default.
- Reconnects back off up to 60 s and fail over to the next host after 3 failed connects.

The JWT lasts about 12 hours. An hour before expiry, or on "Invalid token", the bot calls J7's refresh endpoint. If that gives no new token it re-reads `.env`, so you can paste a fresh `J7_JWT` without restarting. If both fail it sends one Telegram warning.

**Not yet verified against a real J7 account.** The connection, the "Invalid token" rejection and the refresh endpoint were tested without credentials; the post payload fields and the refresh response were read from J7's web client.

## Dashboard

A web dashboard lives in [`dashboard/`](dashboard/README.md). It deploys to Vercel as is and shows placeholder data until the bot exposes an HTTP API.

## Layout

```
tracker/
  app.py               wires modules together, queue and re-checks
  config.py            config.yaml + .env loading
  discovery/           dexscreener.py, helius_ws.py
  filters/             checks.py, onchain.py, pipeline.py
  wallets/             parser.py, watcher.py, webhook.py
  social/              j7_feed.py, filters.py
  alerts/              format.py, telegram.py
  state.py             SQLite dedupe store
```

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

Passing every filter does not make a token safe.
