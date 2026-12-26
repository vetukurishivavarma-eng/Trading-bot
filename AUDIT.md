# Audit register

First audit 26 Dec 2026 at `bddaecd`; hardening the same day on `research/candles`. Virtual rupees only.
**Not finished:** the engineering is done as far as it can be without data. No permitted real prices exist here, and no forward test has run.

## Decision

- **Further paper research: GO for the platform, on permitted files only.** It is NO-GO on Google News and Yahoo. No authorised file exists yet, so research is waiting.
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
| C1 | Critical | Google News and Yahoo forbid this use | **Stopped**: live run paused 26 Dec. The code on `main` is unchanged. Branch: refuses to start without recorded permission, `lab/feeds.py:31`, `lab/cloud.py:72` |
| C2 | Critical | No permitted source of Indian prices or index data | **BLOCKED** until the owner decides on Upstox or a permission arrives, see below |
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

## C1 and C2: data

Every source, its terms, the drafts to send and the proposed evaluation are in [research/DATA_ACCESS.md](research/DATA_ACCESS.md).
In short: Upstox allows private storage, backtesting and paper trading, but needs the owner's account. NSE and the rest are blocked. No news source is cleared for live use.

## Scheduled live run: paused

The owner approved the pause on 26 Dec 2026. "Paper trading" was disabled on GitHub at 17:40 IST, before its first scheduled run; GitHub reports `disabled_manually`.
Code, branches, settings and results are unchanged. No scheduled trading day ever ran. While it is paused, `verify_live.py` reports every weekday as "no scheduled run started".
It must not be enabled again without the owner's approval.

## Readiness

| | State | GO when |
|---|---|---|
| Engineering | **Ready** for authorised files; never used on real ones | Tests pass and one dry week reconciles every day |
| Data | **Not ready** | Written permission for retrieval, storage, research and simulated trading; a private machine that records live; coverage of at least 95% |
| Trading performance | **None demonstrated** | All pass rules hold on 250 future days |
| Real money | **NO-GO** | Not considered before the row above passes and is repeated on new data. Then a separate decision |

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
- [x] Owner decided: live run paused
- [ ] Owner reviews and sends draft A, and decides on an Upstox account
- [ ] Written permission for prices, recorded in `manifest.json`
- [ ] One dry week on permitted live recordings, reconciled every day
- [ ] After 8 Feb: review and merge. Not before: merging changes the frozen code and stops the live run
- [ ] 250 forward days, one registered look
- [ ] Repeat on new data before any talk of real money
