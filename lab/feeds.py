"""Polite polling of official public RSS. Honours <ttl>, ETag, Retry-After; no scraping, no bypass."""
import asyncio
import hashlib
import random
import re
import time
from datetime import datetime
from email.utils import parsedate_to_datetime

import httpx
from defusedxml import ElementTree

from .core import IST, News

FEEDS = {"SEBI": "https://www.sebi.gov.in/sebirss.xml", "RBI": "https://www.rbi.org.in/pressreleases_rss.xml"}
MAX_BYTES = 2_000_000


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
