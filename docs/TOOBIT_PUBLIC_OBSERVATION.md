# Toobit public observation (research only)

This adapter is opt-in. It reads the BTC-SWAP-USDT linear perpetual market, not spot,
and does not place orders on either the guest demo or a live account. Public market
data plus a local paper ledger is not an exchange fill.

## Source contract

- [Official base URL, timestamp and request rules](https://api-docs.toobit.com/api/basic-information.html).
- [USDT-M depth, candles and contract metadata](https://api-docs.toobit.com/api/usdt-m-market-data.html).
  Only the fixed public depth and 1m kline paths are used. The best bid/ask are
  derived from the same depth response; never splice two snapshots. Keep exchange
  event time separate from local receipt time. There is no documented update sequence
  on this depth snapshot, so changes between polls cannot be reconstructed.
- Price is USDT per underlying unit. Public depth documents quantity without an
  unambiguous base/contract unit. Preserve native exchange size; do not assume BTC,
  multiply by a hardcoded contract size, or calculate executable coin volume from it.
  The separately documented contractMultiplier in exchangeInfo alone does not establish
  a depth-size conversion. Candle volume is also retained in native units.
- No key, account, web session, private API, scraping, live order, exchange guest
  order API, automatic retries, redirects, external mirror, or synthetic fallback.
  An unavailable or stale snapshot is an unavailable observation, not a winning trade.
- No raw exchange dataset is committed. Fixtures are synthetic. Use only where the
  provider permits. Respect provider errors, regional restrictions and rate limits.

## Run and inspect

Offline checks: `python -m unittest discover -s tests -p test_toobit_public.py`.
Run `python -m tradebot.toobit_public depth --public` to request one small snapshot;
substitute `candles` for exactly three closed, contiguous one-minute bars. Without
`--public` no GET is sent. The command reports only availability, age and counts.
No software service is started, no result is persisted, and no status implies a fill.

Python callers can reuse one `PublicFeed(enabled=True)` instance. Keep your UTC
clock synchronized. Accepted snapshots are frozen, top-of-book is `bids[0]`,
`asks[0]`, and no base-size conversion is exposed. A 60-second observation gap
starts a new series (a fresh instance after explicit review), never a fabricated
sequence. Do not treat REST sampling as a complete sequence of exchange events.
Access denials, rate limits and redirects stop the instance instead of retrying.
No comparison to a Binance contract, strategy selection, or order routing is implicit.

Checks: synthetic fixtures only (depth, book integrity, spread, OHLC, duplicate and
missing observations, clock age, network failures and refusal of unrequested IO).
One earlier authorized public depth smoke returned unavailable; its diagnostic could
not distinguish network/transport from JSON failure. No quote was accepted. The
updated diagnostics separate DNS, timeout, TLS, invalid JSON and provider HTTP
status; no second real request was made to reclassify that outcome. Candle availability
and any automated exchange-side guest orders have **not** been verified. Respect
[provider terms](https://www.toobit.com/en-US/support/terms-of-service); do not
republish native market data without permission.
