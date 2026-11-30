import base64
import json
import time

from tracker.alerts.format import social_alert
from tracker.config import SocialFilterConfig
from tracker.social.filters import SocialFilter, extract_contract_addresses
from tracker.social.j7_feed import collect_text, jwt_expiry, parse_post

CA = "DezXAZ8z7PnrnRJjz3wXBoRgixCa6xjnB7YaB1pPB263"
PUMP_CA = "79T5K5qa7L76hP13bkQ45pGQno6jmAXeM1VP9U6Lpump"


def test_extract_contract_addresses():
    text = f"new coin CA: {CA}\nhttps://pump.fun/coin/{PUMP_CA} and again {CA}"
    assert extract_contract_addresses(text) == [CA, PUMP_CA]
    assert extract_contract_addresses("no address here 0xabc") == []
    assert extract_contract_addresses("So11111111111111111111111111111111111111112") == []


def test_parse_post_shapes():
    p = parse_post("tweet", {"id": "123", "type": "TWEET", "author": {"handle": "dev"}, "text": "hi", "createdAt": 1})
    assert p.handle == "dev" and p.url == "https://x.com/dev/status/123"
    assert parse_post("tweet", {"no": "id"}) is None
    q = parse_post("tweet_update", {"id": "9", "user": {"username": "x"}, "content": "c", "url": "https://u"})
    assert q.handle == "x" and q.text == "c" and q.url == "https://u"


def test_collect_text_includes_quoted_post():
    data = {"id": "1", "text": "look", "quoted": {"text": f"CA {CA}"}, "author": {"text": "bio not included"}}
    assert collect_text(data) == ["look", f"CA {CA}"]


def test_filter_handles_keywords_and_modes():
    f = SocialFilter(SocialFilterConfig(handles=["@Dev"], keywords=["ca", "deploy"]))
    watched = parse_post("tweet", {"id": "1", "author": {"handle": "dev"}, "text": "gm"})
    assert f.match(watched, "gm")[0]
    stranger = parse_post("tweet", {"id": "2", "author": {"handle": "rando"}, "text": "the CA is out"})
    ok, reasons, _ = f.match(stranger, "the CA is out")
    assert ok and reasons == ["keywords ca"]
    # "ca" must be a whole word: "cat" and "$CAT" do not match
    assert not f.match(stranger, "my cat and $CA tickers")[0]
    strict = SocialFilter(SocialFilterConfig(handles=["dev"], keywords=["deploy"], mode="all"))
    assert not strict.match(watched, "gm")[0]
    assert strict.match(watched, "deploying now")[0] is False  # whole word only
    assert strict.match(watched, "deploy now")[0]


def test_ignore_retweets_and_ca_only_mode():
    f = SocialFilter(SocialFilterConfig(keywords=[], alert_on_contract_address=True))
    post = parse_post("tweet", {"id": "1", "type": "RETWEET", "author": {"handle": "a"}, "text": CA})
    assert not f.match(post, CA)[0]
    post.post_type = "TWEET"
    ok, reasons, cas = f.match(post, CA)
    assert ok and cas == [CA] and "contains contract address" in reasons


def test_jwt_expiry():
    exp = int(time.time()) + 3600
    payload = base64.urlsafe_b64encode(json.dumps({"exp": exp}).encode()).decode().rstrip("=")
    assert jwt_expiry(f"h.{payload}.s") == exp
    assert jwt_expiry("garbage") is None


def test_social_alert_escapes_html():
    post = parse_post("tweet", {"id": "5", "author": {"handle": "dev"}, "text": "<b>launch</b> & go",
                                "createdAt": 1_800_000_000_000})
    msg = social_alert(post, ["keywords launch"], [CA], {})
    assert "&lt;b&gt;launch&lt;/b&gt; &amp; go" in msg
    assert "2027-01-15" in msg and CA in msg and "https://x.com/dev/status/5" in msg
