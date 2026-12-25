# Replay report

Generated 2026-12-26T01:20:34+05:30, data fingerprint `d92b7aab63690f78`.

**Paper trading simulation. Not financial advice.**

## planted (synthetic data)

Splits: {'train': ['2025-01-06', '2025-02-24', 36], 'validation': ['2025-02-25', '2025-03-12', 12], 'test': ['2025-03-13', '2025-03-28', 12]}

Frozen params `712125c94ba484fb`; tuning: {'train': 0.036011732975081534, 'validation': 0.013684101590262898, 'configs_tried': 12}

AI: NOT RUN: no --ai flag or GROQ_API_KEY. No AI numbers are shown because none exist.

| Strategy | OOS net return | Max drawdown | Trades | Precision | Coverage | Mean trade INR (95% CI) | Fees INR |
|---|---|---|---|---|---|---|---|
| rules_news_only | 1.25% | 0.20% | 22 | 77.27% | 25.84% | 567.73 [149.26, 918.1] | 1822 |
| rules_plus_market | 1.25% | 0.20% | 22 | 77.27% | 25.84% | 567.73 [149.26, 918.1] | 1822 |
| random_entry | 0.47% | 0.40% | 28 | 50.00% | 31.46% | 168.47 [-139.04, 529.03] | 2320 |
| no_trade | 0.00% | 0.00% | 0 | n/a | 0.00% | None  | 0 |
| buy_and_hold | -0.61% | 2.02% | 0 | n/a | n/a | None  | 208 |

## null (synthetic data)

Splits: {'train': ['2025-01-06', '2025-02-24', 36], 'validation': ['2025-02-25', '2025-03-12', 12], 'test': ['2025-03-13', '2025-03-28', 12]}

Frozen params `307ae5de2ac1f25f`; tuning: {'train': -0.014086482684296353, 'validation': -0.006931984390847301, 'configs_tried': 12}

AI: NOT RUN: no --ai flag or GROQ_API_KEY. No AI numbers are shown because none exist.

| Strategy | OOS net return | Max drawdown | Trades | Precision | Coverage | Mean trade INR (95% CI) | Fees INR |
|---|---|---|---|---|---|---|---|
| no_trade | 0.00% | 0.00% | 0 | n/a | 0.00% | None  | 0 |
| rules_news_only | -0.39% | 0.39% | 23 | 13.04% | 25.84% | -171.48 [-249.69, -94.82] | 1895 |
| rules_plus_market | -0.39% | 0.39% | 23 | 13.04% | 25.84% | -171.48 [-249.69, -94.82] | 1895 |
| random_entry | -0.52% | 0.58% | 29 | 20.69% | 32.58% | -180.19 [-251.47, -103.0] | 2384 |
| buy_and_hold | -1.98% | 3.21% | 0 | n/a | n/a | None  | 208 |
