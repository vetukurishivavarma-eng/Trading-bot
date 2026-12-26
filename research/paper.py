"""A continuing INR 2,000 paper account per strategy, on supplied files, with a ledger that survives crashes. No broker code.

  python research/paper.py run --inputs DIR [--ledger DIR]    trade every finished day that is not in the ledger yet
  python research/paper.py check [--ledger DIR]               verify the ledgers, list alerts and days nobody ran

Each ledger is append-only and every line carries the hash of the one before. A day is a pure function of the previous close and that
day's files, so after a crash the day is simply played again: lines already written must come out identical, and only the rest is added.
Running twice therefore changes nothing, and changed inputs are caught. Exit code 2 means there is an alert to read.

This account stops for good at a 10% drawdown. The study in candles.py ignores that stop, so its averages are not biased by it.
"""
import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "research")]
import candles as c  # noqa: E402
import inputs  # noqa: E402
from lab.core import IST, Quote, ist_day, iso  # noqa: E402
from lab.sim import Engine, Position  # noqa: E402

START, GOOD_COVERAGE = "0" * 64, 0.95
date = lambda d: iso(d * 86400)[:10]  # noqa: E731


class LedgerError(RuntimeError):
    pass


def _hash(e):
    return hashlib.sha256(json.dumps({k: v for k, v in e.items() if k != "hash"}, sort_keys=True).encode()).hexdigest()


class Ledger:
    def __init__(self, path):
        self.path, self.events, self.size, raw = Path(path), [], 0, b""
        if self.path.exists():
            raw = self.path.read_bytes()
        self.size = raw.rfind(b"\n") + 1              # a last line without its newline was never finished: ignore it
        prev = START
        for n, line in enumerate(raw[:self.size].splitlines()):
            try:
                e = json.loads(line)
                ok = e["n"] == n and e["prev"] == prev and e["hash"] == _hash(e)
            except (ValueError, KeyError, TypeError):
                ok = False
            if not ok:
                raise LedgerError(f"{self.path.name}: line {n + 1} was changed or damaged")
            self.events.append(e)
            prev = e["hash"]
        closes = [i for i, e in enumerate(self.events) if e["kind"] == "close"]
        self.at = closes[-1] + 1 if closes else 0      # anything later belongs to a day that did not finish
        self.torn = len(raw) > self.size

    def state(self):
        return next((e["body"] for e in reversed(self.events[:self.at]) if e["kind"] == "close"), None)

    def emit(self, kind, day, **body):
        body = json.loads(json.dumps(body))
        if self.at < len(self.events):                 # replaying an unfinished day
            old = self.events[self.at]
            if (old["kind"], old["day"], old["body"]) != (kind, day, body):
                raise LedgerError(f"{self.path.name}: replaying {day} gives a different {kind} at line {self.at + 1}; inputs or code changed")
            self.at += 1
            return
        e = dict(n=len(self.events), kind=kind, day=day, body=body, at=datetime.now(IST).isoformat(timespec="seconds"),
                 prev=self.events[-1]["hash"] if self.events else START)
        e["hash"] = _hash(e)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "r+b" if self.path.exists() else "w+b") as f:
            if not self.torn and f.seek(0, 2) != self.size:
                raise LedgerError(f"{self.path.name}: another program is writing to this ledger")
            f.truncate(self.size)
            f.seek(self.size)
            f.write(json.dumps(e).encode() + b"\n")
            f.flush()
            os.fsync(f.fileno())
            self.size = f.tell()
        self.torn = False
        self.events.append(e)
        self.at += 1


def rebuild(events, cash):
    """Cash and shares from the fills alone, without the engine. Raises on anything a cash account cannot do."""
    held, seen = {}, set()
    for e in events:
        if e["kind"] != "fill":
            continue
        f, key = e["body"], (e["day"], e["body"]["order"], e["body"]["ts"])
        if key in seen:
            raise LedgerError(f"the same fill is booked twice: {key}")
        seen.add(key)
        sign = 1 if f["side"] == "buy" else -1
        cash -= sign * f["value"] + f["fee"]
        held[f["symbol"]] = held.get(f["symbol"], 0) + sign * f["qty"]
        if cash < -1e-6 or held[f["symbol"]] < 0 or f["qty"] < 1:
            raise LedgerError(f"impossible after {f['order']}: cash {cash:.2f}, {f['symbol']} {held[f['symbol']]}")
    return cash, {s: q for s, q in held.items() if q}


def verify(led, start=c.BASE.cash):
    """Every close must match the fills before it."""
    for i, e in enumerate(led.events):
        if e["kind"] == "close":
            cash, held = rebuild(led.events[:i], start)
            b = e["body"]
            if abs(cash - b["cash"]) > 1e-6 or held != {p["symbol"]: p["qty"] for p in b["positions"]}:
                raise LedgerError(f"{led.path.name}: the close of {e['day']} does not match its fills")


def restore(state, name, p):
    eng = Engine(p, name, "historical")
    if state:
        eng.cash, eng.peak, eng.killed = state["cash"], state["peak"], state["killed"]
        for x in state["positions"]:
            q = x["last"]                              # the last known price keeps the position in the accounts; it can never fill an order
            eng.positions[x["symbol"]] = Position(**{k: v for k, v in x.items() if k != "last"})
            eng.quotes[x["symbol"]] = Quote(x["symbol"], q["ts"], q["ts"], q["bid"], q["ask"], 0, 0)
        eng.day_start = eng.equity()
    return eng


def trade_day(led, name, day, signals, qs, facts, p=c.BASE):
    """Play one day in the order things became known, then reconcile and close it."""
    d, eng = date(day), restore(led.state(), name, p)
    eng.seen_orders = {(e["body"]["event"], e["body"]["symbol"]) for e in led.events[:led.at] if e["kind"] == "fill" and e["body"]["side"] == "buy"}
    carried, was_killed, fills, trades = sorted(eng.positions), eng.killed, 0, 0
    led.emit("open", d, cash=eng.cash, carried=carried, **{k: v for k, v in facts.items() if k != "coverage"})
    want = {s.symbol for s in signals} | set(eng.positions)
    items = [(q.available, 0, q.ts, q.symbol, q) for s in want for q in qs.get(s, []) if ist_day(q.ts) == day]
    items += [(s.t, 1, 0, s.id, s) for s in signals]
    for t, kind, _, _, x in sorted(items, key=lambda i: i[:4]):
        if kind:
            status = eng.submit(c.Decision(x.id, name, t + p.decision_latency, x.symbol, 1, 1.0, x.name), gate=False)
            led.emit("signal", d, id=x.id, symbol=x.symbol, t=t, name=x.name, outcome=status)
        else:
            eng.on_quote(x)
        for f in eng.fills[fills:]:
            led.emit("fill", d, **f)
        fills = len(eng.fills)
        for k in list(eng.trades)[trades:]:
            led.emit("trade", d, **k)
        trades = len(eng.trades)
    alerts = []
    if eng.killed and not was_killed:
        alerts.append(f"drawdown stop: {eng.killed}. No new trades from now on")
    for s, x in eng.positions.items():
        alerts.append(f"NOT squared off: {x.qty} {s} still open, last price {iso(eng.quotes[s].ts)}. Kept in the account at that price")
    if facts["coverage"] < GOOD_COVERAGE:
        alerts.append(f"only {facts['coverage']:.0%} of the expected price bars arrived")
    for a in alerts:
        led.emit("alert", d, text=a)
    cash, held = rebuild(led.events[:led.at], c.BASE.cash)
    if abs(cash - eng.cash) > 1e-6 or held != {s: x.qty for s, x in eng.positions.items()}:
        raise LedgerError(f"{d}: engine and ledger disagree")
    eq = eng.equity()
    led.emit("close", d, cash=eng.cash, equity=eq, peak=max(eng.peak, eq), killed=eng.killed, squared_off=not eng.positions, coverage=facts["coverage"],
             positions=[dict(symbol=x.symbol, event_id=x.event_id, qty=x.qty, bought=x.bought, cost=x.cost, fees=x.fees, entry_ts=x.entry_ts,
                             proceeds=x.proceeds, last=dict(ts=eng.quotes[s].ts, bid=eng.quotes[s].bid, ask=eng.quotes[s].ask))
                        for s, x in eng.positions.items()])


def note_gaps(led, last, day, calendar):
    """A weekday without data is written down. Only a supplied calendar can say that it was a holiday."""
    for g in range(last + 1, day):
        if (g + 3) % 7 < 5:
            if calendar and date(g) not in calendar:
                led.emit("holiday", date(g))
            else:
                held = [p["symbol"] for p in (led.state() or {}).get("positions", [])]
                led.emit("missed", date(g), text="session expected but no data" if calendar else "no data: holiday or failure, no calendar supplied", held=held)


def run(folder, out, now=None):
    """-> {strategy: Ledger}. Real files must be recorded live and lie after the freeze."""
    now = now or time.time()
    synthetic = inputs.manifest(folder)["synthetic"]
    reg = c.registration(code=not synthetic)
    commit = inputs.commit()
    if not synthetic and not commit.isalnum() or not synthetic and commit == "unknown":
        raise SystemExit("paper results need committed code")
    bars, news, ctx, m, _ = c.load_inputs(folder, forward=not synthetic)
    market, qs = c.Market(bars, reg["candle_minutes"]), c.quotes(bars, reg["spread_bps"])
    arms, _, _ = c.build_arms(market, news, ctx, reg)
    freeze = 0 if synthetic else ist_day(datetime.fromisoformat(reg["frozen_at"]).timestamp())
    days = [d for d in market.days if d > freeze and now >= d * 86400 - 19800 + 15.75 * 3600]      # never a session still running
    ledgers, facts = {}, {}
    for d in days:
        today = {s: [b for b in bs if ist_day(b.start) == d] for s, bs in bars.items()}
        facts[d] = dict(synthetic=synthetic, registration=reg["hash"], code=inputs.code_hash(), commit=commit,
                        data=hashlib.sha256(repr(sorted(today.items())).encode()).hexdigest()[:16],
                        coverage=sum(map(len, today.values())) / (375 * len(bars)))
    for name, signals in arms.items():
        led = ledgers[name] = Ledger(Path(out) / f"{name.replace(' + ', '_')}.jsonl")
        verify(led)
        opens = [e["body"] for e in led.events if e["kind"] == "open"]
        if any((o["synthetic"], o["registration"]) != (synthetic, reg["hash"]) for o in opens):
            raise LedgerError(f"{led.path.name}: belongs to another registration, or mixes made-up and real data")
        closed = [e["day"] for e in led.events[:led.at] if e["kind"] == "close"]
        for d in days:
            if closed and date(d) <= closed[-1]:
                continue
            if closed:
                note_gaps(led, ist_day(datetime.fromisoformat(closed[-1] + "T12:00:00+05:30").timestamp()), d, m["calendar"])
            trade_day(led, name, d, [s for s in signals if ist_day(s.t) == d], qs, facts[d])
            closed.append(date(d))
        verify(led)
    return ledgers


def problems(led, today):
    """Everything a person should look at."""
    out = [f"{e['day']}: {e['kind']} {e['body']['text']}" for e in led.events if e["kind"] in ("alert", "missed")]
    if led.at < len(led.events) or led.torn:
        out.append("the last day did not finish: run again to complete it")
    closed = [e["day"] for e in led.events if e["kind"] == "close"]
    if closed:
        last = ist_day(datetime.fromisoformat(closed[-1] + "T12:00:00+05:30").timestamp())
        if late := [date(g) for g in range(last + 1, today) if (g + 3) % 7 < 5]:
            out.append(f"not run since {closed[-1]}: {len(late)} weekdays missing")
    return out


def main():
    a = argparse.ArgumentParser()
    a.add_argument("what", choices=("run", "check"))
    a.add_argument("--inputs")
    a.add_argument("--ledger", default=str(c.PAPER))
    o = a.parse_args()
    if (o.what == "run") != bool(o.inputs):
        a.error("run needs --inputs; check takes none")
    if o.what == "run":
        ledgers = run(o.inputs, o.ledger)
    else:
        ledgers = {p.stem: Ledger(p) for p in sorted(Path(o.ledger).glob("*.jsonl"))}
        for led in ledgers.values():
            verify(led)
    if not ledgers:
        raise SystemExit("no ledgers found")
    bad = 0
    for name, led in ledgers.items():
        s, n = led.state(), sum(e["kind"] == "trade" for e in led.events)
        print(f"{name}: {f'equity {s['equity']:.2f}' if s else 'no finished day'}, {n} trades, reconciled{', STOPPED: ' + s['killed'] if s and s['killed'] else ''}")
        for x in problems(led, ist_day(time.time())):
            bad += 1
            print(("::warning::" if os.getenv("GITHUB_ACTIONS") else "  ! ") + f"{name}: {x}")
    return 2 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
