"""Input permissions, the crash-safe paper ledger, and the outside check of the live run."""
import json
import shutil
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "research"))
import candles as c  # noqa: E402
import context as x  # noqa: E402
import inputs  # noqa: E402
import paper  # noqa: E402
import verify_live as live  # noqa: E402

D = 20094                                                      # Mon 2025-01-06
SURE = c.BASE.with_(fill_prob=1.0)
FACTS = dict(coverage=1.0, synthetic=True, registration="r")


@pytest.fixture(scope="module")
def made(tmp_path_factory):
    d = tmp_path_factory.mktemp("in") / "x"
    inputs.example(d, days=4)
    return d


# ---------- permissions ----------
def edit(made, tmp_path, change):
    d = tmp_path / "copy"
    shutil.copytree(made, d)
    j = json.loads((d / "manifest.json").read_text())
    change(j, d)
    (d / "manifest.json").write_text(json.dumps(j))
    return d


def real(s, **kw):
    s.update(dict(delivery="recorded-live", provider="P", terms="https://p/terms", permission="contract 7", obtained="2026-12-26",
                  permits=["collection", "storage", "simulation"], exchange_permission="letter 9") | kw)


def test_example_is_reproducible_and_accepted(made, tmp_path):
    inputs.example(tmp_path / "again", days=4)
    assert all(inputs.sha(made / f) == inputs.sha(tmp_path / "again" / f) for f in [*inputs.KINDS.values(), "manifest.json"])
    m = inputs.manifest(made)
    assert m["synthetic"] and not m["live"] and len(m["calendar"]) == 4


@pytest.mark.parametrize("change,why", [
    (lambda j, d: (d / "bars.csv").write_text("changed"), "sha256"),
    (lambda j, d: (d / "extra.csv").write_text("x"), "not in the manifest"),
    (lambda j, d: j["sources"].pop(0), "bars are required"),
    (lambda j, d: real(j["sources"][0]), "cannot be mixed"),
    (lambda j, d: j["sources"][0].update(delivery="scraped"), "delivery"),
    (lambda j, d: j["sources"].append(j["sources"][0]), "repeated"),
    (lambda j, d: [real(s, permission="") for s in j["sources"]], "permission is empty"),
    (lambda j, d: [real(s, permits=["collection", "storage"]) for s in j["sources"]], "does not cover .'simulation'"),
    (lambda j, d: [real(s, exchange_permission="") for s in j["sources"]], "exchange_permission is empty"),
    (lambda j, d: j.pop("sources"), "no usable manifest")])
def test_inputs_without_clear_permission_are_refused(made, tmp_path, change, why):
    with pytest.raises(inputs.InputError, match=why):
        inputs.manifest(edit(made, tmp_path, change))


def test_forward_needs_live_recordings_and_registered_committed_code(made, tmp_path, monkeypatch):
    with pytest.raises(SystemExit, match="recorded live"):
        c.load_inputs(made, forward=True)
    d = edit(made, tmp_path, lambda j, d: [real(s) for s in j["sources"]])
    assert inputs.manifest(d)["live"]
    monkeypatch.setattr(inputs, "commit", lambda: "abc+edited")
    with pytest.raises(SystemExit, match="committed code"):
        paper.run(d, tmp_path / "l")
    monkeypatch.setattr(inputs, "commit", lambda: "abc")
    monkeypatch.setattr(inputs, "code_hash", lambda: "other")
    with pytest.raises(SystemExit, match="code changed"):
        paper.run(d, tmp_path / "l")
    assert not (tmp_path / "l").exists()


def test_rules_cannot_be_registered_again_once_results_exist(monkeypatch, tmp_path):
    monkeypatch.setattr(c, "PAPER", tmp_path)
    with pytest.raises(SystemExit, match="already exist"):
        c.register("better numbers")


# ---------- ledger ----------
def test_full_run_is_reconciled_idempotent_and_hash_chained(made, tmp_path):
    a = paper.run(made, tmp_path)
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    assert len(before) == 7 and any(e["kind"] == "trade" for e in a["candles"].events)
    assert sum(e["kind"] == "close" for e in a["candles"].events) == 4
    o = a["candles"].events[0]["body"]
    assert o["registration"] == c.registration()["hash"] and o["code"] == inputs.code_hash() and o["commit"] and o["data"]
    paper.run(made, tmp_path)
    assert before == {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    f = tmp_path / "candles.jsonl"
    lines = f.read_text().splitlines()
    k = next(i for i, e in enumerate(a["candles"].events) if e["kind"] == "fill")
    f.write_text("\n".join(lines[:k] + [lines[k].replace('"qty": ', '"qty": 1')] + lines[k + 1:]) + "\n")
    with pytest.raises(paper.LedgerError, match=f"line {k + 1} was changed"):
        paper.Ledger(f)
    f.write_text("\n".join(lines[:k] + lines[k + 1:]) + "\n")  # a removed line is noticed too
    with pytest.raises(paper.LedgerError, match="changed or damaged"):
        paper.Ledger(f)


def flat(n=375, day=D, px=100.0, skip=(), vol=100000):
    t = x.at(day, 9.25 * 3600)
    return [c.Bar(t + 60 * i, px, px, px, px, vol, t + 60 * i + 65) for i in range(n) if i not in skip]


def sig(day=D, secs=10 * 3600, i="1", s="A"):
    return c.Signal(x.at(day, secs) + 5, s, i, "test")


def play(path, day, signals, bars, p=SURE, facts=FACTS):
    led = paper.Ledger(path)
    paper.trade_day(led, "t", day, signals, c.quotes({"A": bars}), facts, p)
    paper.verify(led)
    return led


def content(led):
    return [(e["kind"], e["day"], e["body"]) for e in led.events]


def test_crash_after_any_line_resumes_to_the_same_ledger(tmp_path):
    bars = flat(vol=700)                                       # small volume, so the exit needs several fills
    whole = play(tmp_path / "w", D, [sig(), sig(secs=12 * 3600, i="2")], bars)
    raw = (tmp_path / "w").read_bytes().splitlines(keepends=True)
    assert sum(k == "fill" for k, *_ in content(whole)) >= 4
    for n in range(len(raw)):
        for torn in (b"", raw[n][:20]):                        # stopped between lines, and in the middle of a line
            f = tmp_path / "x"
            f.write_bytes(b"".join(raw[:n]) + torn)
            assert content(play(f, D, [sig(), sig(secs=12 * 3600, i="2")], bars)) == content(whole)


def test_partial_exit_is_booked_share_by_share(tmp_path):
    bars = [b._replace(volume=200) if i > 60 else b for i, b in enumerate(flat())]     # 2 shares a minute can be sold
    led = play(tmp_path / "l", D, [sig()], bars)
    sells = [e["body"]["qty"] for e in led.events if e["kind"] == "fill" and e["body"]["side"] == "sell"]
    assert sells == [2] * 9 + [1] and led.state()["squared_off"]


def test_changed_inputs_during_recovery_are_refused(tmp_path):
    play(tmp_path / "l", D, [sig()], flat())
    f = tmp_path / "l"
    f.write_bytes(b"".join(f.read_bytes().splitlines(keepends=True)[:3]))
    with pytest.raises(paper.LedgerError, match="inputs or code changed"):
        play(f, D, [sig()], flat(px=101.0))


def test_forged_line_and_long_unfinished_line(tmp_path):
    f = tmp_path / "l"
    led = play(f, D, [sig()], flat())
    raw = f.read_bytes().splitlines(keepends=True)
    e = json.loads(raw[2])
    e["at"] = "2020-01-01T00:00:00+05:30"
    e["hash"] = paper._hash(e)                                 # consistent in itself, but the next line still names the old hash
    f.write_bytes(b"".join(raw[:2]) + json.dumps(e).encode() + b"\n" + b"".join(raw[3:]))
    with pytest.raises(paper.LedgerError, match="line 4 was changed"):
        paper.Ledger(f)
    f.write_bytes(b"".join(raw) + b"x" * 5000)                 # longer than whatever is written next
    again = paper.Ledger(f)
    again.emit("holiday", "2025-01-07")
    assert len(paper.Ledger(f).events) == len(led.events) + 1 and not paper.Ledger(f).torn


def test_a_second_writer_is_refused(tmp_path):
    play(tmp_path / "l", D, [], flat())
    a, b = paper.Ledger(tmp_path / "l"), paper.Ledger(tmp_path / "l")
    a.emit("holiday", "2025-01-07")
    with pytest.raises(paper.LedgerError, match="another program"):
        b.emit("holiday", "2025-01-07")


def test_missing_prices_never_erase_a_position(tmp_path):
    f = tmp_path / "l"
    led = play(f, D, [sig()], flat(n=60))                      # the feed dies at 10:15
    s = led.state()
    assert not s["squared_off"] and s["positions"][0]["qty"] == 19 and any("NOT squared off" in p for p in paper.problems(led, D + 1))
    paper.note_gaps(led, D, D + 2, None)
    assert led.events[-1]["kind"] == "missed" and led.events[-1]["body"]["held"] == ["A"]
    led = paper.Ledger(f)                                      # stopped right there: the runner notes the gap again, then goes on
    paper.note_gaps(led, D, D + 2, None)
    paper.trade_day(led, "t", D + 2, [sig(D + 2, i="2")], c.quotes({"A": []}), FACTS | dict(coverage=0.0), SURE)       # no price all day
    paper.verify(led)
    assert led.state()["positions"][0]["qty"] == 19 and led.state()["equity"] == s["equity"]
    assert next(e["body"]["outcome"] for e in reversed(led.events) if e["kind"] == "signal").startswith("blocked")
    led = play(f, D + 3, [], flat(day=D + 3))                  # prices return: sold at once, with delivery charges
    s = led.state()
    assert s["squared_off"] and not s["positions"] and led.events[-2]["body"]["fees"] > 15.34


def test_drawdown_stop_survives_the_night_and_loss_is_bounded(tmp_path):
    crash = [b if i < 50 else b._replace(open=85, high=85, low=85, close=85) for i, b in enumerate(flat())]
    led = play(tmp_path / "l", D, [sig()], crash)
    s = led.state()
    assert s["killed"] == "max drawdown" and s["squared_off"] and s["equity"] < 1800 and any("drawdown stop" in p for p in paper.problems(led, D + 1))
    led = play(tmp_path / "l", D + 1, [sig(D + 1, i="2")], flat(day=D + 1))
    assert led.events[-2]["body"]["outcome"] == "blocked: kill switch" and led.state()["cash"] == s["cash"]


def test_stale_prices_block_entries_and_low_coverage_alerts(tmp_path):
    led = play(tmp_path / "l", D, [sig()], flat(skip=range(35, 60)), facts=FACTS | dict(coverage=.9))
    assert [e["body"]["outcome"] for e in led.events if e["kind"] == "signal"] == ["blocked: no fresh quote"]
    assert any("90%" in p for p in paper.problems(led, D + 1))


def test_impossible_books_are_caught():
    fill = lambda side, qty, value, o="1", ts=1: dict(kind="fill", day="d", body=dict(order=o, ts=ts, symbol="A", side=side, qty=qty, value=value, fee=1))  # noqa: E731
    for bad in ([fill("buy", 1, 2000)], [fill("sell", 1, 10)], [fill("buy", 1, 10), fill("buy", 1, 10)], [fill("buy", 0, 0)]):
        with pytest.raises(paper.LedgerError):
            paper.rebuild(bad, 2000.0)
    assert paper.rebuild([fill("buy", 2, 100), fill("sell", 1, 60, "2")], 2000.0) == (1958.0, {"A": 1})


def test_gaps_holidays_and_days_nobody_ran(tmp_path):
    led = play(tmp_path / "l", D, [], flat())
    paper.note_gaps(led, D, D + 7, ["2025-01-08"])             # calendar: only Wednesday was a session
    assert [(e["kind"], e["day"]) for e in led.events[-4:]] == [("holiday", "2025-01-07"), ("missed", "2025-01-08"), ("holiday", "2025-01-09"),
                                                                ("holiday", "2025-01-10")]
    fresh = play(tmp_path / "m", D, [], flat())
    assert paper.problems(fresh, D + 1) == [] and "2 weekdays missing" in paper.problems(fresh, D + 3)[0]


def test_a_session_still_running_is_not_traded(made, tmp_path, monkeypatch):
    bars = c.load_inputs(made)[0]
    noon = max(b[-1].start for b in bars.values()) - 3 * 3600  # the last day is only half over; the loader sees the same clock
    monkeypatch.setattr(c, "load_bars", lambda *a, **k: ({s: [b for b in v if b.start + 60 <= noon] for s, v in bars.items()}, {}))
    got = paper.run(made, tmp_path, now=noon)
    assert all(sum(e["kind"] == "close" for e in led.events) == 3 for led in got.values())


def test_command_line_reports_alerts_with_exit_code(made, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["paper.py", "run", "--inputs", str(made), "--ledger", str(tmp_path)])
    assert paper.main() == 2 and "not run since 2025-01-09" in capsys.readouterr().out        # the made-up days are long past
    monkeypatch.setattr(sys, "argv", ["paper.py", "check", "--ledger", str(tmp_path)])
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    assert paper.main() == 2 and "::warning::" in capsys.readouterr().out


# ---------- outside check of the live run ----------
def book(net=-5.0, trades=(-5.0,), open_=()):
    return dict(net=net, trades=[dict(net=t) for t in trades], still_open=list(open_))


def test_live_run_check_finds_every_kind_of_problem():
    ai = dict(calls=9, quota_errors=0, timeouts=2, invalid=0, errors=0)
    day = lambda rules=None, model=None: dict(rules=rules or book(), ai=model or book(0, ()), health=dict(ai=ai))  # noqa: E731
    days = {"2026-12-28": day(), "2026-12-30": day(book(9)), "2026-12-31": day(book(-1, (), [dict(qty=1, bid=99, avg=100)]))}
    runs = {k: ("success", "good") for k in ("2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31")} | {"2027-01-01": ("failure", "bad")}
    rows = live.check(runs, days, {"2026-12-29": "HTTP 429"}, lambda sha: sha == "good", date(2027, 1, 5))
    got = {d: (" ".join(n), ok) for d, n, ok in rows}
    assert got["2026-12-28"][1] and "2 of 9 AI calls failed" in got["2026-12-28"][0]
    for d, words in {"2026-12-29": "HTTP 429", "2026-12-30": "do not add up", "2026-12-31": "left open", "2027-01-01": "NOT the frozen code", "2027-01-04": "no scheduled run"}.items():
        assert words in got[d][0] and not got[d][1]
    assert len(rows) == 6 and live.check({}, {}, {}, None, date(2026, 12, 26)) == []
