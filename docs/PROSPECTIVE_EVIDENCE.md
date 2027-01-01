# Prospective paper evidence custody

Use this offline CLI to reserve and record the custody of a future dataset for the
[90% observed-win-rate research gate](https://github.com/PhiHungVo00/trading-bot/pull/62).
Use one private SQLite ledger for all development and holdout records. The CLI
writes receipt metadata and computes hashes. It has no simulation, network,
order, or activation entry point.

The v1 gate consumes a Binance USD-M perpetual JSON bundle with trade candles,
mark candles and settled funding. The [Kraken archive auditor](https://github.com/PhiHungVo00/trading-bot/pull/57)
covers spot OHLCVT. Its output is useful for separate cross-venue research and
cannot satisfy this futures gate.

## Before the first warmup bar

1. Record previously accessed development datasets in the ledger. Supply a
   custody JSON object with the following fields. Use private opaque references
   to retained source and access records. Keep credentials and restricted data
   outside the ledger and repository.

   | Field | Meaning |
   | --- | --- |
   | `source_id` | `binance-usdm` for the v1 futures dataset or `synthetic` for fixtures |
   | `custodian_id` | Opaque identifier of the person holding the data |
   | `source_record_ref` | Reference to the acquisition record and original provider evidence |
   | `access_record_ref` | Reference to the custodian's access log and permitted-use record |
   | `acquired_at` | UTC acquisition time with explicit `Z` or `+00:00` |
   | `raw_sha256` | SHA-256 of the exact local dataset JSON file |

   ```sh
   python -m tradebot.prospective_evidence development --ledger private/custody.sqlite \
     --manifest private/development-custody.json --dataset private/development.json
   ```

   Development coverage may overlap other development coverage. It cannot
   intersect a holdout's observation or warmup period for the same symbol,
   even with a different interval. Exact content can only be recorded once.
2. On the reviewed #62 gate checkout, use its `freeze` command and save stdout
   as `gate-freeze.json`. Keep that command's gate ledger for the reviewer.
   Choose the custodian and source before acquisition and specify a maximum
   delay in hours from the final bar close to the acquisition. For example,
   a settings file for a synthetic exercise is
   `{"source_id":"synthetic","custodian_id":"fixture-custodian","max_acquisition_lag_hours":72}`.
   The approved range is 1–720 hours.

   ```sh
   python -m tradebot.prospective_evidence register --ledger private/custody.sqlite \
     --manifest private/custody-policy.json --gate-freeze private/gate-freeze.json \
     > private/registration.json
   ```

   The bridge checks the canonical protocol hash from #62. The gate plan ID
   binds the plan, protocol and engine hashes. The separate
   custody registration hash binds the gate receipt, source/custodian,
   acquisition deadline policy, coverage window including 30 warmup bars,
   and actual local registration time. Both registrations must precede the
   first warmup bar. Keep the receipt and ask the independent custodian to
   timestamp the custody registration hash in a durable external record
   during that period. The record can contain just the hash. Record its
   reference and precise UTC publication time.

## After the observation window closes

The independent custodian can run intake on a privately supplied file from
an authorized source. The CLI verifies the supplied raw hash against bytes,
checks the exact frozen range and symbol, and reuses the futures dataset
validator for aligned, contiguous trade/mark bars and funding checks.
The existing validator cannot establish that a short funding silence
contains no omitted event. Acquisition must fall between the window close
and the frozen deadline. Dates and references in the custody and anchor
records remain attestations for independent review.

The intake manifest has three fields.

| Field | Meaning |
| --- | --- |
| `registration_sha256` | Hash from the custody registration receipt |
| `custody` | The six-field custody object above |
| `anchor` | Object containing the external `record_ref`, UTC `published_at` and the matching `registration_sha256` |

```sh
python -m tradebot.prospective_evidence intake --ledger private/custody.sqlite \
  --manifest private/intake.json --dataset private/holdout.json > private/intake-receipt.json
```

A recorded holdout cannot be replaced or recorded twice. The receipt exports
bounds, counts and hashes. Its canonical dataset hash uses the same
`robustness.dataset_hash` function as #62, so reviewers can compare the
intake and eventual gate receipts. Synthetic fixtures always have status
`synthetic_fixture_only`. Other successful holdout records have status
`pending_external_custody_review`.

This bridge does not modify the #62 evaluation command. Before handing the
file to that command, the independent reviewer must compare the gate freeze
against its original ledger and reviewed source, verify the published hash
and timestamp externally, and verify the provider record, allowed use,
access history and untouched coverage. A local clock, copied ledger or
self-authored receipt cannot prove those facts. SQLite writes are
transactional and append-only through this CLI. Keep the private evidence
and original append-only record under independent custody. If #62 is later
run, compare the plan ID, engine hash and canonical dataset hash exactly.
No eligible independent futures dataset or verified prospective result is
included here.
