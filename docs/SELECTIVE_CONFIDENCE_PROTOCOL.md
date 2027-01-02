# Frozen high-precision selective-paper research (v1)

This is an experiment toward a 90% closed-trade win-rate target, **not a
promise or trading instruction**. The previously examined BTC perpetual
datasets are exploratory development data, overlap, and cannot validate
a real strategy. No blocked-network workaround or fresh price query.

The hypothesis: historical conditional win frequencies may justify
abstaining from low-support signals instead of trading every trend.
Momentum evidence motivates a small fixed feature family (Liu/Tsyvinski,
[Risks and Returns of Cryptocurrency](https://www.nber.org/papers/w24877));
it neither establishes a 90% classifier nor justifies bar-level futures
profits. Calibration and high selectivity can fail under regime drift.
Multiple signal experiments induce selection bias (Novy-Marx,
[Backtesting Strategies Based on Multiple Signals](https://www.nber.org/papers/w21329)).
No further parameter search on these datasets.

## Four fixed candidates plus baseline
SMA8/24 direction (incumbent) on closed trade candles. One possible
entry per nonzero same-sign epoch, observed at close, first grid open
strictly after receipt; hold admitted direction until SMA changes/flat.
A new evaluation window starts a new epoch state and paper account.
No repeat entry attempts within an abstained epoch, no change in exits.
No future news, funding, OHLC, mark, prices, labels, or position outcomes
as features. Compute 8 trailing one-bar log returns r_i and d=SMA sign.
Feature Z=d*sum(r_i)/sqrt(sum(r_i^2)); zero variance maps to Z=0.
Fixed momentum bins: disagreement Z<=0, weak 0<Z<1, strong Z>=1.
Second family crosses momentum bins with fixed realized RMS one-bar log
return split at 0.005 (50 bps) to describe recent volatility.

For each feature family:
1. Training labels are nominal-cost incumbent closed fills with observed
   net PnL (positive = win; zero is not a win), linked to causal features
   at its original entry observation. Include risk-halt/liquidation
   realized closes; exclude artificial boundary terminal closes, open/
   unfilled epochs and anything closing after the training boundary.
2. Estimate bin frequency with Beta(1,1) smoothing p=(wins+1)/(n+2);
   abstain for training bins with n<6. Freeze train probabilities.
3. On calibration window nominal-cost incumbent natural closed outcomes,
   bucket the frozen train probability in [0,.5), [.5,.7), [.7,.9),
   [.9,1]. Use Beta(1,1) smoothed **calibration-only** win frequency
   within that bin, with at least 8 labels. Otherwise unsupported.
   Never fit against test outcomes. Unsupported calibration bin means
   abstention; no backoff/pseudo-confidence to admit more trades.
4. Accept iff supported calibrated p >= a fixed threshold. These are
   exploratory empirical estimates, not proven conditional probabilities.

Frozen roster: momentum-70, momentum-90, momentum-volatility-70,
momentum-volatility-90. Thresholds 0.70 and 0.90, no winner selection.
Incumbent SMA8/24 unconditional is the matched baseline.

## Frozen chronological evaluation
For N=100–5000 complete bars, let a=floor(0.4N), b=floor(0.6N),
c=floor(0.8N). Two expanding folds:
- train [bar30,a), calibration [a,b), test [b,c);
- train [bar30,b), calibration [b,c), test [c,N).
All stages use prior history available as of the start for warmup, but
start a fresh isolated account and target at each stage; no fills before
stage start. First allowable observation at stage-start timestamp.
Training/calibration terminal closes excluded from labels; test terminal
closes are costed and count in net metrics and denominator, explicitly
reported. Later fold may learn from earlier chronological prices/outcomes
only after they would have occurred. No hyperparameter selection on any fold.
Aggregate non-overlapping test windows with separate fixed starting cash;
report each fold and total net PnL/total starting cash (not compounded).

Same model trained/calibrated on nominal history for both test costs:
1x leverage, initial cash 10,000 quote units, 10% cash margin+entry-fee
budget, maintenance 0.5%, close-sampled drawdown halt 10%, fees+adverse
slippage 5+5 bps per fill or stress 10+10, unchanged supplied funding.
Mark candles enforce isolated liquidation as existing simulator. No real
orders and no removal of loss/zero/terminal closes.

## Gate and reporting
For each dataset, each candidate, both costs, report all test windows:
- observed epochs, eligible epochs (possible open inside stage),
  unsupported/low-confidence rejections, accepted opportunities,
  boundary-unexecutable epochs, accepted eligible but no fill, entries,
  closed/won/lost/zero/terminal counts; realized coverage = entries /
  eligible epochs, acceptance coverage separately, undefined if none.
- training and calibration bin counts/wins/probabilities; no label after
  boundary or from future. Quote PnL, return, net expectancy, fees,
  slippage, funding, maximum fold DD, liquidations/halt.
- per matched cost 90% observed win rate **and minimum 100 closed test
  trades** pooled over both folds, ≥10% realized coverage, >0 net return
  and mean net PnL, max DD <=10%, no liquidation/halt, no residual open
  positions. Report Wilson 95% interval if n>0 as an iid comparison
  diagnostic only; a lower bound below 90% is another failed gate.
  Wilson assumptions don't establish validity for dependent trades.
- Deterministic nominal95 percentile circular moving-block bootstrap
  win rates among chronological closed trades, separate within-fold
  resamples, 1,000 draws, block lengths 3 and 8, fixed seed 20261228,
  only when ≥30 total closes; sensitivity, **not** post-selection inference.
  No interval when insufficient. No win rate when no closed trades.
- No passing exploratory result is promoted, regardless of gate outcome.
  No repeated searching or tuning to reach the target. Fresh compatible
  independent validation with frozen plan and provenance is prerequisite.
