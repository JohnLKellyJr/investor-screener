"""SEC EDGAR access: ticker list, filing history (submissions) and XBRL company facts.

SEC's fair-access policy asks for a descriptive User-Agent with a contact email and no more
than 10 requests per second. Set SEC_USER_AGENT, for example "investor-screener you@example.com".
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from .http import Fetcher

TICKERS_URL = "https://www.sec.gov/files/company_tickers_exchange.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
FRAME_URL = "https://data.sec.gov/api/xbrl/frames/{taxonomy}/{tag}/{unit}/{period}.json"

SEC_HOSTS = {"www.sec.gov": 0.12, "data.sec.gov": 0.12}  # ~8 requests/second

LISTED_EXCHANGES = {"NYSE", "Nasdaq"}  # SEC lists NYSE American under NYSE

# SIC codes (https://www.sec.gov/search-filings/standard-industrial-classification-sic-code-list)
# Banks, plus lenders, card issuers and broker-dealers (AmEx 6199, Goldman/Morgan Stanley 6211):
# their debt is raw material, so debt payoff, interest burden and ROIC don't fit them.
BANK_SIC = {6021, 6022, 6029, 6035, 6036, 6099, 6111, 6141, 6153, 6159, 6199, 6211, 6712}
INSURER_SIC = {6311, 6321, 6331, 6351, 6361, 6399, 6411}
REIT_SIC = {6798}
SPAC_SIC = {6770}


def is_utility(sic: int | None) -> bool:
    return sic is not None and 4900 <= sic <= 4991


@dataclass
class Listing:
    cik: int
    name: str
    ticker: str
    exchange: str


@dataclass
class Profile:
    cik: int
    name: str
    sic: int | None
    sic_description: str
    tickers: list[str]
    files_10k: bool
    latest_10k_filed: str | None
    latest_10k_url: str | None = None
    latest_10q_filed: str | None = None
    restatement_8k: list[str] = field(default_factory=list)   # 8-K item 4.02 dates
    auditor_change_8k: list[str] = field(default_factory=list)  # 8-K item 4.01 dates
    amended_10k: list[str] = field(default_factory=list)       # 10-K/A dates

    @property
    def kind(self) -> str:
        if self.sic in BANK_SIC:
            return "bank"
        if self.sic in INSURER_SIC:
            return "insurer"
        if self.sic in REIT_SIC:
            return "reit"
        if is_utility(self.sic):
            return "utility"
        if self.sic in SPAC_SIC:
            return "spac"
        return "company"


class SEC:
    def __init__(self, fetcher: Fetcher):
        self.f = fetcher

    def listings(self) -> list[Listing]:
        """One listing per company (CIK) on NYSE/Nasdaq; the first ticker SEC lists is the primary."""
        payload = self.f.get_json(TICKERS_URL, ttl=24 * 3600)
        if not payload:
            raise RuntimeError("Could not download the SEC ticker list (check SEC_USER_AGENT and network access)")
        return parse_listings(payload)

    def profile(self, cik: int) -> Profile | None:
        data = self.f.get_json(SUBMISSIONS_URL.format(cik=cik), ttl=20 * 3600)
        if not data:
            return None
        return parse_profile(data)

    def company_facts(self, cik: int) -> dict | None:
        # Raw company facts are large; the pipeline caches the extracted table instead.
        return self.f.get_json(FACTS_URL.format(cik=cik))

    def frame(self, taxonomy: str, tag: str, unit: str, period: str) -> dict[int, float]:
        data = self.f.get_json(FRAME_URL.format(taxonomy=taxonomy, tag=tag, unit=unit, period=period), ttl=7 * 24 * 3600)
        if not data:
            return {}
        return {int(d["cik"]): float(d["val"]) for d in data.get("data", [])}


_NOT_COMMON = re.compile(r"-(P[A-Z]?|W[ST]?|U|R|RT|WI)$")


def parse_listings(payload: dict) -> list[Listing]:
    """One listing per company on NYSE/Nasdaq. Common stock wins over preferred shares,
    warrants, units and rights, which SEC sometimes lists first."""
    idx = {name: i for i, name in enumerate(payload["fields"])}
    best: dict[int, Listing] = {}
    for row in payload["data"]:
        cik, name, ticker, exch = row[idx["cik"]], row[idx["name"]], row[idx["ticker"]], row[idx["exchange"]]
        if exch not in LISTED_EXCHANGES or not ticker:
            continue
        cik = int(cik)
        current = best.get(cik)
        if current is None or (_NOT_COMMON.search(current.ticker) and not _NOT_COMMON.search(ticker)):
            best[cik] = Listing(cik, name, ticker, exch)
    return [l for l in best.values() if not _NOT_COMMON.search(l.ticker)]


def parse_profile(data: dict, today: date | None = None) -> Profile:
    today = today or date.today()
    recent = data.get("filings", {}).get("recent", {})
    forms = recent.get("form", [])
    dates = recent.get("filingDate", [])
    items = recent.get("items", [""] * len(forms))
    cutoff = (today - timedelta(days=3 * 365)).isoformat()
    tenk = [d for f, d in zip(forms, dates) if f in ("10-K", "10-KT")]
    tenq = [d for f, d in zip(forms, dates) if f in ("10-Q", "10-Q/A")]
    accessions = recent.get("accessionNumber", [])
    documents = recent.get("primaryDocument", [])
    latest_url = None
    for i, f in enumerate(forms):  # newest first
        if f in ("10-K", "10-KT") and i < len(accessions) and i < len(documents) and documents[i]:
            latest_url = (f"https://www.sec.gov/Archives/edgar/data/{int(data.get('cik', 0))}/"
                          f"{accessions[i].replace('-', '')}/{documents[i]}")
            break
    restatements, auditor, amended = [], [], []
    for form, filed, item in zip(forms, dates, items):
        if filed < cutoff:
            continue
        item_list = [x.strip() for x in (item or "").split(",")]
        if form.startswith("8-K") and "4.02" in item_list:
            restatements.append(filed)
        if form.startswith("8-K") and "4.01" in item_list:
            auditor.append(filed)
        if form == "10-K/A":
            amended.append(filed)
    sic = data.get("sic")
    return Profile(
        cik=int(data.get("cik", 0)),
        name=data.get("name", ""),
        sic=int(sic) if sic not in (None, "") else None,
        sic_description=data.get("sicDescription", "") or "",
        tickers=data.get("tickers", []) or [],
        files_10k=bool(tenk),
        latest_10k_filed=max(tenk) if tenk else None,
        latest_10k_url=latest_url,
        latest_10q_filed=max(tenq) if tenq else None,
        restatement_8k=restatements,
        auditor_change_8k=auditor,
        amended_10k=amended,
    )
