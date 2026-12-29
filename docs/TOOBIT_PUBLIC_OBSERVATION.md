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
status. In a separately authorized, single Windows depth check, HTTP 200 returned
5 levels on each side but matching time was 169 ms ahead of local receipt UTC.
The snapshot was rejected. No raw book, device identifier or address is included
here. This does not diagnose which clock was wrong. No repeat or time probe was
made for this change. Candle availability
and any automated exchange-side guest orders have **not** been verified. Respect
[provider terms](https://www.toobit.com/en-US/support/terms-of-service); do not
republish native market data without permission.

## Receipt clocks: what can and cannot be inferred

The [USDT-M market-data reference](https://api-docs.toobit.com/api/usdt-m-market-data.html)
defines depth `t` as matching time and separately documents `GET /api/v1/time`
returning the REST server's current `serverTime`; the
[basic reference](https://api-docs.toobit.com/api/basic-information.html) specifies
milliseconds. It does not establish a bound between the matching-engine clock and
that REST clock. The adapter does **not** grant access to the time endpoint. A
coarse HTTP Date header, single depth timestamp, estimated half-RTT or cached offset
cannot establish the correct matching time. Future observations are not repaired.

For every permitted GET, UTC readings around the request are bracketed by local
monotonic readings. Receipt is stamped at end-of-body, before JSON parsing. A
request spanning 5 seconds, a reversed clock, a UTC sample bracket over 5 ms or
a UTC step inconsistent with monotonic elapsed time makes data unavailable. For
a book, the entire plausible age interval (integer-ms rounding and a local
1 ms drift budget included) must lie inside the original **0–15,000 ms** gate.
Uncertainty can only reject more evidence; it never increases that maximum or
allows a locally future stamp. This is a local consistency check, not authenticated
UTC: a pre-existing constant machine offset cannot be measured by this procedure.

The CLI emits fixed rejection categories rather than the failed payload or clock
values. Checking clock alignment against an independent service would be a
separate diagnostic requiring separate permission and trust assumptions. Do not
change the device clock, repeat a failed probe, substitute a price or infer a fill.
Run all adapter fixtures with `python -m unittest discover -s tests -p 'test_toobit*.py'`.

## Direct-route policy

Constructing a disabled feed does not inspect proxy configuration. Immediately
before each allowed request, the adapter refuses proxy environment keys even
when a no-proxy exemption exists. On Windows it checks the active user's
[WinHTTP Internet proxy settings](https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpgetieproxyconfigforcurrentuser)
and the [machine default](https://learn.microsoft.com/en-us/windows/win32/api/winhttp/nf-winhttp-winhttpgetdefaultproxyconfiguration).
Static proxy, automatic discovery, PAC configuration, failed lookup, or ambiguous
policy means **no request**; proxy addresses and credentials are not decoded,
logged or returned. Headless Linux without configured proxy variables is supported;
other desktop environments are refused when their system policy is not verified.
Do not disable or modify a proxy, VPN, firewall or organizational policy to
run this adapter. These application checks do not attest the network path outside
the device. This branch has not re-tested any exchange endpoint.
