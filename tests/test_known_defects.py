"""Defects found by the 26 Dec 2026 audit in the frozen live code. Each test states the CORRECT behaviour and is expected to fail.

The code is not changed while the 28 Dec-8 Feb experiment runs. strict=True: when a defect is fixed its test must be moved out of here.
"""
import json

import pytest

from lab import cloud, feeds, replay, server
from lab.core import Decision, Intake, News
from lab.replay import row

T0 = 20094 * 86400 - 19800 + 36000
defect = lambda why: pytest.mark.xfail(strict=True, raises=AssertionError, reason=why)  # noqa: E731


def news(head, i, t=T0):
    return News(i, "g", head, t - 60, t)


@pytest.fixture
def lab(monkeypatch, tmp_path):
    monkeypatch.setattr(server, "LIVE", True)
    monkeypatch.setenv("FEEDS", "off")
    monkeypatch.setattr(cloud, "STATE", tmp_path / "ledger.pkl")
    return server.Lab()


@defect("H1: the log keeps 500 rows, so signals from earlier in the day drop out of the published result")
def test_morning_signals_survive_a_busy_day(lab):
    d = Decision("first", "rules", T0, "INFY", 1, .9, "order_win")
    lab.monitor._record(row(news("Infosys wins order", "first"), d, "entry ordered"))
    for i in range(500):
        lab.monitor._record(row(news("old story", str(i)), None, "stale"))
    cloud.save(lab)
    assert [s["id"] for s in cloud.result(cloud.load())["signals"]] == ["first"]


@defect("H2: AI call statistics restart at the 12:15 handover, so morning failures are not reported")
def test_ai_statistics_survive_the_handover(lab):
    lab.ai.stats["timeouts"] = 40
    cloud.save(lab)
    again = server.Lab()
    cloud.restore(again, cloud.load())
    assert again.ai.stats["timeouts"] == 40


@defect("H3: a day without prices leaves no record, so a failed day looks like a holiday")
def test_a_day_without_prices_is_recorded(lab, tmp_path):
    cloud.save(lab)
    cloud.publish(tmp_path / "out")
    assert (tmp_path / "out").exists()


@defect("M1: the publisher name in Google headlines defeats the duplicate check")
def test_same_headline_from_two_publishers_is_one_event():
    k = Intake(1800)
    h = "Infosys wins $500 million order from European bank - "
    assert [k.check(news(h + p, p), ["INFY"]) for p in ("Mint", "The Economic Times")] == ["ok", "duplicate"]


@defect("M2: with a delayed feed the newest bar is still forming but is taken as complete")
def test_a_forming_bar_from_a_delayed_feed_is_not_used():
    y = feeds.YahooPrices(["INFY"])
    body = {"INFY.NS": dict(timestamp=[T0 - 900, T0 - 840], close=[100.0, 101.0])}     # feed runs 14 minutes behind
    assert y.parse(body, T0)[0].ts == T0 - 840


@defect("M3: the replay loader reads only the close, so impossible candles pass")
def test_replay_refuses_impossible_candles(tmp_path):
    p = tmp_path / "b.csv"
    p.write_text("symbol,start,open,high,low,close,volume\nTCS,2025-01-06T10:00:00+05:30,-5,1,9999,100,1000\n")
    try:
        replay.load_bars(p, 60)
    except ValueError:
        return
    raise AssertionError(json.dumps("accepted"))
