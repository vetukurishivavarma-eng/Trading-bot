"""Market-wide conditions known at one fixed moment, 10:01 IST. Features to test, not signals. Used by candles.py.

context.csv: series,asof,received,value[,contract]   asof = the moment the value describes, received = when you had it, both with
timezone. A row is used only if received is at or before 10:01. No downloader: no free feed was found whose terms allow it (AUDIT.md).

  NIFTY       closing level, asof 15:30 or later
  GIFTNIFTY   futures price, contract = expiry; one near the previous 15:30 Nifty close and one from 08:30-09:15 today
  DJI SPX IXIC  closing levels, asof their own close            INDIAVIX   closing level      NIKKEI HANGSENG  any level today

Breadth and the opening range come from the price bars themselves. Every missing, late or stale input means "unknown", never zero.
"""
import csv
import math
import random
import statistics as st
import time
from bisect import bisect_right
from collections import defaultdict, namedtuple
from datetime import datetime

from lab.core import ist_day, ist_secs

DECIDE = 10 * 3600 + 60              # one decision time for every feature, so that they can be compared
SERIES = {"NIFTY", "GIFTNIFTY", "DJI", "SPX", "IXIC", "INDIAVIX", "NIKKEI", "HANGSENG"}
US, ASIA = ("DJI", "SPX", "IXIC"), ("NIKKEI", "HANGSENG")
VOTERS = ("gift", "us", "breadth", "opening_range")          # vix is a risk veto; asia and gap are only reported
DEADBAND = dict(gift=0.002, us=0.003, breadth=0.2, opening_range=0.0)   # smaller readings are a neutral vote
VIX_VETO = 0.9                       # share of its own last 60 closes, not a fixed level such as 15
Row = namedtuple("Row", "asof received value contract")


def load_context(path, now=None):
    now, out, bad, seen = now or time.time(), defaultdict(list), [], {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        for n, r in enumerate(csv.DictReader(f), 2):
            try:
                a, g = (datetime.fromisoformat(r[k]) for k in ("asof", "received"))
                if a.tzinfo is None or g.tzinfo is None:
                    raise ValueError("time without timezone")
                a, g, v = a.timestamp(), g.timestamp(), float(r["value"])
                if r["series"] not in SERIES:
                    raise ValueError(f"unknown series {r['series']!r}")
                if not math.isfinite(v) or v <= 0 or not a <= g <= now:
                    raise ValueError("impossible value or times")
                c = (r.get("contract") or "").strip()
                if r["series"] == "GIFTNIFTY" and not c:
                    raise ValueError("GIFTNIFTY needs its contract expiry")
                if seen.setdefault((r["series"], a, c), v) != v:
                    raise ValueError("two values for the same moment")
                out[r["series"]].append(Row(a, g, v, c))
            except (ValueError, TypeError, KeyError) as e:
                bad.append(f"line {n}: {e}")
    if bad:
        raise ValueError(f"{len(bad)} bad context rows, file refused: " + "; ".join(bad[:5]))
    return {k: sorted(v) for k, v in out.items()}


def at(day, secs):
    return day * 86400 - 19800 + secs


def _us_day(ts):
    return ist_day(ts - 9.5 * 3600)   # New York date is close enough at UTC-4/-5: a 16:00 close is far from midnight


def _closes(rows, day_of, lo, hi):
    """Last value of each session described between lo and hi."""
    out = {}
    for r in rows:
        if lo <= r.asof <= hi:
            out[day_of(r.asof)] = r
    return [out[d] for d in sorted(out)]


def features(market, ctx, day, etf):
    """{name: value or None} as known at 10:01 on `day`. Previous day = previous day with prices, at most 5 days back."""
    now, f = at(day, DECIDE), dict.fromkeys(("gift", "us", "vix", "breadth", "opening_range", "asia", "gap"))
    i = market.days.index(day)
    prev = market.days[i - 1] if i and day - market.days[i - 1] <= 5 else None
    known = {k: [r for r in v if r.received <= now] for k, v in ctx.items()}
    if prev is not None:
        close = at(prev, 15.5 * 3600)
        nifty = [r for r in known.get("NIFTY", []) if close <= r.asof < at(prev + 1, 0)]
        gift = known.get("GIFTNIFTY", [])
        ref = [r for r in gift if abs(r.asof - close) <= 300]
        pre = [r for r in gift if at(day, 8.5 * 3600) <= r.asof <= at(day, 9.25 * 3600)]
        later = [r for r in known.get("NIFTY", []) if at(prev + 1, 0) <= r.asof < at(day, 0)]  # a session the price file lacks
        if nifty and ref and pre and not later and ref[-1].contract == pre[-1].contract:
            # Implied Nifty = GIFT now minus yesterday's basis (GIFT - Nifty at 15:30); same contract, so the basis cancels.
            basis = ref[-1].value - nifty[-1].value
            f["gift"] = (pre[-1].value - basis) / nifty[-1].value - 1

        us = []
        for s in US:
            c = _closes(known.get(s, []), _us_day, 0, now)
            if len(c) >= 2 and c[-1].asof > close and c[-1].asof - c[-2].asof <= 5 * 86400:  # otherwise a US holiday or stale
                us.append((_us_day(c[-1].asof), c[-1].value / c[-2].value - 1))
        if len(us) == len(US) and len({d for d, _ in us}) == 1:
            f["us"] = st.fmean(x for _, x in us)

        asia = []
        for s in ASIA:
            c = _closes(known.get(s, []), ist_day, 0, now)
            if len(c) >= 2 and ist_day(c[-1].asof) == day and c[-1].asof - c[-2].asof <= 5 * 86400:
                asia.append(c[-1].value / c[-2].value - 1)
        f["asia"] = st.fmean(asia) if len(asia) == len(ASIA) else None

        v = _closes([r for r in known.get("INDIAVIX", []) if ist_secs(r.asof) >= 15.5 * 3600], ist_day, 0, now)
        if len(v) >= 41 and ist_day(v[-1].asof) == prev:
            past = [r.value for r in v[-61:-1]]
            f["vix"] = sum(x < v[-1].value for x in past) / len(past)

        f["breadth"] = breadth(market, i, etf)
        a, b = market.edge.get((etf, day)), market.edge.get((etf, prev))
        if a and b and b[2] and a[0].start == at(day, 9.25 * 3600) and a[0].seen <= now:
            f["gap"] = a[0].open / b[1].close - 1

    # Opening range 09:15-09:45, then the last five-minute candle finished by 10:00 must close outside it.
    cs = [c for c in market.candles.get(etf, []) if ist_day(c.start) == day and c.seen <= now]
    box = [c for c in cs if c.start < at(day, 9.75 * 3600)]
    last = [c for c in cs if c.start == at(day, 9 * 3600 + 55 * 60)]
    if len(box) * market.step == 1800 and last:
        hi, lo, c = max(x.high for x in box), min(x.low for x in box), last[0].close
        f["opening_range"] = c / hi - 1 if c > hi else c / lo - 1 if c < lo else 0.0
    return f


def breadth(market, i, etf):
    """(advances - declines) / all stocks, from the previous day's close against the one before. Needs 90% of the same universe."""
    if i < 2 or market.days[i - 1] - market.days[i - 2] > 5:
        return None
    a, b, names = market.days[i - 2], market.days[i - 1], [s for s in market.bars if s != etf]
    both = [(market.edge[s, a][1].close, market.edge[s, b][1].close) for s in names
            if (s, a) in market.edge and (s, b) in market.edge and market.edge[s, a][2] and market.edge[s, b][2]]
    if not names or len(both) < 0.9 * len(names):
        return None
    return sum((y > x) - (y < x) for x, y in both) / len(both)


def allowed(f, voters=VOTERS, veto=True):
    """True = favourable, False = not, None = an input is unknown, so abstain. Average vote of the voters must be at least 0.5."""
    if any(f[k] is None for k in voters) or veto and f["vix"] is None:
        return None
    if veto and f["vix"] >= VIX_VETO:
        return False
    if not voters:
        return True
    return sum((f[k] > DEADBAND[k]) - (f[k] < -DEADBAND[k]) for k in voters) / len(voters) >= 0.5


ABLATIONS = {"all features": (VOTERS, True)} | {f"without {k}": (tuple(v for v in VOTERS if v != k), True) for k in VOTERS} \
    | {"without vix veto": (VOTERS, False), "only vix veto": ((), True)} | {f"only {k}": ((k,), False) for k in VOTERS}


def gate_value(res, feats, voters=VOTERS, veto=True, tries=2000):
    """Does trading only on favourable days beat trading the same number of days picked at random?

    Fewer trades always lose less when trades lose money, so only the average trade is compared, never the total.
    Days are independent (fresh ledger, flat every night), so keeping a day keeps exactly its trades."""
    ok = {d: allowed(f, voters, veto) for d, f in feats.items()}
    by = defaultdict(lambda: [0.0, 0])
    for t in res["trades"]:
        g = by[ist_day(t["entry_ts"])]
        g[0] += t["net"] / (t["entry"] * t["qty"]) * 1e4
        g[1] += 1
    days = [d for d in by if ok.get(d) is not None]
    kept = [d for d in days if ok[d]]
    out = dict(coverage=sum(v is not None for v in ok.values()) / len(ok), favourable=sum(v is True for v in ok.values()),
               trades=sum(by[d][1] for d in kept), kept=None, skipped=None, diff=None, lo=None, hi=None, p=None)

    def mean(ds):
        n = sum(by[d][1] for d in ds)
        return sum(by[d][0] for d in ds) / n if n else None
    rest = [d for d in days if not ok[d]]
    out |= dict(kept=mean(kept), skipped=mean(rest))
    if len(kept) < 5 or len(rest) < 5:
        return out
    r = random.Random(1)
    rand = [mean(r.sample(days, len(kept))) for _ in range(tries)]
    boot = sorted(mean(r.choices(kept, k=len(kept))) - mean(r.choices(rest, k=len(rest))) for _ in range(tries))
    return out | dict(diff=out["kept"] - out["skipped"], lo=boot[int(tries * .025)], hi=boot[int(tries * .975)],
                      p=(1 + sum(x >= out["kept"] for x in rand)) / (tries + 1))


def target(market, qs, day, etf, until):
    """Mid return of the ETF from the first price made after 10:01 to `until`. None unless both prices exist within two minutes."""
    q = qs.get(etf, [])
    ts = [x.ts for x in q]

    def mid(t):
        k = bisect_right(ts, t)
        return (q[k].bid + q[k].ask) / 2 if k < len(q) and q[k].ts - t <= 120 else None
    a, b = mid(at(day, DECIDE)), mid(until)
    return b / a - 1 if a and b else None


def prediction(market, qs, feats, etf):
    """Registered target: ETF return over the 45 minutes after 10:01. Second target: to 15:00. Rank correlation, day bootstrap."""
    out = {}
    for name, end in (("next 45 min", DECIDE + 2700), ("to 15:00", 15 * 3600)):
        y = {d: target(market, qs, d, etf, at(d, end)) for d in feats}
        for k in ("gift", "us", "breadth", "opening_range", "vix", "asia", "gap"):
            xy = [(f[k], y[d]) for d, f in feats.items() if f[k] is not None and y[d] is not None]
            sign = [(a > 0) == (b > 0) for a, b in xy if a and b]
            row = dict(days=len(xy), coverage=len(xy) / len(feats), rho=None, lo=None, hi=None,
                       same_sign=sum(sign) / len(sign) if sign and k != "vix" else None)
            if len(xy) >= 20:
                r = random.Random(1)
                b = sorted(x for x in (_spearman(r.choices(xy, k=len(xy))) for _ in range(500)) if x is not None)
                if b:
                    row |= dict(rho=_spearman(xy), lo=b[int(len(b) * .025)], hi=b[int(len(b) * .975)])
            out[name, k] = row
    return out


def _spearman(xy):
    try:
        return st.correlation(*zip(*xy), method="ranked")
    except st.StatisticsError:       # one side is constant
        return None


# ---------- made-up context ----------
def synthetic_context(days, seed):
    """-> (rows as load_context returns them, {day: lift in bps a minute}). Only gift and us carry any planted effect."""
    r, out, lift = random.Random(f"ctx{seed}"), defaultdict(list), {}
    lv = dict(DJI=40000.0, SPX=5000.0, IXIC=16000.0, INDIAVIX=14.0, NIKKEI=39000.0, HANGSENG=18000.0)
    nifty, basis = 24000.0, 60.0

    def add(s, t, v, c="", late=60):
        out[s].append(Row(t, t + late, v, c))
    for d in range(days[0] - 90, days[0] - 3):                    # VIX needs a past
        if (d + 3) % 7 < 5:
            lv["INDIAVIX"] *= 1 + r.gauss(0, .04)
            add("INDIAVIX", at(d, 15.5 * 3600), lv["INDIAVIX"])
    for d in [days[0] - 3, *days]:
        us, gift = r.gauss(0, .008), r.gauss(0, .006)
        if d in days:
            add("GIFTNIFTY", at(d, 9 * 3600), (nifty + basis) + gift * nifty, "X")
            lift[d] = 2.0 if us > DEADBAND["us"] and gift > DEADBAND["gift"] else 0.0
        for s in US:                                          # the session that ended in the early morning, IST
            lv[s] *= 1 + us
            add(s, at(d, 2.5 * 3600), lv[s])
        for s in ASIA:
            lv[s] *= 1 + r.gauss(0, .01)
            add(s, at(d, 9 * 3600), lv[s])
        nifty *= 1 + r.gauss(0, .008)
        add("NIFTY", at(d, 15.5 * 3600), nifty)
        add("GIFTNIFTY", at(d, 15.5 * 3600), nifty + basis, "X")
        lv["INDIAVIX"] *= 1 + r.gauss(0, .04)
        add("INDIAVIX", at(d, 15.5 * 3600), lv["INDIAVIX"])
    return {k: sorted(v) for k, v in out.items()}, lift

