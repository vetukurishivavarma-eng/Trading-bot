"""Defects found by the 26 Dec 2026 audit in the frozen live code. Each test states the CORRECT behaviour and is expected to fail.

H1-H3 were fixed on main before the first run; these would change trading, so they wait for the 28 Dec-8 Feb experiment. strict=True: when a defect is fixed its test must be moved out of here.
"""
import json

import pytest

from lab import feeds, replay
from lab.core import Intake, News

T0 = 20094 * 86400 - 19800 + 36000
defect = lambda why: pytest.mark.xfail(strict=True, raises=AssertionError, reason=why)  # noqa: E731


def news(head, i, t=T0):
    return News(i, "g", head, t - 60, t)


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
