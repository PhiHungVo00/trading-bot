# Offline market catalog

`tradebot.market_catalog.MarketCatalog` records one immutable dataset per exact
`MarketKey(venue, symbol, interval)` in memory. Supply the expected coverage and
source explicitly for each import. A second registration of a key fails. A lookup
for an absent key fails, including when another venue, symbol, or native interval
is available. Use separate catalogs to compare different sources or windows for
the same key.

## Import and read

```python
from datetime import datetime, timezone

from tradebot.data import load_csv
from tradebot.market_catalog import MarketCatalog, MarketKey

start = datetime(2024, 1, 1, tzinfo=timezone.utc)
end = datetime(2024, 1, 1, 1, tzinfo=timezone.utc)
key = MarketKey("binance-spot", "BTCUSDT", "1m")
candles = load_csv("btc-20240101-0000.csv", interval_seconds=60)

catalog = MarketCatalog()
original = catalog.register(
    key, candles, source="archive:btc-20240101-0000.csv",
    start=start, end=end, closed_through=end,
)
derived = catalog.aggregate(key, "5m", start=start, end=end, as_of=end)
snapshot = catalog.read(derived.key, as_of=end)
```

Use a source identifier that lets a reviewer find the export or archive version.
`closed_through` is the caller's verified closure cutoff, such as an archive
boundary or observed provider clock. All input candles must already be finalized.
A timestamp and cutoff alone cannot prove that OHLCV was captured after close.
`register_futures` accepts a validated `FuturesDataset` and takes its key from
the dataset. The catalog makes no requests.

Coverage is half-open `[start, end)` in UTC. Each expected open time must occur
once in order on the fixed UTC grid. `diagnose_gaps` returns all missing ranges,
including gaps against either expected boundary, with a missing-bar count per
range. It rejects duplicate, unordered, off-grid, and out-of-range observations.
Registration raises `CoverageError` for missing bars, with `stream` and
`gaps` attributes. It rejects coverage after the verified closure cutoff.

Metadata includes the key, source, coverage, closure cutoff, stream counts, and
SHA-256 of versioned, normalized dataset content. The digest covers the key,
coverage, and ordered trade, mark, and funding values. It identifies the
normalized contents independently of source metadata or the original file's
encoding. Derived metadata also records the exact parent key and full parent
content digest. Parent digests and coverage describe the imports and can include
later observations. Use `read(as_of=...)` for replay inputs.

## Closed bars and funding

`aggregate` accepts a registered 1m parent and an explicit UTC-aligned window for
5m, 15m, or 1h output. Both boundaries must align to the output interval, the
parent must cover the entire window, and the final output must close by `as_of`.
OHLC uses first open, maximum high, minimum low, and last close. Trade volume is
summed. Each output retains its open timestamp and becomes available exactly at
`available_at = timestamp + interval`. At the close boundary `read` includes the
bar. Historical backfills model availability at close. Provider delivery delays
and post-close revisions require source data that carries those timestamps.

Perpetual mark OHLC rolls up on the same boundaries in its own stream with zero
volume. Settled funding remains in its own event stream with original timestamp,
signed rate, and mark price. Aggregation copies every event in `[start, end)`
once, including events at the start. During replay a funding event becomes
visible at its timestamp, independently of candle closes. An event on a shared
boundary belongs to the next window. The catalog retains the parent dataset's
funding validation and does not infer event cadence or synthesize missing events.
`None` marks an absent stream. An empty tuple marks a present stream with no
visible observations.
