# Progress (saved 2026-12-26)

## Paused
- **The weekday run was disabled on GitHub on 26 Dec 2026, before its first day, because its feeds are not allowed. Do not enable it without the owner's approval.** What follows describes how it was set up.
- Weekday paper trading on GitHub Actions, 28 Dec 2026 to 8 Feb 2027: `.github/workflows/paper-trading.yml` + `lab/cloud.py`.
  Starts 07:47 IST (early, GitHub is often late), trades 09:15 to 15:00, hands the ledger over about 12:15, publishes by about 16:00.
  Fresh virtual INR 2,000 a day each for Groq and the fixed rules, one position at a time.
- Results: `results` branch (`README.md` table, `days.json`, `days/<date>.json`) and "Daily results" on the dashboard.
- Dashboard: https://news-paper-lab.onrender.com (Render Free, redeploys on every push to main, sleeps when idle, does no trading).
- 26 Dec, before the first run, record-keeping only (trades unchanged): signals and AI statistics now cover the whole day, and weekdays
  without prices are listed in `missed.json` and the results table. A run GitHub never starts still leaves no trace.
- Smoke test passed on GitHub 26 Dec (both parts, real Groq call, results saved). No full trading day has run yet.
- The laptop task "News Paper Lab - weekday paper trading" is disabled; `run_live.cmd` still works by hand.

## Research branch `research/candles` (do not merge before 9 Feb: it changes trading code and switches the forbidden feeds off)
- `AUDIT.md`: register, scores, plan for the live run, release checklist. Real money: NO-GO.
- `research/INPUTS.md`: file formats. `research/paper.py`: crash-safe paper accounts. `research/candles.py`: registered study. `research/verify_live.py`: check the live run.
- Blocker: no permitted price data. NSE's website terms ban simulated trading outright; any other licence must allow it by name.
- Any change to the files listed in `research/inputs.py` CODE needs `python research/candles.py --register "why"`, possible only until the first real result.
- Next: owner reviews the drafts in `research/DATA_ACCESS.md` and decides on an Upstox account (the only source found that allows paper trading).

## Rules for the 30-day test
- Trading rules are frozen until 8 Feb. Fix crashes only; do not tune on daily results.
- Judge the total over all days, against doing nothing and against the 25 stocks' own move.

## Next
- [ ] After 28 Dec: check the run started on time, Yahoo's real delay (`health.price_delay_s`), news delay, and that nothing stayed open
- [ ] After 8 Feb: add up all days and compare with the benchmarks
- [ ] No new strategy tests on 2019-2026 for now: two ideas have used it, so a third could look good by luck
- Closed: NSE announcements. Its terms ban automated collection and any virtual trading or simulation use without written permission.
  BSE's site refuses automated visits, so its terms are unread

## Findings
- 24 Dec real session, INR 2,000: Groq -15.23 (5 trades, 1 won), rules 0 after the order fix. It assumed a 1-minute news delay, which is too kind.
- With the buy filter added later, the same saved answers gave -14.43. Do not tune further on that day.
- 30-day news backtest is INVALID: Google News gives older headlines a fake 13:30 IST time (2,650 of 3,459). The audit counted 3,070 of all 5,519, and 176 of 1,424 even from 21 Dec on.
- Multi-day trend (`research/trend.py`), scored once on 2019-2026: 14.9%/yr against 16.3% for holding the same stocks and 12.9% for a
  Nifty ETF; beat 29% of random picks. At INR 2,000, charges cut it to 2.4%/yr. That test period is used up.
- Drift after big moves (`research/drift.py`), chosen on 2010-2018, scored once on 2019-2026: 251 trades averaged -0.52% against the
  average stock before charges (95% range -1.39% to +0.30%) and -1.05% after; beat 33% of random entries.
- 23 Dec, headlines judged before seeing prices: no trades from Groq (12 likeliest headlines only) or the rules.
- Synthetic replay (software check only): planted effect rules +1.25%, no effect -0.39%.
- No tested strategy has shown an edge so far.

## Rules to keep
Zero spend, virtual INR only, no broker credentials or live orders, no local LLM, ask before anything needing an account, key or deploy.
The repo is public: never commit keys or price data. Groq key lives in the `GROQ_API_KEY` repo secret and local `.env` only.

## Resume
`python -m pytest -q` (146 pass on the research branch; 64 on main), then read the `results` branch.
Map: core (types, intake, rules), sim (ledger, risk), replay (tuning, reports), pipeline (live path), feeds (news, Yahoo prices), ai, server,
cloud (GitHub runs), static/, research/.
