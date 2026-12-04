# STRATEGY.md — BTC Ledger bot

## Idea in one paragraph

The score is `final BTC × (1 − worst drawdown)`, so a drawdown costs exactly
as much as the same percentage of final BTC. The bot therefore trades only
confirmed uptrends, in small size (20% of total holdings per asset), and
defends the downside with two independent exits plus an equity-level guard
that liquidates everything and pauses when equity slips 0.8% below its peak.
It never chases a single green candle: the baseline momentum bot, which buys
every up candle and sells every down candle, churns 440 trades on the
practice window and scores 0.621 BTC — the 0.3% fee per trade and the
one-candle fill lag eat it alive.

## Rules (exact integers throughout — no floats, no randomness, no time)

Per asset (ETH, SOL, RAY, quoted in BTC), the bot keeps the close history,
whether it holds a filled position, any pending order, and the highest close
since entry. It also reconstructs its own ledger exactly as the replay
engine does: BTC balance, quantities, latest closes, total holdings
`E = BTC + Σ qty × latest close`. Every comparison is integer arithmetic
(e.g. a 4-candle return above +0.3% is `(c − c4) × 1000 > c4 × 3`), so the
same candle stream always yields the same decisions and the two grading
runs agree byte for byte.

1. **Enter — dual-horizon confirmation.** Buy 20% of total holdings only
   when the asset is not held AND its 4-candle return exceeds +0.3% AND its
   12-candle return exceeds +2.0%. The 12-candle leg rejects the bounces
   that are common inside downtrends; the 4-candle leg requires the move to
   still be alive. A buy is only sent when the BTC balance covers it after
   other pending buys.
2. **Exit — reversal or trailing stop.** Sell 100% (the whole position)
   when the 4-candle return falls below −0.8%, or when the close drops
   below 96% of the highest close since entry (4% trailing stop).
3. **Equity guard — the drawdown cap.** If total holdings fall below
   99.2% of their peak, sell every held position immediately and pause all
   new buys for 12 steps (3 hours). This is what keeps the score's
   `(1 − drawdown)` factor near 1 even when the final window trends down.
4. **Fill tracking.** An order fills at the next candle's open, so a pending
   order is only counted as filled when the asset's next line closes exactly
   15 minutes after the decision; a later line means it was rejected and
   nothing changed. Orders on the last step never fill; sending one is
   harmless (the replay rejects it).

## Backtest (practice window 1–4 Dec 2026, 288 steps, exact-integer port of the house engine)

| Strategy | Final BTC | Score | Worst DD | Trades |
|---|---|---|---|---|
| Hold (0 trades — prize-ineligible) | 1.000000 | 1.000000 | 0.000% | 0 |
| Momentum baseline | 0.787967 | 0.620892 | 21.203% | 440 |
| **This bot** | **1.014638** | **1.001404** | **1.304%** | **8** |

Robustness checks on the same engine: first half 0.997295, second half
1.000937; on a geometrically mirrored (downtrend) copy of the window —
same volatility, opposite direction — final 0.993447, score 0.986087,
drawdown 0.741%, 6 trades. The chosen parameters sit in a flat-good
region: neighbouring settings (12-candle threshold 1.5–2.5%, guard
0.6–1.2%, buy 20–40%) all score 0.978–1.002 on the practice window and
0.979–0.993 on the mirrored window, so the result is not a knife-edge fit
to one window. A pyramid add-on buy was tested and rejected (more churn,
lower score on both windows).

## What the bot does NOT do

No leverage, no shorting (the protocol has none), no use of high/low
(information only — fills and marks use open/close), no volume (always 0),
no external data, no network, no environment secrets. It reads only the
candle lines on stdin and writes only one decision line per line in.
