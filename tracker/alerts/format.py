from __future__ import annotations

import html
import time
from datetime import datetime, timezone

from ..models import CheckResult, Evaluation, SocialPost, WalletBuy

SOLSCAN_TX = "https://solscan.io/tx/{}"
SOLSCAN_ACCOUNT = "https://solscan.io/account/{}"
DEX_TOKEN = "https://dexscreener.com/solana/{}"


def _e(s: object) -> str:
    return html.escape(str(s), quote=False)


def _usd(v: float | None) -> str:
    if v is None:
        return "?"
    if v >= 1_000_000:
        return f"${v / 1_000_000:.2f}M"
    if v >= 1_000:
        return f"${v / 1_000:.1f}k"
    return f"${v:,.0f}"


def _links(mint: str) -> str:
    return (f'<a href="{DEX_TOKEN.format(mint)}">DexScreener</a> · '
            f'<a href="https://rugcheck.xyz/tokens/{mint}">RugCheck</a> · '
            f'<a href="{SOLSCAN_ACCOUNT.format(mint)}">Solscan</a>')


# One short phrase per check; {v} is the measured value
_PLAIN = {
    "pair": "not trading on a DEX yet",
    "liquidity": "liquidity is {v}",
    "age": "pair is {v} old",
    "volume": "{v}",
    "liquidity_to_fdv": "liquidity is only {v} of the valuation",
    "volume_to_liquidity": "1h volume is {v} the pool size (looks botted)",
    "rugcheck": "{v}",
    "danger_flags": "{v}",
    "risk_score": "RugCheck risk score is {v}",
    "lp_locked": "only {v} of liquidity is locked, dev can pull it",
    "dev_holdings": "dev still holds {v}",
    "insiders": "{v}",
    "mint_authority": "dev can still mint more supply",
    "freeze_authority": "dev can freeze your tokens",
    "token2022": "{v}",
    "top10_holders": "top 10 wallets hold {v}",
    "single_holder": "{v}",
    "market_cap": "market cap is {v}",
    "dev_dump": "{v}",
    "bundlers": "{v}",
    "wash_trading": "{v}",
    "honeypot": "failed honeypot test ({v})",
    "rpc": "could not read on-chain data",
}


def _plain(c: CheckResult) -> str:
    value = c.detail.split(" > max ")[0].split(" < min ")[0]
    if value == "unknown":
        return f"{c.name.replace('_', ' ')} unknown"
    return _PLAIN.get(c.name, f"{c.name}: {{v}}").format(v=value)


def verdict(ev: Evaluation) -> str:
    """One line: safe or not, with the single most serious reason."""
    if ev.passed:
        return "✅ Passed rug checks"
    fails = ev.failures
    hard = [c for c in fails if not c.retryable]
    main = (hard or fails)[0]
    more = f" (+{len(fails) - 1} more)" if len(fails) > 1 else ""
    return f"{'🚫 Rug risk' if hard else '⚠️ Not cleared yet'}: {_e(_plain(main))}{more}"


def _safety(ev: Evaluation) -> str:
    top10 = f"{ev.top10_pct:.1f}%" if ev.top10_pct is not None else "?"
    parts = [f"Top 10 hold {top10}", "mint + freeze revoked"]
    r = ev.rug
    if r is not None and r.lp_locked_pct is not None and r.creator_pct is not None:
        parts = [f"LP {r.lp_locked_pct:.0f}% locked", f"dev holds {r.creator_pct:.1f}%", f"top 10 hold {top10}"]
    return "✅ " + " · ".join(parts)


def token_alert(ev: Evaluation, now: float | None = None) -> str:
    p = ev.pair
    assert p is not None
    age = ""
    if p.created_at_ms:
        age_min = ((now or time.time()) * 1000 - p.created_at_ms) / 60_000
        age = f"{age_min / 60:.1f}h" if age_min >= 90 else f"{age_min:.0f}m"
    return "\n".join([
        f"🆕 <b>{_e(p.symbol)}</b> · {_e(p.name)}",
        f"<code>{ev.mint}</code>",
        "",
        f"Liquidity {_usd(p.liquidity_usd)} · MC {_usd(p.market_cap_usd or p.fdv_usd)} · Age {age or '?'}",
        f"1h vol {_usd(p.volume_h1)} · {p.buys_h1} buys / {p.sells_h1} sells",
        _safety(ev),
        f"Found via {_e(ev.candidate.source)} ({_e(ev.candidate.detail)}) on {_e(p.dex_id)}",
        "",
        _links(ev.mint),
    ])


def wallet_buy_alert(buy: WalletBuy, ev: Evaluation | None, sol_usd: float | None = None) -> str:
    who = buy.label or f"{buy.wallet[:4]}…{buy.wallet[-4:]}"
    spent = []
    if buy.sol_spent:
        usd = f" (~{_usd(buy.sol_spent * sol_usd)})" if sol_usd else ""
        spent.append(f"{buy.sol_spent:,.3f} SOL{usd}")
    if buy.stable_spent:
        spent.append(f"${buy.stable_spent:,.2f} USDC/USDT")
    symbol = ev.pair.symbol if ev and ev.pair else "token"
    lines = [
        f"🐋 <b>{_e(who)}</b> bought <b>{_e(symbol)}</b>",
        f"<code>{buy.mint}</code>",
        f"Spent {' + '.join(spent) or '?'} · got {buy.token_amount:,.0f}",
    ]
    if ev and ev.pair:
        p = ev.pair
        lines.append(f"Liquidity {_usd(p.liquidity_usd)} · MC {_usd(p.market_cap_usd or p.fdv_usd)} · 1h vol {_usd(p.volume_h1)}")
    if ev:
        lines.append(verdict(ev))
    lines += ["", f'<a href="{SOLSCAN_TX.format(buy.signature)}">Tx</a> · '
              f'<a href="{SOLSCAN_ACCOUNT.format(buy.wallet)}">Wallet</a> · ' + _links(buy.mint)]
    return "\n".join(lines)


def social_alert(post: SocialPost, reasons: list[str], cas: list[str], evals: dict[str, Evaluation]) -> str:
    ts = post.created_at
    try:
        ts = datetime.fromtimestamp(float(post.created_at) / (1000 if float(post.created_at) > 1e11 else 1),
                                    tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    except (TypeError, ValueError):
        pass
    text = post.text if len(post.text) <= 1500 else post.text[:1500] + "…"
    kind = f" · {_e(post.post_type.lower())}" if post.post_type and post.post_type != "TWEET" else ""
    lines = [
        f"📣 <b>@{_e(post.handle)}</b>{kind}",
        f"<i>{_e(ts)}</i>",
        "",
        _e(text),
        "",
        f"Matched: {_e(', '.join(reasons))}",
    ]
    for ca in cas:
        lines.append(f"CA: <code>{ca}</code>")
        ev = evals.get(ca)
        if ev and ev.pair:
            lines.append(f"  {_e(ev.pair.symbol)} · liq {_usd(ev.pair.liquidity_usd)} · "
                         + verdict(ev))
        lines.append("  " + _links(ca))
    if post.url:
        lines += ["", f'<a href="{_e(post.url)}">Open post</a>']
    return "\n".join(lines)
