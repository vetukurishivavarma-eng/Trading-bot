"""Multi-day trend (momentum) test on daily prices. Paper research only; not used by the live bot.

  python research/trend.py --fetch    download daily prices to data/daily.json (Yahoo, personal use, never committed)
  python research/trend.py            choose settings on 2011-2018, then score them once on 2019-2026

Each month-end: rank stocks by past return (skipping the latest month), hold the top N, trade at the NEXT day's close.
Winners are kept, not rebalanced. Costs: Zerodha delivery charges including the fixed DP fee, plus 8 bps spread/slippage a side.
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
sys.path.insert(0, str(ROOT))
from lab.sim import fees  # noqa: E402

DATA = ROOT / "data" / "daily.json"
# Nifty 50 members around 2010, listed from memory: chosen before the test period.
# Six have no Yahoo data and drop out (CAIRN HDFC IDFC JPASSOCIAT RANBAXY RELCAPITAL), two of them failures: results are flattered.
UNIVERSE = """ACC AMBUJACEM AXISBANK BHEL BPCL BHARTIARTL CAIRN CIPLA DLF GAIL GRASIM HCLTECH HDFCBANK HEROMOTOCO HINDALCO
HINDUNILVR HDFC ICICIBANK ITC IDEA IDFC INFY JINDALSTEL JPASSOCIAT KOTAKBANK LT M&M MARUTI NTPC ONGC POWERGRID PNB RANBAXY RCOM
RELIANCE RELINFRA RELCAPITAL RPOWER SBIN SAIL SIEMENS VEDL SUNPHARMA SUZLON TCS TMPV TATAPOWER TATASTEEL UNITECH WIPRO""".split()
INDEX = "NIFTYBEES"
SLIP = 0.0008
DEMERGERS = {"TMPV": "2025-10-14", "VEDL": "2026-04-30"}  # holders got shares in the new company, so that day's drop is not a loss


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
                adj = j["indicators"]["adjclose"][0]["adjclose"]
                out[s] = [[datetime.fromtimestamp(t + 19800, timezone.utc).strftime("%Y-%m-%d"), a]
                          for t, a in zip(j["timestamp"], adj) if a and a > 0]
            except Exception as e:
                bad[s] = f"{type(e).__name__} {str(e)[:40]}"
    async with httpx.AsyncClient(headers={"User-Agent": "Mozilla/5.0"}, timeout=25) as c:
        await asyncio.gather(*[one(c, s) for s in UNIVERSE + [INDEX]])
    DATA.write_text(json.dumps(out))
    print("got", len(out), "missing", bad)
    for s, v in sorted(out.items()):
        jumps = [(b[0], round(b[1] / a[1] - 1, 2)) for a, b in zip(v, v[1:]) if not 0.6 < b[1] / a[1] < 1.6]
        if jumps or v[0][0] > "2010-01-10" or v[-1][0] < "2026-12-01":
            print(" check", s, v[0][0], v[-1][0], len(v), "jumps", jumps[:5])


def month_ends(days):
    return [i for i in range(len(days) - 1) if days[i][:7] != days[i + 1][:7]]


def simulate(px, days, ends, pick, n, capital, whole=False):
    """pick(i) -> wanted names, best first. Returns (month-end equity list, trades, costs)."""
    cash, held, curve, trades, cost = capital, {}, [], 0, 0.0
    last = {}

    def price(s, i):  # a stock that stopped trading keeps its last price until it is sold
        last[s] = px[s].get(days[i], last.get(s))
        return last[s]
    for i in ends:
        want, j = pick(i), i + 1
        curve.append(cash + sum(q * price(s, i) for s, q in held.items()))
        for s in [s for s in held if s not in want[:n]]:
            v = held.pop(s) * price(s, j)
            f = fees("sell", v, True) + v * SLIP
            cash, cost, trades = cash + v - f, cost + f, trades + 1
        equity = cash + sum(q * price(s, j) for s, q in held.items())
        for s in want[:n]:
            if s in held or days[j] not in px[s]:
                continue
            v = min(equity / n, cash / 1.004)
            if whole:
                v = int(v / price(s, j)) * price(s, j)
            if v <= 0:
                continue
            f = fees("buy", v, True) + v * SLIP
            held[s] = v / price(s, j)
            cash, cost, trades = cash - v - f, cost + f, trades + 1
    return curve, trades, cost


def momentum(px, days, ends, look, only_up):
    pos = {i: k for k, i in enumerate(ends)}

    def pick(i):
        k = pos[i]
        if k < look:
            return []
        a, b = days[ends[k - look]], days[ends[k - 1]]  # skip the latest month
        r = {s: v[b] / v[a] - 1 for s, v in px.items() if a in v and b in v and days[i] in v}
        return [s for s in sorted(r, key=r.get, reverse=True) if not only_up or r[s] > 0]
    return pick


def stats(curve):
    m = [b / a - 1 for a, b in zip(curve, curve[1:])]
    peak, dd = 0, 0
    for v in curve:
        peak = max(peak, v)
        dd = max(dd, 1 - v / peak)
    return dict(cagr=(curve[-1] / curve[0]) ** (12 / len(m)) - 1, dd=dd, sharpe=st.mean(m) / st.pstdev(m) * 12 ** .5 if st.pstdev(m) else 0, m=m)


def show(name, curve, trades=0, cost=0.0):
    s = stats(curve)
    print(f"  {name:<34} {s['cagr']:+7.2%}/yr  end x{curve[-1] / curve[0]:5.2f}  worst drop {s['dd']:.0%}  sharpe {s['sharpe']:.2f}  trades {trades}  costs {cost:,.0f}")
    return s


def main():
    raw = {s: dict(v) for s, v in json.loads(DATA.read_text()).items()}
    idx = raw.pop(INDEX)
    for s, d in DEMERGERS.items():
        ratio = raw[s][d] / raw[s][max(x for x in raw[s] if x < d)]
        raw[s] = {x: v * ratio if x < d else v for x, v in raw[s].items()}
    days = sorted(d for d in {d for v in raw.values() for d in v} if sum(d in v for v in raw.values()) > len(raw) / 2)
    ends = month_ends(days)
    part = lambda a, b: [i for i in ends if a <= days[i][:7] <= b]  # noqa: E731
    train, test = part("2010-12", "2018-12"), part("2018-12", "2026-12")
    print(f"{len(raw)} stocks; train {days[train[0]]}..{days[train[-1]]}, test {days[test[0]]}..{days[test[-1]]}")
    grid = list(itertools.product((3, 6, 12), (5, 10), (False, True)))
    print("TRAIN, INR 1,00,000")
    best = max(grid, key=lambda g: show(f"{g[0]}m, top {g[1]}, only rising={g[2]}", *simulate(
        raw, days, train, momentum(raw, days, ends, g[0], g[2]), g[1], 1e5))["sharpe"])
    look, n, up = best
    print("CHOSEN on train (best sharpe):", best, "\nTEST, once")
    pick = momentum(raw, days, ends, look, up)
    res = simulate(raw, days, test, pick, n, 1e5)
    s = show("trend, INR 1,00,000", *res)
    everyone = lambda i: [x for x in raw if days[i] in raw[x]]  # noqa: E731
    first = everyone(test[0])
    hold = simulate(raw, days, test, lambda i: first, len(first), 1e5)
    h = show("hold all the same stocks", *hold)
    show("Nifty ETF, hold", [idx[max(d for d in idx if d <= days[i])] for i in test])
    show("trend, INR 2,000 whole shares", *simulate(raw, days, test, pick, n, 2000, True))
    show("trend, INR 2,000 top 1 whole share", *simulate(raw, days, test, pick, 1, 2000, True))
    ends_r = []
    keep = 1 - (res[1] / 2) / (n * len(test))  # same turnover as the strategy
    for k in range(300):
        rng, cur = random.Random(k), []

        def rnd(i):
            pool = everyone(i)
            cur[:] = [x for x in cur if x in pool and rng.random() < keep]
            cur.extend(rng.sample([x for x in pool if x not in cur], n - len(cur)))
            return list(cur)
        ends_r.append(simulate(raw, days, test, rnd, n, 1e5)[0][-1])
    ends_r.sort()
    print(f"  random top-{n} x300: median x{ends_r[150] / 1e5:.2f}, 5-95% x{ends_r[15] / 1e5:.2f}-x{ends_r[285] / 1e5:.2f}; "
          f"trend beat {sum(res[0][-1] > e for e in ends_r) / 3:.0f}%")
    ex, rng = [a - b for a, b in zip(s["m"], h["m"])], random.Random(1)
    b = sorted(st.mean(rng.choices(ex, k=len(ex))) * 12 for _ in range(2000))
    print(f"  extra vs holding all: {st.mean(ex) * 12:+.1%}/yr, 95% range {b[50]:+.1%} to {b[1949]:+.1%}")
    yr = {}
    for i, a, c in zip(test[1:], s["m"], h["m"]):
        y = yr.setdefault(days[i][:4], [1, 1])
        y[0] *= 1 + a
        y[1] *= 1 + c
    print("  by year (trend / hold all):", ", ".join(f"{y} {a - 1:+.0%}/{c - 1:+.0%}" for y, (a, c) in yr.items()))
    print("  picks at the end:", pick(test[-1])[:n])


def check():
    """A rising and a falling stock: the riser is picked, no look-ahead, and costs reduce the result."""
    days = [f"20{y:02d}-{m:02d}-{d:02d}" for y in (20, 21) for m in range(1, 13) for d in (1, 15, 28)]
    px = {"UP": {d: 100 * 1.01 ** k for k, d in enumerate(days)}, "DN": {d: 100 * 0.99 ** k for k, d in enumerate(days)}}
    ends = month_ends(days)
    p = momentum(px, days, ends, 3, True)
    assert p(ends[2]) == [] and p(ends[5]) == ["UP"]
    a = p(ends[5])
    for d in days[ends[5] + 1:]:
        px["UP"][d] = 0.01
    assert p(ends[5]) == a  # the future does not change today's pick
    curve, trades, cost = simulate({"X": {d: 100.0 for d in days}}, days, ends, lambda i: ["X"], 1, 1000)
    assert trades == 1 and cost > 0 and abs(curve[-1] - (1000 - cost)) < 1e-6


if __name__ == "__main__":
    check()
    asyncio.run(fetch()) if "--fetch" in sys.argv else main()
