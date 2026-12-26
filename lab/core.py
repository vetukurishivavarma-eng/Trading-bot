"""Domain types, news intake (dedupe/staleness) and the deterministic rules baseline."""
import hashlib
import json
import math
import re
from collections import deque
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
OPEN_S, CLOSE_S = 9 * 3600 + 15 * 60, 15 * 3600 + 30 * 60


def ist_day(ts):
    return int((ts + 19800) // 86400)


def ist_secs(ts):
    return (ts + 19800) % 86400


def market_open(ts):
    # Exchange holidays need no table: with no quotes on a holiday nothing can fill.
    return (ist_day(ts) + 3) % 7 < 5 and OPEN_S <= ist_secs(ts) < CLOSE_S


def iso(ts):
    return datetime.fromtimestamp(ts, IST).isoformat(timespec="milliseconds") if ts is not None else None


@dataclass(frozen=True, slots=True)
class News:
    id: str
    source: str
    headline: str
    published: float | None      # None = source gave no usable time
    received: float              # when WE could first have acted on it
    feed: str = "synthetic"      # synthetic | historical | live
    precision: str = "second"    # "day" when the source only gives a date
    link: str = ""


@dataclass(frozen=True, slots=True)
class Quote:
    symbol: str
    ts: float                    # exchange/bar-close time
    available: float             # when we could first see it (>= ts)
    bid: float
    ask: float
    bid_qty: int
    ask_qty: int
    volume: int = 0
    feed: str = "synthetic"      # synthetic | historical | delayed | live


@dataclass(frozen=True, slots=True)
class Decision:
    event_id: str
    engine: str                  # who really decided: "rules" or "ai:<model>"; never blurred
    ts: float
    symbol: str | None = None
    direction: int = 0           # +1 enter, -1 exit an existing long, 0 abstain
    confidence: float = 0.0
    event_type: str = "none"
    evidence: str = ""
    reason: str = ""


@dataclass(frozen=True)
class Params:
    # strategy (tuned on train/validation, then frozen)
    min_conf: float = 0.6
    hold_min: float = 45
    stop_bps: float = 60
    target_bps: float = 120
    max_runup_bps: float = 40    # skip if price already moved this far since publication
    max_spread_bps: float = 20
    # simulator
    cash: float = 1_000_000.0
    position_pct: float = 0.10
    max_positions: int = 5
    daily_loss: float = 0.02
    max_drawdown: float = 0.10
    decision_latency: float = 0.10
    order_latency: float = 0.25
    slip_bps: float = 2.0
    fill_prob: float = 0.90
    participation: float = 0.20  # max share of displayed size we may take
    order_ttl: float = 180
    quote_max_age: float = 180
    square_off: float = 15 * 3600 + 15 * 60
    intraday: bool = True
    # intake
    stale_after: float = 600

    def with_(self, **kw):
        return replace(self, **kw)

    def hash(self):
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True).encode()).hexdigest()[:16]


def bad_ohlcv(o, h, l, c, v):
    """Why these numbers cannot be a real bar, or "". Every price loader uses this one check."""
    if not all(map(math.isfinite, (o, h, l, c, v))):
        return "not a number"
    if not 0 < l <= min(o, c) <= max(o, c) <= h or v < 0:
        return "impossible OHLCV"
    return ""


def without_publisher(headline, publisher):
    """'Infosys wins order - Mint' -> 'Infosys wins order'. Otherwise one story from two papers looks like two events."""
    tail = f" - {publisher}"
    return headline[:-len(tail)].rstrip() if publisher and headline.endswith(tail) else headline


# ---------- entity map ----------
SYNTHETIC = {"SYNALPHA": ["alpha synthetics"], "SYNBETA": ["beta motors demo"], "SYNGAMMA": ["gamma pharma demo"],
             "SYNDELTA": ["delta infra demo"], "SYNOMEGA": ["omega bank demo"], "SYNSIGMA": ["sigma power demo"]}
# Small hand-made large-cap sample, NOT a point-in-time index: any history run on it has survivorship bias.
REAL = {
    "RELIANCE": ["reliance industries"], "TCS": ["tata consultancy services", "tcs"], "INFY": ["infosys"],
    "HDFCBANK": ["hdfc bank"], "ICICIBANK": ["icici bank"], "SBIN": ["state bank of india"],
    "AXISBANK": ["axis bank"], "KOTAKBANK": ["kotak mahindra bank"], "INDUSINDBK": ["indusind bank"],
    "BHARTIARTL": ["bharti airtel"], "ITC": ["itc limited", "itc ltd"], "LT": ["larsen & toubro", "larsen and toubro"],
    "HINDUNILVR": ["hindustan unilever"], "SUNPHARMA": ["sun pharma", "sun pharmaceutical"], "WIPRO": ["wipro"],
    "HCLTECH": ["hcl technologies", "hcltech"], "MARUTI": ["maruti suzuki"], "TITAN": ["titan company"],
    "BAJFINANCE": ["bajaj finance"], "NTPC": ["ntpc"], "TATASTEEL": ["tata steel"], "CIPLA": ["cipla"],
    "ADANIENT": ["adani enterprises"], "ADANIPORTS": ["adani ports"], "ASIANPAINT": ["asian paints"],
}
ALIASES = {a: s for d in (SYNTHETIC, REAL) for s, al in d.items() for a in al}
_ENTITY = re.compile(r"\b(" + "|".join(sorted(map(re.escape, ALIASES), key=len, reverse=True)) + r")\b")


def find_symbols(headline):
    return sorted({ALIASES[m] for m in _ENTITY.findall(headline.lower())})


# ---------- rules baseline ----------
RULES = [(re.compile(p), t, d, c) for p, t, d, c in [
    (r"\b(wins?|bags?|secures?|receives?) (?:\S+ ){0,4}(?:order|contract)s?\b", "order_win", 1, 0.8),
    (r"\b(announces?|approves?) (?:\S+ ){0,3}buyback\b", "buyback", 1, 0.85),
    (r"\b(profit|revenue|earnings)\b.*\b(beats?|surges?|jumps?|above estimates)\b", "results_beat", 1, 0.75),
    (r"\bupgraded? (?:\S+ ){0,3}(?:to|by)\b", "upgrade", 1, 0.6),
    (r"\b(profit|revenue|earnings)\b.*\b(miss(?:es)?|falls?|slumps?|below estimates)\b", "results_miss", -1, 0.75),
    (r"\b(fraud|forensic audit|money laundering|penalty|barred|debarred|raids?)\b", "legal_regulatory", -1, 0.85),
    (r"\bdowngraded? (?:\S+ ){0,3}(?:to|by)\b", "downgrade", -1, 0.6),
    (r"\b(resigns?|steps down)\b", "management_exit", -1, 0.65),
]]
# "Receives GST order" / "NCLT order" is a ruling or a tax demand, not business won.
_RULING = re.compile(r"\b(nclt|nclat|gst|tax|court|tribunal|itat|cestat|sebi|rbi|demand(?:ing)?|merger|amalgamation|certified|"
                     r"arbitration|assessment|adjudication|penalty|show cause|regulatory)\b")
_HEDGE = re.compile(r"\b(denies|denied|not|no|never|rumou?rs?|may|might|could|unconfirmed|cancel(?:s|led)?)\b|\?")


def order_problem(headline):
    """Why an "order win" headline is not one, or "". Shared by the rules and the AI check."""
    text = headline.lower()
    if _RULING.search(text):
        return "order is a ruling or tax matter, not business won"
    # The known company must be the winner, i.e. named before the verb ("X wins order from Wipro" is not Wipro's win).
    verb, who = RULES[0][0].search(text), _ENTITY.search(text)
    return "company is not the one winning the order" if verb and who and who.start() > verb.start() else ""


def rules_decide(news, symbols, ts, name="rules"):
    def out(direction=0, conf=0.0, etype="none", ev="", why=""):
        return Decision(news.id, name, ts, symbols[0] if len(symbols) == 1 else None, direction, conf, etype, ev, why)
    if len(symbols) != 1:
        return out(why="no known company" if not symbols else "ambiguous: several companies")
    text = news.headline.lower()
    if h := _HEDGE.search(text):
        return out(ev=h.group(0), why="hedged, negated or unconfirmed wording")
    hits = [(m.group(0), t, d, c) for r, t, d, c in RULES if (m := r.search(text))]
    if not hits:
        return out(why="no rule matched")
    if any(h[1] == "order_win" for h in hits):
        if why := order_problem(text):
            hits = [h for h in hits if h[1] != "order_win"]
            if not hits:
                return out(why=why)
    if len({h[2] for h in hits}) > 1:
        return out(why="conflicting signals")
    ev, etype, d, c = max(hits, key=lambda h: h[3])
    return out(d, c, etype, ev, f"rule {etype}")


# ---------- intake ----------
_WORD = re.compile(r"[a-z0-9]+")
_NOISE = {"breaking", "update", "alert", "the", "a", "an", "of", "for"}


class Intake:
    """Classifies each item: ok | duplicate | stale | bad_timestamp."""

    def __init__(self, stale_after=600, memory=300):
        self.stale_after = stale_after
        self.seen = deque(maxlen=memory)  # ponytail: linear scan of 300, index by symbol if feeds get busy
        self.ids = deque(maxlen=5000)
        self.idset = set()

    def check(self, n, symbols):
        toks = frozenset(_WORD.findall(n.headline.lower())) - _NOISE
        nums = frozenset(t for t in toks if t.isdigit())
        dup = n.id in self.idset or any(
            s == symbols and u == nums and len(toks & t) >= 0.8 * len(toks | t) for t, u, s in self.seen)
        if n.id not in self.idset:
            if len(self.ids) == self.ids.maxlen:
                self.idset.discard(self.ids[0])
            self.ids.append(n.id)
            self.idset.add(n.id)
        if dup:
            return "duplicate"
        self.seen.append((toks, nums, symbols))
        if n.published is None or n.published > n.received + 300:
            return "bad_timestamp"
        if n.precision == "day":  # only a date: exact age unknowable, so require the same IST day
            return "ok" if ist_day(n.published) == ist_day(n.received) else "stale"
        return "stale" if n.received - n.published > self.stale_after else "ok"
