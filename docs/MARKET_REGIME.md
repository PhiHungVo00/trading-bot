# Offline crypto market regime gate

Use this module to decide which strategy family has enough point-in-time evidence to evaluate in paper research. The CLI reads a local JSON file and prints a decision. Its only inputs are local historical observations and a threshold profile.

```sh
python -m tradebot.market_regime_cli --input market.json --as-of 2026-01-03T13:00:00Z
python -m tradebot.market_regime_cli --input market.json --as-of 2026-01-03T13:00:00Z --thresholds regime.json
python -m pytest -q tests/test_market_regime.py
```

An `abstain` decision is a valid result with exit status 0. An unreadable file, invalid JSON, invalid input envelope, or invalid threshold profile exits with status 2. Inadequate or invalid observations produce structured abstention reasons.

## Input at the decision cutoff

Prepare one JSON snapshot per venue, instrument and decision cutoff. The engine supports `spot` and `linear_perpetual`, without inferring contract or execution mechanics. This example shows the field layout with one bar; it abstains because the default profile requires 61 bars.

```json
{
  "market": "synthetic:COIN-USD",
  "product": "spot",
  "interval_seconds": 3600,
  "bars": [
    {
      "timestamp": "2026-01-03T12:00:00Z",
      "available_at": "2026-01-03T13:00:00Z",
      "open": 100,
      "high": 101,
      "low": 99,
      "close": 100.5,
      "volume": 1000
    }
  ],
  "evidence": {
    "market": "synthetic:COIN-USD",
    "observed_at": "2026-01-03T12:59:45Z",
    "available_at": "2026-01-03T12:59:50Z",
    "spread_bps": 4,
    "taker_fee_bps_per_side": 5,
    "slippage_bps_per_side": 2,
    "paper_notional_quote": 100,
    "bid_depth_quote": 22000,
    "ask_depth_quote": 15000
  }
}
```

Supply UTC open times in ascending order and the earliest time each recorded bar version was available to the research process. A bar is eligible for the window only once the interval has elapsed and the record was available. The gate requires the latest scheduled close and a contiguous window at the supplied cadence. A duplicate, out-of-order visible bar, a gap in the required window, invalid OHLC, or zero volume in the required window blocks eligibility. Use as-recorded histories with actual release times and no gaps filled with invented bars. A revised bar needs point-in-time input preparation to choose the version known at the cutoff. The engine cannot infer late revisions, incorrect market identities or fabricated timestamps from a current export.

Evidence must describe the same market and quote currency, with its observation and availability times both at or before the cutoff. Supply the latest observation available at that cutoff and use the observed best bid and ask to calculate full spread relative to the midpoint. For each side, report only quote-value depth within the modeled slippage distance from that side's best price. Give the intended research notional in the same quote units, the relevant per-side taker fee, and a positive adverse slippage estimate per side beyond the spread. For a linear perpetual, also supply `funding_bps_round_trip` as a nonnegative adverse estimate across the research holding horizon, based only on inputs available at the cutoff. A zero value requires a documented basis, such as a horizon without funding settlement. Fee rebates and funding receipts receive no credit. For past cutoffs, omit evidence when an archived snapshot and cost assumptions are unavailable. OHLCV alone cannot provide them.

## How the gate decides

Features use log prices and basis points (100 bps = 1%). Consecutive close-to-close returns are split into a recent window and a disjoint older baseline. The defaults use 12 and 48 returns, respectively.

| Regime | Evidence in the recent window | Paper research family |
| --- | --- | --- |
| `trend_up` or `trend_down` | Directional efficiency (absolute net move divided by sum of absolute moves) and absolute net move clear their minimums. Both halves move in the same direction. | `trend_following` |
| `range` | Efficiency and absolute net move are each at or below their respective maximums. | `range_reversion` |
| `volatile` | This check takes priority. Recent return RMS reaches the baseline RMS times a multiplier, bounded by an absolute floor and ceiling, or a single recent log high-low width or absolute close-to-close move reaches the shock limit. | Abstain |
| `uncertain` | The valid window falls between the regime thresholds. | Abstain |
| `insufficient_data` | Closed-bar history fails a data quality or freshness check. | Abstain |

A compatible family is eligible only when the same-market evidence is fresh, both sides are deep enough relative to the paper notional, spread and estimated round-trip cost are inside budget, and the median recent intrabar log high-low width is large enough relative to cost. Round-trip cost is one full spread plus twice the per-side fee and twice the per-side slippage, with the adverse funding estimate added for perps. The range-to-cost check screens out small historical price movements relative to assumed costs. The full result includes applicable gate codes, family-specific reason codes, selected features, the cutoff and the effective thresholds. Directional labels describe the price history. The family labels carry no trade direction or sizing instruction.

## Threshold profiles and limits

A profile requires `schema_version` and a name in `profile`. Omitted fields use the defaults. Give changed settings a distinct profile name and keep the profile file and input snapshot with experiment results.

```json
{
  "schema_version": 1,
  "profile": "hourly-crypto-v2",
  "trend_efficiency": 0.75,
  "max_round_trip_bps": 40,
  "max_evidence_age_seconds": 30
}
```

The code enforces policy bounds on profile settings. For example, evidence age is capped at 120 seconds and at one bar, paper notional at 2% of the thinner quoted side, spread at 50 bps, and round-trip costs at 100 bps. The required history, positive slippage, perpetual funding evidence, data validation and paper-only behavior are built into the gate. See [Thresholds](../tradebot/market_regime.py) for defaults and all supported fields.

The windows and thresholds are engineering heuristics. Their meaning depends on the instrument, timeframe and data source. Validate changes on later held-out periods using costs known at each decision. Use the width as a movement statistic and check liquidity with the archived book evidence. Quoted depth can disappear and the slippage and funding estimates can be wrong. Separate paper experiments are still needed to model fills, funding settlement, queue position, partial fills and contract mechanics. Evaluate strategy performance separately with held-out data.

## Sources

- Andersen, Bollerslev, Diebold and Labys motivate measuring volatility with observed return series. This module uses a simpler per-bar RMS and heuristic regime boundaries. [Modeling and Forecasting Realized Volatility](https://www.nber.org/papers/w8160)
- Coinbase candle and Level 2 documentation illustrate bucket start times and bid/ask price and size data. The availability clock and same-market liquidity gate are project conventions. [Get Product Candles](https://docs.cdp.coinbase.com/api-reference/advanced-trade-api/rest-api/products/get-product-candles), [Exchange WebSocket channels](https://docs.cdp.coinbase.com/exchange/websocket-feed/channels)
- Maker and taker costs vary by venue and fee tier, and perpetual funding can be paid or received. The module uses the caller's adverse cost estimates and supplies no exchange fee or funding rates. [Coinbase Exchange fees](https://exchange.coinbase.com/fees), [Coinbase International Exchange funding](https://help.coinbase.com/en/international-exchange/funding/what-is-the-funding-rate)
