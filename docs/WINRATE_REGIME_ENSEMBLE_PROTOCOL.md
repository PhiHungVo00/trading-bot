# Fixed regime/ensemble abstention experiment (paper only)

**Target, not promise:** at least 90% net profitable closed trades. Minimum
100 **nonterminal** realized closes per dataset **and** per cost condition;
break-even positions remain in the denominator. Nonterminal point win rate
must be ≥90%, nominal one-sided Wilson 95% lower reference ≥85% (IID
illustration only), plus circular moving-block resampling lengths 5/10,
1000 repetitions, fixed seed 20261228, each 5th percentile nonterminal
win rate ≥80% and mean net P&L >0. Compute block summaries from 30+ closes
for descriptive output; insufficient results fail the gate.
Cost-inclusive total net return and mean realized net expectancy (including
terminal closes) must be positive, profit factor above 1, sampled peak-to-
trough drawdown at most 10%, sampled mark-close notional/equity ≤20%,
actual bar exposure and nonzero target coverage each ≥10%, no liquidation or
account halt. All conditions must hold in every fixed evaluation cell,
including 2× friction. Nominal Wilson values and fixed-block scenarios
are diagnostics; serial closed positions are not established IID or
stationary, not an inferential or future-profit claim. A zero-trade policy has **undefined** win
rate, not 100%. Even an in-sample pass would be descriptive only and
requires separately frozen unseen data, no promotion.

This protocol is committed before the experiment runs. Existing locally
archived BTC 100-day hourly and December four-hour datasets have already
been inspected in earlier investigations; not fresh holdout evidence. No
extra fetching, no fabricated market depth/spread/news, no real orders.
The fixed market-regime classifier can measure OHLCV features without those
fields, **but the original full liquidity/cost eligibility gate cannot
authorize any trading without real archived evidence**. Exploratory
hypothetical price-only cases below are not eligibility decisions.

## Frozen inputs and candidates

All cases share 72 closed bars of warm-up (the largest window), same
evaluation boundary, fixed 10,000 quote units, leverage 1×, allocation 10%,
5bps one-side fee and 5bps adverse slippage/spread proxy, plus the stress
case doubling both. Existing futures engine with aligned trade and mark
candles, actual supplied funding events, 0.5% simplified maintenance,
10% sampled-drawdown halt, strict next-open after the close is observed:
bar i decision may first execute at i+2. Costed terminal settlement.
Do not add policy to paper supervisor or live runtime.

The **unchanged** existing default-v1 12+48+1 closed-bar OHLCV classifier
(`tradebot.market_regime.Thresholds()` and its price-only measurement)
determines trend_up/down, range, volatile, uncertain. Missing/zero-volume
required trade candles produce abstention, not synthetic replacements.
Thresholds and candidate set below are fixed, not tuned toward 90%.

1. Baseline: existing trend 8/24, ungated price-only comparison.
2. `trend-regime`: trend 8/24 agrees with trend_up/down regime direction;
   otherwise flat.
3. `trend-regime-dual`: regime trend direction and both 8/24 and 24/72 trend
   directions agree; otherwise flat.
4. `regime-switch`: trend 8/24 if confirmed by trend regime; on range regime,
   use the pre-existing contrarian reversal-5 sign of closed 5-bar return;
   volatile/uncertain/no data => flat.
5. `strict-evidence-cash`: actual full evidence unavailable in these
   historical files, so no entries. Control explicitly shows the correct
   fail-closed result when archived liquidity and cost observations absent.
   Costed hypothesis cases never substitute assumptions for evidence here.

No delayed or filtered labels from unseen future data. Gates evaluate
closed trade-bar windows only; marks/funding used by engine accounting, not
predictive selection. On disagreement, exit at same strict future executable
open, not a threshold-price fantasy. A later eligible signal can enter
again, no martingale, no leverage/threshold search and no cherry-picking.

## Report and acceptance

For each dataset/policy/cost (all in declaration order), show actual N closed,
nonterminal N, wins/losses/zero, both rates and one-sided Wilson lower, fixed-block
5/10 p05 win and EV scenarios, net
quote P&L and expectancy per position, profit factor (undefined without
losses), total return, sampled DD, funding, fees, liquidation/halt, turnover,
fraction of eligible observation targets and flat/long/short observations,
regime frequencies, actual bar exposure, and max sampled mark notional/equity. Each case gets explicit reasons
for failing the 90% gate, including sample insufficiency. Summarize all four
fixed cells per policy; no sorting or selecting winners. If a case has no
closes, label insufficient (not a successful high-win strategy). Keep the
strict-evidence control entirely separate from price-only hypotheticals;
all price-only cases lack real archived execution eligibility evidence.
There is no shadow order, API token, market liquidity claim or guaranteed
loss cap.

Reference: [existing market-regime policy](MARKET_REGIME.md), [NIST Wilson
proportion interval](https://itl.nist.gov/div898/handbook/prc/section2/prc241.htm)
for the nominal IID illustration. These rules are heuristics, not proven
predictors; previous results are exploratory and overlapping.
