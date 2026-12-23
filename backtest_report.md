# Back-test: 1H sweep + 5M IFVG

Period: 2026-11-08 to 2026-12-23 (45 days) | coins: 39
Costs: 0.20% round trip, converted to R per trade.
In-sample = first 2/3, out-of-sample = last 1/3.

## Rule only (no trend filter)
Signals taken: 3078 (68.4 per day)

**In-sample**
| Config | Trades | SL rate | Win rate | Net R (gross) | Net R (after costs) | Profit factor | Max DD (R) |
|---|---|---|---|---|---|---|---|
| RR1.5 | 2034 | 63% | 37% | -166.5 | -579.9 | 0.63 | 580.9 |
| RR2 | 2033 | 70% | 30% | -200.0 | -613.3 | 0.64 | 616.1 |
| RR3 | 2029 | 79% | 21% | -297.0 | -709.9 | 0.63 | 727.7 |
| RR1.5 +BE | 2037 | 53% | 30% | -182.5 | -596.1 | 0.57 | 596.2 |
| RR2 +BE | 2037 | 53% | 22% | -201.0 | -614.6 | 0.57 | 615.2 |
| RR3 +BE | 2036 | 53% | 14% | -232.0 | -645.5 | 0.55 | 647.1 |

**Out-of-sample**
| Config | Trades | SL rate | Win rate | Net R (gross) | Net R (after costs) | Profit factor | Max DD (R) |
|---|---|---|---|---|---|---|---|
| RR1.5 | 1036 | 59% | 41% | +19.0 | -209.5 | 0.72 | 210.0 |
| RR2 | 1036 | 65% | 35% | +65.0 | -163.5 | 0.8 | 167.2 |
| RR3 | 1022 | 74% | 26% | +42.0 | -185.2 | 0.8 | 211.1 |
| RR1.5 +BE | 1037 | 51% | 33% | -14.0 | -242.7 | 0.65 | 242.9 |
| RR2 +BE | 1037 | 51% | 26% | +13.0 | -215.7 | 0.69 | 220.4 |
| RR3 +BE | 1032 | 52% | 18% | +22.0 | -206.1 | 0.71 | 218.1 |

## With 4H EMA50 trend filter
Signals taken: 1667 (37.0 per day)

**In-sample**
| Config | Trades | SL rate | Win rate | Net R (gross) | Net R (after costs) | Profit factor | Max DD (R) |
|---|---|---|---|---|---|---|---|
| RR1.5 | 1088 | 60% | 40% | +4.5 | -233.1 | 0.71 | 241.4 |
| RR2 | 1088 | 65% | 35% | +43.0 | -194.6 | 0.78 | 247.2 |
| RR3 | 1085 | 73% | 26% | +67.0 | -170.3 | 0.82 | 308.6 |
| RR1.5 +BE | 1088 | 51% | 33% | -25.0 | -262.6 | 0.64 | 266.6 |
| RR2 +BE | 1088 | 51% | 26% | +3.0 | -234.6 | 0.68 | 242.7 |
| RR3 +BE | 1088 | 51% | 19% | +56.0 | -181.6 | 0.76 | 251.8 |

**Out-of-sample**
| Config | Trades | SL rate | Win rate | Net R (gross) | Net R (after costs) | Profit factor | Max DD (R) |
|---|---|---|---|---|---|---|---|
| RR1.5 | 576 | 64% | 36% | -53.5 | -189.4 | 0.58 | 189.4 |
| RR2 | 576 | 69% | 31% | -42.0 | -177.9 | 0.64 | 177.9 |
| RR3 | 573 | 77% | 23% | -53.0 | -188.7 | 0.65 | 189.4 |
| RR1.5 +BE | 576 | 58% | 30% | -71.0 | -206.9 | 0.51 | 206.9 |
| RR2 +BE | 576 | 58% | 23% | -62.0 | -197.9 | 0.54 | 197.9 |
| RR3 +BE | 575 | 58% | 16% | -50.0 | -185.9 | 0.58 | 186.9 |

## Verdict (automatic, cautious)
- Rule only (no trend filter) / your rule (RR2, no BE): 3069 trades, SL rate 68%, net after costs -776.9R; out-of-sample -163.5R over 1036 trades. NOT positive: no edge shown.
- With 4H EMA50 trend filter / your rule (RR2, no BE): 1664 trades, SL rate 67%, net after costs -372.6R; out-of-sample -177.9R over 576 trades. NOT positive: no edge shown.

## Per coin (first variant, your rule)
| Coin | Trades | Win rate | Net R after costs |
|---|---|---|---|
| SOXLB | 88 | 41% | +6.9 |
| PUMP | 99 | 39% | +0.8 |
| HYPE | 87 | 38% | -3.8 |
| SOXSB | 97 | 37% | -4.7 |
| NEAR | 98 | 37% | -7.2 |
| MEME | 47 | 32% | -8.7 |
| MUB | 88 | 38% | -9.8 |
| ZEC | 93 | 34% | -10.8 |
| NVDAB | 78 | 36% | -12.1 |
| SUI | 90 | 37% | -13.3 |
| ALGO | 87 | 34% | -13.4 |
| STRK | 81 | 33% | -13.7 |
| ADA | 72 | 33% | -13.8 |
| ENA | 83 | 32% | -15.6 |
| UNI | 105 | 35% | -16.4 |

## Per side
| Side | Trades | Win rate | Net R after costs |
|---|---|---|---|
| LONG | 1724 | 28% | -640.5 |
| SHORT | 1345 | 37% | -136.4 |

## Limits
- One trade at a time per coin. Coins are not portfolio-limited.
- Candles hide the order of moves inside a candle (stop assumed first).
- Spread, funding and partial fills are not modelled.
- Results depend on the market period tested and do not predict the future.
