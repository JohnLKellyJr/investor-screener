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


def parse_zip(data: bytes, since: date, out: dict) -> None:
    """Add one quarter's open-market purchases and sales (on or after `since`) to `out`,
    keyed by issuer CIK."""
    zf = zipfile.ZipFile(io.BytesIO(data))
    issuer = {}
    for row in _table(zf, "SUBMISSION"):
        if (row.get("DOCUMENT_TYPE") or "").startswith("4"):
            try:
                issuer[row["ACCESSION_NUMBER"]] = int(row["ISSUERCIK"])
            except (KeyError, ValueError, TypeError):
                continue
    owners = {}
    for row in _table(zf, "REPORTINGOWNER"):
        acc = row.get("ACCESSION_NUMBER")
        if acc in issuer and acc not in owners:
            owners[acc] = (row.get("RPTOWNERCIK") or row.get("RPTOWNERNAME") or "?", row.get("RPTOWNER_RELATIONSHIP") or "")
    for row in _table(zf, "NONDERIV_TRANS"):
        acc = row.get("ACCESSION_NUMBER")
        code = (row.get("TRANS_CODE") or "").strip().upper()
        if acc not in issuer or code not in ("P", "S"):
            continue
        d = _date(row.get("TRANS_DATE"))
        if d is None or d < since:
            continue
        try:
            value = float(row.get("TRANS_SHARES") or 0) * float(row.get("TRANS_PRICEPERSHARE") or 0)
        except ValueError:
            continue
        owner, relation = owners.get(acc, ("?", ""))
        if code == "P" and "tenpercentowner" == relation.replace(" ", "").lower():
            continue  # big outside holders topping up are not the officers and directors Lynch meant
        s = out.setdefault(issuer[acc], {"bought": 0.0, "sold": 0.0, "buyers": set(), "sellers": set(), "last_buy": None})
        if code == "P":
            s["bought"] += value
            s["buyers"].add(owner)
            s["last_buy"] = max(filter(None, [s["last_buy"], d.isoformat()]))
        else:
            s["sold"] += value
            s["sellers"].add(owner)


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
        log.info("Insider data: %d companies with open-market trades from %d quarterly files", len(out), len(links))
        return out
