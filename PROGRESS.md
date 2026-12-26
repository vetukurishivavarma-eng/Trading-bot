# Progress (saved 2026-12-26)

## Running now
- Weekday paper trading on GitHub Actions, 28 Dec 2026 to 8 Feb 2027: `.github/workflows/paper-trading.yml` + `lab/cloud.py`.
  Starts 07:47 IST (early, GitHub is often late), trades 09:15 to 15:00, hands the ledger over about 12:15, publishes by about 16:00.
  Fresh virtual INR 2,000 a day each for Groq and the fixed rules, one position at a time.
- Results: `results` branch (`README.md` table, `days.json`, `days/<date>.json`) and "Daily results" on the dashboard.
- Dashboard: https://news-paper-lab.onrender.com (Render Free, redeploys on every push to main, sleeps when idle, does no trading).
- Smoke test passed on GitHub 26 Dec (both parts, real Groq call, results saved). No full trading day has run yet.
- The laptop task "News Paper Lab - weekday paper trading" is disabled; `run_live.cmd` still works by hand.

## Rules for the 30-day test
- Trading rules are frozen until 8 Feb. Fix crashes only; do not tune on daily results.
- Judge the total over all days, against doing nothing and against the 25 stocks' own move.

## Next
- [ ] After 28 Dec: check the run started on time, Yahoo's real delay (`health.price_delay_s`), news delay, and that nothing stayed open
- [ ] After 8 Feb: add up all days and compare with the benchmarks
- [ ] Optional: read NSE/BSE announcements directly if their terms allow it (Google News is 5 to 30+ minutes late)

## Findings
- 24 Dec real session, INR 2,000: Groq -15.23 (5 trades, 1 won), rules 0 after the order fix. It assumed a 1-minute news delay, which is too kind.
- With the buy filter added later, the same saved answers gave -14.43. Do not tune further on that day.
- 30-day news backtest is INVALID: Google News gives older headlines a fake 13:30 IST time (2,650 of 3,459).
- Multi-day trend (`research/trend.py`), scored once on 2019-2026: 14.9%/yr against 16.3% for holding the same stocks and 12.9% for a
  Nifty ETF; beat 29% of random picks. At INR 2,000, charges cut it to 2.4%/yr. That test period is used up.
- Synthetic replay (software check only): planted effect rules +1.25%, no effect -0.39%.
- No tested strategy has shown an edge so far.

## Rules to keep
Zero spend, virtual INR only, no broker credentials or live orders, no local LLM, ask before anything needing an account, key or deploy.
The repo is public: never commit keys or price data. Groq key lives in the `GROQ_API_KEY` repo secret and local `.env` only.

## Resume
`python -m pytest -q` (63 tests), then read the `results` branch.
Map: core (types, intake, rules), sim (ledger, risk), replay (tuning, reports), pipeline (live path), feeds (news, Yahoo prices), ai, server,
cloud (GitHub runs), static/, research/.
