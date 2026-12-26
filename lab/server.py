"""One process: dashboard, live news monitor, synthetic live demo, replay runner."""
import asyncio
import csv
import hmac
import io
import json
import os
import subprocess
import sys
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

import httpx
from fastapi import FastAPI, Header, HTTPException, Response
from fastapi.responses import FileResponse

from . import feeds, fixtures
from .ai import GroqAI
from .core import IST, Decision, News, Params, Quote
from .pipeline import Pipeline, health

ROOT = Path(__file__).resolve().parent.parent
STARTED = time.time()
TOKEN = os.getenv("ADMIN_TOKEN", "")
HOSTED = bool(os.getenv("RENDER"))
LOG = ROOT / "data" / "live_log.jsonl"
# Optional real session: {day, cash, lag_s, news, bars, ai}. Never committed; a hosted copy gets it as a Render secret file.
SESSION = ROOT / "data" / "session.json"
if HOSTED and not SESSION.exists():
    SESSION = Path("/etc/secrets/session.json")


LIVE = os.getenv("LIVE_PRICES") == "yahoo" and not HOSTED and feeds.permitted("Yahoo Finance") and feeds.permitted("Google News")


def small_account(params, cash=2000.0):
    """One full-size slot: 10% of a small account buys almost nothing."""
    return params.with_(cash=float(cash), position_pct=1.0, max_positions=1)


class SavedAI:
    """Replays model answers recorded earlier, so watching a session again spends no quota."""
    enabled = True

    def __init__(self, answers):
        self.answers = answers

    async def decide(self, n, syms, started=None):
        a = self.answers.get(n.id)
        return Decision(n.id, *a) if a else Decision(n.id, "ai", n.received, reason="no AI answer")


def load_session(s):
    """Same bar model as replay.load_bars: visible 1 s after the bar closes, 6 bps spread, size = 5% of volume."""
    items = [(n["published"] + s["lag_s"], 0, News(n["id"], n["source"], n["headline"], n["published"],
              n["published"] + s["lag_s"], "historical")) for n in s["news"]]
    items += [(t + 61, 1, Quote(sym, t + 60, t + 61, c * (1 - 3e-4), c * (1 + 3e-4), v // 20, v // 20, v, "historical"))
              for sym, bars in s["bars"].items() for t, c, v in bars]
    return sorted(items, key=lambda x: x[:2])


class Lab:
    def __init__(self):
        fz = ROOT / "config" / "frozen.json"
        self.params = Params(**json.loads(fz.read_text())["params"]) if fz.exists() else Params()
        self.ai = GroqAI()
        self.prices = feeds.YahooPrices() if LIVE else None
        # Yahoo may lag by up to 15 minutes: accept older quotes, and square off early enough to still fill before the close.
        # Google News shows most headlines 5 to 30 minutes late, so accept that age; the 0.4% run-up gate still applies.
        self.monitor = Pipeline(small_account(self.params).with_(quote_max_age=1200, square_off=15 * 3600.0, stale_after=1800), "monitor",
                                "live news, live Yahoo prices", self.ai) if LIVE else \
            Pipeline(self.params, "monitor", "live news, no price feed", self.ai)
        for e in filter(None, (self.monitor.rules, self.monitor.ai_engine)):
            e.curve_every = 60
        self.live_file = LOG.parent / f"live-{datetime.now(IST):%Y-%m-%d-%H%M}.json"
        self.demo = None
        self.feeds = [feeds.Feed(k, v) for k, v in feeds.FEEDS.items()] if os.getenv("FEEDS", "on") != "off" else []
        if LIVE and self.feeds:
            self.feeds += [feeds.Feed(k, v, 180) for k, v in feeds.COMPANY_FEEDS.items()]
        self.tasks, self.demo_tasks, self.replay = set(), [], None
        self.replay_error = None

    def spawn(self, coro):
        t = asyncio.create_task(coro)
        self.tasks.add(t)
        t.add_done_callback(self.tasks.discard)
        return t

    async def flush(self):
        while True:
            await asyncio.sleep(5)
            self.flush_now()

    def flush_now(self):
        buf = self.monitor.unflushed
        if buf:
            with open(LOG, "a", encoding="utf-8") as f:
                while buf:
                    f.write(json.dumps(buf.popleft()) + "\n")

    def save_live(self):
        """The ledger lives in memory: keep a copy on disk. ponytail: a restart begins a new ledger and a new file."""
        if self.prices and self.prices.quotes:
            tmp = self.live_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.monitor.state() | dict(prices=self.prices.state())), "utf-8")
            tmp.replace(self.live_file)

    async def keep_live(self):
        while True:
            await asyncio.sleep(60)
            self.save_live()

    async def play(self, pipe):
        """One synthetic day through the real pipeline: about 20 seconds of wall time."""
        days = fixtures.trading_days(1)
        news, eff = fixtures.make_news(days, seed=11, per_day=30)
        items = sorted([(n.received, 0, n) for n in news] +
                       [(q.available, 1, q) for q in fixtures.make_quotes(days, eff, True, seed=11)], key=lambda x: x[:2])
        for i, (_, _, item) in enumerate(items):
            pipe.offer(item)
            if i % 12 == 0:
                await asyncio.sleep(0.1)
        await pipe.q.join()
        pipe.counts["finished"] = 1

    def start_session(self):
        s = json.loads(SESSION.read_text("utf-8"))
        for t in self.demo_tasks:
            t.cancel()
        self.demo = Pipeline(small_account(self.params, s["cash"]), "demo", f"historical {s['day']}", SavedAI(s["ai"]) if s["ai"] else None, simulated_time=True)
        for e in filter(None, (self.demo.rules, self.demo.ai_engine)):
            e.curve_every = 60
        self.demo_tasks = [asyncio.create_task(self.demo.run()),
                           asyncio.create_task(self.play_session(self.demo, load_session(s)))]

    async def play_session(self, pipe, items, pace=0.15):
        """A recorded real session, one market minute per `pace` seconds: about a minute in all."""
        last = None
        for ts, kind, item in items:
            if ts // 60 != last:
                last = ts // 60
                await asyncio.sleep(pace)
            pipe.offer(item)
            if kind == 0:  # keep the AI answer in time order with the quotes
                await pipe.q.join()
                if pipe.ai_task:
                    await pipe.ai_task
        await pipe.q.join()
        pipe.counts["finished"] = 1


@asynccontextmanager
async def lifespan(app):
    lab = app.state.lab = Lab()
    LOG.parent.mkdir(exist_ok=True)
    async with httpx.AsyncClient(headers={"User-Agent": "paper-research-rss/1.0"}) as client:
        lab.spawn(lab.monitor.run())
        lab.spawn(lab.flush())
        for f in lab.feeds:
            lab.spawn(f.loop(client, lab.monitor.offer))
        if lab.prices:
            lab.spawn(lab.prices.loop(client, lab.monitor.offer))
            lab.spawn(lab.keep_live())
        if HOSTED and SESSION.exists():  # visitors have no token, so play it once at start
            lab.start_session()
        yield
        running = list(lab.tasks) + lab.demo_tasks
        for t in running:
            t.cancel()
        await asyncio.gather(*running, return_exceptions=True)
        lab.flush_now()
        lab.save_live()


app = FastAPI(title="News Paper Lab", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def headers(request, call_next):
    r = await call_next(request)
    r.headers["Content-Security-Policy"] = ("default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; "
                                            "connect-src 'self' https://raw.githubusercontent.com; "
                                            "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    r.headers["Cache-Control"] = "no-cache"
    return r


def admin(token):
    """The custom header also blocks cross-site form posts. A hosted copy without ADMIN_TOKEN is read-only."""
    if token is None or (HOSTED and not TOKEN) or (TOKEN and not hmac.compare_digest(token.encode(), TOKEN.encode())):
        raise HTTPException(403, "Controls are locked: enter the admin token")


@app.get("/")
def index():
    return FileResponse(ROOT / "lab" / "static" / "index.html")


@app.get("/app.js")
def js():
    return FileResponse(ROOT / "lab" / "static" / "app.js", media_type="text/javascript")


@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/api/results")
def results():
    p = ROOT / "reports" / "results.json"
    if not p.exists():
        raise HTTPException(404, "No replay yet. Run: python -m lab.replay")
    return Response(p.read_bytes(), media_type="application/json")


@app.get("/api/state")
async def state():
    lab = app.state.lab
    return dict(now=time.time(), uptime_s=round(time.time() - STARTED), hosted=HOSTED,
                controls="locked" if HOSTED and not TOKEN else "token" if TOKEN else "open", health=health(),
                feeds=[f.state() for f in lab.feeds], monitor=lab.monitor.state(),
                prices=lab.prices.state() if lab.prices else None,
                demo=lab.demo.state() if lab.demo else None, params=lab.params.hash(),
                ai=dict(enabled=lab.ai.enabled, **lab.ai.stats, used_today=lab.ai.today),
                session=SESSION.exists(), replay="running" if lab.replay and lab.replay.poll() is None else "idle", replay_error=lab.replay_error)


@app.post("/api/kill")
async def kill(x_lab_token: str | None = Header(None)):
    admin(x_lab_token)
    lab = app.state.lab
    lab.monitor.kill(time.time())
    if lab.demo:
        lab.demo.kill(max((q.available for q in lab.demo.rules.quotes.values()), default=0))
    return {"killed": True}


@app.post("/api/resume")
async def resume(x_lab_token: str | None = Header(None)):
    admin(x_lab_token)
    lab = app.state.lab
    for p in filter(None, (lab.monitor, lab.demo)):
        for e in filter(None, (p.rules, p.ai_engine)):
            if e.killed == "manual":  # a drawdown breach is not resumable
                e.killed = None
    return {"killed": lab.monitor.rules.killed}


@app.post("/api/demo")
async def demo(x_lab_token: str | None = Header(None)):
    admin(x_lab_token)
    lab = app.state.lab
    for t in lab.demo_tasks:
        t.cancel()
    lab.demo = Pipeline(lab.params, "demo", "synthetic", simulated_time=True)
    lab.demo_tasks = [asyncio.create_task(lab.demo.run()), asyncio.create_task(lab.play(lab.demo))]
    return {"started": True}


@app.post("/api/session")
async def session(x_lab_token: str | None = Header(None)):
    admin(x_lab_token)
    lab = app.state.lab
    if not SESSION.exists():
        raise HTTPException(404, "No recorded session in data/session.json")
    lab.start_session()
    return {"started": True}


@app.post("/api/replay")
async def replay(x_lab_token: str | None = Header(None)):
    """Runs in a child process so that a long replay cannot add latency to the live path."""
    admin(x_lab_token)
    lab = app.state.lab
    if HOSTED:
        raise HTTPException(409, "Disabled on the 512 MB host; run it locally and commit reports/results.json")
    if lab.replay and lab.replay.poll() is None:
        raise HTTPException(409, "A replay is already running")
    lab.replay_error = None
    lab.replay = subprocess.Popen([sys.executable, "-m", "lab.replay"], cwd=ROOT,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    async def watch():
        while lab.replay.poll() is None:
            await asyncio.sleep(0.5)
        if lab.replay.returncode:
            lab.replay_error = f"Replay failed (exit {lab.replay.returncode}). Run python -m lab.replay to see why."
    lab.spawn(watch())
    return {"started": True}


def _safe(v):  # stop spreadsheet formula injection from headlines
    return "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


@app.get("/api/export/{source}/{strategy}/{what}.{fmt}")
async def export(source: str, strategy: str, what: str, fmt: str):
    lab = app.state.lab
    if what not in ("trades", "decisions", "curve") or fmt not in ("csv", "json"):
        raise HTTPException(404)
    if source in ("monitor", "demo"):
        pipe = getattr(lab, source)
        st = pipe.state() if pipe else {}
        data = st.get("ai_run" if strategy == "ai" else "run")
    else:
        p = ROOT / "reports" / "results.json"
        data = json.loads(p.read_bytes())["worlds"].get(source, {}).get("runs", {}).get(strategy) if p.exists() else None
    if data is None:
        raise HTTPException(404, "No such run")
    rows = [dict(ts=t, equity=e) for t, e in data["curve"]] if what == "curve" else data[what]
    name = f'attachment; filename="paper_{"".join(c for c in f"{source}_{strategy}_{what}" if c.isalnum() or c in "_-.")}.{fmt}"'
    if fmt == "json":
        return Response(json.dumps(dict(notice="PAPER TRADING SIMULATION", feed=data["feed"], rows=rows), indent=1),
                        media_type="application/json", headers={"Content-Disposition": name})
    buf = io.StringIO()
    w = csv.DictWriter(buf, list(dict.fromkeys(k for r in rows for k in r)), lineterminator="\n")
    w.writeheader()
    w.writerows({k: _safe(v) for k, v in r.items()} for r in rows)
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": name})
