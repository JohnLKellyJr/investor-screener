"""AI "investor's take": a short judgment, in each investor's spirit, on that investor's top picks.

The screen measures what the numbers can show. This step adds what they can't: how durable the moat is,
whether the company leans on one product or customer, whether it could be disrupted, and how management
behaves. For each module's top 10, Claude reads the company's latest 10-K (Item 1 Business and Item 1A Risk
Factors) together with the screen's own metrics, and writes a short verdict as that investor would see it.

Cost control:
  * takes are saved in data/ai_takes.json and reused until the company files a new 10-K or the screen's
    verdict for it changes, so a normal day makes no API calls at all;
  * at most MAX_NEW_TAKES new takes per run (the rest wait for the next run);
  * the 10-K text is sent once per company and prompt-cached for its other investors' takes.

Skipped entirely (the run carries on) when ANTHROPIC_API_KEY is not set or the anthropic package is missing.
"""
from __future__ import annotations

import hashlib
import html
import json
import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger(__name__)

MODEL = "claude-opus-5-5"
EFFORT = "medium"
MAX_NEW_TAKES = int(os.environ.get("AI_TAKE_MAX_NEW", "40"))
TIME_BUDGET_MIN = float(os.environ.get("AI_TAKE_MINUTES", "25"))
WORKERS = 4
BUSINESS_CHARS = 60_000      # about 15k tokens each; long risk sections are cut and the model is told so
RISK_CHARS = 70_000
KEEP_DAYS = 400              # takes older than this are dropped from the file
VERSION = 1                  # bump to regenerate every take after a prompt change

MODULES = ("buffett", "young", "lynch", "compounders", "smith", "sleep", "akre")   # Druckenmiller is macro: no 10-K

INVESTORS = {
    "buffett": ("Warren Buffett", (
        "Buys wonderful businesses at fair prices and holds them for decades. Wants a durable competitive moat "
        "(brand, low cost, network, switching costs) that will still be there in 10-20 years, a business simple "
        "enough to understand, honest and capable managers who allocate capital rationally and treat shareholders "
        "as partners, little debt, and a margin of safety on price. Avoids fast-changing technology outside his "
        "circle of competence, commodity businesses, and companies that depend on one product or customer.")),
    "young": ("Young Warren Buffett (1956-69 partnership years)", (
        "Hunts small, overlooked, statistically cheap stocks: net-nets, cigar butts and bargains below "
        "liquidation or asset value, often ordinary businesses. Cares most about whether the assets are real, "
        "whether cash is being burned, whether there is a catalyst or the value can be unlocked, and whether it is "
        "a value trap (shrinking business, management wasting assets, hidden liabilities). A great moat is a "
        "bonus, not a requirement.")),
    "lynch": ("Peter Lynch", (
        "Growth at a reasonable price. Sorts stocks into slow growers, stalwarts, fast growers, cyclicals, "
        "turnarounds and asset plays, and asks whether 'the story' still works: can the company keep growing "
        "(new stores, new markets, new products), is the growth priced in (PEG), is the balance sheet strong. "
        "Likes simple, boring businesses he can explain in two minutes, niche leaders and insider buying. "
        "Wary of 'diworsification', hot industries with many competitors, and one-customer suppliers.")),
    "compounders": ("a long-term compounder investor (in the spirit of Christopher Mayer's 100-Baggers)", (
        "Looks for small companies that could grow 10-fold in 10-15 years: high returns on capital that can be "
        "reinvested for many years, a long runway, owner-operators with skin in the game, and a sensible "
        "starting price. The big questions are how long the runway is, whether returns hold as it grows, and "
        "whether anything (one product, one customer, regulation, a new technology) could cut the story short.")),
    "smith": ("Terry Smith (Fundsmith)", (
        "'Buy good companies, don't overpay, do nothing.' Wants high returns on capital employed earned in cash, "
        "high gross margins showing pricing power, resilience to change and technological disruption, many small "
        "repeat customers, and growth that can be reinvested at high returns. Avoids companies that need debt to "
        "make returns, depend on a few big customers or a single product, or face obsolescence. Critical of "
        "managers who chase EPS targets with buybacks at high prices or value-destroying acquisitions.")),
    "sleep": ("Nick Sleep (Nomad Investment Partnership)", (
        "'Scale economies shared': companies that pass the savings from growing scale back to customers as lower "
        "prices, so customers keep coming back and the moat widens over time (Costco, Amazon). Values a long-term, "
        "customer-obsessed culture and managers who sacrifice short-term profit for long-term strength. Dislikes "
        "companies that exploit customers with price rises, depend on fashion, or are run for the quarter.")),
    "akre": ("Chuck Akre", (
        "The three-legged stool: an extraordinary business (high returns on owners' capital, a durable advantage), "
        "talented and honest management with integrity who treat shareholders as partners, and plenty of "
        "opportunity to reinvest free cash flow at high returns. Holds compounders for decades. Watches for "
        "anything that breaks a leg: a moat being eroded, poor capital allocation, or the reinvestment runway "
        "running out.")),
}

SYSTEM = """You help a private investor read a stock screener. The screener scores US companies by the rules \
of famous investors using SEC numbers. It cannot judge what numbers miss: how durable the moat is, dependence on \
one product or customer, disruption risk, and the quality of management. Your job is that judgment.

You will get the company's latest 10-K (Item 1 Business and Item 1A Risk Factors), then the screener's results \
for one investor's rules. Write that investor's likely view, in the spirit of their known philosophy. You are \
not the investor and must not claim to know what they actually think or own.

Rules:
- Ground claims in the 10-K. You may add widely known facts about the industry (e.g. AI pressure on creative \
software, patent cliffs, GLP-1 drugs) where relevant, but say plainly when a point is your general knowledge \
rather than the filing. Your knowledge has a cut-off date, so do not assert recent events you cannot see.
- Name specifics: products, customers, shares of revenue, patents and their expiry dates, regulators, rivals.
- Do not repeat the screener's numbers back; add what they miss. Do not invent figures.
- Plain English for a non-expert. No jargon without a short explanation. No markdown.
- Be decisive and honest: if the risk factors show a serious problem (one drug, one customer, a shrinking \
market, aggressive accounting, a controlling shareholder), say so, even if the numbers look great.
- Keep each text field to one to three sentences. This is not investment advice and should not read like it."""

RATING = {"type": "string"}
SECTION = {"type": "object", "additionalProperties": False, "required": ["rating", "text"],
           "properties": {"rating": RATING, "text": {"type": "string"}}}


def _section(enum):
    return {**SECTION, "properties": {"rating": {"type": "string", "enum": enum}, "text": {"type": "string"}}}


SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["stance", "headline", "moat", "concentration", "disruption", "management", "numbers_miss", "bottom_line"],
    "properties": {
        "stance": {"type": "string", "enum": ["Would buy", "Would watch", "Would pass"],
                   "description": "What this investor would most likely do at today's price."},
        "headline": {"type": "string", "description": "One sentence in the investor's voice."},
        "moat": _section(["Strong", "Moderate", "Weak"]),
        "concentration": _section(["Low", "Medium", "High"]),
        "disruption": _section(["Low", "Medium", "High"]),
        "management": _section(["Good", "Mixed", "Poor", "Unclear"]),
        "numbers_miss": {"type": "string", "description": "The single most important thing the screen's numbers miss."},
        "bottom_line": {"type": "string", "description": "Two or three sentences in the investor's voice."},
    },
}


# ----------------------------------------------------------------------------- 10-K text
_DROP = re.compile(r"<(script|style|ix:header)\b.*?</\1\s*>", re.I | re.S)
_HIDDEN = re.compile(r"<div[^>]*display:\s*none[^>]*>.*?</div>", re.I | re.S)
_BREAK = re.compile(r"<(br|/p|/div|/tr|/li|/h[1-6]|/table)\b[^>]*>", re.I)
_TAG = re.compile(r"<[^>]+>")
_SEP = r"[\s\.\:\-–—]*"
BUSINESS_START = re.compile(r"item" + _SEP + r"1" + _SEP + r"(?:and\s*2" + _SEP + r")?business", re.I)
RISK_START = re.compile(r"item" + _SEP + r"1a" + _SEP + r"risk\s*factors", re.I)
RISK_END = re.compile(r"item" + _SEP + r"(?:1b|1c|2" + _SEP + r"(?:properties|description\s*of\s*propert))", re.I)


def html_to_text(raw: str) -> str:
    s = _DROP.sub(" ", raw)
    s = _HIDDEN.sub(" ", s)
    s = _BREAK.sub("\n", s)
    s = _TAG.sub(" ", s)
    s = html.unescape(s).replace("\xa0", " ")
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    s = re.sub(r"\s*\n\s*", "\n", s)
    return s.strip()


def _longest(text: str, starts: re.Pattern, ends: re.Pattern) -> str:
    """The longest span from a start heading to the next end heading. The table of contents also
    matches both headings, but its span is a single line, so the real section wins."""
    best = ""
    for m in starts.finditer(text):
        e = ends.search(text, m.end())
        span = text[m.start(): e.start() if e else len(text)]
        if len(span) > len(best):
            best = span
    return best


def sections(text: str) -> dict:
    """Item 1 (Business) and Item 1A (Risk Factors) of a 10-K, cut to size."""
    business = _longest(text, BUSINESS_START, RISK_START)
    if len(business) < 2000:  # some 10-Ks (banks, odd layouts) have no clean Item 1 heading
        business = ""
    risks = _longest(text, RISK_START, RISK_END)
    if len(risks) < 2000:
        risks = ""
    if not business and not risks:
        return {"business": text[:BUSINESS_CHARS], "risks": "", "whole": True,
                "business_cut": len(text) > BUSINESS_CHARS, "risks_cut": False}
    return {"business": business[:BUSINESS_CHARS], "risks": risks[:RISK_CHARS], "whole": False,
            "business_cut": len(business) > BUSINESS_CHARS, "risks_cut": len(risks) > RISK_CHARS}


def tenk_sections(fetcher, url: str, cache: Path | None) -> dict | None:
    path = None
    if cache:
        path = cache / "tenk" / (hashlib.sha1(url.encode()).hexdigest() + ".json")
        if path.exists():
            try:
                return json.loads(path.read_text())
            except (OSError, ValueError):
                pass
    raw = fetcher.get_text(url)
    if not raw:
        return None
    out = sections(html_to_text(raw))
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(out))
    return out


# ----------------------------------------------------------------------------- prompt
def filing_block(res: dict, sec: dict) -> str:
    parts = [f"Company: {res.get('name')} ({res.get('ticker')}), {res.get('sector') or 'sector unknown'}.",
             f"Latest 10-K: {res.get('latest_10k_url')}"]
    if sec.get("whole"):
        parts.append("The Business and Risk Factors headings could not be found, so this is the start of the 10-K:")
        parts.append(sec["business"])
    else:
        if sec.get("business"):
            parts.append("=== ITEM 1. BUSINESS" + (" (cut short for length)" if sec.get("business_cut") else "") + " ===")
            parts.append(sec["business"])
        if sec.get("risks"):
            parts.append("=== ITEM 1A. RISK FACTORS" + (" (cut short for length; later risks not shown)" if sec.get("risks_cut") else "") + " ===")
            parts.append(sec["risks"])
    return "\n\n".join(parts)


def _money(x) -> str:
    if not isinstance(x, (int, float)):
        return "n/a"
    return f"${x / 1e9:.1f}B" if abs(x) >= 1e9 else f"${x / 1e6:.0f}M"


def screen_block(module: str, res: dict) -> str:
    who, style = INVESTORS[module]
    lines = [f"Investor: {who}.", f"Their approach: {style}", "",
             f"Screener verdict by these rules: {res.get('verdict')}",
             f"Price ${res.get('price')} ({res.get('price_as_of')}), market cap {_money(res.get('market_cap'))}."]
    if res.get("category"):
        lines.append(f"Lynch category: {res['category']}")
    metrics = list(res.get("metrics") or []) + list(((res.get("valuation") or {}).get("lines")) or [])
    if metrics:
        lines.append("Screener metrics (value, rating):")
        for m in metrics:
            lines.append(f"- {m.get('label')}: {m.get('display')} ({m.get('rating')})")
    for w in res.get("warnings") or []:
        lines.append(f"Warning: {w}")
    catch = ((res.get("summary") or {}).get("catch")) or []
    if catch:
        lines.append("Catches the screener already flags: " + " ".join(catch))
    lines += ["", f"Give {who.split(' (')[0]}'s likely take on this company now."]
    return "\n".join(lines)


def take_key(module: str, res: dict) -> str:
    return f"v{VERSION}|{res.get('latest_10k_url')}|{res.get('verdict')}"


# ----------------------------------------------------------------------------- API
def make_client():
    if not os.environ.get("ANTHROPIC_API_KEY", "").strip():
        return None
    try:
        import anthropic
    except ImportError:
        log.warning("AI take: the anthropic package is not installed; skipping")
        return None
    return anthropic.Anthropic(max_retries=3, timeout=300)


def ask(client, filing: str, screen: str) -> tuple[dict | None, dict]:
    """One take. Returns (take or None, usage)."""
    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",   # if the model declines, the API retries on a fallback model
        thinking={"type": "adaptive"},
        output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}},
        system=SYSTEM,
        messages=[{"role": "user", "content": [
            # The filing comes first and is cached, so this company's other investors reuse it cheaply.
            {"type": "text", "text": filing, "cache_control": {"type": "ephemeral"}},
            {"type": "text", "text": screen},
        ]}],
    )
    u = resp.usage
    usage = {"input": u.input_tokens or 0, "cache_write": getattr(u, "cache_creation_input_tokens", 0) or 0,
             "cache_read": getattr(u, "cache_read_input_tokens", 0) or 0, "output": u.output_tokens or 0}
    if resp.stop_reason in ("refusal", "max_tokens"):
        log.warning("AI take: stopped (%s)", resp.stop_reason)
        return None, usage
    text = next((b.text for b in resp.content if b.type == "text"), None)
    try:
        return json.loads(text), usage
    except (TypeError, ValueError):
        log.warning("AI take: reply was not valid JSON")
        return None, usage


def cost_usd(usage: dict) -> float:
    """Claude Opus 5.5 list prices per million tokens: $4 in, $20 out, cache write 1.25x, cache read $0.20."""
    return (usage["input"] * 4 + usage["cache_write"] * 5 + usage["cache_read"] * 0.2 + usage["output"] * 20) / 1e6


# ----------------------------------------------------------------------------- run
def load_existing(out_dir: Path) -> dict:
    try:
        return json.loads((out_dir / "ai_takes.json").read_text())
    except (OSError, ValueError):
        return {}


def run(fetcher, results: dict[str, list[dict]], top10: dict[str, list[str]], out_dir: Path,
        cache: Path | None = None, client=None) -> dict:
    """Write data/ai_takes.json: {"takes": {module: {ticker: take}}, ...}. Never raises."""
    try:
        return _run(fetcher, results, top10, out_dir, cache, client)
    except Exception as exc:   # a bonus feature must never stop the run
        log.exception("AI take step failed: %s", exc)
        return {}


def _run(fetcher, results, top10, out_dir, cache, client):
    old = load_existing(out_dir)
    old_takes = old.get("takes") or {}
    by = {m: {r["ticker"]: r for r in results.get(m, [])} for m in MODULES}
    now = datetime.now(timezone.utc)

    # Keep earlier takes while the company is still scored by that module and the take is not too old.
    takes: dict[str, dict] = {m: {} for m in MODULES}
    for m in MODULES:
        for t, tk in (old_takes.get(m) or {}).items():
            try:
                age = (now - datetime.fromisoformat(tk["generated_at"])).days
            except (KeyError, ValueError):
                continue
            # A test run on a few tickers (small results) keeps everything.
            if (t in by[m] or len(by[m]) < 100) and age <= KEEP_DAYS:
                takes[m][t] = tk

    # What needs a new take: top picks whose take is missing or out of date (new 10-K or new verdict).
    todo: dict[str, list[str]] = {}
    for m in MODULES:
        for t in top10.get(m) or []:
            res = by[m].get(t)
            if not res or not res.get("latest_10k_url"):
                continue
            have = takes[m].get(t)
            if have and have.get("key") == take_key(m, res):
                continue
            todo.setdefault(t, []).append(m)
    wanted = sum(len(v) for v in todo.values())

    client = client if client is not None else make_client()
    stats = {"wanted": wanted, "made": 0, "failed": 0, "usd": 0.0}
    if wanted and client is None:
        log.info("AI take: %d takes would be written, but ANTHROPIC_API_KEY is not set; skipping", wanted)
    elif wanted:
        # Biggest groups first (more takes share one cached 10-K), within the per-run cap.
        queue, n = [], 0
        for t in sorted(todo, key=lambda t: (-len(todo[t]), t)):
            if n >= MAX_NEW_TAKES:
                break
            mods = todo[t][: MAX_NEW_TAKES - n]
            queue.append((t, mods))
            n += len(mods)
        deadline = time.time() + TIME_BUDGET_MIN * 60
        log.info("AI take: writing %d of %d takes for %d companies", n, wanted, len(queue))

        def work(t, mods):
            out = []
            if time.time() > deadline:
                return out
            res0 = by[mods[0]][t]
            sec = tenk_sections(fetcher, res0["latest_10k_url"], cache)
            if not sec or not (sec.get("business") or sec.get("risks")):
                log.warning("AI take: could not read the 10-K for %s", t)
                return [(t, m, None, None) for m in mods]
            filing = filing_block(res0, sec)
            for m in mods:
                if time.time() > deadline:
                    break
                res = by[m][t]
                try:
                    take, usage = ask(client, filing, screen_block(m, res))
                except Exception as exc:
                    log.warning("AI take: %s/%s failed: %s", m, t, exc)
                    out.append((t, m, None, None))
                    continue
                if take:
                    take.update({"key": take_key(m, res), "generated_at": now.isoformat(timespec="seconds"),
                                 "model": MODEL, "screen_verdict": res.get("verdict"),
                                 "source": res["latest_10k_url"], "sections_found": not sec.get("whole")})
                out.append((t, m, take, usage))
            return out

        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            futs = [pool.submit(work, t, mods) for t, mods in queue]
            for f in as_completed(futs):
                for t, m, take, usage in f.result():
                    if usage:
                        stats["usd"] += cost_usd(usage)
                    if take:
                        takes[m][t] = take
                        stats["made"] += 1
                    else:
                        stats["failed"] += 1
        log.info("AI take: %d written, %d failed, about $%.2f", stats["made"], stats["failed"], stats["usd"])

    payload = {"generated_at": now.isoformat(timespec="seconds"), "model": MODEL,
               "enabled": client is not None, "last_run": {**stats, "usd": round(stats["usd"], 2)},
               "takes": takes}
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "ai_takes.json").write_text(json.dumps(payload, separators=(",", ":"), ensure_ascii=False))
    return payload

