"""Polite polling of official public RSS. Honours <ttl>, ETag, Retry-After; no scraping, no bypass."""
import asyncio
import ctypes
import hashlib
import json
import random
import re
import sys
import time
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote_plus

import httpx
from defusedxml import ElementTree

from .core import IST, REAL, News, Quote, market_open, without_publisher

FEEDS = {"SEBI": "https://www.sebi.gov.in/sebirss.xml", "RBI": "https://www.rbi.org.in/pressreleases_rss.xml"}
MAX_BYTES = 2_000_000
_NAMES = [a[0] for a in REAL.values()]
# Headlines that name the companies we follow; five small searches, because one search returns at most 100 items.
COMPANY_FEEDS = {f"Google News {i // 5 + 1}": "https://news.google.com/rss/search?hl=en-IN&gl=IN&ceid=IN:en&q=" + quote_plus(
    "(" + " OR ".join(f'"{n}"' for n in _NAMES[i:i + 5]) + ") when:1d") for i in range(0, len(_NAMES), 5)}


PERMISSIONS = Path(__file__).resolve().parent.parent / "config" / "permissions.json"


def permitted(source):
    """Yahoo and Google News forbid automated use, so they stay off until written permission is recorded. See AUDIT.md, C1."""
    try:
        return bool(json.loads(PERMISSIONS.read_text("utf-8"))[source]["written_permission"])
    except (OSError, ValueError, KeyError, TypeError):
        return False


def parse_date(s):
    """-> (epoch | None, precision). SEBI sends '24 Dec, 2026 +0530' (date only); RBI omits the zone (IST)."""
    s = " ".join((s or "").split())
    if m := re.fullmatch(r"(\d{1,2} \w{3}),? (\d{4})(?: \+0530)?", s):
        try:
            return datetime.strptime(f"{m[1]} {m[2]}", "%d %b %Y").replace(tzinfo=IST).timestamp(), "day"
        except ValueError:
            return None, "second"
    try:
        d = parsedate_to_datetime(s)
        return (d if d.tzinfo else d.replace(tzinfo=IST)).timestamp(), "second"
    except (ValueError, TypeError):
        return None, "second"


def parse_rss(raw, source, received):
    root = ElementTree.fromstring(raw)
    ttl = root.findtext("channel/ttl") or ""
    items = []
    for it in root.findall("channel/item")[:100]:
        title = " ".join((it.findtext("title") or "").split())[:500]
        link = (it.findtext("link") or "").strip()
        if not title:
            continue
        ts, prec = parse_date(it.findtext("pubDate"))
        publisher = (it.findtext("source") or "").strip()  # only aggregators send this
        title = without_publisher(title, publisher)
        if publisher and ts is not None and ts % 86400 == 8 * 3600:  # 08:00:00 GMT is Google's filler for "time unknown"
            ts = None
        nid = hashlib.sha256(f"{source}|{link}|{title}".encode()).hexdigest()[:20]
        items.append(News(nid, source, title, ts, received, "live", prec, link if link.startswith("https://") else ""))
    return items, int(ttl) * 60 if ttl.strip().isdigit() else 0


class Feed:
    def __init__(self, name, url, interval=300):
        self.name, self.url, self.interval = name, url, interval
        self.failures = self.polls = self.items = 0
        self.last_ok = self.error = self.next_at = None
        self.headers, self.known, self.first = {}, set(), True

    async def poll(self, client, offer):
        """One attempt. Returns seconds until the next one."""
        self.polls += 1
        retry_after = 0
        try:
            async with client.stream("GET", self.url, headers=self.headers, timeout=20, follow_redirects=True) as r:
                if r.status_code in (429, 503):
                    ra = r.headers.get("retry-after", "")
                    retry_after = min(int(ra), 86400) if ra.isdigit() else 0
                if r.status_code != 304:
                    r.raise_for_status()
                    raw = b""
                    async for chunk in r.aiter_bytes():
                        raw += chunk
                        if len(raw) > MAX_BYTES:
                            raise ValueError("feed too large")
                    news, ttl = parse_rss(raw, self.name, time.time())
                    self.interval = max(self.interval, ttl)
                    fresh = [n for n in news if n.id not in self.known]
                    for n in reversed(fresh):
                        offer(n, self.first)
                    self.items += len(fresh)
                    self.known = {n.id for n in news}
                    self.first = False
                    self.headers = {k: v for k, v in (("If-None-Match", r.headers.get("etag")),
                                                      ("If-Modified-Since", r.headers.get("last-modified"))) if v}
            self.failures, self.error, self.last_ok = 0, None, time.time()
            return self.interval
        except Exception as e:  # network, HTTP or malformed XML: record it, back off
            self.failures += 1
            self.error = f"{type(e).__name__}: {str(e)[:120]}"
            return max(retry_after, min(3600, 30 * 2 ** min(self.failures, 7)) * random.uniform(0.8, 1.2))

    async def loop(self, client, offer):
        while True:
            wait = await self.poll(client, offer)
            self.next_at = time.time() + wait
            await asyncio.sleep(wait)

    def state(self):
        return dict(name=self.name, polls=self.polls, items=self.items, failures=self.failures, error=self.error,
                    last_ok=self.last_ok, next_at=self.next_at, interval_s=self.interval)


class YahooPrices:
    """Last completed 1-minute close from Yahoo's unofficial feed: opt-in, local use only. Spread and size are assumed."""
    URL = "https://query1.finance.yahoo.com/v8/finance/spark"

    def __init__(self, symbols=tuple(REAL)):
        self.symbols, self.last = list(symbols), {}
        self.polls = self.failures = self.quotes = 0
        self.last_ok = self.error = self.delay_s = None

    def parse(self, body, now):
        out = []
        for key, v in body.items():
            bars = list(zip(v.get("timestamp") or [], v.get("close") or []))
            # The newest bar may still be forming even when the clock says otherwise, because feeds run late: wait for its successor.
            done = [(t + 60, c) for t, c in bars[:-1] if c and t + 60 <= now]
            sym = key.removesuffix(".NS")
            if done and sym in self.symbols and done[-1][0] > self.last.get(sym, 0):
                ts, c = done[-1]
                self.last[sym] = ts
                out.append(Quote(sym, ts, now, c * (1 - 3e-4), c * (1 + 3e-4), 1000, 1000, 0, "live"))
        return out

    async def poll(self, client, offer):
        self.polls += 1
        try:
            for i in range(0, len(self.symbols), 20):
                r = await client.get(self.URL, timeout=15, params=dict(
                    symbols=",".join(s + ".NS" for s in self.symbols[i:i + 20]), interval="1m", range="1d"))
                r.raise_for_status()
                now = time.time()
                for q in self.parse(r.json(), now):
                    self.quotes += offer(q)
                    self.delay_s = round(now - q.ts)
            self.failures, self.error, self.last_ok = 0, None, time.time()
        except Exception as e:  # network, HTTP or an unexpected shape: record it, back off
            self.failures += 1
            self.error = f"{type(e).__name__}: {str(e)[:120]}"
        return self.failures

    async def loop(self, client, offer):
        while True:
            now = time.time()
            if market_open(now) or market_open(now - 1200):  # keep going after the close in case prices are delayed
                if sys.platform == "win32":
                    ctypes.windll.kernel32.SetThreadExecutionState(1)  # restart the idle timer so the laptop stays awake
                fails = await self.poll(client, offer)
                if fails:
                    await asyncio.sleep(min(900, 30 * 2 ** fails))
                    continue
            await asyncio.sleep(65 - time.time() % 60)  # five seconds past the next minute

    def state(self):
        return dict(polls=self.polls, quotes=self.quotes, failures=self.failures, error=self.error, last_ok=self.last_ok,
                    delay_s=self.delay_s)
