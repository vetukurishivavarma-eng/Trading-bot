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
| Live prices | **None by default**: no source was found that is official, free and usable without a broker login. `run_live.cmd` opts in to Yahoo's unofficial feed for personal use on the owner's laptop; spread and size are assumed. Always off on a hosted copy |
| Hosted AI | Built and tested against a mocked provider. **Not yet run against the real one**: needs your key |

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

**30-day forward test:** leave the monitor running so that `data/live_log.jsonl` records news with true receive times. Later
add price bars you are allowed to use and run the same command with `--news data\live_log.jsonl --forward`. Frozen parameters are
hash-checked, and anything from before the freeze is ignored.

## Method

- Order of events is by **availability** time. An order fills only on a quote *generated* after decision + order latency.
- 60/20/20 chronological split. 12 configurations on train, best 3 on validation, one frozen, then test. Every test run is appended to
  `reports/oos_runs.jsonl`, so repeated peeking is visible.
- Costs: spread, 2 bps slippage, 10% missed fills, max 20% of displayed size, and Zerodha's NSE intraday schedule
  (delivery rates if a position is ever stuck overnight). Statutory rounding is ignored.
- Limits: 10% per position, 5 positions, 2% daily loss, 10% drawdown kill, square-off 15:15, one order per event and symbol.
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
| Continuous monitoring | Your laptop, about 60 MB | Free Render cannot do it, and its cron jobs and workers are paid |
| Storage | Local JSON files | Render's free Postgres expires after 30 days, too short for a forward test |
| AI | [Groq](https://console.groq.com/docs/rate-limits) `openai/gpt-oss-20b` | [Strict JSON schema](https://console.groq.com/docs/structured-outputs); 10 req/min, 100/day, 200K tokens/day. Gemini's free tier [uses your content to improve products](https://ai.google.dev/gemini-api/docs/pricing) |
| Prices | Your own files | [Upstox](https://upstox.com/developer/api-documentation/v3/get-historical-candle-data) offers free minute candles but needs a broker login token, which is out of scope. NSE's terms pages timed out, so its data is not used |
| Fees | [Zerodha schedule](https://zerodha.com/charges) | Public and itemized |

## Free deployment (not done; needs your go-ahead)

1. Source is in the GitHub repository `Trading-bot`, including `reports/results.json`. Push after each new replay.
2. Render > New > Blueprint > pick the repository. Check that the plan reads **Free** and add no payment method.
3. Copy the generated `ADMIN_TOKEN` from the Render dashboard to use the buttons. Replays are disabled there; run them locally.
4. Rerun `lab.bench` on that host before quoting any latency for it.
