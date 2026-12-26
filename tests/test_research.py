"""Candles, market context and the study around them (research/). The live experiment is not involved."""
import json
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "research"))
import candles as c  # noqa: E402
import context as x  # noqa: E402

from lab.core import News, ist_day, ist_secs  # noqa: E402

D = 20094                                   # Mon 2025-01-06
OPEN = x.at(D, 9.25 * 3600)
ETF = "NIFTYBEES"
HEAD = "symbol,start,open,high,low,close,volume\n"


def bar(i, o, h, l, cl, v=1000, step=300, t0=OPEN):
    t = t0 + i * step
    return c.Bar(t, o, h, l, cl, v, t + step + 5)


FALL = [bar(i, 110 - i, 110.2 - i, 108.8 - i, 109 - i) for i in range(6)]      # ends at 104
RISE = [bar(i, 90 + i, 91.2 + i, 89.8 + i, 91 + i) for i in range(6)]          # ends at 96


def found(ctx, *cs, cfg=c.Config()):
    cs = ctx + [bar(6 + i, *v) for i, v in enumerate(cs)]
    return c.detect(cs, len(cs) - 1, cfg, 300)


@pytest.mark.parametrize("name,ctx,cs", [
    ("hammer", FALL, [(104, 104.55, 102, 104.5)]), ("shooting_star", RISE, [(96.5, 98.5, 95.95, 96)]),
    ("doji", FALL, [(104, 105, 103, 104.1)]),
    ("bullish_engulfing", FALL, [(104, 104.2, 102.8, 103), (102.9, 104.6, 102.7, 104.4)]),
    ("bearish_engulfing", RISE, [(96, 97.2, 95.8, 97), (97.1, 97.3, 95.4, 95.6)]),
    ("morning_star", FALL, [(104, 104.1, 101.9, 102), (101.9, 102.3, 101.5, 101.8), (101.9, 103.6, 101.8, 103.5)]),
    ("evening_star", RISE, [(96, 98.1, 95.9, 98), (98.1, 98.5, 97.8, 98.2), (98.1, 98.2, 96.3, 96.4)])])
def test_each_pattern_by_hand(name, ctx, cs):
    assert name in found(ctx, *cs)
    wrong = RISE if ctx is FALL else FALL                      # the same shape after the opposite trend
    shift = wrong[-1].close - ctx[-1].close
    moved = [tuple(v + shift for v in k) for k in cs]
    assert (name in found(wrong, *moved)) == (name == "doji")
    assert name in found(wrong, *moved, cfg=c.Config(trend=False))


def test_pattern_filters_and_gaps():
    ham = (104, 104.55, 102, 104.5)
    assert "hammer" not in found(FALL, ham, cfg=c.Config(wick=6))
    assert "hammer" not in found(FALL, ham, cfg=c.Config(size=3))
    assert "hammer" not in found(FALL, ham, cfg=c.Config(vol=1.5))
    assert found(FALL, (104, 104, 104, 104)) == []             # a flat candle is not a doji
    assert c.detect(FALL[:3] + FALL[4:] + [bar(6, *ham)], 5, c.Config(look=5), 300) == []   # one candle missing
    assert c.detect(FALL + [bar(0, *ham, t0=OPEN + 86400)], 6, c.Config(), 300) == []       # never across a night


def test_later_candles_never_change_an_earlier_signal():
    bars, _, _ = c.synthetic(False, 3, 5)
    cut = x.at(D + 1, 12 * 3600)
    changed = {s: [b if b.seen < cut else b._replace(open=1, high=9999, low=1, close=5000) for b in bs] for s, bs in bars.items()}
    a, b = (c.Market(m).signals(c.Config(regime="up")) for m in (bars, changed))
    early = [s for s in a if s.t < cut]
    assert early and early == [s for s in b if s.t < cut]


# ---------- data ----------
def csv_(tmp_path, *rows, head=HEAD):
    p = tmp_path / "b.csv"
    p.write_text(head + "\n".join(rows) + "\n", "utf-8")
    return p


T = "2025-01-06T09:15:00+05:30"


@pytest.mark.parametrize("row,why", [
    (f"A,{T},100,99,98,100,5", "impossible"), (f"A,{T},100,101,100.5,100,5", "impossible"), (f"A,{T},nan,101,99,100,5", "not a number"),
    (f"A,{T},100,101,99,100,-1", "impossible"), ("A,2025-01-06T09:15:00,100,101,99,100,5", "timezone"),
    ("A,2025-01-06T09:15:30+05:30,100,101,99,100,5", "whole minute"), ("A,2999-01-07T09:15:00+05:30,100,101,99,100,5", "not closed"),
    (f",{T},100,101,99,100,5", "no symbol"), (f"A,{T},100,101,99,,5", "line 2")])
def test_bad_rows_refuse_the_file(tmp_path, row, why):
    with pytest.raises(c.DataError, match=why):
        c.load_bars(csv_(tmp_path, row))


def test_duplicates_gaps_holidays_and_late_bars(tmp_path):
    ok = f"A,{T},100,101,99,100,5"
    with pytest.raises(c.DataError, match="two different"):
        c.load_bars(csv_(tmp_path, ok, f"A,{T},100,101,99,100.5,5"))
    with pytest.raises(c.DataError, match="20%"):
        c.load_bars(csv_(tmp_path, ok, "A,2025-01-06T09:16:00+05:30,50,50,50,50,5"))
    with pytest.raises(c.DataError, match="missing columns"):
        c.load_bars(csv_(tmp_path, "A,1", head="symbol,start\n"))
    bars, q = c.load_bars(csv_(tmp_path, ok, ok, "A,2025-01-05T09:15:00+05:30,1,1,1,1,1", "A,2025-01-06T09:17:00+05:30,100,101,99,100,5"))
    assert q["identical duplicates dropped"] == 1 and q["rows outside 09:15-15:30 Mon-Fri dropped"] == 1
    assert len(bars["A"]) == 2 and q["missing_minutes"] == 373 and c.aggregate(bars["A"], 5) == []      # gap: no candle invented
    p = csv_(tmp_path, ok + ",2025-01-06T09:30:00+05:30", head=HEAD.strip() + ",received\n")
    assert c.load_bars(p)[0]["A"][0].seen == OPEN + 900         # the true receive time wins over the assumed delay
    with pytest.raises(c.DataError, match="before the bar closed"):
        c.load_bars(csv_(tmp_path, ok + "," + T, head=HEAD.strip() + ",received\n"))


# ---------- fills ----------
def flat(sym="A", n=375, day=D, px=100.0, vol=100000, skip=()):
    return {sym: [c.Bar(x.at(day, 9.25 * 3600) + 60 * i, px, px, px, px, vol, x.at(day, 9.25 * 3600) + 60 * i + 65) for i in range(n) if i not in skip]}


SURE = c.BASE.with_(fill_prob=1.0)


def test_fill_is_a_later_price_and_the_books_balance():
    t = OPEN + 3605
    r = c.run([c.Signal(t, "A", "1", "x")], c.quotes(flat()), SURE)
    k, = r["trades"]
    assert k["entry_ts"] > t and k["entry"] == pytest.approx(100 * 1.0003 * 1.0002) and k["exit_ts"] - k["entry_ts"] >= 2700
    assert k["qty"] == 19 and sum(r["daily"].values()) == pytest.approx(k["net"], abs=.02) and k["net"] < 0


def test_no_fill_without_prices_volume_or_money():
    s = [c.Signal(OPEN + 3605, "A", "1", "x")]
    for bars, why in ((flat(skip=range(50, 60)), "blocked: no fresh quote"), (flat(skip=range(60, 70)), "orders_expired"),
                      (flat(vol=50), "orders_unfillable"), (flat(px=5000.0), "orders_unfillable")):
        r = c.run(s, c.quotes(bars), SURE)
        assert not r["trades"] and r["counts"][why] == 1, why
    assert c.run([c.Signal(x.at(D, 15 * 3600 + 5), "A", "1", "x")], c.quotes(flat()), SURE)["trades"] == []


def test_partial_exit_square_off_one_position_and_repeatability():
    q = c.quotes(flat(vol=700))                                # 7 shares a minute at most
    r = c.run([c.Signal(x.at(D, 14.5 * 3600), "A", str(i), "x") for i in range(3)], q, SURE)
    assert len(r["trades"]) == 1 and r["trades"][0]["qty"] == 7 and r["trades"][0]["reason"] == "square-off"
    assert ist_secs(r["trades"][0]["exit_ts"]) < 15.1 * 3600 and r["counts"]["blocked: already in a position"] == 2
    assert r == c.run([c.Signal(x.at(D, 14.5 * 3600), "A", str(i), "x") for i in range(3)], q, SURE)


def test_a_feed_that_dies_is_reported_or_pays_delivery_charges():
    s = [c.Signal(OPEN + 605, "A", "1", "x")]
    dead = flat(n=15)
    assert c.run(s, c.quotes(dead), SURE)["still_open"] == 1
    r = c.run(s, c.quotes({"A": dead["A"] + flat(day=D + 1)["A"]}), SURE)
    assert r["still_open"] == 0 and r["trades"][0]["fees"] > 15.34 and list(r["daily"]) == [D]


def test_real_bid_ask_is_used_and_checked(tmp_path):
    head, t = HEAD.strip() + ",bid,ask\n", f"A,{T},100,101,99,100,5000"
    b = c.load_bars(csv_(tmp_path, t + ",99.9,100.3", head=head))[0]
    q, wide = c.quotes(b)["A"][0], c.quotes(b, widen=2)["A"][0]
    assert (q.bid, q.ask) == pytest.approx((99.9, 100.3)) and (wide.bid, wide.ask) == pytest.approx((99.7, 100.5))
    for bad in (",100.3,99.9", ",99.9,", ",50,150"):
        with pytest.raises(c.DataError, match="bid/ask"):
            c.load_bars(csv_(tmp_path, t + bad, head=head))
    with pytest.raises(c.DataError, match="true received time"):
        c.load_bars(csv_(tmp_path, t), live=True)


def test_buy_and_hold_pays_real_costs_in_whole_shares():
    q = c.quotes(flat() | flat("RICH", px=5000.0))
    h = c.buy_hold(c.Market(flat() | flat("RICH", px=5000.0)), q, SURE)
    v = 19 * 100 * 1.0003 * 1.0002
    sold = 19 * 100 * .9997 * .9998
    want = sold - v - c.fees("buy", v, True) - c.fees("sell", sold, True)
    assert (h["bought"], h["stocks"]) == (1, 2) and h["net"] == pytest.approx(want / 2) and want < -15.34


def test_later_data_means_later_fills():
    bars = flat()
    t = OPEN + 605
    for late in (0, 900):
        r = c.run([c.Signal(t + late, "A", "1", "x")], c.quotes(bars, 6, late), SURE.with_(quote_max_age=180.0 + late))
        assert r["trades"][0]["entry_ts"] > t + late


# ---------- statistics and registration ----------
def test_holm_and_untested_ideas():
    assert c.holm(dict(a=.01, b=.04, c=None)) == pytest.approx(dict(a=.03, b=.08, c=1.0))


def test_verdicts():
    reg = c.registration()
    good = dict(trades=500, lo=1, hi=9)
    v = lambda kind="forward", s=good, p=.01, pr=.01, stress=1, n=250: c.verdict(kind, s, p, pr, stress, n, reg)  # noqa: E731
    assert v().startswith("SUPPORTED once") and "software" in v("synthetic") and "exploratory" in v("exploratory")
    assert "interim" in v(n=249) and v(s=good | dict(trades=59)).startswith("INCONCLUSIVE") and v(s=dict(trades=500, lo=-9, hi=-1)).startswith("NEGATIVE")
    for k in (dict(p=.06), dict(pr=.2), dict(pr=None), dict(stress=-1), dict(stress=None), dict(s=dict(trades=500, lo=-1, hi=9))):
        assert v(**k).startswith("INCONCLUSIVE")


def test_registration_cannot_be_edited_and_matches_the_code(monkeypatch, tmp_path):
    reg = c.registration()
    c.registration(code=True)                                  # fails when code changed without being registered again
    assert reg["params_hash"] == c.BASE.hash() and c.Config(**reg["config"]) == c.Config()
    assert reg["context"] == dict(decide_ist="10:01", voters=list(x.VOTERS), deadband=x.DEADBAND, vix_veto_percentile=x.VIX_VETO, min_average_vote=.5)
    monkeypatch.setattr(c, "PREREG", tmp_path / "p.json")
    c.PREREG.write_text(json.dumps(reg | dict(min_trades=5)))
    with pytest.raises(SystemExit, match="edited"):
        c.registration()


def test_forward_refuses_old_days_and_caps_the_window():
    reg = c.registration()
    with pytest.raises(SystemExit, match="before the freeze"):
        c.after_freeze(flat(), None, reg)
    bars = {"A": [b for d in (20813, 20814, 20815) for b in flat(day=d, n=1)["A"]]}     # 26, 27, 28 Dec 2026
    kept, news, n = c.after_freeze(bars, [News("1", "s", "h", None, x.at(20813, 36000))], reg | dict(forward_days=1))
    assert n == 1 and ist_day(kept["A"][0].start) == 20814 and news == []


def test_combination_needs_the_candle_after_the_news():
    n = [c.Signal(1000, "A", "n", "order_win")]
    k = lambda *ts, s="A": [c.Signal(t, s, f"c{t}", "hammer") for t in ts]  # noqa: E731
    assert [s.t for s in c.combine(n, k(900, 1000, 1500, 1600))] == [1500]
    assert c.combine(n, k(2801)) == [] and c.combine(n, k(1500, s="B")) == []


def test_small_study_runs_end_to_end():
    reg = c.registration()
    bars, news, ctx = c.synthetic(True, 5, 7, reg)
    w = c.study(bars, news, ctx, "exploratory", reg, tries=5, wf=False)
    assert set(w["arms"]) == set(reg["family"]) and not w["not_tested"] and w["arms"]["candles"]["mean_bps"] > 20
    only = c.study(bars, None, None, "exploratory", reg, tries=2, wf=False)
    h = w["buy_hold"]
    assert h["stocks"] == 7 and h["bought"] == 7 and h["net"] != 0 and h["drawdown"] >= 0
    assert set(only["arms"]) == {"candles"} and len(only["not_tested"]) == 6
    assert "Not tested, inputs not supplied" in c.report({"w": only}, [])


# ---------- market context ----------
@pytest.fixture(scope="module")
def world():
    bars, _, ctx = c.synthetic(False, 5, 7)
    return c.Market(bars), ctx


def test_context_values_by_hand(world):
    m, ctx = world
    d = m.days[2]
    f = x.features(m, ctx, d, ETF)
    assert None not in f.values()
    prev = m.days[1]
    nifty = next(r.value for r in ctx["NIFTY"] if ist_day(r.asof) == prev)
    ref, pre = (next(r.value for r in ctx["GIFTNIFTY"] if r.asof == t) for t in (x.at(prev, 15.5 * 3600), x.at(d, 9 * 3600)))
    assert f["gift"] == pytest.approx((pre - ref) / nifty)
    v = [r.value for r in ctx["INDIAVIX"] if r.asof < x.at(d, 0)][-61:]
    assert len(v) == 61 and f["vix"] == sum(k < v[-1] for k in v[:-1]) / 60
    a, b = ([m.edge[s, k][1].close for s in m.bars if s != ETF] for k in (m.days[0], prev))
    assert f["breadth"] == pytest.approx(sum((v > u) - (v < u) for u, v in zip(a, b)) / 6)


def test_nothing_after_1001_changes_the_context(world):
    m, ctx = world
    d = m.days[2]
    now = x.at(d, x.DECIDE)
    bars = {s: [b if b.seen <= now else b._replace(open=1, high=9999, low=1, close=7) for b in bs] for s, bs in m.bars.items()}
    late = {s: [r if r.received <= now else r._replace(value=1.0) for r in v] for s, v in ctx.items()}
    assert x.features(c.Market(bars), late, d, ETF) == x.features(m, ctx, d, ETF)
    hidden = {s: [r._replace(received=now + 1) if ist_day(r.asof) == d else r for r in v] for s, v in ctx.items()}   # true but received late
    f = x.features(m, hidden, d, ETF)
    assert f["gift"] is None and f["us"] is None and x.allowed(f) is None


@pytest.mark.parametrize("name,change", [
    ("gift", lambda s, r, d: None if s == "GIFTNIFTY" and ist_day(r.asof) == d else r),              # no price this morning
    ("gift", lambda s, r, d: r._replace(contract="Y") if s == "GIFTNIFTY" and ist_day(r.asof) == d else r),   # contract rolled
    ("gift", lambda s, r, d: None if s == "NIFTY" else r),
    ("us", lambda s, r, d: None if s == "SPX" and ist_day(r.asof) == d else r),                       # one index missing
    ("us", lambda s, r, d: None if s in x.US and ist_day(r.asof) == d else r),                        # US holiday: last close is old
    ("vix", lambda s, r, d: None if s == "INDIAVIX" and ist_day(r.asof) == d - 1 else r),
    ("vix", lambda s, r, d: None if s == "INDIAVIX" and r.asof < x.at(d - 40, 0) else r)])           # too little history to rank it
def test_missing_or_stale_context_is_unknown_and_abstains(world, name, change):
    m, ctx = world
    d = m.days[2]
    f = x.features(m, {s: [k for r in v if (k := change(s, r, d))] for s, v in ctx.items()}, d, ETF)
    assert f[name] is None and x.allowed(f) is None


def test_missing_bars_make_breadth_and_opening_range_unknown(world):
    m, ctx = world
    d = m.days[2]
    cut = lambda sym, lo, hi: c.Market({s: [b for b in bs if s != sym or not lo <= b.start < hi] for s, bs in m.bars.items()})  # noqa: E731
    assert x.features(cut("SYNBETA", x.at(m.days[1], 15 * 3600), x.at(m.days[1], 86399)), ctx, d, ETF)["breadth"] is None
    assert x.features(cut(ETF, OPEN + 2 * 86400 + 600, OPEN + 2 * 86400 + 660), ctx, d, ETF)["opening_range"] is None
    assert x.features(m, ctx, m.days[0], ETF)["breadth"] is None


def test_opening_range_needs_a_close_outside():
    def day(last):
        b = [bar(i, 100, 101, 99, 100, step=60) for i in range(40)] + [bar(i, last, last, last, last, step=60) for i in range(40, 60)]
        return x.features(c.Market({ETF: b}), {}, D, ETF)["opening_range"]
    assert day(102) == pytest.approx(102 / 101 - 1) and day(98) == pytest.approx(98 / 99 - 1) and day(100.5) == 0


def test_votes_and_vix_veto():
    f = dict(gift=.01, us=.01, breadth=0., opening_range=0., vix=.5)
    assert x.allowed(f) is True and x.allowed(f | dict(us=.001)) is False and x.allowed(f | dict(breadth=-.5)) is False
    assert x.allowed(f | dict(vix=.95)) is False and x.allowed(f | dict(vix=None)) is None
    assert x.allowed(f | dict(vix=None), veto=False) is True


def test_gate_test_finds_a_real_effect_and_rarely_a_false_one():
    r, hits = random.Random(3), 0
    for k in range(101):
        real = k == 100
        feats = {D + i: dict(gift=r.choice((.01, -.01))) for i in range(60)}
        trades = [dict(entry_ts=x.at(d, 40000), entry=100, qty=1, net=r.gauss(0, .5) + (.5 if real and f["gift"] > 0 else 0)) for d, f in feats.items()]
        p = x.gate_value(dict(trades=trades), feats, ("gift",), False, tries=200)["p"]
        if real:
            assert p < .05
        else:
            hits += p < .05
    assert hits <= 11                                          # 5 of 100 expected


def test_context_file_is_checked(tmp_path):
    p = tmp_path / "c.csv"
    ok = "INDIAVIX,2025-01-06T15:30:00+05:30,2025-01-06T15:31:00+05:30,14.2,"

    def load(*rows):
        p.write_text("series,asof,received,value,contract\n" + "\n".join(rows) + "\n")
        return x.load_context(p)
    assert load(ok)["INDIAVIX"][0].value == 14.2
    for bad in ("INDIAVIX,2025-01-06T15:30:00+05:30,2025-01-06T15:29:00+05:30,14.2,", "INDIAVIX,2025-01-06T15:30:00+05:30,,14.2,",
                "INDIAVIX,2025-01-06T15:30:00,2025-01-06T15:31:00,14.2,", "WRONG,2025-01-06T15:30:00+05:30,2025-01-06T15:31:00+05:30,14.2,",
                "GIFTNIFTY,2025-01-06T15:30:00+05:30,2025-01-06T15:31:00+05:30,24000,", ok.replace("14.2", "-1"), ok.replace("14.2", "15")):
        with pytest.raises(ValueError, match="refused"):
            load(ok, bad)
