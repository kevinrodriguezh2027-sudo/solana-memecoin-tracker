from __future__ import annotations

import html
import time
from datetime import datetime, timezone

from ..models import Evaluation, SocialPost, WalletBuy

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


def token_alert(ev: Evaluation, now: float | None = None) -> str:
    p = ev.pair
    assert p is not None
    age = ""
    if p.created_at_ms:
        age_min = ((now or time.time()) * 1000 - p.created_at_ms) / 60_000
        age = f"{age_min / 60:.1f}h" if age_min >= 90 else f"{age_min:.0f}m"
    top10 = f"{ev.top10_pct:.1f}%" if ev.top10_pct is not None else "?"
    return "\n".join([
        f"🆕 <b>{_e(p.symbol)}</b> · {_e(p.name)}",
        f"<code>{ev.mint}</code>",
        "",
        f"Liquidity {_usd(p.liquidity_usd)} · MC {_usd(p.market_cap_usd or p.fdv_usd)} · Age {age or '?'}",
        f"1h vol {_usd(p.volume_h1)} · {p.buys_h1} buys / {p.sells_h1} sells",
        f"Top 10 holders {top10} · mint + freeze revoked",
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
        lines.append("✅ Passes filters" if ev.passed else f"⚠️ Fails filters: {_e(ev.summary())}")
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
                         + ("passes filters" if ev.passed else f"fails: {_e(ev.summary())}"))
        lines.append("  " + _links(ca))
    if post.url:
        lines += ["", f'<a href="{_e(post.url)}">Open post</a>']
    return "\n".join(lines)
