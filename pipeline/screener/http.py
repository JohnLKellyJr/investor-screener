"""Small HTTP helper: polite rate limiting, retries and an optional disk cache."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

import requests

log = logging.getLogger(__name__)


class Fetcher:
    """GET with a per-host minimum interval between requests, retries and caching."""

    # After this many failures in a row, a host is treated as down for the rest of the run,
    # so one blocked source can't stall the whole job in retries.
    BREAKER_LIMIT = 30

    def __init__(self, user_agent: str, cache_dir: str | os.PathLike | None = None,
                 min_interval: dict[str, float] | None = None, timeout: float = 30,
                 retries: dict[str, int] | None = None, timeouts: dict[str, float] | None = None):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate"})
        self.cache_dir = Path(cache_dir) if cache_dir else None
        self.min_interval = min_interval or {}
        self.timeout = timeout
        self.retries = retries or {}
        self.timeouts = timeouts or {}
        self._last: dict[str, float] = {}
        self._lock = threading.Lock()
        self.failures_in_row: dict[str, int] = {}
        self.stats: dict[str, dict[str, int]] = {}

    def _record(self, host: str, outcome: str) -> None:
        with self._lock:
            st = self.stats.setdefault(host, {})
            st[outcome] = st.get(outcome, 0) + 1
            if outcome in ("ok", "not_found"):
                self.failures_in_row[host] = 0
            elif outcome == "failed":
                self.failures_in_row[host] = self.failures_in_row.get(host, 0) + 1

    def host_down(self, host: str) -> bool:
        return self.failures_in_row.get(host, 0) >= self.BREAKER_LIMIT

    # -- cache -------------------------------------------------------------
    def _cache_path(self, url: str) -> Path | None:
        if not self.cache_dir:
            return None
        digest = hashlib.sha1(url.encode()).hexdigest()
        return self.cache_dir / "http" / digest[:2] / f"{digest}.json"

    def _cache_get(self, url: str, ttl: float | None):
        path = self._cache_path(url)
        if not path or ttl is None or not path.exists():
            return None
        if time.time() - path.stat().st_mtime > ttl:
            return None
        try:
            return json.loads(path.read_text())
        except (OSError, ValueError):
            return None

    def _cache_put(self, url: str, payload) -> None:
        path = self._cache_path(url)
        if not path:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload))
        tmp.replace(path)

    # -- fetching ----------------------------------------------------------
    def _wait_turn(self, host: str) -> None:
        interval = self.min_interval.get(host, 0.0)
        if interval <= 0:
            return
        with self._lock:
            now = time.monotonic()
            wait = self._last.get(host, 0.0) + interval - now
            if wait > 0:
                time.sleep(wait)
            self._last[host] = time.monotonic()

    def get(self, url: str, *, params: dict | None = None, headers: dict | None = None,
            retries: int | None = None) -> requests.Response | None:
        host = urlparse(url).netloc
        if self.host_down(host):
            self._record(host, "skipped_host_down")
            return None
        retries = self.retries.get(host, 3) if retries is None else retries
        delay = 2.0
        for attempt in range(retries + 1):
            self._wait_turn(host)
            try:
                resp = self.session.get(url, params=params, headers=headers,
                                        timeout=self.timeouts.get(host, self.timeout))
            except requests.RequestException as exc:
                log.debug("GET %s failed: %s", url, exc)
                self._record(host, f"error_{type(exc).__name__}")
                resp = None
            if resp is not None and resp.status_code == 200:
                self._record(host, "ok")
                return resp
            if resp is not None and resp.status_code == 404:
                self._record(host, "not_found")
                return None
            if resp is not None:
                self._record(host, f"http_{resp.status_code}")
            if attempt < retries:
                wait = delay
                if resp is not None and resp.status_code == 429:
                    try:
                        wait = max(wait, min(float(resp.headers.get("Retry-After", 0)), 60.0))
                    except ValueError:
                        pass
                time.sleep(wait)
                delay *= 2
        self._record(host, "failed")
        log.debug("GET %s gave up (%s)", url, resp.status_code if resp is not None else "no response")
        return None

    def get_json(self, url: str, *, ttl: float | None = None, params: dict | None = None,
                 headers: dict | None = None):
        cache_key = url if not params else url + "?" + "&".join(f"{k}={v}" for k, v in sorted(params.items()))
        cached = self._cache_get(cache_key, ttl)
        if cached is not None:
            return cached
        resp = self.get(url, params=params, headers=headers)
        if resp is None:
            return None
        try:
            payload = resp.json()
        except ValueError:
            return None
        if ttl is not None:
            self._cache_put(cache_key, payload)
        return payload

    def get_text(self, url: str, *, params: dict | None = None) -> str | None:
        resp = self.get(url, params=params)
        return resp.text if resp is not None else None
