"""Latency/memory benchmark of the live rules path: python -m lab.bench  -> reports/benchmark.md"""
import asyncio
import platform
import time
from datetime import datetime
from pathlib import Path

import psutil

from . import fixtures
from .core import IST, Params
from .pipeline import PROC, Pipeline


async def one(n_news, burst, gap):
    days = fixtures.trading_days(20)
    news, eff = fixtures.make_news(days, 5, per_day=n_news // 20)
    items = sorted([(n.received, 0, n) for n in news] + [(q.available, 1, q) for q in fixtures.make_quotes(days, eff, True, 5)],
                   key=lambda x: x[:2])
    pipe = Pipeline(Params(), "bench", "synthetic", simulated_time=True)
    worker = asyncio.create_task(pipe.run())
    cpu0, t0 = PROC.cpu_times(), time.perf_counter()
    for i, (_, _, it) in enumerate(items):
        pipe.offer(it)
        if i % burst == 0:
            await asyncio.sleep(gap)
    await pipe.q.join()
    wall, cpu1 = time.perf_counter() - t0, PROC.cpu_times()
    worker.cancel()
    s = pipe.state()
    return dict(events=len(items), per_s=round(len(items) / wall), wall=wall, lat=s["latency_ms"], depth=s["max_queue_depth"],
                counts=s["counts"], cpu=(cpu1.user + cpu1.system - cpu0.user - cpu0.system) / wall * 100)


async def main():
    out = [("steady", await one(2000, 20, 0.001)), ("overload (bursts bigger than the queue)", await one(2000, 700, 0.001))]
    rss = PROC.memory_info()
    L = ["# Live-path benchmark", "", f"Measured {datetime.now(IST):%Y-%m-%d %H:%M} IST on {platform.platform()}, Python "
         f"{platform.python_version()}, {psutil.cpu_count()} logical CPUs. Synthetic input.", "",
         "Internal time only: queued -> parsed -> decided -> simulated order. Source, network and AI time are excluded.",
         "**These are laptop numbers. A free 0.1-CPU host will be slower; rerun this there before quoting it.**", ""]
    for name, r in out:
        c = r["counts"]
        L += [f"## {name}", "", f"{r['events']} events at {r['per_s']}/s, {r['cpu']:.0f}% of one core, max queue depth {r['depth']}, "
              f"dropped news {c.get('dropped_news', 0)}, dropped quotes {c.get('dropped_quotes', 0)}, stale {c.get('stale', 0)}, "
              f"duplicates {c.get('duplicate', 0)}, errors {c.get('errors', 0)}", "",
              "| Stage | p50 ms | p95 ms | p99 ms | n |", "|---|---|---|---|---|"]
        L += [f"| {k} | {v['p50']} | {v['p95']} | {v['p99']} | {v['n']} |" for k, v in r["lat"].items()] + [""]
    t = out[0][1]["lat"]["total"]
    ok = t["p50"] < 100 and t["p99"] < 250
    L += [f"Peak process memory, including the benchmark's own fixtures: {getattr(rss, 'peak_wset', rss.rss) / 1048576:.0f} MB.",
          f"Target p50 < 100 ms and p99 < 250 ms (steady): **{'met' if ok else 'MISSED'}** on this machine."]
    text = "\n".join(L)
    (Path(__file__).resolve().parent.parent / "reports" / "benchmark.md").write_text(text, "utf-8")
    print(text)


if __name__ == "__main__":
    asyncio.run(main())
