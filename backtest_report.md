# Back-test grid: 1H sweep + 5M IFVG (crypto)

Period: 2026-10-24 to 2026-12-23 (60 days) | coins: 50 | max 10 signals/day
In-sample (IS) = first 2/3 of the period, out-of-sample (OOS) = last 1/3. Costs: 0.20% and 0.10% round trip.
Net R columns include costs. Gross = before costs.

| Variant | Plan | Sig/day | IS trades | IS net R | OOS trades | OOS SL% | OOS gross R | OOS net R (0.2%) | OOS net R (0.1%) |
|---|---|---|---|---|---|---|---|---|---|
| min stop 0.3% | RR2 | 10.1 | 408 | -67 | 191 | 67% | -2 | -47 | -24 |
| min stop 0.3% | RR3 | 10.1 | 405 | -41 | 191 | 76% | -7 | -52 | -29 |
| min stop 0.3% | RR2 +BE | 10.1 | 410 | -87 | 191 | 50% | +10 | -35 | -12 |
| min stop 0.3% | RR3 +BE | 10.1 | 407 | -71 | 191 | 50% | +9 | -36 | -13 |
| min stop 0.3% + 4H trend | RR2 | 10.1 | 407 | -17 | 194 | 69% | -11 | -59 | -35 |
| min stop 0.3% + 4H trend | RR3 | 10.1 | 407 | +19 | 194 | 75% | -2 | -50 | -26 |
| min stop 0.3% + 4H trend | RR2 +BE | 10.1 | 407 | -55 | 194 | 52% | -6 | -54 | -30 |
| min stop 0.3% + 4H trend | RR3 +BE | 10.1 | 407 | -35 | 194 | 52% | +2 | -46 | -22 |
| min stop 0.6% | RR2 | 10.1 | 408 | -56 | 191 | 70% | -17 | -54 | -35 |
| min stop 0.6% | RR3 | 10.1 | 405 | -23 | 191 | 79% | -27 | -64 | -45 |
| min stop 0.6% | RR2 +BE | 10.1 | 410 | -73 | 191 | 52% | -2 | -39 | -20 |
| min stop 0.6% | RR3 +BE | 10.1 | 407 | -50 | 191 | 52% | -7 | -44 | -25 |
| min stop 0.6% + 4H trend | RR2 | 10.1 | 406 | +10 | 195 | 69% | -12 | -50 | -31 |
| min stop 0.6% + 4H trend | RR3 | 10.1 | 406 | +30 | 195 | 76% | -7 | -45 | -26 |
| min stop 0.6% + 4H trend | RR2 +BE | 10.1 | 406 | -27 | 195 | 51% | -9 | -47 | -28 |
| min stop 0.6% + 4H trend | RR3 +BE | 10.1 | 406 | -5 | 195 | 51% | +0 | -38 | -19 |
| min stop 1.0% | RR2 | 10.0 | 408 | -45 | 190 | 67% | -1 | -28 | -14 |
| min stop 1.0% | RR3 | 10.0 | 404 | -29 | 190 | 76% | -10 | -37 | -23 |
| min stop 1.0% | RR2 +BE | 10.0 | 410 | -66 | 190 | 47% | +12 | -15 | -1 |
| min stop 1.0% | RR3 +BE | 10.0 | 407 | -55 | 190 | 47% | -3 | -30 | -16 |
| min stop 1.0% + 4H trend | RR2 | 9.8 | 392 | -30 | 195 | 77% | -60 | -88 | -74 |
| min stop 1.0% + 4H trend | RR3 | 9.8 | 391 | -38 | 195 | 84% | -71 | -99 | -85 |
| min stop 1.0% + 4H trend | RR2 +BE | 9.8 | 392 | -52 | 195 | 59% | -45 | -73 | -59 |
| min stop 1.0% + 4H trend | RR3 +BE | 9.8 | 392 | -46 | 195 | 59% | -43 | -71 | -57 |

## Verdict (automatic, cautious)
- Best on the in-sample part: min stop 0.6% + 4H trend / RR3 (IS +30R). Its out-of-sample result: -45R over 195 trades.
- No variant is positive on both in-sample and out-of-sample after costs. No edge shown: do not post these as signals.

## Limits
- One trade at a time per coin; coins are not portfolio-limited.
- Several variants were compared on the same data, so a good-looking one can be luck (overfitting).
- Candles hide the order of moves inside a candle (stop assumed first). Spread and funding are not modelled.
- Results depend on the period tested and do not predict the future.
