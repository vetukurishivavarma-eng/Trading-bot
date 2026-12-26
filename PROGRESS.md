# Progress (saved 2026-12-26)

## Done
- [x] Core, simulator, synthetic replay, rules baseline, benchmarks
- [x] Live SEBI/RBI news monitor, demo day, dashboard, exports, kill switch
- [x] 50 tests passing, latency benchmark, clean-install check, browser check (desktop and phone width)
- [x] Source on GitHub: vetukurishivavarma-eng/Trading-bot (public, so never commit keys or licensed price data)

- [x] Order rule fixed: rulings/tax orders and customer-side headlines no longer count as order wins
- [x] Dashboard plays a recorded real session from `data/session.json` (gitignored; the hosted copy gets it as a Render secret file)

- [x] Live paper trading on the laptop: `run_live.cmd` (Google News company searches, Yahoo 1-min prices, INR 2,000, one position).
      Windows task "News Paper Lab - weekday paper trading", Mon-Fri 09:00, 28 Dec 2026 to 8 Feb 2027. Results: `data/live-*.json`.
      Headlines up to 30 min old are accepted (set 26 Dec, before the test). Do not change trading rules during the run.
      Unproven until the first session: Yahoo's real delay for NSE

## Waiting on the owner
- [ ] Hosted AI run: needs a free Groq key in `GROQ_API_KEY` (no card). Then `python -m lab.replay --ai`
- [ ] Real historical prices: needs minute bars the owner may legally use. Then `python -m lab.replay --news n.jsonl --bars b.csv`
- [ ] 30-day forward test: needs the item above first (it writes `config/frozen.json`), then the monitor running on the laptop
- [x] Deployed to Render Free: https://news-paper-lab.onrender.com (demo only, rules only, it sleeps and loses files)

## Findings (synthetic data, 12 test days; software checks only)
- Planted effect: rules +1.25%, random entry +0.47%, buy and hold -0.61%
- No effect: rules -0.39%, random entry -0.52%, buy and hold -1.98%
- The market gate never changed a trade, so it is unproven
- Laptop rules path: p50 0.46 ms, p99 2.0 ms; server about 60 MB. Not measured on a free host
- SEBI/RBI items rarely name large companies: expect few live signals

## Rules to keep
Zero spend, virtual INR only, no broker credentials or live orders, no local LLM, ask before anything needing an account, key or deploy.

## Resume
`python -m pytest -q`, then `python -m uvicorn lab.server:app --port 8765`
Map: core (types, intake, rules), sim (ledger, risk), replay (tuning, reports), pipeline (live path), feeds, ai, server, static/.
