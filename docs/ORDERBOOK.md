# Public L2 replay and hypothetical taker depth estimation

This is a standalone research tool, **not an executable strategy, order router,
or live order-book trading bot**. The existing candle-based spot/futures
simulators are unchanged. There is no account, credential, order or private
endpoint support in this module; it has no third-party runtime dependency.

- One **public REST** snapshot can be captured from the fixed Binance USD-M
  depth endpoint and saved to a bounded JSON-lines tape.
- Reconciliation of snapshot + depth diffs is **offline replay only**. The
  caller supplies already recorded public diff messages with their original
  UTC receipt timestamps. This module does not connect to a WebSocket, claim
  uninterrupted live streaming, or auto-repair missing events.
- A taker estimate walks recorded opposite-side price levels, not a real
  exchange matching engine. Remaining volume stays unfilled.

## Actual public snapshot capture (no account)

From the repository root:

```python
from tradebot.orderbook import (
    capture_depth_snapshot, DepthRecorder, load_tape, estimate_taker_fill,
)

snapshot = capture_depth_snapshot("BTCUSDT", limit=20)
recorder = DepthRecorder()
recorder.append(snapshot)
recorder.save("depth-example.jsonl")  # do not commit transient market data

quote = load_tape("depth-example.jsonl")[0]
# Example is a historical hypothetical calculation at the receipt timestamp;
# it is NOT claiming the same prices/amounts are available now.
estimate = estimate_taker_fill(
    quote, "buy", "0.005",
    decision_ms=quote.received_ms, fee_bps="5", liquidity_fraction="0.5",
)
print(estimate.filled, estimate.remaining, estimate.vwap, estimate.fee)
```

Use a synchronized UTC system clock. The default 5s maximum snapshot age is
checked against the exchange transaction timestamp and local receipt time;
stale/future/inconsistent data is rejected rather than fabricated. The allowed
REST depth limits are 5/10/20/50/100/500/1000. Use sparingly: the provider assigns
higher request weight to deeper snapshots. No fallback to another venue or
authenticated endpoint. The smoke check in this implementation retrieved
20 bids and 20 asks and exactly round-tripped the tape; this was not a trade.

## Offline stream replay

A recorder should retain the original exchange timestamps and the **local
receipt UTC milliseconds** of each message, even when the prices are not used
yet. This prevents accidental look-ahead. For each connection/segment,
subscribe and buffer public diffs before acquiring a fresh REST snapshot,
then record the snapshot when it arrives and continue recording diffs. Emit
`StreamReset(symbol,received_ms)` at a known discontinuity/reconnect.
`parse_depth_diff` accepts raw Binance `depthUpdate` messages or their public
combined-stream wrapper. Invalid payloads and unsupported records are rejected.

```python
from tradebot.orderbook import BookReconciler, DepthRecorder, parse_depth_diff, StreamReset
# records is an iterable of previously parsed DepthSnapshot, DepthDiff and
# StreamReset objects; it is deliberately not a live stream client.
def replay_recorded_depth(records, output_path):
    reconciler = BookReconciler("BTCUSDT")
    tape = DepthRecorder()
    for record in records:
        tape.append(record)
        reconciler.accept(record)
        if reconciler.state == "ready":
            reconciler.quote(record.received_ms)
    tape.save(output_path)
```

The reconciler normalizes price levels to unique Decimal tuples, drops only
pre-bridge diffs whose final sequence predates the snapshot, and requires a
first event covering the snapshot update ID. Later events must satisfy prior
`u == pu` and advance the final update ID. Quantities are absolute, zero
removes the level (even if unknown), and immutable quote publication occurs
only after applying the whole event. Buffer/event/level bounds, duplicate or
reordered events, missing bridge/sequence, crossed/empty book, stale quotes
and symbol inconsistencies fail closed. Any such fault requires explicit
reset, fresh snapshot and bridge. On reconnect NEVER continue feeding a prior
connection's buffered events. The caller must record discontinuities; a local
replay cannot detect an unrecorded disconnect with no follow-up data.
A fresh snapshot alone is useful for the separately labelled REST estimate,
but `BookReconciler.quote()` will not publish until the stream bridges it.

Tape files contain only supported typed depth records and use explicit schema,
byte/record limits and atomic writes. There is no silent dropped oldest record.
A faulted recorder cannot save a misleadingly complete tape. Provenance in
loaded files is an assertion, not cryptographic verification of data origin.

## Execution model and limitations

The estimate consumes displayed asks for a hypothetical buy and bids for a
hypothetical sell. Sizes are decimal strings in base-asset units, not number of
contracts; fees and net cashflow are in quote units. Execution is bounded by
the initial snapshot's known per-side price frontier. Subsequent diffs outside
that frontier are not treated as complete deeper liquidity. Insufficient known
depth returns a partial or zero fill, never an invented price. VWAP includes
only the filled amount, fees are shown separately, and no later quote may be
used for an earlier decision. A user-selected `liquidity_fraction` can reduce
assumed visible quantity, but is a sensitivity setting, not a calibrated
probability. Estimated fee bps is provided by the caller, NOT fetched from an
account. The depth-only call uses the requested quantity directly. The optional static
checks below require an instrument observation and a mark. Account balances,
leverage/margin, liquidation, latency, hidden liquidity, queue position, market
impact/replenishment and dynamic venue rejection rules are outside this model.
No maker fill-on-touch assumption is included. Repeatedly estimating the same
snapshot is independent, not cumulative capacity consumed by a paper account.
Never substitute these hypothetical estimates for actual executions or use the
module to bypass account permissions. Public market-data API behavior and
sandbox support change over time. A demo account's fills are also not evidence
of production fills or profitability.

### Optional USD-M market rules

Pass an immutable [instrument snapshot](INSTRUMENTS.md) and a caller-observed
mark price for the same symbol to enable the checks. Use the original UTC
receipt timestamp of the mark. The mark must have been available by the
decision and observed within `max_age_ms`. The caller supplies the mark's source,
symbol match and receipt time. The estimator checks the supplied timestamp.
The instrument observation must
also have been available by the decision and match the quote's listing.

```python
def estimate_checked(quote, instrument, mark_price, mark_observed_ms, decision_ms):
    return estimate_taker_fill(
        quote, "buy", "0.005", decision_ms=decision_ms,
        instrument=instrument, mark_price=mark_price,
        mark_observed_ms=mark_observed_ms, round_quantity=True,
    )
```

The estimator checks MARKET_LOT_SIZE and the order's minimum notional at the
mark. It checks both sides of depth against PRICE_FILTER and retains the
observed execution prices. The market mark and computed VWAP may be off-tick.
The default rejects an off-grid size. With `round_quantity=True`, the estimator
floors an in-range size to the market lot grid anchored at the reported minimum
and checks minimum notional on the resulting size. Below-minimum and above-maximum
requests are rejected in both modes. A partial execution can be smaller than
the minimum order size. `requested` is the original size, `remaining` includes
any discarded size, and `complete` means the entire original size was estimated
to fill. `market_check` records the admitted size, the caller's mark and its
observation time, and the instrument snapshot with its provenance and version
digests. The estimate keeps its separate depth provenance and update ID.

Use recorded inputs for offline replay. A current exchangeInfo response gives
rules as observed when retrieved. It cannot establish the rules at an earlier
decision, and the supplied payload and mark retain their caller-supplied
provenance. These market checks apply only to the depth estimator.

See official documentation:
- [Binance USD-M REST market data (Order Book)](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data#order-book)
- [Binance USD-M local order book sequencing](https://developers.binance.com/en/docs/products/derivatives-trading-usds-futures/websocket-market-streams/How-to-manage-a-local-order-book-correctly)

## Kiểm thử và sử dụng an toàn

Chỉ thu nhận dữ liệu sổ lệnh **công khai**, không kết nối tài khoản, không gửi
lệnh tiền thật hay lệnh thử lên sàn. Dữ liệu WebSocket chỉ phát lại ngoại tuyến
từ bản ghi có sẵn; chưa triển khai bộ thu WebSocket liên tục. Kết quả khớp lệnh
là **ước tính giả định** từ thanh khoản đã ghi nhận (không phải lệnh đã khớp).
Bài kiểm `tests/test_orderbook.py` kiểm chuỗi snapshot/delta, mất/trùng/đảo gói,
dữ liệu cũ, dấu thời gian tương lai, thiếu thanh khoản, khớp một phần, phí VWAP,
giới hạn bộ nhớ và tính bất biến của các bản ghi.
