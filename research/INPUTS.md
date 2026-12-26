# Input files

One folder holds everything. Nothing is downloaded, and nothing outside this list is accepted.
`python research/inputs.py --example DIR` writes a complete made-up folder to copy from. `python research/inputs.py --hash DIR` prints the hashes.

## manifest.json

| Field | Meaning |
|---|---|
| `calendar` | Optional list of trading days, `YYYY-MM-DD`. Without it a holiday and a failed day cannot be told apart |
| `sources[].kind` | `bars` (required), `news` or `context` |
| `sources[].delivery` | `recorded-live`, `historical` or `synthetic`. Only `recorded-live` can count as forward evidence |
| `sources[].sha256` | Hash of the file. Any later change is refused |
| `sources[].provider`, `terms`, `obtained` | Who supplied it, the address of the terms, and the date |
| `sources[].permission` | The licence or letter that allows this use, in words that can be looked up |
| `sources[].permits` | Must contain `collection`, `storage` and `simulation` |
| `sources[].exchange_permission` | For bars and context: who at the exchange or licensed vendor allows **simulated trading** |

The program checks that these are stated. It cannot check that they are true. That is the owner's responsibility.

## bars.csv: one-minute candles

`symbol,start,open,high,low,close,volume,received,bid,ask`

- `start`: opening time of the minute, with timezone. `received`: when you really got it; required for forward runs.
- `bid,ask`: at the close of that minute. Optional; without them a 6 bps spread is assumed and the report says so.
- Include `NIFTYBEES` for the market-context strategies.
- The whole file is refused for: impossible prices, a missing timezone, unfinished bars, two versions of one minute, or a jump above 20% in one step.
- Missing minutes stay missing: no candle is built from them and no order is filled.

## news.jsonl: one headline per line

`{"id","source","publisher","headline","published","received"}`. `received` is required. `published` may be null; the item is then ignored for trading.

## context.csv: market-wide values

`series,asof,received,value,contract`

| Series | Value |
|---|---|
| `NIFTY` | Closing level, as of 15:30 or later |
| `GIFTNIFTY` | Futures price with its expiry as `contract`: one near 15:30 the day before, one from 08:30-09:15 |
| `DJI`, `SPX`, `IXIC` | Closing levels |
| `INDIAVIX` | Closing level, at least 41 past days |
| `NIKKEI`, `HANGSENG` | Any level that morning. Reported only |

Only rows received by 10:01 IST are used. A missing or old value means no context trade that day.

## Daily use

```
python research/paper.py run --inputs DIR     trade every finished day not yet in the ledger (data/paper, never committed)
python research/paper.py check                verify ledgers, list alerts and days nobody ran (exit code 2 = read them)
python research/candles.py --inputs DIR --forward     the registered evaluation
```
