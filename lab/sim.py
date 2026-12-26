"""Paper-trading simulator: long-only virtual ledger. There is no broker code anywhere in this project."""
import random
from collections import Counter, deque
from dataclasses import dataclass

from .core import Params, iso, ist_day, ist_secs, market_open


def fees(side, value, delivery=False):
    """Zerodha NSE equity schedule read 2026-12-26 (zerodha.com/charges). Statutory rounding ignored."""
    brokerage = 0.0 if delivery else min(20.0, value * 0.0003)
    txn, sebi = value * 0.0000307, value * 0.000001
    stt = value * 0.001 if delivery else (value * 0.00025 if side == "sell" else 0.0)
    stamp = value * (0.00015 if delivery else 0.00003) if side == "buy" else 0.0
    dp = 15.34 if delivery and side == "sell" else 0.0
    return brokerage + txn + sebi + 0.18 * (brokerage + txn + sebi) + stt + stamp + dp


@dataclass(slots=True)
class Order:
    id: str
    event_id: str
    symbol: str
    side: str
    created: float
    arrives: float     # reaches the simulated exchange after decision + order latency
    reason: str


@dataclass(slots=True)
class Position:
    symbol: str
    event_id: str
    qty: int
    bought: int
    cost: float        # total paid, excluding fees
    fees: float
    entry_ts: float
    proceeds: float = 0.0
    exiting: bool = False

    @property
    def avg(self):
        return self.cost / self.bought


class Engine:
    def __init__(self, params=None, name="rules", feed="synthetic", seed=0, curve_every=900):
        self.p = params or Params()
        self.name, self.feed, self.seed, self.curve_every = name, feed, seed, curve_every
        self.cash = self.peak = self.day_start = self.p.cash
        self.realized = self.max_dd = self.turnover = self.fees_paid = 0.0
        self.quotes, self.hist = {}, {}
        self.positions, self.pending = {}, {}
        self.seen_orders = set()
        self.trades, self.curve = deque(maxlen=20000), deque(maxlen=20000)
        self.fills = []              # every simulated execution, so that a ledger can be rebuilt and checked without this class
        self.counts = Counter()
        self.killed = None
        self.day = None
        self.halted_day = None
        self._n = 0

    # ---- valuation (marked at the bid, i.e. what a sale would get) ----
    def equity(self):
        return self.cash + sum(p.qty * self.quotes[s].bid for s, p in self.positions.items())

    def _mark(self, ts):
        eq = self.equity()
        self.peak = max(self.peak, eq)
        dd = 1 - eq / self.peak
        self.max_dd = max(self.max_dd, dd)
        if not self.curve or ts - self.curve[-1][0] >= self.curve_every:
            self.curve.append((ts, round(eq, 2)))
        if dd >= self.p.max_drawdown and not self.killed:
            self.kill(ts, "max drawdown")
        if eq <= self.day_start * (1 - self.p.daily_loss) and self.halted_day != self.day:
            self.halted_day = self.day
            self.counts["daily_loss_halts"] += 1

    # ---- orders ----
    def _order(self, symbol, side, event_id, ts, reason):
        self._n += 1
        self.pending[symbol] = Order(f"{self.name}-{self._n}", event_id, symbol, side, ts,
                                     ts + self.p.order_latency, reason)

    def _exit(self, pos, ts, reason):
        if not pos.exiting:
            pos.exiting = True
            self._order(pos.symbol, "sell", pos.event_id, ts, reason)

    def kill(self, ts, reason="manual"):
        """Cancel entries, flatten positions, refuse new entries."""
        self.killed = reason
        for s in [s for s, o in self.pending.items() if o.side == "buy"]:
            del self.pending[s]
        for pos in self.positions.values():
            self._exit(pos, ts, f"kill switch: {reason}")

    def submit(self, d, published=None, gate=True):
        """Turn a decision into a simulated order, or say why not. Uses only quotes already available."""
        status = self._submit(d, published, gate)
        self.counts[status] += 1
        return status

    def _submit(self, d, published, gate):
        p = self.p
        if d.direction == 0 or d.symbol is None:
            return "abstain"
        if d.confidence < p.min_conf:
            return "low confidence"
        pos = self.positions.get(d.symbol)
        if d.direction < 0:
            if pos and not pos.exiting:
                self._exit(pos, d.ts, f"negative news: {d.event_type}")
                return "exit ordered"
            o = self.pending.get(d.symbol)
            if o and o.side == "buy":
                del self.pending[d.symbol]
                return "entry cancelled"
            return "nothing to sell (long-only)"
        if self.killed:
            return "blocked: kill switch"
        if (d.event_id, d.symbol) in self.seen_orders:
            return "blocked: duplicate order"
        if pos or d.symbol in self.pending:
            return "blocked: already in symbol"
        arrives = d.ts + p.order_latency
        if not market_open(arrives) or p.intraday and ist_secs(arrives) >= p.square_off:
            return "blocked: market closed"
        q = self.quotes.get(d.symbol)
        if q is None or d.ts - q.ts > p.quote_max_age:
            return "blocked: no fresh quote"
        if self.halted_day == ist_day(d.ts):
            return "blocked: daily loss limit"
        if len(self.positions) + sum(o.side == "buy" for o in self.pending.values()) >= p.max_positions:
            return "blocked: position limit"
        if gate:
            mid = (q.bid + q.ask) / 2
            if (q.ask - q.bid) / mid * 1e4 > p.max_spread_bps:
                return "gate: spread too wide"
            ref = next((m for t, m in reversed(self.hist[d.symbol]) if t <= (published or d.ts)), None)
            if ref is None:
                return "gate: no reference price"
            if (mid / ref - 1) * 1e4 > p.max_runup_bps:
                return "gate: move already happened"
        self.seen_orders.add((d.event_id, d.symbol))
        self._order(d.symbol, "buy", d.event_id, d.ts, d.event_type)
        return "entry ordered"

    # ---- market data ----
    def on_quote(self, q):
        last = self.quotes.get(q.symbol)
        if not (0 < q.bid <= q.ask) or q.available < q.ts or last and q.ts <= last.ts:
            self.counts["bad_quotes"] += 1
            return
        self.quotes[q.symbol] = q
        self.hist.setdefault(q.symbol, deque(maxlen=45)).append((q.available, (q.bid + q.ask) / 2))
        day = ist_day(q.ts)
        if day != self.day:
            self.day, self.day_start = day, self.equity()
        # A quote may fill an order only if it was *generated* after the order arrived.
        o = self.pending.get(q.symbol)
        if o and q.ts >= o.arrives and market_open(q.ts):
            self._try_fill(o, q)
            self._mark(q.available)
        if self.positions or not self.curve or q.available - self.curve[-1][0] >= self.curve_every:
            self._mark(q.available)  # flat book: equity cannot change, so skip the work
        pos = self.positions.get(q.symbol)
        if pos and not pos.exiting:
            move = (q.bid / pos.avg - 1) * 1e4
            why = ("kill switch" if self.killed else
                   "stop loss" if move <= -self.p.stop_bps else
                   "target" if move >= self.p.target_bps else
                   "time exit" if q.ts - pos.entry_ts >= self.p.hold_min * 60 else
                   "square-off" if self.p.intraday and (ist_secs(q.ts) >= self.p.square_off
                                                        or ist_day(pos.entry_ts) != day) else None)
            if why:
                self._exit(pos, q.available, why)

    def _try_fill(self, o, q):
        p = self.p
        if o.side == "buy" and q.ts - o.arrives > p.order_ttl:
            del self.pending[o.symbol]
            self.counts["orders_expired"] += 1
            return
        # Seeded per order+quote: uncertain but reproducible, and independent of other strategies.
        if random.Random(f"{self.seed}|{o.event_id}|{o.side}|{q.ts}").random() > p.fill_prob:
            self.counts["fill_misses"] += 1
            return
        if o.side == "buy":
            px = q.ask * (1 + p.slip_bps / 1e4)
            budget = min(self.equity() * p.position_pct, self.cash / 1.005)  # 0.5% headroom for fees
            qty = min(int(budget / px), int(q.ask_qty * p.participation))
            del self.pending[o.symbol]
            if qty < 1:
                self.counts["orders_unfillable"] += 1
                return
            value, fee = qty * px, fees("buy", qty * px)
            self.cash -= value + fee
            self.positions[o.symbol] = Position(o.symbol, o.event_id, qty, qty, value, fee, q.ts)
        else:
            pos = self.positions[o.symbol]
            qty = min(pos.qty, int(q.bid_qty * p.participation))
            if qty < 1:
                return
            px = q.bid * (1 - p.slip_bps / 1e4)
            value = qty * px
            delivery = ist_day(pos.entry_ts) != ist_day(q.ts)
            fee = fees("sell", value, delivery)
            if delivery:  # bought at intraday rates; true up that slice to delivery rates
                part = pos.cost * qty / pos.bought
                fee += max(0.0, fees("buy", part, True) - fees("buy", part))
            self.cash += value - fee
            pos.qty -= qty
            pos.proceeds += value
            pos.fees += fee
            if pos.qty == 0:
                del self.pending[o.symbol], self.positions[o.symbol]
                net = pos.proceeds - pos.cost - pos.fees
                self.realized += net
                self.trades.append(dict(
                    symbol=o.symbol, event_id=o.event_id, qty=pos.bought, entry_ts=pos.entry_ts, exit_ts=q.ts,
                    entry=round(pos.avg, 4), exit=round(pos.proceeds / pos.bought, 4),
                    gross=round(pos.proceeds - pos.cost, 2), fees=round(pos.fees, 2), net=round(net, 2),
                    reason=o.reason))
        self.fills.append(dict(order=o.id, event=o.event_id, symbol=o.symbol, side=o.side, ts=q.ts, qty=qty, value=value, fee=fee, reason=o.reason))
        self.fees_paid += fee
        self.turnover += value
        self.counts["fills"] += 1

    def snapshot(self):
        eq = self.equity()
        curve = list(self.curve)
        if curve and self.quotes:
            curve.append((max(q.available for q in self.quotes.values()), round(eq, 2)))
        return dict(
            name=self.name, feed=self.feed, start_cash=self.p.cash, cash=round(self.cash, 2), equity=round(eq, 2),
            realized=round(self.realized, 2), unrealized=round(eq - self.p.cash - self.realized, 2),
            max_drawdown=self.max_dd, drawdown=1 - eq / self.peak, fees=round(self.fees_paid, 2),
            killed=self.killed, counts=dict(self.counts), curve=curve,
            positions=[dict(symbol=p.symbol, qty=p.qty, avg=round(p.avg, 2), bid=self.quotes[p.symbol].bid,
                            since=iso(p.entry_ts)) for p in self.positions.values()],
            trades=list(self.trades))
