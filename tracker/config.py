from __future__ import annotations

import os
from dataclasses import dataclass, field, fields, is_dataclass
from pathlib import Path
from typing import Any, get_args, get_origin, get_type_hints

import yaml
from dotenv import load_dotenv

PUBLIC_RPC = "https://api.mainnet-beta.solana.com"


@dataclass
class ProgramWatch:
    name: str
    program_id: str
    log_match: str
    match: str = "exact"  # exact | prefix | contains


@dataclass
class DexScreenerConfig:
    enabled: bool = True
    poll_interval_sec: int = 30
    feeds: list[str] = field(default_factory=lambda: [
        "https://api.dexscreener.com/token-profiles/latest/v1",
        "https://api.dexscreener.com/token-boosts/latest/v1",
    ])


@dataclass
class HeliusWsConfig:
    enabled: bool = True
    max_concurrent_tx_fetches: int = 3
    programs: list[ProgramWatch] = field(default_factory=list)


@dataclass
class DiscoveryConfig:
    dexscreener: DexScreenerConfig = field(default_factory=DexScreenerConfig)
    helius_ws: HeliusWsConfig = field(default_factory=HeliusWsConfig)


@dataclass
class RugcheckConfig:
    enabled: bool = True
    max_risk_score: float = 40
    min_lp_locked_pct: float = 95
    max_creator_pct: float = 3
    max_insider_pct: float = 10
    reject_danger_flags: bool = True


@dataclass
class FilterConfig:
    require_mint_authority_revoked: bool = True
    require_freeze_authority_revoked: bool = True
    min_liquidity_usd: float = 7500
    max_liquidity_usd: float | None = None
    max_top10_holders_pct: float = 30
    min_age_minutes: float = 5
    max_age_minutes: float | None = 1440
    min_volume_h1_usd: float = 5000
    min_txns_h1: int = 50
    # Thin liquidity against the valuation means a small sell moves the price a lot
    min_liquidity_to_fdv: float | None = 0.05
    # 1h volume many times the pool size is usually bots trading with themselves
    max_volume_to_liquidity_h1: float | None = 20
    rugcheck: RugcheckConfig = field(default_factory=lambda: RugcheckConfig())
    reject_token2022_extensions: list[str] = field(default_factory=list)
    exclude_holder_owners: list[str] = field(default_factory=list)
    recheck_interval_sec: int = 120
    max_rechecks: int = 10


@dataclass
class TrackedWallet:
    address: str
    label: str = ""


@dataclass
class WebhookConfig:
    host: str = "0.0.0.0"
    port: int = 8080
    path: str = "/helius"


@dataclass
class WalletsConfig:
    enabled: bool = True
    mode: str = "poll"  # poll | webhook
    poll_interval_sec: int = 30
    min_buy_sol: float = 0.5
    evaluate_bought_tokens: bool = True
    webhook: WebhookConfig = field(default_factory=WebhookConfig)
    tracked: list[TrackedWallet] = field(default_factory=list)


@dataclass
class J7Config:
    enabled: bool = False
    hosts: list[str] = field(default_factory=lambda: ["https://nyc.j7tracker.io", "https://dfw.j7tracker.io"])
    origin: str = "https://j7tracker.io"
    refresh_url: str = "https://core.j7tracker.io/api/auth/refresh"
    events: list[str] = field(default_factory=lambda: ["tweet", "tweet_update", "external_message"])
    # Refresh this many minutes before the JWT's exp claim
    refresh_before_expiry_min: int = 60
    dedupe_cache_size: int = 5000


@dataclass
class SocialFilterConfig:
    handles: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    # any: watched handle OR keyword match. all: watched handle AND keyword match
    mode: str = "any"
    # Alert on any post that contains a Solana contract address, even from unwatched accounts
    alert_on_contract_address: bool = False
    ignore_types: list[str] = field(default_factory=lambda: ["RETWEET"])
    evaluate_contract_addresses: bool = True


@dataclass
class SocialConfig:
    j7: J7Config = field(default_factory=J7Config)
    filters: SocialFilterConfig = field(default_factory=SocialFilterConfig)


@dataclass
class TelegramConfig:
    enabled: bool = True
    min_seconds_between_messages: float = 1.0


@dataclass
class AlertsConfig:
    telegram: TelegramConfig = field(default_factory=TelegramConfig)
    startup_message: bool = True


@dataclass
class StateConfig:
    db_path: str = "data/state.db"


@dataclass
class LoggingConfig:
    level: str = "INFO"
    file: str | None = "logs/tracker.log"


@dataclass
class Secrets:
    helius_api_key: str = ""
    solana_rpc_url: str = ""
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    helius_webhook_auth: str = ""
    j7_jwt: str = ""

    @property
    def rpc_url(self) -> str:
        if self.solana_rpc_url:
            return self.solana_rpc_url
        if self.helius_api_key:
            return f"https://mainnet.helius-rpc.com/?api-key={self.helius_api_key}"
        return PUBLIC_RPC

    @property
    def ws_url(self) -> str | None:
        if self.helius_api_key:
            return f"wss://mainnet.helius-rpc.com/?api-key={self.helius_api_key}"
        return None


@dataclass
class Config:
    discovery: DiscoveryConfig = field(default_factory=DiscoveryConfig)
    filters: FilterConfig = field(default_factory=FilterConfig)
    wallets: WalletsConfig = field(default_factory=WalletsConfig)
    social: SocialConfig = field(default_factory=SocialConfig)
    alerts: AlertsConfig = field(default_factory=AlertsConfig)
    state: StateConfig = field(default_factory=StateConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    secrets: Secrets = field(default_factory=Secrets)
    env_file: str | None = None


def load_secrets(env_file: str | None = None, override: bool = False) -> Secrets:
    if env_file and Path(env_file).exists():
        load_dotenv(env_file, override=override)
    return Secrets(
        helius_api_key=os.getenv("HELIUS_API_KEY", "").strip(),
        solana_rpc_url=os.getenv("SOLANA_RPC_URL", "").strip(),
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", "").strip(),
        helius_webhook_auth=os.getenv("HELIUS_WEBHOOK_AUTH", "").strip(),
        j7_jwt=os.getenv("J7_JWT", "").strip(),
    )


def load_config(path: str = "config.yaml", env_file: str | None = ".env") -> Config:
    raw: dict[str, Any] = {}
    if path and Path(path).exists():
        raw = yaml.safe_load(Path(path).read_text()) or {}
    cfg = _build(Config, raw)
    cfg.env_file = env_file
    cfg.secrets = load_secrets(env_file)
    return cfg


def _build(cls: type, data: Any) -> Any:
    """Build a dataclass from a dict, recursing into nested dataclasses and lists of them."""
    if data is None:
        return cls()
    if not isinstance(data, dict):
        raise ValueError(f"expected a mapping for {cls.__name__}, got {type(data).__name__}")
    hints = get_type_hints(cls)
    known = {f.name for f in fields(cls)}
    unknown = set(data) - known
    if unknown:
        raise ValueError(f"unknown config key(s) in {cls.__name__}: {', '.join(sorted(unknown))}")
    kwargs = {}
    for name, value in data.items():
        kwargs[name] = _coerce(hints[name], value)
    return cls(**kwargs)


def _coerce(tp: Any, value: Any) -> Any:
    if value is None:
        return None if _is_optional(tp) else _default_for(tp)
    origin = get_origin(tp)
    if origin is list:
        (item_tp,) = get_args(tp)
        return [_coerce(item_tp, v) for v in value]
    if is_dataclass(tp):
        return _build(tp, value)
    return value


def _is_optional(tp: Any) -> bool:
    return type(None) in get_args(tp)


def _default_for(tp: Any) -> Any:
    if get_origin(tp) is list:
        return []
    if is_dataclass(tp):
        return tp()
    return None
