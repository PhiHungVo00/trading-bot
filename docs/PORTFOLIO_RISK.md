# One virtual wallet, several futures markets

Run from a checkout (Python 3.11+, no credentials, exchange account, network or dependencies):

```sh
python -m tradebot.portfolio examples/portfolio_risk.json
```

This command **models** supplied target weights and synchronized marks. It does not decide which markets are profitable, submit orders, load independent single-market ledger balances, or change the account used by any other command. It does not run continuously. A real forward portfolio feed is not integrated; the separate single-market watch and demo order helper are unchanged.

### Read the included example

The BTC and ETH prices, target fractions, rates and lot sizes in the example are **invented inputs for a reproducible accounting test**, not observations or a strategy recommendation. Start with 10,000 virtual USDT. The first frame requests 50% long BTC and 50% short ETH. Neither is filled in that frame. At the next supplied marks, the shared stress limit trims both sides before sizing; the resulting portfolio holds 0.047 BTC and −1.19 ETH. Its gross exposure is 4,730 USDT even though its net exposure is only −30 USDT. At the third frame the previous request flattens both sides. The ending balance is 9,776.7896 USDT:

| Component | USDT |
|---|---:|
| Starting simulated wallet | 10,000 |
| Change in marked value | −213 |
| Net funding cash flow | −0.7254 |
| Modelled fees | −4.7425 |
| Modelled slippage | −4.7425 |
| Ending simulated wallet | 9,776.7896 |

### Supply another scenario

- Set `schema` to `tradebot.paper-portfolio.v1`. Supply **one** positive `initial_cash` for the whole portfolio. Scenario inputs are local, untrusted data, not exchange instructions.
- Use fixed `interval_ms` and synchronized UTC epoch-millisecond `time_ms` values. Every frame must have marks, funding and targets for **every** configured symbol; missing, duplicated and out-of-order frames are rejected. Use actual as-observed synchronized inputs for research. The script cannot detect a strategy that has already looked into the future.
- `marks` are positive USDT prices; `targets` are signed fractions of wallet equity (e.g. `"0.15"` or `"-0.15"`; `0` requests flat). Targets at time T are first considered at the **next** frame. Targets in the last frame stay unfilled. Do not put later market data in an earlier frame.
- `funding` is a **settlement rate at that frame's mark**, not an annualized or per-tick rate. Use zero if no settlement occurred. Positive funding debits longs and credits shorts. Off-boundary funding must not be moved to the nearest frame; choose aligned inputs or a different model.
- `lot_step` is the assumed quantity increment. `stress_move` is an adverse fractional move (same shock magnitude whichever direction is held). All markets use linear, USDT-denominated payoffs. The validator does not model the full venue rulebook or fetch historical lot rules.
- `gross_cap` and `symbol_cap` are absolute exposures as fractions of post-cost shared equity. `cash_reserve` leaves a fraction unallocated. Gross exposure never assumes that opposite positions hedge each other. `stress_budget` bounds the sum of absolute notional × adverse shock across all markets at rebalance. `max_drawdown` is a sampled halt from the portfolio high-water mark; reaching the threshold closes the modelled holdings and the halt stays on for the rest of that replay.
- Use non-exponential decimal **strings** or integers, no JSON floating-point literals. `fee_bps` and `slippage_bps` are one-way cost rates on gross **turnover**, including closing or reversing positions. 1 bp = 0.01%. Bounds: at most 32 symbols, 5,000 frames and 4 MiB. Output errors return status 2, not a partial equity curve.

### Update order and limitations

1. Mark previously held units to the new prices. Apply funding to those old holdings only; a credit cannot conceal a drawdown that happened before settlement.
2. If still active, clamp each requested exposure, proportionally shrink all targets for gross and stress limits, and round **down** to each lot step. Input symbol ordering has no priority effect. Before sizing, reserve an upper bound on trading costs: with old gross exposure `G0`, effective gross cap `g` and all-in cost rate `c`, use at most `max(0, (equity − c·G0)/(1 + c·g))` as the common sizing equity. Gross cap also accounts for the cash reserve. This deliberately leaves some unused capacity.
3. Charge modelled costs on every changed unit; check for a drawdown breach again. Record virtual equity, gross/net exposure, unallocated collateral, stress loss, quantities, cash flows, source intent time and halt status. The wallet identity is starting cash + mark P&L + funding − fees − slippage.
4. Gross leverage is capped at 1× here. No cross-margin liquidation approximation, queue priority, spread/depth guarantee, intraframe path or fill guarantee is provided. A sudden price gap can exceed the drawdown limit or leave a negative paper balance; neither is hidden. A same-frame emergency flatten is an accounting assumption, not a forecast of execution. Scenarios establish no profitability or future performance.
