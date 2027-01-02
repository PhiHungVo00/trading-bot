# Frozen exit-policy experiment (paper only)

**Exploratory, not a trading recommendation or independent holdout.** The
available local BTCUSDT perpetual snapshots were inspected in prior research.
No external market requests, API keys, actual orders, strategy promotion or
profitability guarantees. No use of synthetic data as evidence of returns.

## Fixed protocol before evaluation

Same entry family for every policy: existing causal trend crossover (SMA
8/24), 30 completed bars warm-up, decisions use only observed closed trade
candles, strict next eligible open *after* the close is observed (zero
additional observation lag, so decision at candle i's end executes first at
i+2). No position sizing or leverage search. Use the existing futures
account, isolated collateral, 10,000 simulated quote units, 1x leverage,
10% cash allocation, 0.5% maintenance fraction, 10% sampled-drawdown halt.
Use genuine provided aligned trade and mark OHLC and funding events.
Fee/slippage 5/5 bps per fill, and both doubled to 10/10 bps. Slippage is a
conservative combined adverse fill/spread proxy, not observed bid/ask data.
Force a costed close at the prespecified final candle; do not discard losses.

Four candidates, all reported for each fixed cost case:

| Policy | Initial risk exit | Favorable target | Trailing | Time stop |
|---|---:|---:|---:|---:|
| signal-only | None | None | None | None |
| atr-small-target | 1.5 ATR | 1 ATR | None | None |
| atr-balanced-time | 1.5 ATR | 1.5 ATR | None | 24 held bars |
| atr-trailing-time | 2 ATR | None | 2 ATR | 24 held bars |

ATR is the arithmetic mean of the last 14 completed true ranges, each
using the prior close; this is frozen at the **entry decision**, before
the future fill. Anchor thresholds on the modeled entry fill price, including
adverse slippage. Long and short mirror. Zero ATR means no managed entry until
the raw entry conditions are next valid; document the count if encountered.
No intra-bar threshold fill assumptions: only evaluate a completed candle's
high/low against pre-existing levels; if adverse and favorable thresholds
are both touched, record adverse-stop precedence. Any trigger schedules
a market exit for the same strict next-eligible open as normal signals.
Gaps may make the realized exit price much worse than its threshold.
Trailing uses only the favorable extreme of **previously completed** bars
for current threshold testing; ratchet only after testing. Existing trend
reversal can close/flip at the same eligible open. If a previously
scheduled exit/reversal already closes the old position before this
decision becomes executable, don't exit a new position for the old one.
After managed exit, remain flat while the raw trend stays in that direction;
only a change/neutralization of the original trend re-arms that direction.
All costs, funding, mark-price liquidation and halt handling come from the
existing engine, before any discretionary signal exit. Liquidation and
drawdown are possible; neither exit nor this simulation guarantees caps.

## Reporting and interpretation

Report every policy/cost/dataset combination in declaration order, no sorting
by win rate and no winner selection. On every case: counts of closed trades,
wins/losses/zero, after-cost win rate, mean realized net P&L and mean per-entry
notional return, profit factor (undefined if no losses), account return,
max sampled drawdown, fees, net funding, liquidations, halt, reason counts,
bar-exposure fraction and executed turnover normalized by starting equity.
Exposure counts bars for which capital was exposed; terminal and liquidation
bars counted conservatively, discretionary open exit bar excluded unless
a reversal opens another position. Liquidation settlement notional reported
separately from discretionary execution turnover.

For binomial win rate give a nominal 95% Wilson interval, **independence
illustration only** (adjacent financial trades are not IID). For 30+ closed
trades also report fixed-seed circular moving-block bootstrap, blocks of
5 consecutive trades, 1000 resamples, 2.5/97.5 percentile intervals for win
rate and expectancy. These conditional intervals describe sampling
uncertainty, not validity of the model, future probabilities or an
independent comparison of correlated candidates. With fewer than 30 closes,
mark insufficient, and with no closes, win rate/expectancy undefined.
Overlapping datasets and all tried configurations are not independent.
Do not fit, optimize or recommend parameters using this replay. A rise in
win rate accompanied by lower expectancy or worse drawdown is not an
improvement. The input data itself is previously examined; only an actually
unseen future holdout and separate approval could support promotion to a
paper forward trial, never a live order.
