import json
from types import SimpleNamespace

from screener import ai_take

FILLER = "The company sells widgets to many customers. " * 80

TENK = f"""<html><body><ix:header><div>hidden xbrl junk</div></ix:header>
<div style="display:none">more hidden</div>
<table><tr><td>Item 1.</td><td>Business</td><td>4</td></tr>
<tr><td>Item 1A.</td><td>Risk Factors</td><td>12</td></tr>
<tr><td>Item 1B.</td><td>Unresolved Staff Comments</td><td>30</td></tr>
<tr><td>Item 2.</td><td>Properties</td><td>31</td></tr></table>
<p>PART I</p><p><b>ITEM&#160;1. BUSINESS</b></p><p>{FILLER}</p><p>Acme&rsquo;s largest customer is 40% of revenue.</p>
<p><b>Item 1A &mdash; Risk Factors</b></p><p>{FILLER}</p><p>We depend on one drug.</p>
<p><b>Item 1B. Unresolved Staff Comments</b></p><p>None.</p><p>Item 2. Properties</p><p>An office.</p>
</body></html>"""


def test_sections_skip_table_of_contents():
    sec = ai_take.sections(ai_take.html_to_text(TENK))
    assert not sec["whole"]
    assert sec["business"].startswith("ITEM 1. BUSINESS")
    assert "largest customer is 40%" in sec["business"] and "one drug" not in sec["business"]
    assert "one drug" in sec["risks"] and "Unresolved" not in sec["risks"]
    assert "hidden" not in sec["business"]


def test_sections_fall_back_to_whole_text():
    sec = ai_take.sections("No headings here. " * 10)
    assert sec["whole"] and sec["business"]


class FakeFetcher:
    def __init__(self):
        self.calls = 0

    def get_text(self, url):
        self.calls += 1
        return TENK


class FakeClient:
    def __init__(self):
        self.calls = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kw):
        self.calls.append(kw)
        take = {"stance": "Would watch", "headline": "h", "moat": {"rating": "Strong", "text": "m"},
                "concentration": {"rating": "High", "text": "c"}, "disruption": {"rating": "Low", "text": "d"},
                "management": {"rating": "Good", "text": "g"}, "numbers_miss": "n", "bottom_line": "b"}
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=json.dumps(take))],
                               usage=SimpleNamespace(input_tokens=100, cache_creation_input_tokens=1000,
                                                     cache_read_input_tokens=0, output_tokens=500))


def _res(t, verdict="Buy", url="https://sec/x.htm"):
    return {"ticker": t, "name": t + " Inc", "verdict": verdict, "latest_10k_url": url, "price": 10,
            "metrics": [{"label": "ROE", "display": "20%", "rating": "Ideal"}]}


def test_run_writes_and_reuses_takes(tmp_path):
    results = {"buffett": [_res("AAA"), _res("BBB")], "smith": [_res("AAA")]}
    top = {"buffett": ["AAA", "BBB"], "smith": ["AAA"]}
    client, fetcher = FakeClient(), FakeFetcher()
    out = ai_take.run(fetcher, results, top, tmp_path, tmp_path / "cache", client=client)
    assert out["takes"]["buffett"]["AAA"]["moat"]["rating"] == "Strong"
    assert set(out["takes"]["smith"]) == {"AAA"}
    assert len(client.calls) == 3
    # The filing block is shared and cached; the investor block differs.
    aaa = [c for c in client.calls if "AAA Inc" in c["messages"][0]["content"][0]["text"]]
    assert aaa[0]["messages"][0]["content"][0]["cache_control"] == {"type": "ephemeral"}
    assert aaa[0]["messages"][0]["content"][0]["text"] == aaa[1]["messages"][0]["content"][0]["text"]
    assert client.calls[0]["model"] == "claude-opus-5-5"

    # Same filing and verdict: no new calls. New verdict: one call.
    client2 = FakeClient()
    ai_take.run(fetcher, results, top, tmp_path, tmp_path / "cache", client=client2)
    assert client2.calls == []
    results["buffett"][1] = _res("BBB", verdict="Watch")
    client3 = FakeClient()
    out = ai_take.run(fetcher, results, top, tmp_path, tmp_path / "cache", client=client3)
    assert len(client3.calls) == 1 and out["takes"]["buffett"]["BBB"]["screen_verdict"] == "Watch"
    assert json.loads((tmp_path / "ai_takes.json").read_text())["takes"]["smith"]["AAA"]


def test_no_key_skips_but_keeps_old_takes(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    results = {"buffett": [_res("AAA")]}
    ai_take.run(FakeFetcher(), results, {"buffett": ["AAA"]}, tmp_path, None, client=FakeClient())
    out = ai_take.run(FakeFetcher(), results, {"buffett": ["AAA"]}, tmp_path, None)
    assert out["enabled"] is False and "AAA" in out["takes"]["buffett"]


def test_screen_block_names_investor():
    text = ai_take.screen_block("sleep", _res("AAA"))
    assert "Nick Sleep" in text and "ROE: 20% (Ideal)" in text
