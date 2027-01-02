# Causal top-of-book features (research only)

This offline experiment asks what can be measured before a decision when both
sides of a quote arrive together. It does **not** ask whether an imbalance alone
beats market costs. It cannot place an order, issue a signal or report a win rate.

## Frozen data contract

- Scope: one venue/instrument, a fixed tick and quantity unit, atomic bid/ask
  quantities, exchange and receipt timestamps on a common clock. Without these
  prerequisites do not infer flow. A REST poll is a snapshot, not an event feed.
- Calculate a depth-weighted midpoint and quote-to-quote pressure. Only label
  pressure *event OFI* when the source guarantees each book event and its
  consecutive per-stream event sequence has no gaps. Neither output reveals
  aggressor-signed trades, passive queue position or a fill.
- Test with manufactured quotes only. Require causal receipt-time gating, fresh
  and uncrossed quotes, and fail-closed handling of missing/invalid inputs.
- Before assessing any strategy, freeze the instrument, sampling rule, latency,
  horizon, execution size, fee schedule and slippage assumptions. Use later,
  untouched time windows, purge overlapping horizons across splits; report all
  windows including abstentions. Compare with static midpoint and no-trade
  baselines; stress spread/fees/latency. Never count a midpoint move as a fill.

References: [Cont, Kukanov & Stoikov (order book events)](https://arxiv.org/abs/1011.6402)
study a contemporaneous relation in US equities, not a universal crypto forecast.
[Avellaneda & Stoikov (inventory and order arrivals)](https://doi.org/10.1080/14697680701381228)
model market-making risks; their assumptions do not establish queue priority or
a profitable crypto execution. Existing #32 covers static visible depth/costs;
#76 separately studies queue replay. This module targets **causal inter-update
best-quote changes**, and intentionally does not duplicate either execution model.

## Reproduce and interpret

Run `python -m tradebot.l1_microstructure` after installing the package; no
network or credentials are used. With a synthetic bid/ask of 99/101 ticks and
9/3 lots, midpoint is 100 and the depth-weighted midpoint is 100.5 ticks.
That **isn't** the price at which one can sell: the displayed bid is 99.
An unchanged quote costs 200 bps round-trip before the specified allowances.
With 2 bps fee and 1 bp slippage on each touch notional the illustration is
206 bps relative to midpoint. Costs are unknown when either allowance is absent.
The weighted midpoint is a simple proxy, not a fitted conditional microprice.

`observe` consumes one atomic book image and optionally its immediately
preceding image. Do not silently skip intervening bad rows; after a gap,
reconnect or grid change, start again without a predecessor. Use a new stream
ID per venue/contract/grid/session, distinct from any other feed. Never merge
independently sampled bid/ask fields as if they were simultaneous. A batch or
coalesced quote is a snapshot even when the provider attaches a sequence
number: do not pass that sequence as evidence of individual events. A fresh
first quote can describe the queue but cannot supply a flow. A receipt after
the decision may not supply either. Clock alignment and lossless feed semantics
are preconditions supplied by the caller, not facts inferred from snapshots.

### Before forecasting

Training requires an independent prospectively captured feed, separate labels
after the decision plus latency; keep future mark-outs out of the feature
module. Use chronological walk-forward splits with training-only normalization,
purge/embargo at least the label horizon and decision/execution latency across
boundaries. Keep the final test period sealed. Report coverage, sample size,
calibration by score bin, rejection rate, and per-regime net returns / drawdown
with time-block uncertainty versus unweighted midpoint and cash, including fee
and spread stress. No fitted model, prospective trades, venue fills or win-rate
evidence is supplied here. Static L1 does not reveal hidden depth, queue ahead
or cancellation-vs-execution attribution. A reversal or widening spread can
dominate any small mark-out. No automatic strategy promotion.
