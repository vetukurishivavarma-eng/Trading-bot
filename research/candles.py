"""Candlestick, news-rule and market-context study on one-minute OHLCV files. Paper research only; the live experiment never imports this.

  python research/candles.py --synthetic               software check on made-up prices (planted effect / no effect)
  python research/candles.py --inputs DIR              your own history: exploratory only
  python research/candles.py --inputs DIR --forward    days after the freeze in prereg.json only, recorded live
  python research/candles.py --register "why"          lock changed code or rules again; impossible once a forward result exists

DIR holds bars.csv, optionally news.jsonl and context.csv, and manifest.json stating the right to use them: see INPUTS.md.
There is no downloader on purpose. Fills, fees and risk limits are lab.sim.Engine.
"""
import argparse
import csv
import hashlib
import json
import math
import random
import statistics as st
import sys
import time
from bisect import bisect_right
from collections import Counter, defaultdict, namedtuple
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from datetime import datetime
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "research")]
from lab import fixtures  # noqa: E402
import context as cx  # noqa: E402
import inputs  # noqa: E402
from lab.core import IST, OPEN_S, SYNTHETIC, Decision, Params, Quote, bad_ohlcv, ist_day, ist_secs, iso, market_open, rules_decide  # noqa: E402
from lab.replay import classify, load_news  # noqa: E402
from lab.sim import Engine, fees  # noqa: E402

PREREG = ROOT / "research" / "prereg.json"
LOOKS = ROOT / "reports" / "candle_looks.jsonl"
PAPER = ROOT / "data" / "paper"


# ---------- data: refuse bad files, never repair or invent ----------
class DataError(ValueError):
    pass


Bar = namedtuple("Bar", "start open high low close volume seen bid ask", defaults=(None, None))  # seen = when we could first act on it


def load_bars(path, delay=5.0, now=None, live=False):
    """-> ({symbol: [Bar]}, quality). Any impossible value rejects the whole file. Missing minutes stay missing.

    live=True: every bar needs its true receive time, because an assumed delay is not evidence."""
    now, seen, bad, q = now or time.time(), {}, [], Counter()
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = csv.DictReader(f)
        need = {"symbol", "start", "open", "high", "low", "close", "volume"}
        if missing := need - set(rows.fieldnames or ()):
            raise DataError(f"missing columns: {sorted(missing)}")
        for n, r in enumerate(rows, 2):
            q["rows"] += 1
            try:
                t = datetime.fromisoformat(r["start"])
                if t.tzinfo is None:
                    raise ValueError("start has no timezone")
                t = t.timestamp()
                o, h, l, c, v = (float(r[k]) for k in ("open", "high", "low", "close", "volume"))
                if why := bad_ohlcv(o, h, l, c, v):
                    raise ValueError(why)
                bid, ask = (float(r[k]) if r.get(k) else None for k in ("bid", "ask"))
                if (bid is None) != (ask is None) or bid is not None and not 0.98 * c < bid <= ask < 1.02 * c:
                    raise ValueError("impossible bid/ask")
                if t % 60:
                    raise ValueError("start is not on a whole minute")
                if t + 60 > now:
                    raise ValueError("bar has not closed yet")
                got = t + 60 + delay
                if r.get("received"):
                    g = datetime.fromisoformat(r["received"])
                    if g.tzinfo is None or g.timestamp() < t + 60:
                        raise ValueError("received has no timezone or is before the bar closed")
                    got = g.timestamp()
                elif live:
                    raise ValueError("forward data needs the true received time")
                sym = r["symbol"].strip()
                if not sym:
                    raise ValueError("no symbol")
                b = Bar(t, o, h, l, c, int(v), got, bid, ask)
                old = seen.get((sym, t))
                if old and old[:6] != b[:6]:
                    raise ValueError("two different bars for the same minute")
                if old:
                    q["identical duplicates dropped"] += 1
                elif not market_open(t):
                    q["rows outside 09:15-15:30 Mon-Fri dropped"] += 1
                else:
                    seen[sym, t] = b
            except (ValueError, TypeError, AttributeError) as e:
                bad.append(f"line {n}: {e}")
    out = defaultdict(list)
    for (sym, _), b in sorted(seen.items()):
        out[sym].append(b)
    for sym, bs in out.items():
        bad += [f"{sym} {iso(b.start)}: price moved over 20% in one step (bad tick or split)" for a, b in zip(bs, bs[1:])
                if ist_day(a.start) == ist_day(b.start) and not 0.8 < b.close / a.close < 1.25]
    if bad:
        raise DataError(f"{len(bad)} bad rows, file refused: " + "; ".join(bad[:5]))
    if not out:
        raise DataError("no usable bars")
    days = {ist_day(b.start) for bs in out.values() for b in bs}
    want = 375 * len(out) * len(days)
    return dict(out), dict(q) | dict(symbols=len(out), days=len(days), missing_minutes=want - len(seen), coverage=len(seen) / want,
                                 real_bid_ask=sum(b.bid is not None for b in seen.values()) / len(seen))


def aggregate(bars, minutes):
    """Whole candles only: one missing minute means no candle. A candle is known once its last minute has been received."""
    slots = defaultdict(list)
    for b in bars:
        slots[ist_day(b.start), int(ist_secs(b.start) - OPEN_S) // (60 * minutes)].append(b)
    return [Bar(g[0].start, g[0].open, max(b.high for b in g), min(b.low for b in g), g[-1].close, sum(b.volume for b in g),
                max(b.seen for b in g)) for _, g in sorted(slots.items()) if len(g) == minutes]


def quotes(bars, spread_bps=6.0, late=0.0, widen=1.0):
    """One quote per minute close: the supplied bid and ask (times widen), else an assumed spread. Size is guessed at 5% of volume."""
    def one(s, b):
        half = (b.ask - b.bid) / 2 * widen if b.bid is not None else b.close * spread_bps / 2e4
        mid = (b.ask + b.bid) / 2 if b.bid is not None else b.close
        return Quote(s, b.start + 60, b.seen + late, mid - half, mid + half, b.volume // 20, b.volume // 20, b.volume, "historical")
    return {s: sorted((one(s, b) for b in bs), key=lambda q: (q.available, q.ts)) for s, bs in bars.items()}


# ---------- patterns: explicit formulas ----------
@dataclass(frozen=True)
class Config:
    look: int = 6            # candles of context before the pattern
    wick: float = 2.0        # long shadow at least this many bodies
    trend: bool = True       # require the textbook prior trend
    vol: float = 0.0         # last candle's volume at least this many context medians
    size: float = 0.5        # last candle's range at least this many average context ranges
    regime: str = "any"      # "up" = the average stock is above its open


def body(c):
    return abs(c.close - c.open)


def rng(c):
    return c.high - c.low


def upper(c):
    return c.high - max(c.open, c.close)


def lower(c):
    return min(c.open, c.close) - c.low


def doji(c, k):
    return body(c[0]) <= 0.1 * rng(c[0])


def hammer(c, k):
    return body(c[0]) > 0.1 * rng(c[0]) and lower(c[0]) >= k * body(c[0]) and upper(c[0]) <= 0.1 * rng(c[0])


def shooting_star(c, k):
    return body(c[0]) > 0.1 * rng(c[0]) and upper(c[0]) >= k * body(c[0]) and lower(c[0]) <= 0.1 * rng(c[0])


def bullish_engulfing(c, k):
    a, b = c
    return a.close < a.open and b.close > b.open and b.open <= a.close and b.close >= a.open and body(b) > body(a)


def bearish_engulfing(c, k):
    a, b = c
    return a.close > a.open and b.close < b.open and b.open >= a.close and b.close <= a.open and body(b) > body(a)


def morning_star(c, k):  # the daily-chart gap is not required: inside a session candles almost never gap
    a, m, b = c
    return (a.close < a.open and body(a) >= 0.5 * rng(a) and body(m) <= 0.3 * body(a) and min(m.open, m.close) <= a.close
            and b.close > b.open and b.close >= (a.open + a.close) / 2)


def evening_star(c, k):
    a, m, b = c
    return (a.close > a.open and body(a) >= 0.5 * rng(a) and body(m) <= 0.3 * body(a) and max(m.open, m.close) >= a.close
            and b.close < b.open and b.close <= (a.open + a.close) / 2)


# name -> (test, candles used, direction, prior trend the textbook asks for)
PATTERNS = {"hammer": (hammer, 1, 1, -1), "shooting_star": (shooting_star, 1, -1, 1), "doji": (doji, 1, 0, 0),
            "bullish_engulfing": (bullish_engulfing, 2, 1, -1), "bearish_engulfing": (bearish_engulfing, 2, -1, 1),
            "morning_star": (morning_star, 3, 1, -1), "evening_star": (evening_star, 3, -1, 1)}
BULLISH = [k for k, v in PATTERNS.items() if v[2] > 0]


def detect(cs, i, cfg, step, names=tuple(PATTERNS)):
    """Names of the patterns that complete at candle i, using only candles up to i, all from one unbroken stretch."""
    found, last = [], cs[i]
    if rng(last) <= 0 or last.volume <= 0:
        return found
    for name in names:
        test, n, _, want = PATTERNS[name]
        a = i - n + 1 - cfg.look
        if a < 0 or last.start - cs[a].start != (i - a) * step or not test(cs[i - n + 1:i + 1], cfg.wick):
            continue
        ctx = cs[a:i - n + 1]
        avg = st.fmean(map(rng, ctx))
        if avg <= 0 or rng(last) < cfg.size * avg or last.volume < cfg.vol * st.median(c.volume for c in ctx):
            continue
        drift = ctx[-1].close - ctx[0].open
        if cfg.trend and want and (0 if abs(drift) <= avg else math.copysign(1, drift)) != want:
            continue
        found.append(name)
    return found


Signal = namedtuple("Signal", "t symbol id name")


class Market:
    """Everything one study needs, built once from bars."""

    def __init__(self, bars, minutes=5):
        self.bars, self.step = bars, minutes * 60
        self.candles = {s: aggregate(b, minutes) for s, b in bars.items()}
        self.days = sorted({ist_day(b.start) for bs in bars.values() for b in bs})
        self.edge, at = {}, defaultdict(list)          # (stock, day) -> first bar, last bar, traded to the close
        for s, bs in bars.items():
            for b in bs:
                a = self.edge.get((s, ist_day(b.start)), (b,))[0]
                self.edge[s, ist_day(b.start)] = (a, b, ist_secs(b.start) >= 15 * 3600 + 25 * 60)
        for s, cs in self.candles.items():
            for c in cs:
                at[c.start].append((c.seen, c.close / self.edge[s, ist_day(c.start)][0].open - 1))
        self.at, self.pool = at, defaultdict(list)     # pool: every moment at which some strategy could have acted
        for s, cs in self.candles.items():
            for c in cs:
                self.pool[ist_day(c.start)].append((c.seen, s))

    def rising(self, c):
        return st.fmean(x for seen, x in self.at[c.start] if seen <= c.seen) > 0

    def signals(self, cfg, names=BULLISH):
        out = []
        for s, cs in self.candles.items():
            for i, c in enumerate(cs):
                hit = detect(cs, i, cfg, self.step, names)
                if hit and (cfg.regime == "any" or self.rising(c)):
                    out.append(Signal(c.seen, s, f"{s}|{int(c.start)}", "+".join(hit)))
        return sorted(out)


def news_signals(news, market, stale_after=1800):
    out = []
    for n, syms, status in classify(news, stale_after):
        d = rules_decide(n, syms, n.received)
        if status == "ok" and d.direction > 0 and d.symbol in market.bars and ist_day(n.received) in set(market.days):
            out.append(Signal(n.received, d.symbol, n.id, d.event_type))
    return sorted(out)


def combine(news, candle, window=1800):
    """Good news, then the first bullish candle on the same stock that completes within the window. Acts on the candle."""
    out = {}
    for n in news:
        c = next((c for c in candle if c.symbol == n.symbol and n.t < c.t <= n.t + window), None)
        if c:
            out[c.id] = c
    return sorted(out.values())


# ---------- simulation: the lab's own ledger, a fresh INR 2,000 each day, one position at a time ----------
BASE = Params(cash=2000.0, position_pct=1.0, max_positions=1, square_off=15 * 3600.0)


def run(signals, qs, p=BASE):
    """Same engine, costs, exits and limits for every strategy. Only the entry signals differ."""
    seen = {s: [q.available for q in v] for s, v in qs.items()}
    trades, daily, counts, free, eng, day, left = [], defaultdict(float), Counter(), 0.0, None, None, 0

    def close():
        nonlocal left
        if eng:
            net = eng.equity() - p.cash
            open_ = sum(x.proceeds + x.qty * eng.quotes[s].bid - x.cost - x.fees for s, x in eng.positions.items())
            if abs(net - sum(t["net"] for t in eng.trades) - open_) > 0.01 * (len(eng.trades) + 1):
                raise RuntimeError("ledger does not reconcile")
            daily[day] += net
            left += len(eng.positions)
            trades.extend(eng.trades)
            counts.update(eng.counts)
    for t, sym, sid, name in sorted(signals):
        if t < free:
            counts["blocked: already in a position"] += 1
            continue
        if ist_day(t) != day:
            close()
            eng, day = Engine(p, "candles", "historical"), ist_day(t)
        i = bisect_right(seen[sym], t)
        for q in qs[sym][max(0, i - 1):i]:
            eng.on_quote(q)
        if eng.submit(Decision(sid, "candles", t + p.decision_latency, sym, 1, 1.0, name), gate=False) != "entry ordered":
            continue
        for q in qs[sym][i:]:
            eng.on_quote(q)
            free = q.available
            if not eng.pending and not eng.positions:
                break
    close()
    return dict(trades=trades, daily=dict(daily), counts=dict(counts), still_open=left)


# ---------- statistics ----------
def bps(t):
    return t["net"] / (t["entry"] * t["qty"]) * 1e4


def summary(res, days, draws=2000):
    """95% range and one-sided p of the mean trade, resampling whole days because trades in a day are related."""
    xs, by = [bps(t) for t in res["trades"]], defaultdict(list)
    for t, x in zip(res["trades"], xs):
        by[ist_day(t["entry_ts"])].append(x)
    pnl = [res["daily"].get(d, 0.0) for d in days]
    eq = peak = BASE.cash
    dd = 0.0
    for x in pnl:
        eq += x
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    sd = st.pstdev(pnl) if len(pnl) > 1 else 0
    out = dict(trades=len(xs), net=sum(pnl), drawdown=dd, sharpe=st.fmean(pnl) / sd * 252 ** .5 if sd else None, win=None,
               mean_inr=None, mean_bps=None, gross_bps=None, lo=None, hi=None, p=None, still_open=res["still_open"])
    if xs:
        out |= dict(win=sum(x > 0 for x in xs) / len(xs), mean_bps=st.fmean(xs), mean_inr=st.fmean(t["net"] for t in res["trades"]),
                    gross_bps=st.fmean(t["gross"] / (t["entry"] * t["qty"]) * 1e4 for t in res["trades"]))
    if len(by) >= 5:
        r, groups, means = random.Random(1), [(sum(v), len(v)) for v in by.values()], []
        for _ in range(draws):
            g = r.choices(groups, k=len(groups))
            means.append(sum(a for a, _ in g) / sum(b for _, b in g))
        means.sort()
        out |= dict(lo=means[int(draws * .025)], hi=means[int(draws * .975)], p=(1 + sum(m <= 0 for m in means)) / (draws + 1))
    return out


def against_random(signals, market, qs, p=BASE, tries=200):
    """Same number of signals on the same days, at random stocks and times. -> (random median bps, p that random does as well)."""
    res = run(signals, qs, p)
    if not res["trades"]:
        return None, None
    me, means = st.fmean(map(bps, res["trades"])), []
    for k in range(tries):
        r = random.Random(k)
        pick = [Signal(*r.choice(market.pool[ist_day(s.t)]), f"r{k}|{i}", "random") for i, s in enumerate(signals)]
        if t := run(pick, qs, p)["trades"]:
            means.append(st.fmean(map(bps, t)))
    return (st.median(means), (1 + sum(m >= me for m in means)) / (len(means) + 1)) if means else (None, None)


def holm(ps):
    """Correct for testing several ideas at once. Untested ideas (None) count as p = 1."""
    order, out, top = sorted(ps, key=lambda k: 1 if ps[k] is None else ps[k]), {}, 0.0
    for i, k in enumerate(order):
        top = max(top, min(1.0, (len(ps) - i) * (1 if ps[k] is None else ps[k])))
        out[k] = top
    return out


def buy_hold(market, qs, p=BASE):
    """One INR 2,000 account per stock: bought once through the same engine in whole shares, held to the end, delivery charges both ways.

    -> mean over the accounts, i.e. what picking one stock blindly would be expected to give. Stocks above INR 2,000 a share buy nothing."""
    big = 1e12
    q = p.with_(intraday=False, hold_min=big, stop_bps=big, target_bps=big, daily_loss=9.0, max_drawdown=9.0, quote_max_age=big)
    path, bought = defaultdict(float), 0
    for s, v in qs.items():
        eng, fee = Engine(q, "hold"), 0.0
        for k, x in enumerate(v):
            eng.on_quote(x)
            if not k or not eng.fills and not eng.pending and eng.counts["orders_unfillable"] < 5:
                eng.submit(Decision(f"hold{k}", "hold", x.available, s, 1, 1.0, "hold"), gate=False)
            pos = eng.positions.get(s)
            if pos:
                worth = pos.qty * x.bid * (1 - p.slip_bps / 1e4)
                fee = fees("buy", pos.cost, True) + fees("sell", worth, True)
                path[s, ist_day(x.ts)] = worth - pos.cost - fee
        bought += bool(eng.positions)
    held, peak, dd, last = defaultdict(float), 0.0, 0.0, 0.0
    for d in market.days:
        for s in qs:
            if (s, d) in path:
                held[s] = path[s, d]                   # a day without prices keeps the last known value
        last = sum(held.values()) / len(qs)
        peak = max(peak, last)
        dd = max(dd, peak - last)
    return dict(net=last, drawdown=dd, bought=bought, stocks=len(qs))


GRID = [Config(wick=w, trend=t, vol=v, size=z, regime=g)
        for w, t, v, z, g in product((2.0, 3.0), (True, False), (0.0, 1.5), (0.5, 1.0), ("any", "up"))]


def walk_forward(market, qs, p=BASE):
    """Choose a setting on all days so far, score it on the next block, repeat. Positions never cross blocks."""
    d, n = market.days, len(market.days)
    if n < 20:
        return None
    sig, folds, trades, daily, left = [market.signals(c) for c in GRID], [], [], {}, 0
    for a, b in ((.4, .6), (.6, .8), (.8, 1)):
        a, b = int(n * a), int(n * b)

        def part(s, lo, hi):
            keep = set(d[lo:hi])
            return [x for x in s if ist_day(x.t) in keep]

        def score(k):
            t = run(part(sig[k], 0, a), qs, p)["trades"]
            return st.fmean(map(bps, t)) if len(t) >= 20 else -math.inf
        scores = [score(k) for k in range(len(GRID))]
        k = max(range(len(GRID)), key=scores.__getitem__)
        if scores[k] == -math.inf:
            folds.append(dict(chosen=None, train_bps=None, test_bps=None, trades=0))
            continue
        r = run(part(sig[k], a, b), qs, p)
        folds.append(dict(chosen=asdict(GRID[k]), train_bps=scores[k], trades=len(r["trades"]),
                          test_bps=st.fmean(map(bps, r["trades"])) if r["trades"] else None))
        trades += r["trades"]
        daily |= r["daily"]
        left += r["still_open"]
    return folds, summary(dict(trades=trades, daily=daily, still_open=left), d[int(n * .4):])


# ---------- the study ----------
def verdict(kind, s, p_adj, p_rand, stress_bps, n_days, reg):
    if kind == "synthetic":
        return "software check only, says nothing about markets"
    if kind == "exploratory":
        return "exploratory: history can reject an idea, never confirm it"
    if n_days < reg["forward_days"]:
        return f"interim: {n_days} of {reg['forward_days']} days, no verdict"
    if s["trades"] < reg["min_trades"] or s["lo"] is None:
        return f"INCONCLUSIVE: {s['trades']} trades, needs {reg['min_trades']}"
    if s["hi"] < 0:
        return "NEGATIVE: loses money after costs"
    if s["lo"] > 0 and p_adj < reg["alpha"] and p_rand is not None and p_rand < reg["alpha"] and (stress_bps or -1) > 0:
        return "SUPPORTED once: must be repeated on new data before it means anything"
    return "INCONCLUSIVE: no edge shown"


def build_arms(m, news, ctx, reg):
    """-> ({strategy: signals}, {context strategy: its signals on every day}, features per day)."""
    cfg = Config(**reg["config"])
    arms = {"candles": m.signals(cfg)}
    if news is not None:
        arms["news"] = news_signals(news, m)
        arms["news + candle"] = combine(arms["news"], arms["candles"])
    etf, feats, base = reg["market_symbol"], None, {}
    if ctx is not None:
        feats = {d: cx.features(m, ctx, d, etf) for d in m.days}
        after = {d: cx.at(d, cx.DECIDE) for d in m.days}
        # One market trade every day at 10:01: the context rule only chooses which of these days to take.
        base = {"context": [Signal(t, etf, f"ctx|{d}", "context") for d, t in after.items() if etf in m.bars]}
        base |= {f"{k} + context": [x for x in s if x.t >= after[ist_day(x.t)]] for k, s in arms.items()}
        for k, s in base.items():
            arms[k] = [x for x in s if cx.allowed(feats[ist_day(x.t)])]
    return arms, base, feats


def study(bars, news, ctx, kind, reg, tries=200, wf=True):
    m, cfg, etf = Market(bars, reg["candle_minutes"]), Config(**reg["config"]), reg["market_symbol"]
    qs = quotes(bars, reg["spread_bps"])
    arms, base, feats = build_arms(m, news, ctx, reg)
    rand = {k: run(s, qs) for k, s in base.items()}
    out = dict(kind=kind, days=len(m.days), first=iso(m.days[0] * 86400)[:10], last=iso(m.days[-1] * 86400)[:10], arms={}, patterns={},
               sensitivity={}, buy_hold=buy_hold(m, qs), candles=sum(map(len, m.candles.values())))
    for k, s in arms.items():
        r = run(s, qs)
        if k in rand:                                  # what matters here is the choice of days, so shuffle the days
            g = cx.gate_value(rand[k], feats)
            rnd, p_rand = g["skipped"], g["p"]
        else:
            rnd, p_rand = against_random(s, m, qs, tries=tries)
        out["arms"][k] = summary(r, m.days) | dict(signals=len(s), random_bps=rnd, p_random=p_rand, counts=r["counts"])
    out["not_tested"] = [k for k in reg["family"] if k not in arms]
    out["coverage"] = feats and {k: sum(f[k] is not None for f in feats.values()) / len(feats) for k in feats[m.days[0]]}
    out["ablation"] = {k: {a: cx.gate_value(r, feats, *v) for a, v in cx.ABLATIONS.items()} for k, r in rand.items()}
    out["prediction"] = feats and cx.prediction(m, qs, feats, etf)
    adj = holm({k: a["p"] for k, a in out["arms"].items()} | {k: None for k in out["not_tested"]})
    for label, spread, slip, late in (("no spread or slippage", 0, 0, 0), ("as registered", reg["spread_bps"], 2, 0),
                                      ("double spread and slippage", 2 * reg["spread_bps"], 4, 0), ("data 1 min later", reg["spread_bps"], 2, 60),
                                      ("data 5 min later", reg["spread_bps"], 2, 300), ("data 15 min later", reg["spread_bps"], 2, 900)):
        q2, p2 = quotes(bars, spread, late, spread / reg["spread_bps"]), BASE.with_(slip_bps=float(slip), quote_max_age=BASE.quote_max_age + late)
        out["sensitivity"][label] = {k: summary(run([x._replace(t=x.t + (late if k != "news" else 0)) for x in s], q2, p2), m.days, 200)
                                     for k, s in arms.items()}
    for k, a in out["arms"].items():
        stress = out["sensitivity"]["double spread and slippage"][k]["mean_bps"]
        a["stop"] = a["drawdown"] >= BASE.cash * BASE.max_drawdown   # the paper account would have been stopped for good
        a |= dict(p_holm=adj[k], verdict=verdict(kind, a, adj[k], a["p_random"], stress, len(m.days), reg))
    for n in BULLISH:
        out["patterns"][n] = summary(run(m.signals(cfg, [n]), qs), m.days)
    counts = Counter(n for s, cs in m.candles.items() for i in range(len(cs)) for n in detect(cs, i, cfg, m.step))
    out["pattern_counts"] = {k: counts[k] for k in PATTERNS}
    out["walk_forward"] = walk_forward(m, qs) if wf else None
    return out


# ---------- made-up prices ----------
def synthetic(planted, n_days=60, seed=7, reg=None):
    """Random walks. planted: bullish patterns and good headlines really lift the price. Fictional companies."""
    reg = reg or registration()
    cfg, step = Config(**reg["config"]), 300
    days = fixtures.trading_days(n_days)
    ctx, lift = cx.synthetic_context(days, seed)
    news, eff = fixtures.make_news(days, seed)
    out = {}
    for k, s in enumerate([*SYNTHETIC, reg["market_symbol"]]):
        r, px, bars, cs = random.Random(f"{seed}|{s}"), 100.0 * (k + 1), [], []
        for d in days:
            t0, until = d * 86400 - 19800 + OPEN_S, 0
            px *= 1 + r.gauss(0, 40) / 1e4
            for i in range(375):
                t = t0 + 60 * i
                drift = (sum(b for a, z, b in eff.get(s, []) if a <= t < z) + (2.0 if t < until else 0)
                         + (lift[d] if 0 <= t - cx.at(d, cx.DECIDE - 60) < 2700 else 0)) if planted else 0
                path = [px]
                for _ in range(4):
                    path.append(path[-1] * (1 + (r.gauss(0, 2.5) + drift / 4) / 1e4))
                px = path[-1]
                bars.append(Bar(t, path[0], max(path), min(path), px, r.randrange(20000, 200000), t + 65))
                if planted and i % 5 == 4:
                    cs += aggregate(bars[-5:], 5)
                    if set(detect(cs, len(cs) - 1, cfg, step)) & set(BULLISH):
                        until = t + 60 + 45 * 60
        out[s] = bars
    return out, news, ctx


def _no_effect(seed, reg, tries=100):
    bars, _, _ = synthetic(False, 15, seed, reg)
    m = Market(bars, reg["candle_minutes"])
    return against_random(m.signals(Config(**reg["config"])), m, quotes(bars, reg["spread_bps"]), tries=tries)[1]


def _world(planted, reg):
    return study(*synthetic(planted, reg=reg), "synthetic", reg)


def software_check(reg, worlds=40):
    """Both made-up worlds, plus: with no effect, how often do candles look better than random at p < 0.05? Should be near 5%."""
    with ProcessPoolExecutor(4) as ex:                 # four, so a laptop stays usable
        w = {"Planted effect (made-up prices)": ex.submit(_world, True, reg), "No effect (made-up prices)": ex.submit(_world, False, reg)}
        ps = list(ex.map(_no_effect, range(100, 100 + worlds), [reg] * worlds))
        return {k: j.result() for k, j in w.items()}, sum(p is not None and p < 0.05 for p in ps), worlds


# ---------- registration and report ----------
def reg_hash(j):
    return hashlib.sha256(json.dumps({k: v for k, v in j.items() if k != "hash"}, sort_keys=True).encode()).hexdigest()[:16]


def registration(code=False):
    """code=True: results that count also need the exact code that was registered."""
    j = json.loads(PREREG.read_text("utf-8"))
    if j["hash"] != reg_hash(j):
        raise SystemExit("prereg.json was edited after registration; refusing to run")
    if code and j["code"] != inputs.code_hash():
        raise SystemExit("the code changed after registration; refusing to run")
    return j


def register(why):
    if LOOKS.exists() or PAPER.exists():
        raise SystemExit("forward results already exist: the rules and code cannot be registered again")
    j = json.loads(PREREG.read_text("utf-8"))
    now = datetime.now(IST).isoformat(timespec="seconds")
    j |= dict(frozen_at=now, code=inputs.code_hash(), amendments=j.get("amendments", []) + [f"{now}: {why}"])
    j["hash"] = reg_hash(j)
    PREREG.write_text(json.dumps(j, indent=1) + "\n", "utf-8", newline="\n")
    return j


def load_inputs(folder, forward=False):
    """-> bars, news, context, facts for the report. forward: recorded live, with true receive times, or refused."""
    m = inputs.manifest(folder)
    if forward and not m["live"]:
        raise SystemExit("forward evidence must be recorded live; historical or made-up files do not count")
    p = m["paths"]
    bars, quality = load_bars(p["bars"], live=forward)
    news = load_news(p["news"]) if "news" in p else None
    ctx = cx.load_context(p["context"]) if "context" in p else None
    late = sorted(b.seen - b.start - 60 for bs in bars.values() for b in bs)
    gap = sorted(n.received - n.published for n in news or [] if n.published is not None and n.precision == "second")
    q = lambda v, f: round(v[int((len(v) - 1) * f)], 1) if v else None  # noqa: E731
    facts = dict(quality=quality, price_delay_s=dict(median=q(late, .5), p95=q(late, .95), worst=q(late, 1)),
                 news_publication_to_receipt_s=dict(median=q(gap, .5), p95=q(gap, .95), n=len(gap), without_time=len(news or []) - len(gap)),
                 missing_inputs=[k for k in inputs.KINDS if k not in p], sources=[{k: s.get(k) for k in ("kind", "provider", "delivery", "permission", "sha256")} for s in m["sources"]])
    return bars, news, ctx, m, facts


def after_freeze(bars, news, reg):
    """Only whole days after the freeze, and never more than the registered number of days."""
    f = ist_day(datetime.fromisoformat(reg["frozen_at"]).timestamp())
    days = sorted({ist_day(b.start) for bs in bars.values() for b in bs if ist_day(b.start) > f})[:reg["forward_days"]]
    if not days:
        raise SystemExit("every bar is from before the freeze: that is not a forward test")
    keep = set(days)
    bars = {s: k for s, bs in bars.items() if (k := [b for b in bs if ist_day(b.start) in keep])}
    return bars, news and [n for n in news if ist_day(n.received) in keep], len(days)


def report(worlds, notes):
    f = lambda x, s="{:+.1f}": "n/a" if x is None else s.format(x)  # noqa: E731
    L = ["# Candles, news and market context", "", "**Virtual rupees only. Not financial advice.** Written by `research/candles.py`.", "", *notes, ""]
    for name, w in worlds.items():
        L += [f"## {name}", "", f"{w['days']} trading days, {w['first']} to {w['last']}; {w['candles']} complete candles. "
              f"No trading: 0.", "",
              f"Buy and hold, one INR 2,000 account per stock, same costs: average {w['buy_hold']['net']:+.2f} INR, worst drop {w['buy_hold']['drawdown']:.2f}, "
              f"{w['buy_hold']['bought']} of {w['buy_hold']['stocks']} affordable.", "",
              "| Strategy | Signals | Trades | Net INR | Worst drop INR | Won | Per trade INR | Per trade bps (95% range) | Before charges bps | "
              "Sharpe | Random bps* | p vs random | p vs zero (Holm) | Verdict |", "|" + "---|" * 14]
        for k, a in w["arms"].items():
            L.append(f"| {k} | {a['signals']} | {a['trades']} | {a['net']:+.2f} | {a['drawdown']:.2f} | {f(a['win'], '{:.0%}')} | "
                     f"{f(a['mean_inr'], '{:+.2f}')} | {f(a['mean_bps'])} ({f(a['lo'])} to {f(a['hi'])}) | {f(a['gross_bps'])} | {f(a['sharpe'])} | "
                     f"{f(a['random_bps'])} | {f(a['p_random'], '{:.3f}')} | {f(a['p_holm'], '{:.3f}')} | {a['verdict']} |")
        L += ["", "*Without context: same number of entries, same days, random stock and time. With context: the days the rule skipped, and p is "
              "against the same number of days picked at random."]
        if any(a["stop"] for a in w["arms"].values()):
            L += ["", "The 10% drawdown stop would have ended the paper account for: " + ", ".join(k for k, a in w["arms"].items() if a["stop"])
                  + ". The table ignores that stop, so that the average trade is not biased by when trading ended."]
        if w["not_tested"]:
            L += ["", "Not tested, inputs not supplied: " + ", ".join(w["not_tested"]) + "."]
        L += ["", "Mean trade in bps when costs or data delay change:", "", "| Case | " + " | ".join(w["arms"]) + " |", "|" + "---|" * (1 + len(w["arms"]))]
        L += [f"| {c} | " + " | ".join(f"{f(v['mean_bps'])} ({v['trades']} trades)" for v in r.values()) + " |" for c, r in w["sensitivity"].items()]
        L += ["", "Single patterns (secondary, not corrected for multiple tests):", "", "| Pattern | Seen | Trades | Per trade bps (95% range) |", "|---|---|---|---|"]
        for k, n in w["pattern_counts"].items():
            p = w["patterns"].get(k)
            L.append(f"| {k} | {n} | " + (f"{p['trades']} | {f(p['mean_bps'])} ({f(p['lo'])} to {f(p['hi'])}) |" if p else "not traded | long-only account |"))
        for k, rows in w["ablation"].items():
            L += ["", f"Context features on `{k}` (exploratory; trades from 10:01 on):", "", "| Rule | Days known | Days taken | Trades | Taken bps | Skipped bps "
                  "| Difference (95% range) | p vs random days |", "|" + "---|" * 8]
            L += [f"| {n} | {g['coverage']:.0%} | {g['favourable']} | {g['trades']} | {f(g['kept'])} | {f(g['skipped'])} | {f(g['diff'])} ({f(g['lo'])} to "
                  f"{f(g['hi'])}) | {f(g['p'], '{:.3f}')} |" for n, g in rows.items()]
        if w["prediction"]:
            L += ["", "Does the reading at 10:01 predict the market ETF? Rank correlation; 0 means no.", "",
                  "| Feature | Target | Days | Coverage | Correlation (95% range) | Same direction |", "|---|---|---|---|---|---|"]
            L += [f"| {k} | {t} | {v['days']} | {v['coverage']:.0%} | {f(v['rho'], '{:+.2f}')} ({f(v['lo'], '{:+.2f}')} to {f(v['hi'], '{:+.2f}')}) | "
                  f"{f(v['same_sign'], '{:.0%}')} |" for (t, k), v in w["prediction"].items()]
        if w["walk_forward"]:
            folds, s = w["walk_forward"]
            L += ["", f"Walk-forward over {len(GRID)} settings: next-block mean {f(s['mean_bps'])} bps ({f(s['lo'])} to {f(s['hi'])}), {s['trades']} trades. "
                  + "; ".join(f"block {i}: chosen on {f(x['train_bps'])}, then got {f(x['test_bps'])}" for i, x in enumerate(folds, 1)) + "."]
        L.append("")
    return "\n".join(L)


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--synthetic", action="store_true")
    a.add_argument("--inputs")
    a.add_argument("--forward", action="store_true")
    a.add_argument("--register", metavar="WHY")
    o = a.parse_args()
    if o.register:
        j = register(o.register)
        return print("registered", j["hash"], "code", j["code"])
    if o.synthetic == bool(o.inputs) or o.synthetic and o.forward:
        a.error("give either --synthetic or --inputs")
    reg, code, commit = registration(code=o.forward), inputs.code_hash(), inputs.commit()
    if o.forward and not commit.isalnum() or o.forward and commit == "unknown":
        raise SystemExit("forward results need committed code")
    notes = [f"Registration `{reg['hash']}`, code `{code}`{'' if code == reg['code'] else ' (NOT the registered code)'}, commit `{commit}`."]
    if o.synthetic:
        worlds, hit, n = software_check(reg)
        notes.append(f"False alarms: in {n} worlds with no effect, candles looked better than random (p < 0.05) in {hit}; about {n * .05:.0f} expected.")
        out = ROOT / "reports" / "candles_synthetic.md"
    else:
        bars, news, ctx, m, facts = load_inputs(o.inputs, o.forward)
        kind = "forward" if o.forward else "synthetic" if m["synthetic"] else "exploratory"
        if o.forward:
            bars, news, n = after_freeze(bars, news, reg)
            old = [json.loads(x) for x in LOOKS.read_text("utf-8").splitlines()] if LOOKS.exists() else []
            if any(x["final"] for x in old):
                raise SystemExit("the final forward look was already taken; a second one would not be independent")
        notes += [f"{k}: `{json.dumps(v)}`" for k, v in facts.items()]
        worlds = {kind: study(bars, news, ctx, kind, reg)}
        if o.forward:
            with open(LOOKS, "a", encoding="utf-8") as f:
                f.write(json.dumps(dict(at=datetime.now(IST).isoformat(timespec="seconds"), registration=reg["hash"], code=code, commit=commit, days=n,
                                        final=n >= reg["forward_days"])) + "\n")
        out = ROOT / "reports" / f"candles_{kind}_inputs.md"
    text = report(worlds, ["\n".join(f"- {x}" for x in notes)])
    out.write_text(text, "utf-8", newline="\n")
    print(text)


if __name__ == "__main__":
    main()
