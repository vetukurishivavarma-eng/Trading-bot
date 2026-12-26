# Audit register

First audit 26 Dec 2026 at `bddaecd`; hardening the same day on `research/candles`. Virtual rupees only.
**Not finished:** the engineering is done as far as it can be without data. No permitted real prices exist here, and no forward test has run.

## Decision

- **Further paper research: GO for the platform, on permitted files only.** It is NO-GO on Google News and Yahoo.
- **Real money: NO-GO.** There is no evidence of an edge. Passing tests does not change that.

## Scores

| Area | First audit | Live run on `main` | Research branch | What still costs points on the research branch |
|---|---|---|---|---|
| Engineering | 64 | 86 | 82 | -8 never used on a real day, -4 nothing starts it automatically, -3 live workflow clean-up deferred, -3 an owner could rewrite a whole ledger file |
| Data | 30 | 30 | 35 | -50 no permitted price file, -5 size at the touch is guessed, -5 stated permissions cannot be verified by software, -5 no permitted news source connected |
| Evaluation | 40 | 50 | 75 | -10 needs 250 future days and context may still trade too rarely, -5 old history lacks failed companies, -5 old replay comparison is weak, -5 spread is assumed when bid and ask are not supplied |
| Strategy evidence | 5 | 5 | 5 | Unchanged. Nothing new has been learned about markets |
| Safety | 60 | 60 | 80 | -10 the whole INR 2,000 can sit in one stock (registered rule), -5 stops act on minute closes, -5 a person must run the check to see alerts |

Live run: engineering rose because H1-H3 were fixed; evaluation rose because its freeze can now be checked from outside.

## Severity register

Line numbers are from the research branch.

| ID | Severity | Finding | Status |
|---|---|---|---|
| C1 | Critical | Google News and Yahoo forbid this use | **OPEN on `main`**, owner's decision. Branch: refuses to start without recorded permission, `lab/feeds.py:31`, `lab/cloud.py:72` |
| C2 | Critical | No permitted source of Indian prices or index data | **BLOCKED**, see below |
| H1-H3 | High | Lost signals, lost AI errors, invisible failed days | Fixed on `main` in `8003c56`. A run GitHub never starts is now found by `research/verify_live.py` |
| H4 | High | Freeze was a promise | Fixed on the branch: every result and ledger names registration, code hash and commit; forward runs refuse changed or uncommitted code, `research/candles.py:567`. Live run: checked from outside |
| H5 | High | Benchmarks not real | Fixed on the branch: matched random entries `research/candles.py:352`; buy and hold in whole shares with the same engine and costs `:375`. Live run: still has none, because its prices may not be stored |
| H6 | High | Live run too short | **OPEN**, cannot be fixed. Expect INCONCLUSIVE |
| M1 | Medium | Same story from two publishers counted twice | Fixed on the branch, `lab/feeds.py:65`. A reworded story can still count twice; blocking that would be a strategy change, deferred |
| M2 | Medium | Unfinished bar used | Fixed on the branch, `lab/feeds.py:138` |
| M3 | Medium | Impossible candles accepted | Fixed on the branch, one shared check, `lab/core.py:103` |
| M4 | Medium | 2019-2026 used twice, failed companies missing | Documented in `research/trend.py`. Not reused |
| M5 | Medium | Old replay's comparison says nothing | Replaced by the study in `candles.py`; old replay kept for software checks |
| M6 | Medium | No automatic tests | Fixed on the branch, `.github/workflows/tests.yml`. A pull request that changes trading code on `main` before 9 Feb gets a red check. It is a warning only: `main` is unprotected, and direct pushes are not checked |
| M7 | Medium | Filler time 13:30 looks fresh | Fixed on the branch, `lab/feeds.py:66` |
| M8 | Medium | A position left open was forgotten overnight | Fixed in the new paper account, `research/paper.py:118`. Live run: only reported |
| L1 | Low | Failed AI task not counted | Fixed on the branch, `lab/pipeline.py:95` |
| L2 | Low | Taxes not rounded to the rupee | Open; needs a confirmed rule |
| L3 | Low | Live workflow: actions not pinned, no retry on publishing, one delay reading a day | Deferred to 9 Feb, because it belongs to the frozen run |

M1, M2 and M7 change trading decisions, so they are **not** on `main`.

## C1 and C2: what the sources allow (read 26 Dec 2026)

| Source | Finding | Basis |
|---|---|---|
| Google News feed | "solely for ... a personal feed reader"; "Any other use of the feed is expressly prohibited" | Read in the feed itself |
| [Yahoo](https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html) | No automated collection without permission | Read |
| [NSE website terms](https://www.nseindia.in/static/nse-terms-of-use) | No "systematic or automated data collection"; content not to be used "for any gaming, virtual trading or simulation activities under any circumstances whatsoever" | Read |
| [SEBI circular, 24 May 2024](https://www.sebi.gov.in/legal/circulars/may-2024/norms-for-sharing-of-real-time-price-data-to-third-parties_83572.html) | Limits passing real-time prices to third parties; aimed at virtual trading platforms | Only title and number loaded; extract only |
| BSE | Refuses automated visits | Unread |
| Broker data (Upstox, Zerodha) | Needs a login, out of scope. Extracts say Zerodha also bars mock trading use | Partly read |
| [FRED](https://fred.stlouisfed.org/legal/) | Storing not allowed; S&P and Dow may not be reproduced | Read |
| [RBI](https://www.rbi.org.in/Scripts/Disclaimer.aspx) | Accurate reproduction with credit allowed, caching not | Read. Shown on the dashboard, not used as evidence |
| SEBI press releases | Reuse terms not found | Unclear |
| [GDELT](https://www.gdeltproject.org/about.html#termsofuse) | "unlimited and unrestricted use", with credit | Read. **Possible news source**; does not solve prices |

This is a reading of public terms, not legal advice. NSE's ban covers what is on its website and app. **Prices bought or exported elsewhere may carry the same ban**, so check that licence for simulated trading.

**To unblock C2**, one of these is needed, in writing:
1. NSE permission covering collection, storage and simulated trading by an individual. NSE publishes a
   [data sharing policy for research](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/NSE_Data_Sharing%26Usage_Policy.pdf); it did not load, so eligibility is unknown.
2. A licensed vendor's file whose licence names simulated trading.

Unavailable today: one-minute OHLCV, bid and ask, GIFT Nifty, India VIX, Nifty close, US index closes. Breadth and the opening range follow from the price file.

## Plan for the scheduled live run (needs separate approval; nothing was changed)

- **A, recommended: pause it before Monday 28 Dec.** GitHub > Actions > Paper trading > "..." > Disable workflow. No code changes, the freeze stays intact, and one click resumes it.
  Ask NSE, Yahoo or a vendor for permission. If it comes, start a fresh window on the hardened branch.
- **B: let it run** as decided earlier today, accepting the breach of terms. It would most likely end INCONCLUSIVE anyway (H6).
- **C: cancel it** and wait for permitted data.

## What the platform now does

- **Inputs** (`research/INPUTS.md`): a folder is refused if a file is unlisted, changed, or lacks a stated permission for simulated trading. Only live recordings with true receive times count as forward evidence.
- **Paper account** (`research/paper.py`): one continuing INR 2,000 account per strategy, with an append-only, hash-chained ledger.
  Tested by stopping it after every single line, and in the middle of every line: it always resumes to the same ledger. Running it twice changes nothing.
- **Open positions** are never dropped. Without prices they stay on the books at the last known price, raise an alert, and are sold at the next real price with delivery charges.
- **Stops**: a 10% drawdown ends the account for good, across days. A sudden price jump can still lose more than 10%. Stale prices block entries. No borrowing and no short selling, checked independently from the fills.
- **Missed days** are recorded. Alerts are plain output plus exit code 2, so no account or message service is needed.
- **Reports** show net result, expectancy, 95% range, drawdown, matched benchmarks, price and news delay, and results at double costs and later data.

## Verdict rules (registered, unchanged in substance)

250 future trading days, 60 trades, seven strategies with Holm correction, 95% range above zero, better than matched random, positive at double spread and slippage. One look.
Otherwise: NEGATIVE or INCONCLUSIVE. `prereg.json` lists each amendment; all were made before any real data. Registration is refused once a result exists.

**Results so far: none on real prices.** [reports/candles_synthetic.md](reports/candles_synthetic.md) is a software check on made-up prices only.

## Commands and results

```
python -m pytest -q tests/test_lab.py        73 passed
python -m pytest -q tests/test_research.py   46 passed
python -m pytest -q tests/test_paper.py      27 passed
total                                        146 passed, 0 failed, 0 expected failures (the three known defects are now ordinary tests)
python research/verify_live.py               no finished trading day yet; main still has the frozen trading code
python research/inputs.py --example DIR      made-up inputs, the same bytes every time
python research/paper.py run --inputs DIR    exit code 2 on the example, as intended: a strategy hit its drawdown stop
```

GitHub runs the same three suites on every push. Its first run failed on one older test that depended on this laptop's settings; the test was fixed and the next run passed.

The tests were tested too: eleven deliberate errors in copies of the new code. Two were missed at first, both in the ledger; tests were added, and all eleven are now caught.

## Release checklist

- [x] Known defects fixed with regression tests; automatic tests on every push to `research/**`
- [x] Results carry registration, code and commit; ledger survives crashes and reconciles
- [ ] Owner decides on the live run (A, B or C)
- [ ] Written permission for prices, recorded in `manifest.json`
- [ ] One dry week on permitted live recordings, reconciled every day
- [ ] After 8 Feb: review and merge. Not before: merging changes the frozen code and stops the live run
- [ ] 250 forward days, one registered look
- [ ] Repeat on new data before any talk of real money
