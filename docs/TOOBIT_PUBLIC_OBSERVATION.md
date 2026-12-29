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
