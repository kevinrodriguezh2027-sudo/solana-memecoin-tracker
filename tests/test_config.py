from pathlib import Path

import pytest

from tracker.config import load_config


def test_repo_config_loads():
    cfg = load_config(str(Path(__file__).resolve().parents[1] / "config.yaml"), env_file=None)
    assert cfg.filters.min_liquidity_usd == 7500
    assert cfg.discovery.helius_ws.programs[0].program_id.startswith("675kPX9")
    assert "ca" in cfg.social.filters.keywords
    assert cfg.wallets.tracked == []


def test_unknown_key_is_an_error(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("filters:\n  min_liquidty_usd: 5\n")
    with pytest.raises(ValueError, match="min_liquidty_usd"):
        load_config(str(p), env_file=None)


def test_env_secrets(tmp_path, monkeypatch):
    for k in ("HELIUS_API_KEY", "SOLANA_RPC_URL", "J7_JWT"):
        monkeypatch.delenv(k, raising=False)
    env = tmp_path / ".env"
    env.write_text("HELIUS_API_KEY=abc\nJ7_JWT=tok\n")
    cfg = load_config(str(tmp_path / "missing.yaml"), env_file=str(env))
    assert cfg.secrets.rpc_url.endswith("api-key=abc")
    assert cfg.secrets.ws_url.startswith("wss://")
    assert cfg.secrets.j7_jwt == "tok"
