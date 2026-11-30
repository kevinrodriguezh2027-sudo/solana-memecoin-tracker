from __future__ import annotations

import argparse
import asyncio
import logging

import httpx

from .alerts.format import token_alert
from .alerts.telegram import Alerter
from .app import Tracker, install_signal_handlers
from .config import load_config
from .filters.pipeline import log_evaluation
from .log import setup_logging
from .models import Candidate
from .state import State

log = logging.getLogger("main")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="tracker", description="Solana memecoin tracker (monitoring + alerts only)")
    p.add_argument("--config", default="config.yaml")
    p.add_argument("--env", default=".env")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--check", metavar="MINT", help="run the filters on one token and print every decision")
    g.add_argument("--once", action="store_true", help="poll DexScreener once, evaluate everything, then exit")
    g.add_argument("--test-telegram", action="store_true", help="send a test message to Telegram and exit")
    p.add_argument("-v", "--verbose", action="store_true", help="debug logging")
    return p.parse_args()


async def amain(args: argparse.Namespace) -> int:
    cfg = load_config(args.config, args.env)
    setup_logging("DEBUG" if args.verbose else cfg.logging.level, cfg.logging.file)
    alerter = Alerter(cfg.secrets.telegram_bot_token, cfg.secrets.telegram_chat_id,
                      cfg.alerts.telegram.enabled, cfg.alerts.telegram.min_seconds_between_messages)

    if args.test_telegram:
        await alerter.send_now("✅ Solana memecoin tracker can reach this chat.")
        print("sent")
        return 0

    state = State(":memory:" if (args.check or args.once) else cfg.state.db_path)
    async with httpx.AsyncClient(timeout=20, headers={"User-Agent": "solana-memecoin-tracker/0.1"}) as client:
        tracker = Tracker(cfg, client, state, alerter)
        log.info("RPC: %s", "Helius" if "helius" in cfg.secrets.rpc_url else cfg.secrets.rpc_url)

        if args.check:
            ev = await tracker.evaluator.evaluate(Candidate(args.check, "manual"))
            log_evaluation(ev)
            for c in ev.checks:
                print(f"{'PASS' if c.passed else 'FAIL'}  {c.name:<17} {c.detail}")
            print("\nRESULT:", "PASS" if ev.passed else ("DEFER (may pass later)" if ev.retryable else "REJECT"))
            if ev.passed:
                print("\n" + token_alert(ev))
            return 0

        if args.once:
            mints = await tracker.dex.latest_solana_mints(cfg.discovery.dexscreener.feeds)
            log.info("evaluating %d tokens from DexScreener", len(mints))
            pairs = await tracker.dex.pairs_for([m for m, _ in mints])
            counts = {"pass": 0, "defer": 0, "reject": 0}
            for mint, feed in mints:
                ev = await tracker.evaluator.evaluate(Candidate(mint, "dexscreener", feed), pairs.get(mint, []))
                log_evaluation(ev)
                counts["pass" if ev.passed else "defer" if ev.retryable else "reject"] += 1
                if ev.passed:
                    await alerter.send(token_alert(ev))
            stop = asyncio.Event()
            stop.set()
            await alerter.run(stop)
            log.info("done: %(pass)d passed, %(defer)d deferred, %(reject)d rejected", counts)
            return 0

        stop = asyncio.Event()
        install_signal_handlers(stop)
        log.info("tracker starting (Ctrl+C to stop)")
        await tracker.run(stop)
        log.info("tracker stopped")
    state.close()
    return 0


def main() -> None:
    raise SystemExit(asyncio.run(amain(parse_args())))


if __name__ == "__main__":
    main()
