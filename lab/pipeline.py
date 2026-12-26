"""Wall-clock pipeline: bounded queue -> intake -> rules -> simulated order. No I/O on this path."""
import asyncio
import time
from collections import Counter, deque
from dataclasses import replace

import psutil

from .core import Intake, News, find_symbols, market_open, rules_decide
from .replay import row
from .sim import Engine

PROC = psutil.Process()
PROC.cpu_percent()  # first call primes the counter


def pct(xs):
    s = sorted(xs)
    return {k: round(s[min(len(s) - 1, int(len(s) * p))], 3) for k, p in
            (("p50", .5), ("p95", .95), ("p99", .99))} | {"n": len(s)} if s else {"n": 0}


class Pipeline:
    def __init__(self, params, name, feed, ai=None, simulated_time=False, maxsize=500):
        self.rules = Engine(params, "rules", feed)
        self.ai_engine = Engine(params, "ai", feed) if ai and ai.enabled else None
        self.name, self.feed, self.ai, self.simulated = name, feed, ai, simulated_time
        self.intake = Intake(params.stale_after)
        self.q = asyncio.Queue(maxsize)
        self.counts, self.log = Counter(), deque(maxlen=500)
        self.signals = []  # every row with a direction: the log above forgets old rows on a busy day
        self.unflushed = deque(maxlen=5000)  # drained by a background task, never on the decision path
        self.lat = {k: deque(maxlen=5000) for k in ("queue", "parse", "decide", "order", "total")}
        self.source_lat = deque(maxlen=5000)
        self.max_depth = 0
        self.ai_task, self.ai_tasks, self.ai_lock = None, set(), asyncio.Lock()

    def offer(self, item, backlog=False):
        try:
            self.q.put_nowait((time.perf_counter(), item, backlog))
            self.max_depth = max(self.max_depth, self.q.qsize())
            return True
        except asyncio.QueueFull:
            self.counts["dropped_news" if isinstance(item, News) else "dropped_quotes"] += 1
            return False

    async def run(self):
        while True:
            t, item, backlog = await self.q.get()
            try:
                if isinstance(item, News):
                    self.on_news(t, item, backlog)
                else:
                    self.rules.on_quote(item)
                    if self.ai_engine:
                        self.ai_engine.on_quote(item)
            except Exception as e:  # one poisoned item must not stop the loop
                self.counts["errors"] += 1
                self.counts[f"error:{type(e).__name__}"] += 1
            finally:
                self.q.task_done()

    def on_news(self, t_in, n, backlog=False):
        t0 = time.perf_counter()
        syms = find_symbols(n.headline)
        status = self.intake.check(n, syms)
        if status == "ok" and backlog:  # first poll after start: we do not know when these appeared
            status = "backlog"
        t1 = time.perf_counter()
        self.counts["news"] += 1
        self.counts[status] += 1
        if n.published is not None and n.precision == "second" and status == "ok":
            self.source_lat.append(max(0.0, (n.received - n.published) * 1000))
        if status != "ok":
            self._record(row(n, None, status))
            return
        d = rules_decide(n, syms, 0.0)
        t2 = time.perf_counter()
        now = n.received + (t2 - t_in) if self.simulated else time.time()
        d = replace(d, ts=now)
        outcome = self.rules.submit(d, n.published)
        t3 = time.perf_counter()
        for k, v in (("queue", t0 - t_in), ("parse", t1 - t0), ("decide", t2 - t1), ("order", t3 - t2), ("total", t3 - t_in)):
            self.lat[k].append(v * 1000)
        self._record(row(n, d, outcome))
        # Live, spend the daily quota only while a trade is possible.
        if self.ai_engine and syms and (self.simulated or market_open(now)):
            if len(self.ai_tasks) >= 10:  # about a minute of waiting at the free rate
                self.counts["ai_busy_skipped"] += 1
            else:
                self.ai_task = asyncio.create_task(self._ai(n, syms))
                self.ai_tasks.add(self.ai_task)
                self.ai_task.add_done_callback(self._ai_done)

    def _ai_done(self, task):
        self.ai_tasks.discard(task)
        if not task.cancelled() and task.exception():
            self.counts["errors"] += 1
            self.counts[f"error:ai:{type(task.exception()).__name__}"] += 1

    async def _ai(self, n, syms):
        async with self.ai_lock:  # one poll can bring several headlines: answer them in turn
            if not self.simulated:
                await asyncio.sleep(self.ai.wait_s())
            d = await self.ai.decide(n, syms, n.received if self.simulated else None)
            self._record(row(n, d, self.ai_engine.submit(d, n.published)))

    def _record(self, r):
        self.log.append(r)
        if r.get("direction"):
            self.signals.append(r)
        self.unflushed.append(r | {"pipeline": self.name})

    def kill(self, ts):
        for e in (self.rules, self.ai_engine):
            if e:
                e.kill(ts)

    def state(self):
        by_ai = [r.get("engine", "").startswith("ai") for r in self.log]
        out = dict(name=self.name, feed=self.feed, latency_ms={k: pct(v) for k, v in self.lat.items()},
                   source_latency_ms=pct(self.source_lat), queue_depth=self.q.qsize(), max_queue_depth=self.max_depth,
                   counts=dict(self.counts), run=self.rules.snapshot() | dict(decisions=[r for r, a in zip(self.log, by_ai) if not a]))
        if self.ai_engine:
            out["ai_run"] = self.ai_engine.snapshot() | dict(decisions=[r for r, a in zip(self.log, by_ai) if a])
        return out


def health():
    return dict(rss_mb=round(PROC.memory_info().rss / 1048576, 1), cpu_percent=PROC.cpu_percent())
