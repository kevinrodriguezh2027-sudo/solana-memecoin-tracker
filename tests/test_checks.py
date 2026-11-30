from tracker.config import FilterConfig
from tracker.filters import checks
from tracker.filters.onchain import parse_mint_account
from tracker.models import MintInfo, PairInfo

NOW_MS = 1_800_000_000_000


def pair(**kw):
    base = dict(pair_address="PAIR", dex_id="raydium", url="", symbol="TEST", name="Test", quote_symbol="SOL",
                price_usd=0.001, liquidity_usd=20_000, fdv_usd=100_000, market_cap_usd=100_000, volume_m5=500,
                volume_h1=10_000, volume_h24=50_000, buys_h1=80, sells_h1=40, created_at_ms=NOW_MS - 30 * 60_000)
    base.update(kw)
    return PairInfo(**base)


def test_liquidity_soft_fail_then_pass():
    cfg = FilterConfig(min_liquidity_usd=7500)
    low = checks.check_liquidity(pair(liquidity_usd=3000), cfg)
    assert not low.passed and low.retryable and "$3,000" in low.detail
    assert checks.check_liquidity(pair(), cfg).passed


def test_liquidity_max_is_hard_fail():
    r = checks.check_liquidity(pair(liquidity_usd=1e7), FilterConfig(max_liquidity_usd=1e6))
    assert not r.passed and not r.retryable


def test_age_window():
    cfg = FilterConfig(min_age_minutes=5, max_age_minutes=60)
    young = checks.check_age(pair(created_at_ms=NOW_MS - 60_000), cfg, now_ms=NOW_MS)
    old = checks.check_age(pair(created_at_ms=NOW_MS - 120 * 60_000), cfg, now_ms=NOW_MS)
    ok = checks.check_age(pair(), cfg, now_ms=NOW_MS)
    assert young.retryable and not young.passed
    assert not old.passed and not old.retryable
    assert ok.passed


def test_activity():
    cfg = FilterConfig(min_volume_h1_usd=5000, min_txns_h1=50)
    assert checks.check_activity(pair(), cfg).passed
    assert not checks.check_activity(pair(volume_h1=100), cfg).passed
    assert not checks.check_activity(pair(buys_h1=10, sells_h1=5), cfg).passed


def test_authorities_and_extensions():
    cfg = FilterConfig(reject_token2022_extensions=["permanentDelegate"])
    bad = MintInfo("spl-token-2022", 6, 1e9, "AUTH", None, ["permanentDelegate"])
    results = {r.name: r for r in checks.check_authorities(bad, cfg)}
    assert not results["mint_authority"].passed
    assert results["freeze_authority"].passed
    assert not results["token2022"].passed
    good = MintInfo("spl-token", 6, 1e9, None, None)
    assert all(r.passed for r in checks.check_authorities(good, cfg))


def test_top10_excludes_pools_and_burns():
    holders = [("vault", "RaydiumAuth", 500.0), ("poolacct", "PAIR", 100.0)] + [(f"a{i}", f"w{i}", 10.0) for i in range(12)]
    pct = checks.top10_pct(holders, 1000.0, exclude_owners={"RaydiumAuth"}, exclude_accounts={"PAIR"})
    assert pct == 10.0  # ten wallets of 10 tokens out of 1000
    assert checks.check_top10(pct, FilterConfig(max_top10_holders_pct=30)).passed
    assert not checks.check_top10(45.0, FilterConfig(max_top10_holders_pct=30)).passed


def test_parse_mint_account():
    acct = {"data": {"program": "spl-token", "parsed": {"type": "mint", "info": {
        "decimals": 6, "supply": "1000000000000", "mintAuthority": None, "freezeAuthority": "F"}}}}
    info = parse_mint_account(acct)
    assert info.supply == 1_000_000 and info.mint_authority is None and info.freeze_authority == "F"
