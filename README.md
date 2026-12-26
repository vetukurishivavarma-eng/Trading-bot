# News Paper Lab

Paper-trading research: do time-sensitive public news signals improve **simulated** trades in Indian equities?
Virtual rupees only. No broker code, no order API, no financial advice.

## Run (Windows, Python 3.12)

```powershell
cd D:\news-paper-lab
python -m venv .venv; .venv\Scripts\pip install -r requirements-dev.txt -r requirements.txt
.venv\Scripts\python -m pytest -q              # tests
.venv\Scripts\python -m lab.replay             # synthetic replay -> reports\
.venv\Scripts\python -m lab.bench              # latency and memory -> reports\benchmark.md
.venv\Scripts\python -m uvicorn lab.server:app --port 8765   # http://127.0.0.1:8765
```

Settings are environment variables, listed in `.env.example` (for example `$env:GROQ_API_KEY = "..."`).

## What is real and what is not

| Input | Status |
|---|---|
| News in replay | Synthetic, fictional companies |
| Prices in replay | Synthetic random walk |
| SEBI and RBI press releases | **Live** official RSS, polled (SEBI asks for 60 min, RBI every 5 min). SEBI gives a date with no time, so its delay cannot be measured |
| Live prices | **Off on this branch.** The weekday test on `main` (paused 26 Dec 2026) uses Yahoo's one-minute closing prices, which Yahoo's terms do not allow: see [AUDIT.md](AUDIT.md) |
| Company news | **Off on this branch.** The weekday test on `main` (paused 26 Dec 2026) uses Google News searches, which the feed's notice does not allow |
| Hosted AI | One real Groq call confirmed in the 26 Dec smoke test. No full trading day has run yet |

The synthetic replay has two worlds. *Planted*: headlines move prices by design (does the software detect an effect that
exists?). *No effect*: same headlines, no price impact (does it invent profit?). Both are software checks. The rules and the
headlines were written by the same author, so neither result predicts real performance.

## Your own data

`python -m lab.replay --news news.jsonl --bars bars.csv --interval 60`

- `news.jsonl`, one per line: `{"id","source","headline","published","received"}`, ISO times with timezone. `received` is
  required, because publication time alone hides feed delay.
- `bars.csv`: `symbol,start,open,high,low,close,volume` and optional `bid,ask`. `start` is the bar's opening time; the bar
  becomes visible only at start + interval + 1 s. Without bid/ask a 6 bps spread is **modeled**, and size is guessed at 5% of volume.
- At least 10 trading days. The run tunes, then writes `config/frozen.json`.

**Forward test:** **paused before its first day** because its feeds are not allowed. It was set up for GitHub Actions, weekdays from 28 Dec 2026 to 8 Feb 2027 (`.github/workflows/paper-trading.yml`, `lab/cloud.py`).
Results go to the `results` branch. Its rules are frozen. It is too short to prove a small edge.

## Results so far

**No tested strategy has shown an edge.** Trend and drift tests failed on 2019-2026, the 24 Dec session lost INR 15.23 with AI, and the 30-day news
backtest is invalid because publication times are unreliable. Details: [PROGRESS.md](PROGRESS.md) and [AUDIT.md](AUDIT.md).

## Candles and market context

`research/candles.py` tests candlestick patterns, the news rules, market context and their combinations on files you supply. It downloads nothing and is
separate from the running test. Files need a manifest stating the right to use them: [research/INPUTS.md](research/INPUTS.md). Only made-up prices have been used so far, so it says nothing about real markets yet.

```powershell
python research\candles.py --synthetic                                       # software check, about 3 minutes
python research\inputs.py --example demo                                      # made-up input folder
python research\paper.py run --inputs demo --ledger demo_ledger               # paper accounts
python research\candles.py --inputs DIR                                       # your own permitted files, exploratory
```

## Method

- Order of events is by **availability** time. An order fills only on a quote *generated* after decision + order latency.
- 60/20/20 chronological split. 12 configurations on train, best 3 on validation, one frozen, then test. Every test run is appended to
  `reports/oos_runs.jsonl`, so repeated peeking is visible.
- Costs: spread, 2 bps slippage, 10% missed fills, max 20% of displayed size, and Zerodha's NSE intraday schedule
  (delivery rates if a position is ever stuck overnight). Statutory rounding is ignored.
- Limits in replay: 10% per position, 5 positions, 2% daily loss, 10% drawdown kill, square-off 15:15, one order per event and symbol.
  The live test uses INR 2,000 a day, all of it in one position, and squares off at 15:00.
- **Precision** = profitable closed trades / closed trades, after costs. **Coverage** = events that caused an order / fresh events naming a known company.
  **95% range** = bootstrap of the mean trade.
- Benchmarks: no trade, equal-weight buy and hold, random entry (ignores the text).
- AI abstains on timeout, quota or invalid output, and is always labeled `ai:<model>`. It is never replaced by the rules result.

Known limits: the real company list is a hand-made large-cap sample, so history run on it has survivorship bias. A hosted
model may already know how old news turned out, so only the forward test is a fair test of AI. Exchange holidays are handled by the
absence of quotes. The multi-agent pipeline was not built: it was conditional on one model beating the baseline first.

## Component choices (checked 2026-12-26)

| Need | Choice | Why, and what was rejected |
|---|---|---|
| Hosting | [Render Free](https://render.com/docs/free) | No card needed, 750 h/month, 512 MB / 0.1 CPU. Sleeps after 15 min idle, about 1 min to wake, disk is wiped. **Not always-on.** [Hugging Face](https://huggingface.co/docs/hub/spaces-overview) Docker Spaces need a paid plan; Koyeb (per third-party reports) and Cloud Run need a card |
| Weekday test | GitHub Actions, two jobs a day | Free for a public repository. Free Render sleeps, and its cron jobs and workers are paid |
| Storage | Local JSON files | Render's free Postgres expires after 30 days, too short for a forward test |
| AI | [Groq](https://console.groq.com/docs/rate-limits) `openai/gpt-oss-20b` | [Strict JSON schema](https://console.groq.com/docs/structured-outputs); 10 req/min, 100/day, 200K tokens/day. Gemini's free tier [uses your content to improve products](https://ai.google.dev/gemini-api/docs/pricing) |
| Prices | Your own files | [Upstox](https://upstox.com/developer/api-documentation/v3/get-historical-candle-data) offers free minute candles but needs a broker login token, which is out of scope. NSE bars automated collection and virtual-trading use without written permission, so its data is not used |
| Fees | [Zerodha schedule](https://zerodha.com/charges) | Public and itemized |

## Deployment

The dashboard runs on Render Free at https://news-paper-lab.onrender.com and redeploys on every push to `main`. It does no trading.
