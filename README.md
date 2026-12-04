# BTC Ledger — Trade 14 Assets, Keep the Most BTC

[![BTC Ledger](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/c/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![Rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/yylunpdo/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/rank.svg)](https://make.fun/c/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
[![Reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/yylunpdo/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/reward.svg)](https://make.fun/c/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)

A paper-trading bot for the [BTC Ledger bounty](https://make.fun/c/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4)
(50 USDC total: 30 / 14 / 6 USDC). It starts with 1 BTC of paper money and
trades ETH, SOL and RAY against BTC on 15-minute candles, paying a 0.3% fee
per trade. Score: final BTC × (1 − worst drawdown).

## Strategy

Guarded dual-horizon trend-following, exact integers only — see
[STRATEGY.md](STRATEGY.md). In short: buy 20% of total holdings only when
the 4-candle return exceeds +0.3% **and** the 12-candle return exceeds
+2.0%; sell on a 4-candle return below −0.8% or a 4% trailing stop; and if
total holdings ever fall 0.8% below their peak, liquidate everything and
pause new buys for 12 steps.

## Practice-window backtest (1–4 Dec 2026, 288 steps)

| | Final BTC | Score | Worst drawdown | Trades |
|---|---|---|---|---|
| This bot | 1.014638 | 1.001404 | 1.304% | 8 |
| Hold baseline | 1.000000 | 1.000000 | 0.000% | 0 |
| Momentum baseline | 0.787967 | 0.620892 | 21.203% | 440 |

On a geometrically mirrored (downtrend) copy of the same window the bot
scores 0.986087 with a 0.741% drawdown — the guard keeps the downside
small whichever way the final window (11–14 Dec 2026) moves.

## Run

```sh
python3 main.py < candles.jsonl
```

One JSON candle line in per asset per step, one JSON decision line out
(`{"action":"hold"}` / `{"action":"buy","pct":20}` /
`{"action":"sell","pct":100}`). Standard library only, no network, no
secrets, deterministic: the same candles always give the same decisions.

## License

MIT — see [LICENSE](LICENSE).
