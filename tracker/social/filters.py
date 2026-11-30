"""Decide which social posts matter and pull Solana contract addresses out of them."""
from __future__ import annotations

import re

from ..config import SocialFilterConfig
from ..models import SocialPost

B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
B58_RE = re.compile(r"(?<![1-9A-HJ-NP-Za-km-z])[1-9A-HJ-NP-Za-km-z]{32,44}(?![1-9A-HJ-NP-Za-km-z])")
NOT_TOKENS = {
    "11111111111111111111111111111111",
    "So11111111111111111111111111111111111111112",
    "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
    "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb",
}


def b58decode(s: str) -> bytes:
    n = 0
    for ch in s:
        n = n * 58 + B58_ALPHABET.index(ch)
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    pad = len(s) - len(s.lstrip("1"))
    return b"\x00" * pad + raw


def extract_contract_addresses(text: str) -> list[str]:
    """Base58 strings that decode to 32 bytes, i.e. valid Solana public keys, in order of appearance."""
    out: list[str] = []
    for m in B58_RE.findall(text or ""):
        if m in out or m in NOT_TOKENS:
            continue
        try:
            if len(b58decode(m)) == 32:
                out.append(m)
        except ValueError:
            continue
    return out


class SocialFilter:
    def __init__(self, cfg: SocialFilterConfig):
        self.cfg = cfg
        self.handles = {h.lower().lstrip("@") for h in cfg.handles}
        self.keyword_res = [
            (kw, re.compile(rf"(?<![\w$]){re.escape(kw)}(?!\w)", re.IGNORECASE)) for kw in cfg.keywords
        ]
        self.ignore_types = {t.upper() for t in cfg.ignore_types}

    def match(self, post: SocialPost, search_text: str) -> tuple[bool, list[str], list[str]]:
        """Return (relevant, reasons, contract addresses)."""
        cas = extract_contract_addresses(search_text)
        if post.post_type.upper() in self.ignore_types:
            return False, [f"ignored type {post.post_type}"], cas
        handle_hit = post.handle.lower().lstrip("@") in self.handles
        keywords = [kw for kw, rx in self.keyword_res if rx.search(search_text)]
        reasons = []
        if handle_hit:
            reasons.append(f"watched @{post.handle}")
        if keywords:
            reasons.append("keywords " + ", ".join(keywords))
        if self.cfg.mode == "all":
            relevant = handle_hit and bool(keywords)
        else:
            relevant = handle_hit or bool(keywords)
        if not relevant and self.cfg.alert_on_contract_address and cas:
            relevant = True
            reasons.append("contains contract address")
        return relevant, reasons, cas
