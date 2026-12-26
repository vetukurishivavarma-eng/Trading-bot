"""Do stocks keep drifting after a big move on heavy volume? Paper research only; not used by the live bot.

  python research/drift.py --fetch    download daily prices and volume to data/ohlcv.json (Yahoo, personal use, never committed)
  python research/drift.py            choose settings on 2010-2018, then score them once on 2019-2026

Event on day t: the return minus the equal-weight market is at least K times its own 60-day deviation, and volume is at least
M times its 60-day median. Trade: buy at the open of t+1, sell at the close of t+HOLD. Same 2010-era stocks and costs as trend.py.
"""
import asyncio
import itertools
import json
import random
import statistics as st
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "research")]
from lab.sim import fees  # noqa: E402
from trend import DEMERGERS, SLIP, UNIVERSE  # noqa: E402

DATA = ROOT / "data" / "ohlcv.json"
SLOTS, CAPITAL, SPLIT = 10, 1e5, "2019-01-01"
GRID = list(itertools.product((3, 4), (2, 3), (5, 20)))  # K, M, HOLD


async def fetch():
    import httpx
    out, bad, sem = {}, {}, asyncio.Semaphore(4)

    async def one(c, s):
        async with sem:
            try:
                r = await c.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{s.replace('&', '%26')}.NS",
                                params=dict(interval="1d", period1=1230768000, period2=int(time.time())))
                r.raise_for_status()
                j = r.json()["chart"]["result"][0]
                q, adj = j["indicators"]["quote"][0], j["indicators"]["adjclose"][0]["adjclose"]
                out[s] = [[datetime.fromtimestamp(t + 19800, timezone.utc).strftime("%Y-%m-%d"), o * a / c_, a, v or 0]
                          for t, o, c_, a, v in zip(j["timestamp"], q["open"], q["close"], adj, q["volume"]) if o and c_ and a and a > 0]
            except Exception as e:
                bad[s] = f"{type(e).__name__} {str(e)[:30]}"
    async with httpx.AsyncClient(headers={"User-Agent": "Mozilla/5.0"}, timeout=25) as c:
        await asyncio.gather(*[one(c, s) for s in UNIVERSE])
    DATA.write_text(json.dumps(out))
    print("got", len(out), "missing", sorted(bad))


def align(raw):
    """-> days, {symbol: (open, close, volume, return)} on one calendar, None where a stock did not trade."""
    count = {}
    for v in raw.values():
        for r in v:
            count[r[0]] = count.get(r[0], 0) + 1
    days = sorted(d for d, n in count.items() if n > len(raw) / 2)
    out = {}
    for s, v in raw.items():
        m = {r[0]: r for r in v}
        o, c, q = ([m[d][k] if d in m else None for d in days] for k in (1, 2, 3))
        ret = [None] + [b / a - 1 if a and b else None for a, b in zip(c, c[1:])]
        for i, d in enumerate(days):  # demergers and data errors are not news
            if ret[i] is not None and (d == DEMERGERS.get(s) or abs(ret[i]) > 0.4):
                ret[i] = None
        out[s] = (o, c, q, ret)
    return days, out


def signals(px, n):
    """For each stock and day: (abnormal return / its 60-day deviation, volume / its 60-day median), from past data only."""
    mkt = []
    for i in range(n):
        r = [p[3][i] for p in px.values() if p[3][i] is not None]
        mkt.append(st.fmean(r) if r else 0.0)
    out = {}
    for s, (_, _, q, ret) in px.items():
        ab = [None if r is None else r - m for r, m in zip(ret, mkt)]
        z = []
        for i in range(61, n):
            if ab[i] is None or not q[i]:
                continue
            past, vol = [x for x in ab[i - 60:i] if x is not None], [x for x in q[i - 60:i] if x]
            if len(past) < 50 or len(vol) < 50:
                continue
            sd, mv = st.pstdev(past), st.median(vol)
            if sd > 0 and mv > 0:
                z.append((i, ab[i] / sd, q[i] / mv))
        out[s] = z
    return out


def events(sig, k, m, lo, hi, sign):
    return sorted((i, s) for s, z in sig.items() for i, a, v in z if lo <= i < hi and a * sign >= k and v >= m)


def forward(px, i, s, hold):
    """Return from the next open to the close `hold` days on, and the same for the average stock."""
    def one(p):
        o, c = p[0][i + 1], p[1][i + hold]
        return c / o - 1 if o and c else None
    r = one(px[s])
    if r is None or any(px[s][3][j] is None for j in range(i + 1, i + hold + 1)):
        return None
    return r, st.fmean(x for x in map(one, px.values()) if x is not None)


def cost(value):
    return (fees("buy", value, True) + fees("sell", value, True)) / value + 2 * SLIP


def study(px, days, ev, hold):
    """Mean extra return per event after costs, with a 95% range that resamples whole months (events cluster)."""
    by = {}
    for i, s in ev:
        if i + hold < len(days) and (f := forward(px, i, s, hold)):
            by.setdefault(days[i][:7], []).append(f[0] - f[1])
    xs = [x for v in by.values() for x in v]
    if len(xs) < 20:
        return None
    rng, months, means = random.Random(1), list(by.values()), []
    for _ in range(1000):
        pick = [x for v in rng.choices(months, k=len(months)) for x in v]
        means.append(st.fmean(pick))
    means.sort()
    return dict(n=len(xs), mean=st.fmean(xs), lo=means[25], hi=means[974], win=sum(x > 0 for x in xs) / len(xs),
                t=st.fmean(xs) / (st.pstdev(means) or 1))


def portfolio(px, days, ev, hold, lo, hi):
    """INR 1 lakh, ten equal slots, skipping events when full. Returns the final multiple, trades and worst drop."""
    cash, held, todo, trades, peak, dd = CAPITAL, [], {}, 0, CAPITAL, 0.0
    for i, s in ev:
        todo.setdefault(i + 1, []).append(s)
    last, eq = {}, CAPITAL
    for i in range(lo, hi):
        for s in todo.get(i, []):
            o = px[s][0][i]
            if o and len(held) < SLOTS and all(h[0] != s for h in held):
                v = min(eq / SLOTS, cash / 1.005)
                f = fees("buy", v, True) + v * SLIP
                cash -= v + f
                held.append((s, v / o, i))
                last[s] = o
                trades += 1
        for h in list(held):
            s, q, t = h
            last[s] = px[s][1][i] or last[s]
            if i - t >= hold - 1 and px[s][1][i] or i == hi - 1:
                v = q * last[s]
                cash += v - fees("sell", v, True) - v * SLIP
                held.remove(h)
        eq = cash + sum(q * last[s] for s, q, _ in held)
        peak = max(peak, eq)
        dd = max(dd, 1 - eq / peak)
    return eq / CAPITAL, trades, dd


def line(name, r):
    c = cost(CAPITAL / SLOTS)
    print(f"  {name:<34} " + ("too few events" if not r else
          f"events {r['n']:<5} extra {r['mean']:+.2%} (95% {r['lo']:+.2%} to {r['hi']:+.2%})  after costs {r['mean'] - c:+.2%}  won {r['win']:.0%}"))


def main():
    days, px = align(json.loads(DATA.read_text()))
    n, mid = len(days), next(i for i, d in enumerate(days) if d >= SPLIT)
    sig = signals(px, n)
    print(f"{len(px)} stocks, {days[0]}..{days[-1]}; round-trip cost on INR 10,000: {cost(1e4):.2%}, on INR 2,000: {cost(2e3):.2%}")
    print("TRAIN 2010-2018, big jumps")
    res = {}
    for g in GRID:
        k, m, h = g
        res[g] = study(px, days, events(sig, k, m, 0, mid - h, 1), h)  # no training trade runs into the test period
        line(f"move {k}x, volume {m}x, hold {h}", res[g])
    best = max((g for g in GRID if res[g]), key=lambda g: res[g]["t"])
    k, m, h = best
    print("CHOSEN on train (strongest evidence):", best, "\nTEST 2019-2026, once")
    up = events(sig, k, m, mid, n - h, 1)
    line("after big jumps (buy)", study(px, days, up, h))
    line("after big falls (cannot trade)", study(px, days, events(sig, k, m, mid, n - h, -1), h))
    x, trades, dd = portfolio(px, days, up, h, mid, n)
    yrs = (n - mid) / 247
    print(f"  portfolio INR 1,00,000: x{x:.2f} ({x ** (1 / yrs) - 1:+.1%}/yr), trades {trades}, worst drop {dd:.0%}")
    hold = [p[1][n - 1] / p[1][mid] if (p[1][n - 1] and p[1][mid]) else None for s, p in px.items() if s not in DEMERGERS]
    hold = [a for a in hold if a]
    print(f"  holding {len(hold)} of the same stocks: x{st.fmean(hold):.2f} ({st.fmean(hold) ** (1 / yrs) - 1:+.1%}/yr)")
    rnd, pool = [], [(i, s) for s, z in sig.items() for i, _, _ in z if mid <= i < n - h]
    for seed in range(200):
        rnd.append(portfolio(px, days, sorted(random.Random(seed).sample(pool, len(up))), h, mid, n)[0])
    rnd.sort()
    print(f"  random entries x200: median x{rnd[100]:.2f}, 5-95% x{rnd[10]:.2f}-x{rnd[190]:.2f}; drift beat {sum(x > r for r in rnd) / 2:.0f}%")


def check():
    """Planted drift is found, no drift is not, and future prices never change today's signal."""
    def world(drift, seed=3):
        r, days = random.Random(seed), [f"{2010 + i // 240}-{i % 240 // 20 + 1:02d}-{i % 20 + 1:02d}" for i in range(1200)]
        raw = {}
        for s in range(12):
            c, rows, left = 100.0, [], 0
            for i, d in enumerate(days):
                jump = i > 70 and r.random() < 0.02
                o = c
                c *= 1 + r.gauss(0, 0.01) + (0.08 if jump else 0) + (drift if left else 0)
                left = 5 if jump else max(0, left - 1)
                rows.append([d, o, c, 5000 if jump else 1000])
            raw[f"S{s}"] = rows
        return align(raw)
    for drift, found in ((0.01, True), (0.0, False)):
        days, px = world(drift)
        sig = signals(px, len(days))
        r = study(px, days, events(sig, 3, 2, 0, len(days) - 5, 1), 5)
        assert (r["lo"] > 0.02) == found, r
    cut = 600
    for p in px.values():
        for j in range(cut, len(days)):
            p[3][j] = 0.3
    again = signals(px, cut)
    assert all([e for e in sig[s] if e[0] < cut] == again[s] for s in sig)


if __name__ == "__main__":
    check()
    asyncio.run(fetch()) if "--fetch" in sys.argv else main()
