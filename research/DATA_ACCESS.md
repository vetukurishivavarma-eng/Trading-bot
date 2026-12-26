# Data access: what may be used, and what to ask

Checked 26 Dec 2026 against the providers' own pages unless noted. A reading of public terms, not legal advice.
Rule used: a source is **blocked** unless its terms clearly allow automated retrieval, storage, research **and** simulated trading.

## Result

**One source clearly allows all four for prices: the Upstox API, for private use by an Upstox account holder.** It is not connected: it needs the owner's own account
and a read-only token, and two questions should be answered first. **No news source is cleared for live use.** Everything else is blocked.

## Prices

| Source | Retrieve | Store | Research | Simulated trading | Coverage and delay | Cost | Status |
|---|---|---|---|---|---|---|---|
| [Upstox API](https://upstox.com/developer/api-documentation/api-usage-policy) | Yes | Yes, no time limit | Yes, backtesting named | **Yes: "Paper trade with virtual capital"** | [1-minute from Jan 2022, daily from Jan 2000](https://upstox.com/developer/api-documentation/v3/get-historical-candle-data); live feed with bid and ask; India VIX, GIFT Nifty, Dow, S&P listed | [Read-only token free](https://upstox.com/developer/api-documentation/analytics-token). [Account](https://upstox.com/brokerage-charges/): a processing fee may apply; yearly charge zero in year one, then INR 300 + GST unless a basic account | **Allowed by its policy, private use only. Waiting for owner** |
| [NSE website](https://www.nseindia.in/static/nse-terms-of-use) | No | No | No | No, "under any circumstances whatsoever" | | Free to view | Blocked |
| [NSE Data & Analytics](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/NSE_Data_Sharing%26Usage_Policy.pdf) | By agreement | By agreement | By agreement | **No**: clause 7.4, and the [historical data undertaking](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/NDAL-v.2024-Historical%20Trade%20Undertaking.doc) | Trades, orders, end of day | Paid | Blocked |
| [NSE research data](https://www.nseindia.in/static/research/initiatives-data-for-research) | On request | On request | Academic only | No | Daily files, some intraday | Up to 2 GB a year free | Blocked: the [SEBI circular](https://www.msei.in/SX-Content/Circulars/2025/February/Circular-16794.pdf) limits it to accredited academic institutions |
| [Fyers API](https://fyers.in/terms-and-conditions-api/) | Yes | Limited | No | **No, names paper trading** | | Free | Blocked |
| [Dhan API](https://dhan.co/support/platforms/dhanhq-api/how-does-the-dhanhq-data-api-subscription-work/) | | | Not stated | Not stated | 5 years of 1-minute | INR 499 a month (search extract) | Blocked: paid |
| Zerodha Kite, Angel One | | | | | | | Blocked: terms would not load |
| [Twelve Data](https://twelvedata.com/exchanges/XNSE) | Yes | Internal use | Yes | Not named | NSE end of day only | NSE needs a paid plan, from USD 24 a month | Blocked: paid, no intraday |
| [EODHD](https://eodhd.com/financial-apis/terms-conditions) | Yes | Yes, private | Yes | Not named | No Indian exchange found in its list | Free tier | Blocked: no coverage found |
| [Finnhub](https://finnhub.io/terms-of-service), [Alpha Vantage](https://www.alphavantage.co/terms_of_service/) | | Not stated | Not stated | Not stated | | Free tiers | Blocked: unclear |
| BSE | | | | | | | Blocked: terms could not be read |
| Yahoo | No | | | | | | Blocked |
| Kaggle, Hugging Face, Mendeley, GitHub files | | | | | 1-minute sets exist | Free | Blocked: an uploader's licence does not show that the exchange agreed |

## News with timestamps

| Source | Finding | Status |
|---|---|---|
| [GDELT](https://www.gdeltproject.org/about.html) | "unlimited and unrestricted use", with credit and a link. No stated rule on the publishers' own headlines. Coverage of our 25 companies and delay not measured | **Research allowed by GDELT**; live use only after a delay test |
| [Upstox News API](https://upstox.com/developer/api-documentation/get-news) | Headline, summary, publication time to the millisecond, by stock. Only the last 7 days. Its usage policy speaks of market data, not news | Blocked until Upstox confirms |
| Google News | "personal feed reader" only | Blocked |
| NSE and BSE announcements | Website terms above; BSE unread | Blocked |
| SEBI and RBI feeds | Regulator news only, few company stories. RBI allows reproduction with credit but no caching; SEBI's terms not found | Display only |

## Open points on Upstox

1. **Conflict to clear up.** Upstox says no separate exchange licence is needed for private use, including paper trading. NSE's own policy says its data shall not go to
   people or platforms "engaging in ... virtual trading or simulation". Upstox's page is the direct permission; a written confirmation removes the doubt.
2. **Nobody else may see the data.** This repository is public, and files stored by its GitHub runs can be downloaded by others. Prices, and results that contain prices, must stay on
   a private machine. The dashboard could show totals only, if Upstox agrees.
3. **Forward evidence needs a recorder running 09:15-15:30.** Downloading the day afterwards counts as history, not as live. The laptop is not always on, and
   no free private machine has been identified.
4. **Bid and ask exist only live**, not in the history.
5. A strategy that asks Groq would send headlines to a third party. That needs a yes from the news provider.

## Drafts for review (nothing has been sent)

### A. Upstox, support@upstox.com: recommended

> Subject: Written confirmation of private API use for paper trading research
>
> Hello,
> I am an individual [with / planning to open] an Upstox account. I want to use the read-only Analytics Token for private, non-commercial research. No orders would be placed through it.
> Your API Usage Policy allows local storage, backtesting and paper trading with virtual capital for private use. Please confirm:
> 1. This covers one-minute candles and live bid/ask for about 25 NSE stocks and one ETF, plus Nifty 50, India VIX and the global indices, collected automatically and kept long term.
> 2. It holds although NSE's Data Usage and Data Sharing Policy (clause 7.4) restricts data for "virtual trading or simulation", and I need no separate exchange licence.
> 3. I may store News API headlines and timestamps for the same private research, and have them classified by an external AI service.
> 4. I may publish totals that contain no market data, such as number of trades and percentage result.
> Thank you,
> [name, client ID]

### B. NSE Data & Analytics, marketdata@nse.co.in: fallback

> Subject: Permission or licence for private paper-trading research
>
> Hello,
> I am an individual researching rule-based strategies with virtual money only: no orders, no clients, no platform, no redistribution, no commercial use.
> I need one-minute OHLCV for about 25 NSE cash-market stocks and one ETF: past data if available, and about 12 months of new data with delivery times. Bid/ask, India VIX and Nifty 50 would help.
> 1. Your policy (clause 7.4) and historical data undertaking exclude "virtual trading or simulation". Does this cover private strategy testing by one person?
> 2. If it does, can you give written permission covering automated receipt, storage, backtesting and simulated trading?
> 3. If not, which product or authorised vendor licence allows it, and at what cost, including any waiver for non-commercial users (clause 8.3)?
> I will not start or buy anything before your written answer.
> Thank you,
> [name, contact]

## Proposed evaluation, once data is authorised (needs approval; not registered)

Same seven strategies and settings as `prereg.json`. No new ones, no tuning.

| Stage | Data | Purpose | May influence the rules? |
|---|---|---|---|
| 1. History | Jan 2022 to the day before registration | File checks, and one run of the fixed rules marked exploratory | **No.** 2019-2026 was already used twice |
| 2. Dry week | 5 live-recorded days | Delay, gaps, reconciliation | No. Not counted |
| 3. Register | | Lock code, data source and permission reference by hash | |
| 4. Holdout | The next 250 trading days, recorded live | The only evidence. One look, at the end | Never |

- **Costs:** Indian fees, measured bid and ask, 2 bps slippage, limited fill size. Repeated at double spread and slippage, and with later data.
- **Benchmarks:** no trading, matched random entries, buy and hold of the same stocks with the same costs.
- **Reported:** net result, average per trade, number of trades and days, 95% range by whole days, largest drop, corrected p-value for seven strategies.
- **Pass:** at least 60 trades; 95% range above zero after costs; better than random after correction; still positive at double costs; coverage of at least 95%. Anything else is NEGATIVE or INCONCLUSIVE.
- **What it can detect:** if single trades vary by about 0.60% (an assumption), 60 trades reveal only an average edge near 0.27% a trade after costs, and 300 trades about 0.12%. Smaller edges will most likely end INCONCLUSIVE.
