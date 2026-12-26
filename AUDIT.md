# Independent audit, 26 December 2026

Audited: `main` at `bddaecd` and the `results` branch. Virtual rupees only. New work is on the branch
`research/candles`. Line numbers refer to `bddaecd`.

**Update, same day:** with the owner's approval, H1-H3 were fixed on `main` (`8003c56`) before the first run. Only record-keeping changed: replaying the 24 Dec
session gives an identical ledger before and after. The scores below are from before the fix. The owner chose to let the 28 Dec run go ahead on the current feeds, so C1 stays open.

## Decision

- **Real money: NO-GO.** No strategy here has shown an edge, and no full forward trading day exists yet.
- **Paper research: GO for the software, NO-GO for collecting more data from Google News and Yahoo** until their permission is settled (C1).
  Candles and market context can be tested as soon as permitted data files exist. Today none do.
- **The 28 Dec-8 Feb run:** goes ahead by the owner's decision, with C1 still open.

## Scores

| Area | Score | Deductions |
|---|---|---|
| Engineering reliability | 64 | -10 signals lost from the record (H1), -6 AI failures lost at the handover (H2), -8 a failed day is invisible (H3), -6 no automatic test run, -6 never run for a full market day |
| Data integrity | 30 | -30 the feeds' terms forbid this use (C1), -15 no real bid, ask or volume in live prices, -10 publication times are often false, -5 duplicate stories (M1), -5 forming bars (M2), -5 candles not checked in replay (M3) |
| Evaluation method | 40 | -15 freeze neither enforced nor recorded (H4), -15 benchmarks not recorded (H5), -15 too few days to detect a realistic edge (H6), -10 history reused and failed companies missing (M4), -5 replay comparison shows nothing (M5) |
| Strategy evidence | 5 | -40 no forward result, -30 both historical tests failed, -15 the only real session lost money, -10 costs of about 21 bps a round trip exceed anything measured |
| Risk control | 60 | -15 the whole account in one position with no stop between polls, in outages or at the handover, -10 a position left open is marked at the last price and forgotten, -10 limits never exercised in a live session, -5 nobody is alerted to a failure |

Plain average: 40. An average hides the point: 5 for evidence alone rules out real money.

## What was checked

| Claim in the documents | Finding |
|---|---|
| 63 tests pass | **Confirmed**: `63 passed`. No workflow runs them |
| Smoke test only, no full day | **Confirmed** from GitHub's public API: one "Paper trading" run (26 Dec, a Saturday, push event), about 70 seconds a part. No prices, no trades. The schedule itself has never fired |
| Real Groq call | **Confirmed**: the run's notice says `works: model decision`; `smoke.json` has 1 call, 1 valid answer, 468 tokens |
| Results storage works | **Partly**: the smoke file was stored. A real day has never been stored |
| 24 Dec: Groq -15.23, 5 trades, 1 won; rules 0 | **Reproduced** from the saved session. It assumes news arrives after 1 minute |
| 30-day news backtest is invalid | **Confirmed**, and worse than written. 3,070 of all 5,519 saved headlines carry exactly 13:30:00. So do 176 of the 1,424 dated 21-26 Dec, so "fine for the last few days" is too kind. The quoted 2,650 of 3,459 could not be matched exactly |
| Trend and drift results | **Reproduced** to the printed digits. Both fail |
| "Later failures stay in" (`research/trend.py:24`) | **False in part**: 6 of 50 stocks have no data and silently drop out: CAIRN, HDFC, IDFC, JPASSOCIAT, RANBAXY, RELCAPITAL. Two of them went bust, so every historical return is flattered |
| "Frozen until 8 Feb" | **A promise, not a control** (H4) |
| No keys in the repository | No Groq or Render key pattern in any commit |

No look-ahead was found in the simulator: orders fill only on prices made after the decision, and a test tampers with the future to prove it.
The AI cannot know the outcome of news from after its training, so forward days are fair; AI results on old news would not be.

## Findings

### Critical

**C1. The running experiment uses two feeds against their terms.** `lab/feeds.py:22`, `lab/feeds.py:109`, `.github/workflows/paper-trading.yml:15`
- The Google News feed says it is only for "a personal feed reader" and "Any other use of the feed is expressly prohibited."
- [Yahoo's terms](https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html) bar collecting data "using any automated means" without permission.
- The code calls Yahoo "local use only" (`lab/feeds.py:108`, `lab/server.py:35`), yet the workflow runs it on GitHub. The guard only recognises Render.
- To see it: open the feed address and read its `<copyright>` line. Fix: get permission or replace both feeds. No free replacement was found.

### High

**H1. Morning signals disappear from the published result.** `lab/pipeline.py:30` keeps 500 rows; `lab/cloud.py:112` publishes signals from them.
Every stale and duplicate headline takes a row. A 13-hour log on 26 Dec has 1,357 rows, so a normal day overflows. Trades and totals are kept.
The full log is never written on GitHub. Fix: keep rows with a direction in their own list.

**H2. Morning AI failures are not reported.** `lab/cloud.py:55` restores the daily count but not the statistics. The published numbers cover the afternoon only.

**H3. A failed day looks like a holiday.** `lab/cloud.py:90` and `:128`: no prices by 10:00 means "holiday", and nothing is published. A price outage,
a job GitHub never started and a real holiday look the same, so bad days can drop out of the total. Partial days carry no start time or coverage.

**H4. The freeze is not enforced.** Each run checks out whatever is on `main`, the branch is unprotected, and the daily file does not store the code version.
Check by hand: `git diff --stat 8003c56 origin/main -- lab .github requirements.txt` must print nothing.

**H5. The promised benchmarks are not recorded.** The plan compares with "the 25 stocks' own move", but no daily file stores it, and there is no random-entry comparison.

**H6. The run is too short to prove much.** With 30 trades and a typical spread of 40 bps between trades (an assumption), only an edge above about 18 bps a trade
after costs would be found 80% of the time. Expect "inconclusive". A good total would not be proof.

### Medium

- **M1. One story can be bought twice.** `lab/core.py:187`: the publisher's name is part of the Google headline and defeats the duplicate check.
- **M2. A bar that is still forming can pass as complete** when the feed runs late. `lab/feeds.py:119` compares with the clock, not with the next bar. Up to a minute of error.
  Yahoo lists NSE as real-time, so this may be rare.
- **M3. The replay reads only the close.** `lab/replay.py:213` accepts a candle with open -5 and low 9999.
- **M4. The 2019-2026 period has been used twice** and lacks companies that vanished. It cannot confirm anything any more.
- **M5. "News only" and "news plus market" gave identical results** in every saved replay, so that comparison says nothing. Random entries had 28 trades against 22, so they were not matched.
- **M6. No automatic tests** run on a push to `main`, although a push changes the next trading run.
- **M7. False publication times can look fresh.** A headline falsely stamped 13:30 and received by 14:00 passes the 30-minute check.

### Low

- Taxes are not rounded to the rupee, which matters at INR 2,000. `lab/sim.py:10`
- A failed AI task is dropped without being counted. `lab/pipeline.py:90`
- `price_delay_s` stores only the last reading of the day. `lab/feeds.py:137`
- Groq's limit is per organisation, and 14 calls were left after the smoke test on 26 Dec. Other use of the account reduces what the bot gets.
- Workflow actions are pinned to a tag, not to an exact version. The publish step does not retry a failed push.

Reproduce M1, M2 and M3: `python -m pytest -q tests/test_known_defects.py` gives `3 xfailed` (6 before H1-H3 were fixed). Each test states the correct behaviour and will complain once the defect is fixed.
M1-M3 stay as they are until 8 Feb, because fixing M1 or M2 would change trades. One gap in H3 remains: a run that GitHub never starts leaves no trace.

## The new research module

`research/candles.py` and `research/context.py`, rules fixed in `research/prereg.json` before any real data was seen. (Amended once the same day, before any data, to add market context.)

- **Candles** are built from complete one-minute OHLCV files. A bad file is refused; a missing minute means no candle.
- **Patterns** have explicit formulas: hammer, shooting star, doji, both engulfings, morning and evening star. Trend, size, shadow, volume and market direction are settings under test.
- **Market context**, one decision at 10:01 IST: GIFT Nifty with the basis removed, last US session, previous day's breadth, 09:15-09:45 opening range with a later close as
  confirmation. India VIX only blocks trades, by its rank in its own last 60 closes. Asian indices and the opening gap are reported, not traded.
- **Target**: return of the Nifty ETF over the 45 minutes after 10:01, the same limit every trade has. Second target: to 15:00.
- **Seven strategies** share one engine, INR 2,000 a day, one position, the same costs, delays and exits. Unknown or late inputs mean no trade.
- **Value of a feature** is measured on the average trade against the same number of random days. Totals would mislead: skipping trades always "helps" when trades lose money.
- **Verdict** needs 250 future days, 60 trades, a 95% range above zero, a correction for seven tests, a win over random, and survival at double costs. One look only.

### Results so far: software checks only

Full output: [reports/candles_synthetic.md](reports/candles_synthetic.md), made-up prices.

- Planted candle and news effects are found. A planted context effect is **not** detected by the full context rule in 60 days (p = 0.31): about one trade
  on a third of the days is too little evidence. The table shows what each feature does alone. Expect context to stay inconclusive for a long time.
- With no effect, every strategy loses roughly its costs (about 21 bps a round trip).
- With no effect, candles still beat random entries at p = 0.005 in one world. That was checked: over 60 more such worlds the average advantage was -0.47 bps
  (standard error 0.44), so it was luck, not a bias. It shows how convincing one lucky run can look.
- Some context features also look good in the no-effect world, as expected with 44 comparisons. This is why ablations are labelled exploratory.
- **Nothing here says candles or market context work on real prices. That has not been tested.**

### Blocker: no permitted free data

| Source | Finding on 26 Dec 2026 |
|---|---|
| Yahoo prices | Automated collection barred without permission; redistribution barred |
| Upstox candles | Examples need a login token from a broker account, which is out of scope |
| FRED: S&P 500, Dow, Nasdaq | S&P and Dow "reproduction ... in any form is prohibited"; FRED's terms also bar storing its content |
| FRED: Nikkei | Download for research is allowed by Nikkei, but FRED's own storage rule still applies |
| NSE, India VIX, Nifty indices, GIFT Nifty (NSE IX) | Terms pages timed out today. Earlier project notes record that NSE bars automated collection and virtual-trading use without written permission |

So the module takes files you are entitled to use. Formats are at the top of `candles.py` and `context.py`. Old Yahoo files on the laptop were not used for it.

## Commands and results

```
python -m pytest -q tests/test_lab.py             64 passed (63 before the fix)
python -m pytest -q tests/test_research.py        44 passed
python -m pytest -q tests/test_known_defects.py   3 xfailed (6 before the fix)
python research/trend.py                          same numbers as PROGRESS.md
python research/drift.py                          same numbers as PROGRESS.md
python research/candles.py --synthetic            reports/candles_synthetic.md, about 3 minutes
python research/candles.py --bars B --forward     refused: every bar is from before the freeze
```
Seven deliberate errors were put into copies of the new code (such as using late data or skipping the test correction). One slipped past the tests at first; the test was strengthened, and all seven are now caught.

## Before real money could even be discussed

All of these, none of which is met: permitted data with real bid and ask; one registered strategy that passes on at least 250 future days; the same result again on new data;
drawdown within the limit set in advance; H4 and H5 fixed; alerts and a tested stop procedure; and proper advice on regulation and tax.
