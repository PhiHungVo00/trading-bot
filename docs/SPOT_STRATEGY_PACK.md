# Paper spot strategy pack

The pack replays one spot instrument and its quote cash offline. Use the repository’s synthetic hourly fixture for a smoke test, or supply a local file of completed candles for historical replay.

```sh
python -m tradebot.spot_cli --demo --strategy channel-breakout
python -m tradebot.spot_cli --demo --strategy volatility-momentum
python -m tradebot.spot_cli --demo --strategy periodic-rebalance --params '{"every_bars":48,"allocation":0.4}'
python -m tradebot.spot_cli --csv spot.csv --interval-seconds 3600 --strategy channel-breakout --fee-bps 10 --slippage-bps 5 --min-notional 10
```

The CSV header is `timestamp,open,high,low,close,volume`. Use UTC bar-open timestamps in increasing order and exclude partial candles. With `--interval-seconds`, the loader checks against that cadence. Otherwise, it infers cadence from the first pair. The JSON report includes the source, resolved parameters, warmup length, starting balance, fills, closing equity, drawdown, fees, slippage in quote currency, and gross traded notional.

| Strategy | Rule | Defaults and warmup |
| --- | --- | --- |
| `channel-breakout` | Target the configured allocation when the close exceeds all prior entry-window highs. Target cash when it falls below all prior exit-window lows. The decision bar is excluded from both channels. Each fresh breakout can resize to the target. | `entry_bars=20`, `exit_bars=10`, `allocation=0.5`. Uses `max(entry_bars, exit_bars) + 1` completed bars. |
| `volatility-momentum` | With positive close-to-close momentum, target the smaller of the cap and target volatility divided by the trailing population standard deviation of log returns. A variation of zero uses the cap. Nonpositive momentum targets cash. Both volatility measures use per-bar units. | `momentum_bars=48`, `volatility_bars=24`, `target_volatility=0.01`, `max_allocation=0.5`. Uses `max(momentum_bars, volatility_bars) + 1` completed bars. |
| `periodic-rebalance` | Restore a fixed spot share of equity on the first decision and every configured number of bars thereafter. The first input bar anchors the schedule. Quote funds come from the starting balance and simulated sales. | `every_bars=24`, `allocation=0.5`. Uses one completed bar. |

These settings are illustrative. The bundled fixture is synthetic and serves to verify code paths. It provides no evidence about historical or future performance.

## Replay and runner contract

Call `make_target_strategy(name, **params)` in `tradebot.spot_strategies` and pass the policy to `run_spot_replay(candles, strategy, config)` in `tradebot.spot_replay`. A runner can also supply a read-only sequence containing the completed prefix, including its latest decision bar, to `strategy.target(history)` once `strategy.warmup_bars` bars have completed. A return of `None` leaves holdings alone. A return in `[0, 1]` sets a desired spot share of equity, where zero targets cash. The periodic policy requires the prefix length from the original replay anchor, so a runner that truncates history must preserve that anchor through its integration.

A target can fill only at the immediately following bar’s open. Sizing uses the open reference price and accounts for the fee and adverse slippage on the simulated fill. A target can increase or decrease holdings within available quote cash and spot units. Fees apply to the slipped notional, and an order below the minimum notional is skipped for that bar. Final equity and drawdown use closing marks. The final bar’s target expires, and holdings remain marked at the final close.

Targets carry allocation semantics. The existing event-based spot runner takes integer entry, exit, and hold signals, so use the allocation replay or an allocation-aware runner with the same sizing and timing contract. The CLI and replay have no exchange, credential, or order-submission path. The current fill assumptions are fractional units, one fill per open, fixed fees and slippage, and no intrabar liquidity model.
