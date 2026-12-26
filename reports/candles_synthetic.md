# Candles, news and market context

**Virtual rupees only. Not financial advice.** Written by `research/candles.py`.

- Registration `4c32731f19f11c7c`, code `c01d8f6545a2a6df`, commit `dd8de84ba30e`.
- False alarms: in 40 worlds with no effect, candles looked better than random (p < 0.05) in 2; about 2 expected.

## Planted effect (made-up prices)

60 trading days, 2025-01-06 to 2025-03-28; 31500 complete candles. No trading: 0.

Buy and hold, one INR 2,000 account per stock, same costs: average +3494.12 INR, worst drop 0.00, 7 of 7 affordable.

| Strategy | Signals | Trades | Net INR | Worst drop INR | Won | Per trade INR | Per trade bps (95% range) | Before charges bps | Sharpe | Random bps* | p vs random | p vs zero (Holm) | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| candles | 1017 | 289 | +3053.28 | 0.00 | 93% | +10.56 | +63.4 (+58.7 to +68.0) | +74.1 | +47.3 | +1.5 | 0.005 | 0.003 | software check only, says nothing about markets |
| news | 146 | 109 | +905.06 | 16.15 | 83% | +8.30 | +48.8 (+37.3 to +60.3) | +59.4 | +12.6 | +3.5 | 0.005 | 0.003 | software check only, says nothing about markets |
| news + candle | 22 | 22 | +312.87 | 4.07 | 91% | +14.22 | +83.9 (+66.1 to +102.0) | +94.6 | +8.8 | +3.4 | 0.005 | 0.003 | software check only, says nothing about markets |
| context | 23 | 23 | +32.62 | 20.44 | 35% | +1.42 | +8.8 (-15.3 to +35.7) | +19.5 | +1.5 | +1.3 | 0.312 | 0.234 | software check only, says nothing about markets |
| candles + context | 367 | 105 | +1182.82 | 0.00 | 94% | +11.26 | +67.9 (+60.2 to +75.3) | +78.6 | +11.5 | +60.4 | 0.077 | 0.003 | software check only, says nothing about markets |
| news + context | 57 | 46 | +452.20 | 7.91 | 83% | +9.83 | +60.6 (+43.3 to +76.7) | +71.2 | +7.8 | +39.2 | 0.057 | 0.003 | software check only, says nothing about markets |
| news + candle + context | 7 | 7 | +125.78 | 0.00 | 100% | +17.97 | +109.6 (+104.0 to +114.6) | +120.4 | +4.8 | +75.8 | 0.056 | 0.003 | software check only, says nothing about markets |

*Without context: same number of entries, same days, random stock and time. With context: the days the rule skipped, and p is against the same number of days picked at random.

Mean trade in bps when costs or data delay change:

| Case | candles | news | news + candle | context | candles + context | news + context | news + candle + context |
|---|---|---|---|---|---|---|---|
| no spread or slippage | +72.6 (290 trades) | +57.1 (109 trades) | +91.1 (22 trades) | +18.1 (23 trades) | +76.8 (105 trades) | +67.1 (46 trades) | +116.7 (7 trades) |
| as registered | +63.4 (289 trades) | +48.8 (109 trades) | +83.9 (22 trades) | +8.8 (23 trades) | +67.9 (105 trades) | +60.6 (46 trades) | +109.6 (7 trades) |
| double spread and slippage | +54.2 (289 trades) | +39.7 (109 trades) | +77.2 (22 trades) | -1.5 (23 trades) | +59.5 (105 trades) | +53.2 (46 trades) | +106.5 (7 trades) |
| data 1 min later | +62.1 (288 trades) | +50.5 (106 trades) | +82.0 (22 trades) | +9.1 (23 trades) | +66.8 (104 trades) | +61.7 (45 trades) | +110.9 (7 trades) |
| data 5 min later | +60.8 (247 trades) | +56.9 (103 trades) | +94.3 (21 trades) | +7.4 (23 trades) | +64.4 (86 trades) | +67.6 (42 trades) | +118.7 (7 trades) |
| data 15 min later | +43.9 (199 trades) | +67.1 (90 trades) | +71.1 (20 trades) | +10.4 (23 trades) | +47.0 (73 trades) | +60.4 (36 trades) | +84.0 (7 trades) |

Single patterns (secondary, not corrected for multiple tests):

| Pattern | Seen | Trades | Per trade bps (95% range) |
|---|---|---|---|
| hammer | 221 | 131 | +56.6 (+49.4 to +63.8) |
| shooting_star | 411 | not traded | long-only account |
| doji | 1856 | not traded | long-only account |
| bullish_engulfing | 740 | 267 | +61.9 (+57.6 to +66.5) |
| bearish_engulfing | 1230 | not traded | long-only account |
| morning_star | 99 | 73 | +71.9 (+63.6 to +79.2) |
| evening_star | 253 | not traded | long-only account |

Context features on `context` (exploratory; trades from 10:01 on):

| Rule | Days known | Days taken | Trades | Taken bps | Skipped bps | Difference (95% range) | p vs random days |
|---|---|---|---|---|---|---|---|
| all features | 97% | 23 | 23 | +8.8 | +1.3 | +7.6 (-22.1 to +37.3) | 0.312 |
| without gift | 97% | 17 | 17 | +18.6 | -1.7 | +20.3 (-13.3 to +53.5) | 0.101 |
| without us | 97% | 22 | 22 | +12.5 | -0.7 | +13.2 (-17.2 to +43.1) | 0.188 |
| without breadth | 98% | 7 | 7 | +61.6 | -2.4 | +64.0 (+13.4 to +103.0) | 0.002 |
| without opening_range | 97% | 22 | 22 | +14.9 | -2.3 | +17.2 (-13.7 to +47.0) | 0.129 |
| without vix veto | 97% | 23 | 23 | +8.8 | +1.3 | +7.6 (-22.1 to +37.3) | 0.312 |
| only vix veto | 98% | 59 | 59 | +5.2 | n/a | n/a (n/a to n/a) | n/a |
| only gift | 98% | 20 | 20 | +19.1 | -2.0 | +21.1 (-8.4 to +52.9) | 0.084 |
| only us | 98% | 18 | 18 | +29.0 | -5.3 | +34.2 (+1.3 to +65.1) | 0.015 |
| only breadth | 97% | 58 | 58 | +4.3 | n/a | n/a (n/a to n/a) | n/a |
| only opening_range | 100% | 10 | 10 | +1.7 | +5.8 | -4.0 (-36.5 to +34.5) | 0.565 |

Context features on `candles + context` (exploratory; trades from 10:01 on):

| Rule | Days known | Days taken | Trades | Taken bps | Skipped bps | Difference (95% range) | p vs random days |
|---|---|---|---|---|---|---|---|
| all features | 97% | 23 | 105 | +67.9 | +60.4 | +7.5 (-1.7 to +17.5) | 0.077 |
| without gift | 97% | 17 | 79 | +61.6 | +64.1 | -2.5 (-13.9 to +9.0) | 0.673 |
| without us | 97% | 22 | 104 | +68.7 | +59.9 | +8.7 (-1.2 to +18.2) | 0.058 |
| without breadth | 98% | 7 | 31 | +70.1 | +62.5 | +7.6 (-7.3 to +23.0) | 0.171 |
| without opening_range | 97% | 22 | 97 | +68.5 | +60.4 | +8.1 (-1.8 to +18.3) | 0.064 |
| without vix veto | 97% | 23 | 105 | +67.9 | +60.4 | +7.5 (-1.7 to +17.5) | 0.077 |
| only vix veto | 98% | 59 | 272 | +63.3 | n/a | n/a (n/a to n/a) | n/a |
| only gift | 98% | 20 | 93 | +69.2 | +60.3 | +8.9 (-0.3 to +18.3) | 0.051 |
| only us | 98% | 18 | 79 | +63.7 | +63.2 | +0.6 (-9.9 to +11.7) | 0.459 |
| only breadth | 97% | 58 | 267 | +63.3 | n/a | n/a (n/a to n/a) | n/a |
| only opening_range | 100% | 10 | 47 | +56.3 | +65.3 | -9.1 (-23.5 to +4.2) | 0.915 |

Context features on `news + context` (exploratory; trades from 10:01 on):

| Rule | Days known | Days taken | Trades | Taken bps | Skipped bps | Difference (95% range) | p vs random days |
|---|---|---|---|---|---|---|---|
| all features | 97% | 23 | 46 | +60.6 | +39.2 | +21.4 (-4.1 to +46.3) | 0.057 |
| without gift | 97% | 17 | 31 | +51.8 | +48.9 | +2.9 (-26.9 to +29.9) | 0.429 |
| without us | 97% | 22 | 44 | +54.9 | +45.3 | +9.6 (-15.5 to +34.9) | 0.250 |
| without breadth | 98% | 7 | 20 | +54.9 | +47.4 | +7.4 (-30.6 to +35.9) | 0.346 |
| without opening_range | 97% | 22 | 49 | +65.5 | +32.1 | +33.3 (+9.2 to +56.4) | 0.012 |
| without vix veto | 97% | 23 | 46 | +60.6 | +39.2 | +21.4 (-4.1 to +46.3) | 0.057 |
| only vix veto | 98% | 59 | 95 | +49.0 | n/a | n/a (n/a to n/a) | n/a |
| only gift | 98% | 20 | 39 | +58.0 | +42.7 | +15.3 (-9.4 to +39.4) | 0.130 |
| only us | 98% | 18 | 37 | +48.2 | +49.5 | -1.4 (-27.4 to +22.7) | 0.528 |
| only breadth | 97% | 58 | 92 | +49.9 | n/a | n/a (n/a to n/a) | n/a |
| only opening_range | 100% | 10 | 19 | +56.2 | +48.2 | +8.0 (-38.3 to +35.8) | 0.305 |

Context features on `news + candle + context` (exploratory; trades from 10:01 on):

| Rule | Days known | Days taken | Trades | Taken bps | Skipped bps | Difference (95% range) | p vs random days |
|---|---|---|---|---|---|---|---|
| all features | 97% | 23 | 7 | +109.6 | +75.8 | +33.8 (+5.8 to +62.0) | 0.056 |
| without gift | 97% | 17 | 5 | +109.8 | +80.6 | n/a (n/a to n/a) | n/a |
| without us | 97% | 22 | 8 | +104.3 | +76.6 | +27.7 (-4.4 to +55.4) | 0.102 |
| without breadth | 98% | 7 | 3 | +108.8 | +79.1 | n/a (n/a to n/a) | n/a |
| without opening_range | 97% | 22 | 7 | +109.5 | +75.9 | +33.6 (+6.2 to +60.3) | 0.057 |
| without vix veto | 97% | 23 | 7 | +109.6 | +75.8 | +33.8 (+5.8 to +62.0) | 0.056 |
| only vix veto | 98% | 59 | 21 | +83.3 | n/a | n/a (n/a to n/a) | n/a |
| only gift | 98% | 20 | 4 | +106.1 | +78.0 | n/a (n/a to n/a) | n/a |
| only us | 98% | 18 | 6 | +86.1 | +82.3 | n/a (n/a to n/a) | n/a |
| only breadth | 97% | 58 | 19 | +88.3 | n/a | n/a (n/a to n/a) | n/a |
| only opening_range | 100% | 10 | 6 | +102.6 | +75.6 | +27.0 (-5.7 to +53.0) | 0.170 |

Does the reading at 10:01 predict the market ETF? Rank correlation; 0 means no.

| Feature | Target | Days | Coverage | Correlation (95% range) | Same direction |
|---|---|---|---|---|---|
| gift | next 45 min | 59 | 98% | +0.06 (-0.24 to +0.31) | 53% |
| us | next 45 min | 59 | 98% | +0.32 (+0.02 to +0.56) | 54% |
| breadth | next 45 min | 58 | 97% | -0.09 (-0.34 to +0.19) | 67% |
| opening_range | next 45 min | 60 | 100% | -0.10 (-0.31 to +0.14) | 50% |
| vix | next 45 min | 59 | 98% | -0.17 (-0.41 to +0.13) | n/a |
| asia | next 45 min | 59 | 98% | +0.15 (-0.11 to +0.39) | 56% |
| gap | next 45 min | 59 | 98% | -0.20 (-0.42 to +0.04) | 39% |
| gift | to 15:00 | 59 | 98% | +0.13 (-0.14 to +0.39) | 59% |
| us | to 15:00 | 59 | 98% | -0.05 (-0.32 to +0.23) | 51% |
| breadth | to 15:00 | 58 | 97% | -0.11 (-0.33 to +0.13) | 98% |
| opening_range | to 15:00 | 60 | 100% | -0.06 (-0.34 to +0.24) | 61% |
| vix | to 15:00 | 59 | 98% | -0.04 (-0.30 to +0.21) | n/a |
| asia | to 15:00 | 59 | 98% | +0.09 (-0.14 to +0.35) | 46% |
| gap | to 15:00 | 59 | 98% | -0.27 (-0.49 to +0.01) | 42% |

Walk-forward over 32 settings: next-block mean +59.8 bps (+54.3 to +65.3), 149 trades. block 1: chosen on +66.3, then got +58.4; block 2: chosen on +64.6, then got +66.3; block 3: chosen on +65.0, then got +54.4.

## No effect (made-up prices)

60 trading days, 2025-01-06 to 2025-03-28; 31500 complete candles. No trading: 0.

Buy and hold, one INR 2,000 account per stock, same costs: average -40.83 INR, worst drop 58.46, 7 of 7 affordable.

| Strategy | Signals | Trades | Net INR | Worst drop INR | Won | Per trade INR | Per trade bps (95% range) | Before charges bps | Sharpe | Random bps* | p vs random | p vs zero (Holm) | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| candles | 1425 | 316 | -942.26 | 942.26 | 28% | -2.98 | -16.7 (-20.4 to -12.8) | -6.1 | -17.4 | -20.9 | 0.005 | 1.000 | software check only, says nothing about markets |
| news | 146 | 106 | -501.41 | 505.86 | 17% | -4.73 | -25.5 (-30.9 to -20.2) | -14.9 | -16.7 | -21.0 | 0.910 | 1.000 | software check only, says nothing about markets |
| news + candle | 39 | 34 | -164.56 | 165.94 | 21% | -4.84 | -26.0 (-37.5 to -13.6) | -15.4 | -6.2 | -21.0 | 0.776 | 1.000 | software check only, says nothing about markets |
| context | 14 | 14 | -38.11 | 38.81 | 29% | -2.72 | -17.9 (-33.6 to -3.3) | -7.3 | -4.2 | -23.3 | 0.303 | 1.000 | software check only, says nothing about markets |
| candles + context | 327 | 71 | -137.88 | 137.88 | 37% | -1.94 | -11.7 (-19.7 to -3.4) | -1.0 | -4.8 | -18.5 | 0.067 | 1.000 | software check only, says nothing about markets |
| news + context | 37 | 27 | -127.14 | 127.14 | 19% | -4.71 | -25.7 (-37.9 to -13.4) | -15.1 | -5.8 | -26.5 | 0.455 | 1.000 | software check only, says nothing about markets |
| news + candle + context | 8 | 6 | -16.62 | 16.66 | 33% | -2.77 | -15.7 (-37.0 to +4.2) | -5.1 | -2.8 | -25.5 | 0.281 | 1.000 | software check only, says nothing about markets |

*Without context: same number of entries, same days, random stock and time. With context: the days the rule skipped, and p is against the same number of days picked at random.

The 10% drawdown stop would have ended the paper account for: candles, news. The table ignores that stop, so that the average trade is not biased by when trading ended.

Mean trade in bps when costs or data delay change:

| Case | candles | news | news + candle | context | candles + context | news + context | news + candle + context |
|---|---|---|---|---|---|---|---|
| no spread or slippage | -6.9 (316 trades) | -15.7 (106 trades) | -14.1 (34 trades) | -7.5 (14 trades) | -2.9 (71 trades) | -15.8 (27 trades) | -5.7 (6 trades) |
| as registered | -16.7 (316 trades) | -25.5 (106 trades) | -26.0 (34 trades) | -17.9 (14 trades) | -11.7 (71 trades) | -25.7 (27 trades) | -15.7 (6 trades) |
| double spread and slippage | -27.6 (310 trades) | -35.9 (106 trades) | -33.9 (34 trades) | -27.5 (14 trades) | -21.7 (71 trades) | -35.0 (27 trades) | -25.7 (6 trades) |
| data 1 min later | -16.2 (316 trades) | -25.2 (102 trades) | -22.8 (34 trades) | -17.5 (14 trades) | -12.6 (70 trades) | -24.7 (26 trades) | -16.5 (6 trades) |
| data 5 min later | -15.5 (272 trades) | -25.3 (97 trades) | -19.4 (31 trades) | -20.6 (14 trades) | -17.4 (60 trades) | -22.6 (25 trades) | -9.7 (5 trades) |
| data 15 min later | -15.3 (220 trades) | -26.7 (89 trades) | -20.3 (30 trades) | -15.9 (14 trades) | -16.0 (49 trades) | -21.5 (22 trades) | -12.8 (5 trades) |

Single patterns (secondary, not corrected for multiple tests):

| Pattern | Seen | Trades | Per trade bps (95% range) |
|---|---|---|---|
| hammer | 317 | 163 | -22.4 (-27.2 to -17.4) |
| shooting_star | 287 | not traded | long-only account |
| doji | 2120 | not traded | long-only account |
| bullish_engulfing | 1033 | 291 | -17.2 (-21.0 to -13.2) |
| bearish_engulfing | 986 | not traded | long-only account |
| morning_star | 144 | 93 | -21.7 (-28.4 to -14.7) |
| evening_star | 186 | not traded | long-only account |

Context features on `context` (exploratory; trades from 10:01 on):

| Rule | Days known | Days taken | Trades | Taken bps | Skipped bps | Difference (95% range) | p vs random days |
|---|---|---|---|---|---|---|---|
| all features | 97% | 14 | 14 | -17.9 | -23.3 | +5.4 (-13.4 to +23.6) | 0.303 |
| without gift | 97% | 6 | 6 | -3.9 | -24.1 | +20.3 (-11.0 to +49.4) | 0.070 |
| without us | 97% | 11 | 11 | -16.2 | -23.4 | +7.2 (-11.9 to +25.1) | 0.257 |
| without breadth | 98% | 7 | 7 | -25.9 | -21.5 | -4.4 (-36.5 to +25.7) | 0.633 |
| without opening_range | 97% | 12 | 12 | -19.9 | -22.6 | +2.7 (-16.8 to +21.8) | 0.400 |
| without vix veto | 97% | 14 | 14 | -17.9 | -23.3 | +5.4 (-13.4 to +23.6) | 0.303 |
| only vix veto | 98% | 59 | 59 | -22.0 | n/a | n/a (n/a to n/a) | n/a |
| only gift | 98% | 20 | 20 | -24.4 | -20.8 | -3.6 (-20.5 to +11.8) | 0.653 |
| only us | 98% | 18 | 18 | -25.5 | -20.4 | -5.1 (-23.9 to +14.1) | 0.716 |
| only breadth | 97% | 24 | 24 | -7.9 | -32.0 | +24.0 (+8.9 to +39.0) | 0.004 |
| only opening_range | 100% | 10 | 10 | -24.7 | -21.0 | -3.8 (-23.4 to +15.8) | 0.625 |

Context features on `candles + context` (exploratory; trades from 10:01 on):

| Rule | Days known | Days taken | Trades | Taken bps | Skipped bps | Difference (95% range) | p vs random days |
|---|---|---|---|---|---|---|---|
| all features | 97% | 14 | 71 | -11.7 | -18.5 | +6.8 (-2.4 to +15.8) | 0.067 |
| without gift | 97% | 6 | 30 | -11.9 | -17.4 | +5.5 (-4.4 to +14.0) | 0.186 |
| without us | 97% | 11 | 55 | -6.4 | -19.2 | +12.9 (+4.0 to +21.6) | 0.007 |
| without breadth | 98% | 7 | 38 | -16.5 | -17.0 | +0.5 (-10.1 to +9.8) | 0.467 |
| without opening_range | 97% | 12 | 62 | -9.0 | -18.9 | +10.0 (+0.2 to +19.8) | 0.022 |
| without vix veto | 97% | 14 | 71 | -11.7 | -18.5 | +6.8 (-2.4 to +15.8) | 0.067 |
| only vix veto | 98% | 59 | 304 | -17.0 | n/a | n/a (n/a to n/a) | n/a |
| only gift | 98% | 20 | 101 | -13.2 | -18.8 | +5.6 (-2.6 to +14.0) | 0.089 |
| only us | 98% | 18 | 94 | -16.3 | -17.3 | +0.9 (-6.8 to +8.2) | 0.425 |
| only breadth | 97% | 24 | 122 | -15.9 | -17.5 | +1.6 (-6.6 to +10.1) | 0.327 |
| only opening_range | 100% | 10 | 51 | -12.5 | -17.7 | +5.1 (-4.4 to +15.9) | 0.182 |

Context features on `news + context` (exploratory; trades from 10:01 on):

| Rule | Days known | Days taken | Trades | Taken bps | Skipped bps | Difference (95% range) | p vs random days |
|---|---|---|---|---|---|---|---|
| all features | 97% | 14 | 27 | -25.7 | -26.5 | +0.8 (-12.4 to +15.3) | 0.455 |
| without gift | 97% | 6 | 12 | -23.2 | -26.8 | +3.6 (-19.7 to +25.5) | 0.341 |
| without us | 97% | 11 | 22 | -22.2 | -27.6 | +5.4 (-9.9 to +20.6) | 0.244 |
| without breadth | 98% | 7 | 17 | -28.5 | -25.9 | -2.6 (-21.9 to +16.1) | 0.601 |
| without opening_range | 97% | 12 | 28 | -24.5 | -27.1 | +2.6 (-10.8 to +16.2) | 0.366 |
| without vix veto | 97% | 14 | 27 | -25.7 | -26.5 | +0.8 (-12.4 to +15.3) | 0.455 |
| only vix veto | 98% | 59 | 91 | -26.4 | n/a | n/a (n/a to n/a) | n/a |
| only gift | 98% | 20 | 36 | -26.3 | -26.5 | +0.1 (-13.1 to +12.8) | 0.475 |
| only us | 98% | 18 | 34 | -27.2 | -26.0 | -1.2 (-13.5 to +11.0) | 0.570 |
| only breadth | 97% | 24 | 37 | -31.4 | -22.6 | -8.8 (-19.1 to +2.8) | 0.915 |
| only opening_range | 100% | 10 | 16 | -24.8 | -25.8 | +1.0 (-17.9 to +16.4) | 0.460 |

Context features on `news + candle + context` (exploratory; trades from 10:01 on):

| Rule | Days known | Days taken | Trades | Taken bps | Skipped bps | Difference (95% range) | p vs random days |
|---|---|---|---|---|---|---|---|
| all features | 97% | 14 | 6 | -15.7 | -25.5 | +9.8 (-15.1 to +33.5) | 0.281 |
| without gift | 97% | 6 | 5 | -7.7 | -26.8 | n/a (n/a to n/a) | n/a |
| without us | 97% | 11 | 4 | -8.2 | -25.9 | n/a (n/a to n/a) | n/a |
| without breadth | 98% | 7 | 7 | -14.6 | -28.3 | +13.7 (-7.9 to +34.8) | 0.165 |
| without opening_range | 97% | 12 | 8 | -21.1 | -24.4 | +3.3 (-22.7 to +27.3) | 0.408 |
| without vix veto | 97% | 14 | 6 | -15.7 | -25.5 | +9.8 (-15.1 to +33.5) | 0.281 |
| only vix veto | 98% | 59 | 32 | -25.3 | n/a | n/a (n/a to n/a) | n/a |
| only gift | 98% | 20 | 10 | -14.1 | -30.4 | +16.2 (-7.3 to +37.7) | 0.085 |
| only us | 98% | 18 | 14 | -30.1 | -21.6 | -8.5 (-29.9 to +13.9) | 0.757 |
| only breadth | 97% | 24 | 10 | -26.5 | -21.9 | -4.6 (-29.4 to +25.5) | 0.633 |
| only opening_range | 100% | 10 | 6 | -16.9 | -26.0 | +9.1 (-13.0 to +26.7) | 0.263 |

Does the reading at 10:01 predict the market ETF? Rank correlation; 0 means no.

| Feature | Target | Days | Coverage | Correlation (95% range) | Same direction |
|---|---|---|---|---|---|
| gift | next 45 min | 59 | 98% | -0.06 (-0.32 to +0.21) | 49% |
| us | next 45 min | 59 | 98% | +0.12 (-0.16 to +0.40) | 51% |
| breadth | next 45 min | 58 | 97% | +0.36 (+0.10 to +0.56) | 72% |
| opening_range | next 45 min | 60 | 100% | -0.08 (-0.30 to +0.16) | 56% |
| vix | next 45 min | 59 | 98% | -0.22 (-0.49 to +0.09) | n/a |
| asia | next 45 min | 59 | 98% | +0.14 (-0.12 to +0.39) | 49% |
| gap | next 45 min | 59 | 98% | -0.14 (-0.42 to +0.11) | 39% |
| gift | to 15:00 | 59 | 98% | +0.08 (-0.20 to +0.35) | 53% |
| us | to 15:00 | 59 | 98% | -0.01 (-0.31 to +0.26) | 51% |
| breadth | to 15:00 | 58 | 97% | -0.09 (-0.33 to +0.15) | 42% |
| opening_range | to 15:00 | 60 | 100% | +0.10 (-0.21 to +0.38) | 56% |
| vix | to 15:00 | 59 | 98% | -0.05 (-0.30 to +0.20) | n/a |
| asia | to 15:00 | 59 | 98% | +0.02 (-0.27 to +0.26) | 46% |
| gap | to 15:00 | 59 | 98% | -0.01 (-0.26 to +0.23) | 42% |

Walk-forward over 32 settings: next-block mean -17.4 bps (-27.6 to -7.8), 39 trades. block 1: chosen on -10.0, then got -24.5; block 2: chosen on -12.8, then got -18.7; block 3: chosen on -13.6, then got -9.3.
