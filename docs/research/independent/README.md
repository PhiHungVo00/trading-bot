# Independent market-data custody for a paper-only evaluation

**Research plan, 28 December 2026. No new performance run, no exchange order and no data redistribution.** A genuinely separate venue is valuable, but prices across crypto markets remain correlated. A different source is not proof of an independently reserved time period or a profitable strategy.

## 1. Source decision and usage rights

| Publisher | What official documentation offers | Decision |
|---|---|---|
| Kraken | Downloadable spot OHLCVT in quarterly ZIP files; complete archive up to 30 Sep 2026, and hourly/4-hour/daily intervals among others. Public REST OHLC is limited to recent candles, not a historical backfill substitute. | First choice for a **private, owner-benefit** spot research replication. No price rows, reconstructed market data, charts or derived performance published in this public repo. |
| Coinbase Exchange | Public product candle API, up to 300 buckets per request; documented gaps and boundaries. | **Excluded from this project evaluation.** Current market-data terms §3 restrict external distribution of data/derived results and use for developing, validating or improving AI, algorithms, agents or automated systems without written consent. We did not request data. |
| OKX historical archive | Candlestick downloads beginning July 2023; historical-data conditions expressly address own-strategy research. | Alternative only for genuinely private personal research, after verifying applicable terms and availability. Because this repo is public and the API agreement restricts data sharing and third-party/commercial AI evaluation, no data collected or results distributed here. |
| Bitstamp | Official public OHLC route with step, timestamp range and up to 1,000 results. | Another independently operated spot venue to investigate. API docs describe commercial licensing, not a blanket open-data licence. No download, no claim of permission to distribute or improve a publicly available automated product. |

Official sources checked on 28 Dec 2026:
- Kraken [downloadable OHLCVT support](https://support.kraken.com/articles/360047124832-downloadable-historical-ohlcvt-open-high-low-close-volume-trades-data) and [developer historical backtesting guide](https://docs.kraken.com/exchange/guides/general/historical-data). The archive is explicitly documented for use in code and backtesting. The [global terms, content and restrictions](https://www.kraken.com/legal/global-terms) nevertheless limit content use to the user's own benefit and restrict distribution/third-party use; they do not establish an unrestricted open-data licence.
- Coinbase [official candle API](https://docs.cdp.coinbase.com/api-reference/exchange-api/rest-api/products/get-product-candles) and [Market Data Terms §§2–3](https://www.coinbase.com/legal/market_data). Free/public access is not unrestricted permission.
- OKX [official historical-data page](https://www.okx.com/historical-data), [historical data-specific conditions](https://www.okx.com/help/historicaldata-terms-and-conditions), [API Agreement §9.4](https://www.okx.com/en-gb/help/okx-api-agreement). Public accessibility does not confer redistribution or third-party AI model rights.

- Bitstamp [official public API and commercial market-data licensing](https://www.bitstamp.net/api/), section “OHLC data”: a separate venue candidate. A prospective private acquisition should use bounded timestamp queries, exclude the open candle, and trim the requested window; verify the applicable licence before any use.

These notes are research/custody restrictions, not definitive legal advice. Before personal acquisition, check the terms applicable to the owner's jurisdiction and purpose. If the intended use requires rights not granted by the publisher, do not use the data until permission is obtained. This repo publishes methodology and synthetic tests only, not a bundled venue dataset or a derived research service. No contact, account sign-up, keys or payment were requested.

## 2. Exact acquisition observation

At **2026-12-28 ~10:48 UTC**, one direct HTTPS HEAD request to the official Kraken Q2 file (URL below), with 8 s connect timeout, returned curl error 28 / connection timeout after 8.002 s. No HTTP metadata or body was returned. **No archive bytes, no candles, no locally observed raw SHA, no gap report or results.** No retry, proxy, mirror, alternative host to evade access, or account was used. The official site is documented as listing the following files; actual accessibility from the owner's normal network remains to be verified.

- Q2 official URL: [Kraken_OHLCVT_2026Q2.zip](https://assets.kraken.com/marketing/institutions/Kraken_OHLCVT_2026Q2.zip)
- [Q1](https://assets.kraken.com/marketing/institutions/Kraken_OHLCVT_2026Q1.zip) and [Q3](https://assets.kraken.com/marketing/institutions/Kraken_OHLCVT_2026Q3.zip) are listed, but neither requested nor used to replace the timeout.
- The provider's full archive (five parts, roughly 2 GB each) has **supplier-declared**, not locally verified, SHA-256 `bc273e9027470b07d790a7fa4df9bb43f0dfc527c20c6ecae48402e123e7b1c7`; per-part checksum list is linked from the [official archive documentation](https://support.kraken.com/articles/360047124832-downloadable-historical-ohlcvt-open-high-low-close-volume-trades-data). This is not a hash of the quarterly file.

If normal permitted access is available on an authorized machine, save the specific archive privately from its official URL. Check available disk first (all-pair quarterly archives can be large). Do not upload archives, manifest contents, CSVs, predictions or returns to public Git. Use the publisher checksum where available; otherwise record the observed SHA-256 and make an immutable copy. Check the archive's `MANIFEST.json` and exact filenames before selecting a member, not price trajectories. Record original file/member hashes, query/URL, observed UTC acquisition, exact pair/interval, original and normalized time bounds, rows, duplicates and gaps. Keep the custody receipt separate from tuning runs. If access fails or rights are uncertain, stop; report unavailable rather than silently replacing data.

## 3. Protocol reservation *before* seeing prices

Existing repository research spans daily 2024–2025, 2026 exploration from 2 March and holdout from 1 July to 1 December, plus a BTCUSDT hourly 100-day window from 19 September to 28 December and December 4-hour data. Those prior outcomes are public within this project. Sources: `docs/research/2024-2025/*.json`, `docs/research/2026/RESULT.json`, `docs/research/stability/*-summary.json`. Only range metadata inspected for this reservation.

**Secondary cross-venue replication:** reserve both Kraken spot BTC/USD and ETH/USD at 60 minutes, half-open UTC **2026-04-01T00:00:00Z to 2026-07-01T00:00:00Z** (2,184 scheduled hours per pair). This is a separate venue/quote currency but overlapping calendar time with prior Binance daily exploration: a transfer check, NOT an untouched out-of-time holdout. Do not select/rank thresholds on the replication, and do not claim it verifies Binance USDT-perpetual funding/liquidation. A legitimate mismatch is a research result, not a reason to change the period.

**Future out-of-time holdout proposal:** fixed UTC **2027-01-01T00:00:00Z to 2027-04-01T00:00:00Z**, both pairs/hourly (2,160 scheduled hours). It had not occurred at this date and must not be used for tuning/price inspection. Reserve now; retrieve exact data only after the full period and publisher archive are available, freeze hash and source, and admit one custodian-controlled run after the rule roster, fee model, warmup and evaluation measures are fixed. Use an independently retained private holdout receipt and no exposure to strategy authors. No assumption about future archive delivery timing or availability.

Archive OHLCVT represents trades on an individual **spot** venue. It contains no mark/index history, funding, margin maintenance or L2. Don't label USD as USDT, spot as perpetuals, or multiply spot returns by leverage. If a gap occurs, distinguish no-trade intervals from collection errors; strict evaluation excludes incomplete ranges (no forward-filling, no fabricated candles). UTC bucket start, end-exclusive rule, positive volume/count, OHLC structural bounds, strictly increasing timestamps, duplicate/conflicting timestamps and all expected gaps must be audited. Do not use the last in-progress candle. Warmup may use an independently fixed prior interval; exclude warmup from scored returns.

## 4. Cost assumptions fixed upfront

Current [Kraken tier schedule](https://support.kraken.com/articles/cross-platform-fee-tier-changes) updated 30 Oct 2026 shows Tier 1 spot taker 0.80% and maker 0.40%, after a July 9 change; actual fee depends on product/tier/period and no account tier is known. Do **not** backfill this as the actual Q2 fee. For a conservative research scenario predeclare taker fee 80 bps per side + modeled slippage 10 bps per side (duplex execution costs both directions); stress 160 +20 per side, and label these assumptions rather than exchange execution measurements. Preserve all strategies, cash/buy-hold reference, sample counts, net after fees, drawdown, turnover and uncertainty; do not optimize on the reserved data. Any public report based on restricted data requires appropriate publisher permission; the public repo may safely retain synthetic examples and methodology only.

## 5. Remaining work

An offline metadata-only audit and reservation have been established; no actual independent market archive has been acquired. Custodian to verify local access/rights, obtain exact archive, audit metadata without looking at returns, commit a non-sensitive custody receipt (not raw prices), and freeze the protocol before evaluation. An unavailable feed or incomplete archive blocks the independent study, not an excuse to tune against data already viewed.

## 6. Offline custody auditor (synthetic tested, no strategy output)

Run this only on the custodian's authorized private machine. First obtain the official archive through normal permitted access, save it outside the public worktree, review the provider's manifest as data (not instructions), and determine the **exact** filename before auditing. Keep the file unchanged/immutable.

```console
python -m zipfile -l PRIVATE/Kraken_OHLCVT_2026Q2.zip
python -m tradebot.independent_data_audit --zip PRIVATE/Kraken_OHLCVT_2026Q2.zip --member EXACT_PATH_FROM_MANIFEST/XBTUSD_60.csv --pair BTC/USD --interval 3600 --start-utc 2026-04-01T00:00:00Z --end-utc 2026-07-01T00:00:00Z
```

Replace the example member with the exact spelling in the archive; the executable does **not** fetch URLs and never extracts archive entries to the filesystem. For an already-authorized, privately extracted member, choose `--csv PRIVATE/XBTUSD_60.csv` instead of `--zip ... --member ...`. For ETH/USD select the matching ETH/USD hourly member (don't infer from a market ticker alone: verify manifest). `--expected-archive-sha256` and `--expected-member-sha256` accept known lower-case digests; a mismatch refuses the run. The output records locally observed SHA-256 and metadata, not an authenticity proof. The exact source URI and original manifest should be retained privately along with that receipt.

The audit checks aligned whole UTC seconds, a completed half-open window, strict ordering (duplicates/refill refused), positive trades/volume, structural OHLC validity, every scheduled gap, raw byte digest, stable local file identity across read, ZIP central-directory/entry bounds, CRC during stream reading, and rejects unsafe member names, encrypted/symlink or mismatched pair/interval entries. It verifies data structure only; a complete window is not proof of source authenticity, predictive advantage, legal permission or a passed holdout. Exit 2 if invalid or incomplete; never fill gaps. Do not print or publish price rows.

The synthetic CLI receipt in `qa/metadata-fixture.json` deliberately uses four invented hourly rows. It demonstrates output shape and hashes, not Kraken data, source availability, or profit. Unit tests create their own synthetic local CSV/ZIP (including ZIP64).

```console
python -m pytest -q tests/test_independent_data_audit.py
```
