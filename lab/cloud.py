"""One weekday of paper trading on GitHub Actions, in two parts because a job may last six hours at most.

  python -m lab.cloud run 12:15       trade until 12:15 IST, saving the ledger to state/ledger.pkl every minute
  python -m lab.cloud run 15:50       continue from that ledger
  python -m lab.cloud publish DIR     write DIR/days/<date>.json and rebuild DIR/README.md and DIR/days.json

SMOKE=1 runs each part for one minute on any day and publishes to DIR/smoke.json only.
The pickle is only ever read back within the same workflow run. It never contains the API key.
"""
import asyncio
import json
import os
import pickle
import sys
import time
from datetime import date, datetime
from pathlib import Path

import httpx

from . import server
from .core import IST, News, ist_day, iso

LAST_DAY = date(2027, 2, 8)
STATE = server.ROOT / "state" / "ledger.pkl"
SMOKE = os.getenv("SMOKE") == "1"


def at(hhmm):
    h, m = map(int, hhmm.split(":"))
    return datetime.now(IST).replace(hour=h, minute=m, second=0, microsecond=0).timestamp()


def save(lab):
    m = lab.monitor
    STATE.parent.mkdir(exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_bytes(pickle.dumps(dict(
        day=ist_day(time.time()), rules=m.rules, ai=m.ai_engine, intake=m.intake, log=m.log, signals=m.signals, counts=m.counts,
        source_lat=m.source_lat, ai_used=(lab.ai.day, lab.ai.today), known={f.name: f.known for f in lab.feeds if not f.first},
        last=lab.prices.last, health=dict(price_delay_s=lab.prices.delay_s, price_error=lab.prices.error, ai=lab.ai.stats,
                                          feed_errors={f.name: f.error for f in lab.feeds if f.error}))))
    tmp.replace(STATE)


def load():
    return pickle.loads(STATE.read_bytes()) if STATE.exists() else None


def restore(lab, s):
    m = lab.monitor
    m.rules, m.intake, m.log, m.counts, m.source_lat = s["rules"], s["intake"], s["log"], s["counts"], s["source_lat"]
    m.signals = s["signals"]
    lab.ai.stats.update(s["health"]["ai"])  # the published figures cover the whole day, not only the afternoon
    if m.ai_engine and s["ai"]:
        m.ai_engine = s["ai"]
    lab.ai.day, lab.ai.today = s["ai_used"]
    lab.prices.last = s["last"]
    for f in lab.feeds:
        if f.name in s["known"]:  # headlines that arrived between the parts count as new, not as backlog
            f.known, f.first = s["known"][f.name], False


def traded_today(engine):
    return any(ist_day(q.ts) == ist_day(time.time()) for q in engine.quotes.values())


async def run(until):
    if not SMOKE and (datetime.now(IST).date() > LAST_DAY or datetime.now(IST).weekday() > 4):
        return print("Outside the test period: nothing to do")
    if not server.LIVE:
        raise SystemExit("::error::Refusing to run: config/permissions.json records no written permission for Yahoo Finance and Google News")
    lab = server.Lab()
    s = load()
    if s and s["day"] == ist_day(time.time()):
        restore(lab, s)
        print("continuing with", {e.name: round(e.equity(), 2) for e in (lab.monitor.rules, lab.monitor.ai_engine) if e})
    print("AI on" if lab.ai.enabled else "::warning::GROQ_API_KEY is not set: only the fixed rules trade")
    if SMOKE and lab.ai.enabled:  # one real call: is the key valid?
        before = lab.ai.stats["ok"]
        d = await lab.ai.decide(News("smoke", "test", "Infosys wins $500 million order from European bank", None, time.time()), ["INFY"])
        ok = lab.ai.stats["ok"] > before
        print(f"::{'notice' if ok else 'error'} title=Groq key::{'works' if ok else 'failed'}: {d.reason}")
    end = time.time() + 60 if SMOKE else at(until)
    if not SMOKE:
        await asyncio.sleep(max(0, min(at("08:55"), end) - time.time()))
    async with httpx.AsyncClient(headers={"User-Agent": "paper-research-rss/1.0"}) as client:
        tasks = [asyncio.create_task(c) for c in (lab.monitor.run(), lab.prices.loop(client, lab.monitor.offer),
                                                  *(f.loop(client, lab.monitor.offer) for f in lab.feeds))]
        while time.time() < end:
            await asyncio.sleep(min(60, max(1, end - time.time())))
            save(lab)
            if dead := [t for t in tasks if t.done()]:
                raise RuntimeError(f"a worker stopped: {dead[0]}")
            if not SMOKE and time.time() > at("10:00") and not traded_today(lab.monitor.rules):
                print("::notice::No prices for today by 10:00: treating it as a market holiday")
                break
        for t in [*tasks, *lab.monitor.ai_tasks]:
            t.cancel()
        await asyncio.gather(*tasks, *lab.monitor.ai_tasks, return_exceptions=True)
    save(lab)
    print("stopped", dict(lab.monitor.counts))


def result(s):
    """The public record of a day: trades and the headlines acted on, not the full feed or the price data."""
    def one(e):
        r = e.snapshot()
        return dict(start=r["start_cash"], end=r["equity"], net=round(r["equity"] - r["start_cash"], 2), fees=r["fees"],
                    max_drawdown=round(r["max_drawdown"], 5), trades=r["trades"], still_open=r["positions"], outcomes=r["counts"])
    keep = ("id", "source", "link", "precision", "engine", "headline", "published", "received", "decided", "symbol", "direction",
            "confidence", "event_type", "evidence", "reason", "outcome")
    lat = sorted(s["source_lat"])
    return dict(day=date.fromordinal(s["day"] + date(1970, 1, 1).toordinal()).isoformat(), rules=one(s["rules"]),
                ai=one(s["ai"]) if s["ai"] else None, news=dict(s["counts"]), health=s["health"],
                news_delay_min=dict(median=round(lat[len(lat) // 2] / 60000, 1), n=len(lat)) if lat else None,
                provenance=dict(commit=os.getenv("GITHUB_SHA"), params=s["rules"].p.hash()),
                prices_seen=[iso(s["rules"].curve[0][0]), iso(max(q.ts for q in s["rules"].quotes.values()))] if s["rules"].quotes else None,
                signals=[{k: r.get(k) for k in keep} for r in s["signals"]])


def table(days, missed=None):
    cell = lambda x: f"{x['net']:+.2f} ({len(x['trades'])} trades{', 1 still open' if x['still_open'] else ''})" if x else "off"  # noqa: E731
    total = lambda k: sum(d[k]["net"] for d in days if d[k])  # noqa: E731
    return "\n".join([
        "# Paper-trading results", "", "**Virtual rupees only. Not financial advice.** Each day starts with a fresh INR 2,000.", "",
        "| Day | Groq AI, INR | Fixed rules, INR | Median news delay |", "|---|---|---|---|",
        *(f"| {d['day']} | {cell(d['ai'])} | {cell(d['rules'])} | "
          f"{str(d['news_delay_min']['median']) + ' min' if d['news_delay_min'] else 'n/a'} |" for d in days),
        f"| **Total, {len(days)} days** | **{total('ai'):+.2f}** | **{total('rules'):+.2f}** | |", "",
        *(["Weekdays without prices, not counted above (a holiday or a failure):", "", *(f"- {d}: {why}" for d, why in sorted(missed.items())), ""]
          if missed else [])])


def publish(out):
    s = load()
    today = datetime.fromtimestamp(time.time(), IST).date()
    empty = not s or not SMOKE and not traded_today(s["rules"])
    if empty and (SMOKE or today > LAST_DAY or today.weekday() > 4):
        return print("::notice::No trading day recorded")
    out.mkdir(exist_ok=True)
    path = out / "missed.json"  # {date: why}, so that a failed day cannot pass unnoticed
    missed = json.loads(path.read_text("utf-8")) if path.exists() else {}
    if empty:
        missed[today.isoformat()] = (s["health"]["price_error"] or "no price error, so probably a holiday") if s else "the run left no ledger"
    else:
        r = result(s)
        missed.pop(r["day"], None)
    if not SMOKE:
        path.write_text(json.dumps(missed, indent=1), "utf-8")
    if SMOKE:
        (out / "smoke.json").write_text(json.dumps(r, indent=1), "utf-8")
        text = table([r])
    else:
        (out / "days").mkdir(exist_ok=True)
        if not empty:
            (out / "days" / f"{r['day']}.json").write_text(json.dumps(r, indent=1), "utf-8")
        days = [json.loads(p.read_text("utf-8")) for p in sorted((out / "days").glob("*.json"))]
        (out / "days.json").write_text(json.dumps(days, separators=(",", ":")), "utf-8")  # read by the dashboard
        text = table(days, missed)
        (out / "README.md").write_text(text, "utf-8")
    if p := os.getenv("GITHUB_STEP_SUMMARY"):
        Path(p).write_text(text, "utf-8")
    if empty:
        return print(f"::warning::No trading day recorded for {today}: {missed[today.isoformat()]}")
    ai = f"AI {r['ai']['net']:+.2f}" if r["ai"] else "AI off"
    print(f"::notice title={'Smoke test' if SMOKE else r['day']}::{ai}; rules {r['rules']['net']:+.2f}; news {r['news']}")


if __name__ == "__main__":
    if sys.argv[1] == "run":
        asyncio.run(run(sys.argv[2]))
    else:
        publish(Path(sys.argv[2]))
