"""Chronological replay: tune on train, choose on validation, freeze, then score out-of-sample once.

  python -m lab.replay                      synthetic controls  -> reports/results.json
  python -m lab.replay --ai                 also run Groq on the test split (needs GROQ_API_KEY)
  python -m lab.replay --news n.jsonl --bars b.csv --interval 60    your own authorized history
  ... --forward                             use frozen params only; anything from before the freeze is ignored
"""
import argparse
import csv
import hashlib
import heapq
import itertools
import json
import random
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from . import ai, fixtures
from .core import IST, Decision, Intake, News, Params, Quote, bad_ohlcv, find_symbols, iso, ist_day, rules_decide, without_publisher
from .sim import Engine

ROOT = Path(__file__).resolve().parent.parent
GRID = [dict(hold_min=h, stop_bps=s, target_bps=t, max_runup_bps=m)
        for h, (s, t), m in itertools.product((20, 40, 60), ((60, 120), (100, 200)), (8, 40))]


def coin_flip(news, symbols, ts):
    """Benchmark that ignores the text: does reading the news matter at all?"""
    up = len(symbols) == 1 and random.Random("coin" + news.id).random() < 0.4
    return Decision(news.id, "coin", ts, symbols[0] if up else None, int(up), 1.0 if up else 0.0, "random",
                    "", "coin flip, text ignored")


STRATEGIES = {  # name -> (decide, use market gate)
    "rules_news_only": (rules_decide, False),
    "rules_plus_market": (rules_decide, True),
    "random_entry": (coin_flip, False),
}


def classify(news, stale_after):
    """One shared intake pass so that every strategy sees identical events."""
    intake, out = Intake(stale_after), []
    for n in news:
        syms = find_symbols(n.headline)
        out.append((n, syms, intake.check(n, syms)))
    return out


def run(events, quotes, engines, ai_decisions=None):
    """engines: list of (Engine, decide, gate). Ordering is by AVAILABILITY time, never by publication."""
    logs = [[] for _ in engines]
    merged = heapq.merge(((e[0].received, 0, i, e) for i, e in enumerate(events)),
                         ((q.available, 1, i, q) for i, q in enumerate(quotes)))
    for _, kind, _, item in merged:
        if kind:
            for e, _, _ in engines:
                e.on_quote(item)
            continue
        n, syms, status = item
        for (eng, decide, gate), log in zip(engines, logs):
            if status != "ok":
                eng.counts[status] += 1
                log.append(row(n, None, status))
                continue
            d = (ai_decisions.get(n.id) or Decision(n.id, "ai", n.received, reason="no AI answer")) \
                if decide == "ai" else decide(n, syms, n.received + eng.p.decision_latency)
            log.append(row(n, d, eng.submit(d, n.published, gate)))
    return logs


def row(n, d, outcome):
    r = dict(id=n.id, source=n.source, feed=n.feed, headline=n.headline, link=n.link, published=iso(n.published),
             precision=n.precision, received=iso(n.received), outcome=outcome)
    if d:
        r |= dict(engine=d.engine, symbol=d.symbol, direction=d.direction, confidence=d.confidence,
                  event_type=d.event_type, evidence=d.evidence, reason=d.reason, decided=iso(d.ts))
    return r


def metrics(eng, log):
    s = eng.snapshot()
    nets = [t["net"] for t in eng.trades]
    seen = [r for r in log if r.get("engine") and r.get("reason") != "no known company"]
    acted = sum(r["outcome"] in ("entry ordered", "exit ordered", "entry cancelled") for r in seen)
    ci = None
    if len(nets) >= 5:  # bootstrap of the mean: is the average trade distinguishable from zero?
        r = random.Random(1)
        means = sorted(sum(r.choices(nets, k=len(nets))) / len(nets) for _ in range(1000))
        ci = [round(means[25], 2), round(means[974], 2)]
    return dict(
        net_return=s["equity"] / s["start_cash"] - 1, max_drawdown=s["max_drawdown"], trades=len(nets),
        precision=sum(x > 0 for x in nets) / len(nets) if nets else None,
        coverage=acted / len(seen) if seen else None,
        mean_trade=round(sum(nets) / len(nets), 2) if nets else None, mean_trade_ci95=ci,
        fees=s["fees"], turnover=round(eng.turnover, 2), model_cost_inr=0)


def split_days(days):
    a, b = int(len(days) * 0.6), int(len(days) * 0.8)
    return dict(train=days[:a], validation=days[a:b], test=days[b:])


def tune(events, quotes, splits, base):
    """Grid on train -> best 3 -> best on validation. The test split is not touched here."""
    def score(configs, part):
        ev = [e for e in events if ist_day(e[0].received) in part]
        engs = [(Engine(base.with_(**c)), rules_decide, True) for c in configs]
        run(ev, (q for q in quotes if ist_day(q.ts) in part), engs)
        return [e.equity() / e.p.cash - 1 for e, _, _ in engs]
    tr = score(GRID, set(splits["train"]))
    top = sorted(range(len(GRID)), key=lambda i: -tr[i])[:3]
    va = score([GRID[i] for i in top], set(splits["validation"]))
    j = max(range(len(top)), key=lambda i: va[i])
    return base.with_(**GRID[top[j]]), dict(train=tr[top[j]], validation=va[j], configs_tried=len(GRID))


def buy_hold(quotes, symbols, base):
    """Equal weight, bought at the first fill after the open, marked at the final bid."""
    big = 10 ** 9
    p = base.with_(position_pct=0.99 / len(symbols), max_positions=big, daily_loss=9, max_drawdown=9, intraday=False,
                   hold_min=big, stop_bps=big, target_bps=big, participation=1, fill_prob=1, slip_bps=2)
    eng, todo = Engine(p, "buy_and_hold"), set(symbols)
    for q in quotes:
        eng.on_quote(q)
        if q.symbol in todo:
            todo.discard(q.symbol)
            eng.submit(Decision("hold", "benchmark", q.available, q.symbol, 1, 1.0, "benchmark"), gate=False)
    return eng


def evaluate(name, news, quotes, symbols, feed, use_ai=False, frozen=None, base=None):
    base = base or Params()
    events = classify(news, base.stale_after)
    days = sorted({ist_day(q.ts) for q in quotes})
    if frozen:
        splits, params, tuning = dict(train=[], validation=[], test=days), frozen, None
    else:
        if len(days) < 10:
            raise SystemExit(f"{len(days)} trading days is too few to split; need at least 10")
        splits = split_days(days)
        params, tuning = tune(events, quotes, splits, base)
    test = set(splits["test"])
    ev = [e for e in events if ist_day(e[0].received) in test]
    engines = [(Engine(params, k, feed), f, g) for k, (f, g) in STRATEGIES.items()]
    ai_info = dict(status="NOT RUN: no --ai flag or GROQ_API_KEY. No AI numbers are shown because none exist.")
    ai_dec = {}
    if use_ai:
        ai_dec, ai_info = ai.batch(ev, find_symbols)
        engines.append((Engine(params, "ai_" + ai.MODEL, feed), "ai", True))
    tq = [q for q in quotes if ist_day(q.ts) in test]
    logs = run(ev, tq, engines, ai_dec)
    runs, board = {}, []
    for (e, _, _), log in zip(engines, logs):
        runs[e.name] = e.snapshot() | dict(decisions=log)
        board.append(dict(name=e.name, kind="strategy") | metrics(e, log))
    bh = buy_hold(tq, symbols, base)
    runs["buy_and_hold"] = bh.snapshot() | dict(decisions=[])
    board.append(dict(name="buy_and_hold", kind="benchmark") | metrics(bh, []))
    board.append(dict(name="no_trade", kind="benchmark", net_return=0.0, max_drawdown=0.0, trades=0, precision=None,
                      coverage=0.0, mean_trade=None, mean_trade_ci95=None, fees=0, turnover=0, model_cost_inr=0))
    board.sort(key=lambda b: (-b["net_return"], b["max_drawdown"]))
    span = {k: [iso(v[0] * 86400 - 19800)[:10], iso(v[-1] * 86400 - 19800)[:10], len(v)] for k, v in splits.items() if v}
    return dict(name=name, feed=feed, splits=span, params=asdict(params), params_hash=params.hash(), tuning=tuning,
                ai=ai_info, leaderboard=board, runs=runs)


def synthetic(use_ai=False, n_days=60, seed=7):
    days = fixtures.trading_days(n_days)
    news, eff = fixtures.make_news(days, seed)
    with ProcessPoolExecutor(2) as ex:
        jobs = {k: ex.submit(_world, k, k == "planted", days, news, eff, seed, use_ai) for k in ("planted", "null")}
        return {k: j.result() for k, j in jobs.items()}


def _world(key, planted, days, news, eff, seed, use_ai):
    return evaluate(key, news, list(fixtures.make_quotes(days, eff, planted, seed)),
                    list(fixtures.SYNTHETIC), "synthetic", use_ai and planted)


# ---------- user-supplied data ----------
def _ts(s):
    d = datetime.fromisoformat(s)
    if d.tzinfo is None:
        raise ValueError(f"timestamp without timezone: {s}")
    return d.timestamp()


def load_news(path):
    out = []
    for line in Path(path).read_text("utf-8").splitlines():
        if line.strip():
            j = json.loads(line)
            if j.get("outcome") == "backlog":  # live log: item was already on the feed when the monitor started
                continue
            if not j.get("received"):
                raise ValueError("every news row needs 'received': publication time alone hides feed delay")
            out.append(News(str(j["id"]), j["source"], without_publisher(j["headline"][:500], j.get("publisher")),
                            _ts(j["published"]) if j.get("published") else None, _ts(j["received"]),
                            j.get("feed", "historical"), j.get("precision", "second"), j.get("link", "")))
    return sorted(out, key=lambda n: (n.received, n.id))


def load_bars(path, interval, delay=1.0, spread_bps=6.0):
    """CSV: symbol,start,open,high,low,close,volume[,bid,ask]. A bar is only known at start+interval+delay."""
    out = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            t, close, vol = _ts(r["start"]) + interval, float(r["close"]), int(float(r["volume"]))
            if why := bad_ohlcv(*(float(r[k]) for k in ("open", "high", "low", "close", "volume"))):
                raise ValueError(f"{why}: {r}")
            bid = float(r.get("bid") or close * (1 - spread_bps / 2e4))
            ask = float(r.get("ask") or close * (1 + spread_bps / 2e4))
            # ponytail: size at touch guessed as 5% of bar volume; use real depth if you have it
            out.append(Quote(r["symbol"], t, t + delay, bid, ask, vol // 20, vol // 20, vol, "historical"))
    return sorted(out, key=lambda q: (q.available, q.symbol))


def write_report(res, path):
    f = lambda x, s="{:.2%}": "n/a" if x is None else s.format(x)  # noqa: E731
    L = ["# Replay report", "", f"Generated {res['generated']}, data fingerprint `{res['fingerprint']}`.", "",
         "**Paper trading simulation. Not financial advice.**", ""]
    for w in res["worlds"].values():
        L += [f"## {w['name']} ({w['feed']} data)", "", f"Splits: {w['splits']}", "",
              f"Frozen params `{w['params_hash']}`; tuning: {w['tuning']}", "", f"AI: {w['ai']['status']}", "",
              "| Strategy | OOS net return | Max drawdown | Trades | Precision | Coverage | Mean trade INR (95% CI) | Fees INR |",
              "|---|---|---|---|---|---|---|---|"]
        L += [f"| {b['name']} | {f(b['net_return'])} | {f(b['max_drawdown'])} | {b['trades']} | {f(b['precision'])} | "
              f"{f(b['coverage'])} | {b['mean_trade']} {b['mean_trade_ci95'] or ''} | {b['fees']:.0f} |" for b in w["leaderboard"]]
        L.append("")
    path.write_text("\n".join(L), "utf-8")


def build(use_ai=False, news=None, bars=None, interval=60, forward=False):
    t0 = time.time()
    frozen_path = ROOT / "config" / "frozen.json"
    if news and bars:
        n, q = load_news(news), load_bars(bars, interval)
        frozen = None
        if forward:
            fz = json.loads(frozen_path.read_text())
            frozen = Params(**fz["params"])
            if frozen.hash() != fz["hash"]:
                raise SystemExit("frozen.json was edited after freezing; refusing to run")
            t0f = _ts(fz["frozen_at"])
            total = len(n), len(q)
            n, q = [x for x in n if x.received > t0f], [x for x in q if x.ts > t0f]
            if not q:
                raise SystemExit("all price data predates the parameter freeze; that is not a forward test")
            print(f"forward: ignored {total[0] - len(n)} news rows and {total[1] - len(q)} bars from before the freeze")
        key = "forward" if forward else "historical"
        worlds = {key: evaluate(key, n, q, sorted({x.symbol for x in q}), "historical", use_ai, frozen)}
        src = Path(news).read_bytes() + Path(bars).read_bytes()
        if not forward:
            p = worlds[key]["params"]
            frozen_path.write_text(json.dumps(dict(
                frozen_at=datetime.now(IST).isoformat(), hash=Params(**p).hash(), params=p), indent=1))
    else:
        worlds, src = synthetic(use_ai), (Path(__file__).parent / "fixtures.py").read_bytes()
    res = dict(generated=datetime.now(IST).isoformat(timespec="seconds"), worlds=worlds,
               fingerprint=hashlib.sha256(src).hexdigest()[:16], seconds=round(time.time() - t0, 1))
    # Every out-of-sample look is logged, so repeated peeking stays visible.
    with open(ROOT / "reports" / "oos_runs.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(dict(at=res["generated"], data=res["fingerprint"], worlds={
            k: dict(params=w["params_hash"], net={b["name"]: round(b["net_return"], 6) for b in w["leaderboard"]})
            for k, w in worlds.items()})) + "\n")
    tmp = ROOT / "reports" / "results.tmp"
    tmp.write_text(json.dumps(res, separators=(",", ":")), "utf-8")
    tmp.replace(ROOT / "reports" / "results.json")
    write_report(res, ROOT / "reports" / "replay_report.md")
    return res


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--ai", action="store_true")
    a.add_argument("--news")
    a.add_argument("--bars")
    a.add_argument("--interval", type=int, default=60)
    a.add_argument("--forward", action="store_true")
    o = a.parse_args()
    if bool(o.news) != bool(o.bars) or o.forward and not o.news:
        a.error("--news and --bars go together, and --forward needs both")
    r = build(o.ai, o.news, o.bars, o.interval, o.forward)
    for w in r["worlds"].values():
        print(f"\n{w['name']}  splits={w['splits']}  tuning={w['tuning']}\n  AI: {w['ai']['status']}")
        for b in w["leaderboard"]:
            print(f"  {b['name']:<22} net {b['net_return']:+.2%}  dd {b['max_drawdown']:.2%}  trades {b['trades']}"
                  f"  precision {b['precision'] if b['precision'] is None else round(b['precision'], 2)}  ci {b['mean_trade_ci95']}")
    print(f"\n{r['seconds']}s -> reports/results.json")
