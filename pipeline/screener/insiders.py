"""Insider buying from SEC's quarterly "Insider Transactions Data Sets" (Forms 3, 4 and 5).

Lynch: "Insiders might sell their shares for any number of reasons, but they buy them for only
one: they think the price will rise." So only open-market purchases (transaction code P) count
as a signal; sales (code S) are shown but not held against a company.

SEC publishes one zip per quarter (https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets).
The last four are downloaded, cached on disk (a published quarter never changes) and summed
per company over the last 12 months.
"""
from __future__ import annotations

import csv
import io
import logging
import re
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path

from .http import Fetcher

log = logging.getLogger("screener")

INDEX_URL = "https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets"
ZIP_LINK = re.compile(r'href="([^"]*?(\d{4})q([1-4])_form345\.zip)"', re.I)
QUARTERS = 4
CLASS = re.compile(r"class\s+([a-z])\b")   # "Class B Common Stock" -> b; other titles count as one common class


def zip_links(html: str) -> list[str]:
    """Newest-first absolute URLs of the quarterly zips listed on SEC's page."""
    found = {}
    for href, year, q in ZIP_LINK.findall(html or ""):
        url = href if href.startswith("http") else "https://www.sec.gov" + (href if href.startswith("/") else "/" + href)
        found[(int(year), int(q))] = url
    return [found[k] for k in sorted(found, reverse=True)]


def _date(s: str) -> date | None:
    s = (s or "").strip()
    for fmt in ("%d-%b-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _table(zf: zipfile.ZipFile, name: str):
    member = next((m for m in zf.namelist() if Path(m).stem.upper() == name), None)
    if member is None:
        return []
    text = io.TextIOWrapper(zf.open(member), encoding="utf-8", errors="replace", newline="")
    return csv.DictReader(text, delimiter="\t", quoting=csv.QUOTE_NONE)


def _num(x) -> float | None:
    try:
        return float(x) if x not in (None, "") else None
    except ValueError:
        return None


def _is_officer_or_director(relation: str) -> bool:
    r = relation.replace(" ", "").lower()
    return "director" in r or "officer" in r


def parse_zip(data: bytes, since: date, out: dict) -> None:
    """Add one quarter's open-market purchases and sales (on or after `since`) to `out`,
    keyed by issuer CIK. Also records the shares each officer or director reported owning
    after their latest filing (Forms 3, 4 and 5), the "skin in the game" the compounders
    module looks for."""
    zf = zipfile.ZipFile(io.BytesIO(data))
    issuer, issuer_any, period = {}, {}, {}
    for row in _table(zf, "SUBMISSION"):
        doc = (row.get("DOCUMENT_TYPE") or "")
        if not doc[:1] in ("3", "4", "5"):
            continue
        try:
            cik = int(row["ISSUERCIK"])
        except (KeyError, ValueError, TypeError):
            continue
        issuer_any[row["ACCESSION_NUMBER"]] = cik
        period[row["ACCESSION_NUMBER"]] = _date(row.get("PERIOD_OF_REPORT"))
        if doc.startswith("4"):
            issuer[row["ACCESSION_NUMBER"]] = cik
    owners = {}
    for row in _table(zf, "REPORTINGOWNER"):
        acc = row.get("ACCESSION_NUMBER")
        if acc in issuer_any and acc not in owners:
            owners[acc] = (row.get("RPTOWNERCIK") or row.get("RPTOWNERNAME") or "?", row.get("RPTOWNER_RELATIONSHIP") or "")

    def entry(cik):
        return out.setdefault(cik, {"bought": 0.0, "sold": 0.0, "buyers": set(), "sellers": set(), "last_buy": None})

    def holding(acc, row, d):
        """Latest reported shares owned, per owner and per way of holding (direct, or each trust)."""
        owner, relation = owners.get(acc, ("?", ""))
        shares = _num(row.get("SHRS_OWND_FOLWNG_TRANS"))
        if shares is None or d is None or d < since or not _is_officer_or_director(relation):
            return
        cls = CLASS.search((row.get("SECURITY_TITLE") or "").lower())
        key = (owner, cls.group(1) if cls else "", (row.get("DIRECT_INDIRECT_OWNERSHIP") or "").strip().upper(), (row.get("NATURE_OF_OWNERSHIP") or "").strip().lower())
        held = entry(issuer_any[acc]).setdefault("holdings", {})
        if key not in held or d >= held[key][0]:
            held[key] = (d, shares)

    for row in _table(zf, "NONDERIV_TRANS"):
        acc = row.get("ACCESSION_NUMBER")
        if acc not in issuer_any:
            continue
        d = _date(row.get("TRANS_DATE"))
        holding(acc, row, d)
        code = (row.get("TRANS_CODE") or "").strip().upper()
        if acc not in issuer or code not in ("P", "S"):
            continue
        if d is None or d < since:
            continue
        try:
            value = float(row.get("TRANS_SHARES") or 0) * float(row.get("TRANS_PRICEPERSHARE") or 0)
        except ValueError:
            continue
        owner, relation = owners.get(acc, ("?", ""))
        if code == "P" and "tenpercentowner" == relation.replace(" ", "").lower():
            continue  # big outside holders topping up are not the officers and directors Lynch meant
        s = entry(issuer[acc])
        if code == "P":
            s["bought"] += value
            s["buyers"].add(owner)
            s["last_buy"] = max(filter(None, [s["last_buy"], d.isoformat()]))
        else:
            s["sold"] += value
            s["sellers"].add(owner)
    for row in _table(zf, "NONDERIV_HOLDING"):
        acc = row.get("ACCESSION_NUMBER")
        if acc in issuer_any:
            holding(acc, row, period.get(acc))


def insider_shares(s: dict | None) -> tuple[float, int] | None:
    """(shares held by officers and directors, number of holders) from their latest filings in
    the last 12 months. A lower bound: insiders who filed nothing in a year are not counted."""
    held = (s or {}).get("holdings")
    if not held:
        return None
    people = {k[0] for k, v in held.items() if v[1] > 0}
    return sum(v[1] for v in held.values()), len(people)


class Insiders:
    def __init__(self, fetcher: Fetcher, cache_dir: Path | None):
        self.f = fetcher
        self.cache = Path(cache_dir) / "insiders" if cache_dir else None

    def _zip(self, url: str) -> bytes | None:
        name = url.rsplit("/", 1)[-1]
        path = self.cache / name if self.cache else None
        if path and path.exists() and path.stat().st_size > 0:
            return path.read_bytes()
        resp = self.f.get(url, retries=2)
        if resp is None or not resp.content.startswith(b"PK"):
            return None
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(resp.content)
        return resp.content

    def summary(self, today: date | None = None) -> dict[int, dict]:
        """{issuer CIK: {bought, sold, buyers, sellers, last_buy}} over the last 12 months.
        Empty when SEC's page or files can't be reached; the check then shows n/a."""
        today = today or date.today()
        since = today - timedelta(days=365)
        html = self.f.get_text(INDEX_URL)
        links = zip_links(html or "")[:QUARTERS]
        if not links:
            log.warning("Insider data: no quarterly files found on SEC's page")
            return {}
        out: dict[int, dict] = {}
        for url in links:
            data = self._zip(url)
            if data is None:
                log.warning("Insider data: could not download %s", url)
                continue
            try:
                parse_zip(data, since, out)
            except (zipfile.BadZipFile, KeyError, csv.Error) as exc:
                log.warning("Insider data: could not read %s: %s", url, exc)
        for s in out.values():
            s["buyers"], s["sellers"] = len(s["buyers"]), len(s["sellers"])
            held = insider_shares(s)
            s.pop("holdings", None)
            if held:
                s["insider_shares"], s["insider_holders"] = held
        log.info("Insider data: %d companies with open-market trades from %d quarterly files", len(out), len(links))
        return out
