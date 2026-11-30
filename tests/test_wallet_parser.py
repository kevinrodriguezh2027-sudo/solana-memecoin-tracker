from tracker.wallets.parser import WSOL, parse_buys

WALLET = "Wa11et1111111111111111111111111111111111111"
MINT = "Meme111111111111111111111111111111111111111"
USDC = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"


def bal(mint, owner, amount, decimals=6, idx=1):
    return {"accountIndex": idx, "mint": mint, "owner": owner,
            "uiTokenAmount": {"amount": str(int(amount * 10**decimals)), "decimals": decimals}}


def tx(pre_sol, post_sol, pre_tok, post_tok, parsed=True, err=None):
    keys = [{"pubkey": WALLET}, {"pubkey": "Other"}] if parsed else [WALLET, "Other"]
    return {
        "blockTime": 1, "transaction": {"signatures": ["SIG"], "message": {"accountKeys": keys}},
        "meta": {"err": err, "preBalances": [int(pre_sol * 1e9), 0], "postBalances": [int(post_sol * 1e9), 0],
                 "preTokenBalances": pre_tok, "postTokenBalances": post_tok},
    }


def test_sol_buy():
    buys = parse_buys(tx(10, 8.995, [], [bal(MINT, WALLET, 1_000_000)]), WALLET, "whale")
    assert len(buys) == 1
    b = buys[0]
    assert b.mint == MINT and b.label == "whale" and abs(b.sol_spent - 1.005) < 1e-6 and b.token_amount == 1_000_000


def test_raw_format_and_wsol_route():
    # Wallet wraps SOL then swaps: lamports barely move but wSOL balance drops
    pre = [bal(WSOL, WALLET, 3, decimals=9)]
    post = [bal(WSOL, WALLET, 0, decimals=9), bal(MINT, WALLET, 500)]
    buys = parse_buys(tx(1, 0.999, pre, post, parsed=False), WALLET)
    assert len(buys) == 1 and abs(buys[0].sol_spent - 3.001) < 1e-6


def test_stable_buy():
    pre = [bal(USDC, WALLET, 1000)]
    post = [bal(USDC, WALLET, 0), bal(MINT, WALLET, 42)]
    buys = parse_buys(tx(1, 1, pre, post), WALLET)
    assert buys and buys[0].stable_spent == 1000


def test_sell_and_failed_tx_are_not_buys():
    sell = tx(1, 3, [bal(MINT, WALLET, 100)], [bal(MINT, WALLET, 0)])
    assert parse_buys(sell, WALLET) == []
    failed = tx(10, 8, [], [bal(MINT, WALLET, 1)], err={"InstructionError": [0, "x"]})
    assert parse_buys(failed, WALLET) == []


def test_airdrop_without_spend_is_not_a_buy():
    assert parse_buys(tx(1, 0.9999, [], [bal(MINT, WALLET, 1_000)]), WALLET) == []
