# Paper maker replay

The standalone replay studies hypothetical fills for one passive limit order on one synthetic market. The existing [depth tool](ORDERBOOK.md) reconciles public depth and estimates taker liquidity. This study models queue position and adverse inventory marks using explicit trade evidence.

```sh
python -m tradebot.maker_replay examples/maker_replay_synthetic.json
```

The CLI prints JSON with fixed-point decimal strings. An invalid tape exits with status 2 and emits no report. Python callers can pass the decoded tape to `tradebot.maker_replay.replay`.

## Input contract

Use the repository fixture as the schema example. Supply `tradebot.synthetic-maker.v1`, one `SYNTHETIC` market and one continuous sequence of frames. Each frame includes full synthetic bid and ask depth for the included levels, a consecutive sequence integer, exchange event time and receipt time in UTC milliseconds, and an explicit `trade` field. The first frame establishes the book. Later frames carry either a signed trade at one price or an explicit null, with the book reflecting the state **after** that frame. A synthetic signed trade can represent an aggregate at one price and side over a book update. The replay requires at least one signed print in the tape. Prices and quantities use positive fixed-point decimal strings. Book prices on each side must be unique and the best bid must be below the best ask.

The replay rejects missing or nonconsecutive sequence numbers, timestamps that fail to advance, future or stale receipt times, gaps beyond the tape's time bounds, missing book sides, malformed trade evidence and duplicate JSON fields. The single segment needs trustworthy native ordering and complete trade coverage by construction. Synthetic sequence numbers alone cannot establish exchange feed continuity, source authenticity or cross-channel ordering.

## Execution assumptions

- Submit and optional cancel decisions occur after observing the frames with their exact receipt timestamps. A submission takes effect after the configured latency on the first observed frame at or beyond that time. Only a later exchange event can advance the order. A cancel remains subject to fills until its latency elapses. A cancel wins an exact timestamp tie. If a cancel has already taken effect by the candidate activation receipt, the pending order is cancelled.
- Orders must join their own best price at activation. A marketable submission is rejected, as is a submission away from the best price. A later quote reaching the order from the opposite side cancels its unfilled remainder. A quote cross or an OHLC price touch alone cannot produce a fill.
- Queue ahead starts with all displayed volume at the price. An opposite-aggressor print at the exact resting price, with the order's price at the prior same-side touch, consumes queue first. Only excess print size can fill the order, capped by the remaining quantity. New displayed depth can increase assumed queue ahead. Cancellations and disappearing depth alone never reduce it. If the price returns to the touch, the displayed quantity and any stress buffer are used as a minimum.
- The report retains unfilled quantity even when cancelled. Each fill pays the signed maker rate, with a negative fee representing a rebate. Independently stress the queue with extra volume or the cost with a higher fee. Buy inventory is marked at the best bid and sell inventory at the best ask. The marks are indicative prices and do not assume enough exit depth or include exit fees. The report includes end-of-tape open gross P&L, signed fees, net marked P&L and the worst marked net P&L reached during the replay. Open inventory remains open.

The fixture buys 1.5 units at 100, then cancels the remaining 1.5 units. Marking at the final bid of 94 gives a gross open loss of 9 quote units. The net loss is 8.985 with a 1 bp rebate and 9.075 under a 5 bp fee. With two extra units ahead, the same tape produces zero fills.

Queue position is a model assumption. Hidden orders, time priority within a price, exchange acknowledgments and adverse response to the hypothetical order are not observed. Trade-through evidence, multiple simultaneous orders, venue filters, real data ingestion, a funded spot or derivatives ledger and closed-trade win-rate evaluation are outside this study. The synthetic outcome provides no evidence of an observed market win rate or trading profitability.
