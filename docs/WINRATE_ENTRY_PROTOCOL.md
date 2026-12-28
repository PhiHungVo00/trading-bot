# Frozen entry-filter research protocol, version 1

Paper-only exploratory research; not investment advice or an execution policy.
This protocol is committed before evaluating any of the four new candidates.
Prior work already inspected the BTCUSDT 100-day hourly dataset and the
overlapping December 4-hour dataset, including the SMA(8,24) incumbent. Both
are **development/descriptive**, never fresh holdouts.

## Hypothesis and scope

Time-series momentum has been studied for cryptocurrency returns (Liu and
Tsyvinski, [Risks and Returns of Cryptocurrency](https://www.nber.org/papers/w24877),
NBER 24877, 2018; RFS 2021). Trading frictions alter the benefit of responding
to predictive signals (Gârleanu and Pedersen, [Dynamic Trading with Predictable
Returns and Transaction Costs](https://www.nber.org/papers/w15205), NBER 15205,
2009; JF 2013). These are motivations, **not evidence that the proposed
bar-level futures filter works**. Multiple signal combinations can overfit
(Novy-Marx, [Backtesting Strategies Based on Multiple Signals](https://www.nber.org/papers/w21329),
NBER 21329, 2015). Do not select parameters after viewing results.

Incumbent: current SMA8/24 signed target, unchanged. Candidate observes only
the same closed trade-price candles, with no funding/mark/future information
in the signal. Let M = log(P_t) - log(P_(t-8)); let V be RMS of the 8
one-bar log returns, multiplied by sqrt(8).

For the current nonzero SMA trend sign d, admit only when d*M is positive,
d*M >= z*V, and d*M >= b*2*(fee_bps+slippage_bps)/10000. V=0 abstains.
The momentum magnitude is a **heuristic**, not an estimated expected return;
it is not a forecasted cost recovery probability. The cost band assumes the
modeled fee/slippage rate in each scenario and excludes uncertain future
funding from the signal. Funding is still charged during accounting.

After admission, maintain that signed target until the SMA trend changes or
goes flat, then clear admission. The next epoch may admit immediately if its
filters pass. Rejected entries can become admitted on a later observation of
the same trend. This keeps the incumbent's direction-change exit rule
identical for admitted entries; no protective exit/filter-churn optimization.
Target admission is a signal state, not a claim that a fill has occurred.
Each replay starts a new filter at the common observation boundary.

The frozen grid has exactly four variants; no further tuning:

| Candidate ID | z | b |
|---|---:|---:|
| momentum-z05-cost1 | 0.5 | 1 |
| momentum-z05-cost2 | 0.5 | 2 |
| momentum-z10-cost1 | 1.0 | 1 |
| momentum-z10-cost2 | 1.0 | 2 |

## Execution and outcome definition

- Same current repository isolated single-position USDT perpetual simulator,
  synchronized trade/mark candles and recorded funding, not exchange orders.
- One independent virtual account per case; initial cash 10,000 quote units,
  leverage 1x, 10% fraction of account cash reserved for entry margin plus
  entry fee, maintenance 0.5%, close-sampled drawdown halt threshold 10%.
- First 30 bars warmup; first permitted observation at timestamp of bar 31;
  observed-lag zero, strict first grid open after receipt (not a coincident
  close/open). All cases fully close at the known terminal bar.
- Modeled one-way fee 5 bps and adverse slippage 5 bps. Repeat exactly all
  five targets with doubled fee/slippage (10+10 bps); actual supplied funding
  stays unchanged.
- All wins count strictly positive closed net PnL after allocated entry/exit
  fees, adverse prices, funding and any isolated collateral loss. Zero PnL
  counts in denominators; no closed trades means undefined win rate.
- Report every case, entry count, closed/won/lost/zero, final/net return,
  average net PnL/closed, net funding and event count, paid fees, modeled
  slippage cost for non-liquidation fills (liquidation mark is not a priced
  execution), max drawdown and liquidation/halt status.
- Sample adequacy floor: at least 30 closed trades in both incumbent and
  candidate per dataset/cost. For ≥30 closes compute deterministic 1000-draw
  circular moving-block bootstrap, adjacent blocks of 5 chronological
  closed-net-PnLs; seed 20261228. Report nominal 95% percentile ranges for
  within-case win proportion and mean net PnL, **descriptive only**, not
  independent or familywise confidence. No ranges when n<30. Dependence
  beyond 5 closes, nonstationary sizing, reused datasets, selection bias
  and multiple comparisons remain.
- At least 90 evaluated bars per case required for descriptive screening.
  31–5000 complete candles accepted by the local CLI. Any supplied dataset's
  declared venue is not proof of historic authenticity.

## Preregistered screening and future independent test

For every dataset and both cost levels, a candidate is screen-eligible
only if baseline and candidate samples meet the adequacy floors, candidate
net expectancy and total return are strictly positive and strictly greater
than matched incumbent, DD <= matched incumbent, no liquidation/early halt,
and win rate strictly higher. No sorting by win rate. If any future
independent protocol run has eligible candidates, rank the smallest
across its dataset/cost cells of net return minus max DD, descending;
tie-break on the smallest positive net expectancy improvement vs matched
incumbent, descending, then lexical ID. Screening today's development
datasets reports pass/fail but **never selects or promotes a winner**.

An independent archive must be identified and frozen before its returns
are examined; the day-long local spot-only archive lacks compatible marks
and funding, so it cannot validate this perpetual study. No network
fallback around denied market requests. If new compatible evidence comes
later, freeze data provenance, evaluate chronological untouched windows
with pre-window-only warmup and candidate definitions, charge all costs,
and keep the final untouched test separate. Never retune on that test.
Any live deployment/automatic adoption is out of scope, irrespective of
a candidate's score.

This study does not imply forecasting certainty, a guaranteed loss cap,
a realistic execution fill at all trade sizes, or guaranteed profitability.
