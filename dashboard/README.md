# Tracker dashboard

Dark, read-only monitoring dashboard for the Solana memecoin tracker bot. Next.js (App Router), TypeScript, Tailwind CSS 4 and shadcn/ui. It builds to static files, so it can be hosted anywhere.

Until a bot is connected it runs on generated placeholder data, labelled "Placeholder data" in the top bar.

## Run it

```bash
cd dashboard
npm install
npm run dev        # http://localhost:3000
```

`npm run build` writes the static site to `dashboard/out`. `npm run lint` and `npx tsc --noEmit` check the code.

## Deploy to Vercel

Import the repository and deploy. The `vercel.json` in the repository root builds `dashboard/` and serves `dashboard/out`, so no project settings need changing.

## Sections

| Section | Component | Shows |
| --- | --- | --- |
| Social feed | `social-feed.tsx` | J7Tracker posts, matched keywords and watched accounts, search by handle or keyword |
| Token discoveries | `token-table.tsx` | Every evaluated token with status and reason, age, liquidity, volume, top 10 holders, authorities, explorer links |
| Smart money | `whale-activity.tsx` | Buys and sells from tracked wallets in SOL and USD, with transaction links |
| Alerts | `alerts-feed.tsx` | Mirror of the Telegram alerts, filterable by type |
| Watchlist and detail | `token-table.tsx`, `token-detail.tsx` | Star a token and use the Pinned filter; selecting a token opens price chart, filter checks, authorities, holders, transactions and social mentions |
| Settings | `config-overview.tsx` | Opens from the top bar: source status, active thresholds, watched wallets, X accounts and keywords (read only) |

Below 1280px the panels switch to one at a time with a bottom navigation bar.

## Placeholder data

`lib/mock.ts` generates the data and emits a new event about every 2.6 seconds.

| URL | Data |
| --- | --- |
| `/` | Realistic demo data |
| `/?data=worst` | Hostile data: very long names, missing values, huge numbers, failed deliveries |
| `/?data=empty` | Nothing yet, to see the empty states |

## Connecting the Python bot

The UI only talks to a `TrackerSource` (`lib/types.ts`):

```ts
interface TrackerSource {
  snapshot(): Promise<Snapshot>;
  subscribe(onEvent: (e: TrackerEvent) => void, onStatus: (connected: boolean) => void): () => void;
}
```

Set `NEXT_PUBLIC_TRACKER_API` to the bot's base URL at build time and the dashboard uses `lib/bot-source.ts` instead of the placeholder source. It expects two endpoints, which the bot does not serve yet:

| Endpoint | Returns |
| --- | --- |
| `GET {base}/api/snapshot` | `Snapshot`: tokens, posts, trades, alerts, sources, config, stats |
| `GET {base}/api/events?since={ms}` | `TrackerEvent[]` newer than `since` |

The bot must allow the dashboard's origin with CORS. The shapes are defined in `lib/types.ts`. To move from polling to Socket.IO, replace the interval in `BotSource.subscribe`; no component needs to change.

## Layout

```
app/                    layout, global tokens (globals.css), page
components/dashboard/   one file per section, plus shared primitives
components/ui/          shadcn/ui components
hooks/use-tracker.ts    snapshot + live events, pinned tokens
lib/                    types, formatting, placeholder source, bot source
```

Colors are role tokens in `app/globals.css`: background `#090b10`, surfaces `#10141c`, text `#e7e9ee`, positive `#3f9d72`, negative `#c45c5c`.
