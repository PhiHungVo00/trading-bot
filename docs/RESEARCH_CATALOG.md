# Paper research catalog

The catalog describes paper research evidence packaged with this build. The
prospective research target is at least 90% observed wins under both baseline
and doubled costs. The packaged record contains no approved candidate and no
eligible prospective dataset. The frozen 2026 historical evaluation is
available separately. The prospective protocol requires independent review
even after a technical pass. The catalog has no execution controls.

## CLI and loopback API

```sh
tradebot research-catalog
tradebot research-catalog --report prospective-audit
tradebot dashboard --futures-db run/futures.sqlite
```

The CLI emits JSON. The futures dashboard server uses its existing loopback
and Host-header checks and serves the same payloads at these exact paths:

| Method | Path | Response schema |
| --- | --- | --- |
| GET, HEAD | `/api/research` | `tradebot.research-catalog.v1` |
| GET, HEAD | `/api/research/<report-id>` | `tradebot.research-report.v1` |

The catalog has `gate`, `data_availability`, and `reports` fields. The gate
includes the pinned protocol and threshold source links, a `win_rate_target`
of 0.90, and `historical_audit` counts read from the audit summary. The archived
audit covers PRs #55, #56 and #58. #60 and #61 are separate exploratory studies.
Repeated rows across studies or cost scenarios do not represent independent
trades. `data_availability.scope` is `packaged_repository_evidence`.

Report IDs are `stability`, `holdout-2026`, `exit-policy`, `entry-filter`,
`winrate-validation`, `selective-confidence`, `regime-ensemble`, and
`prospective-audit`. Each report includes its source revision, documentation
and protocol links, summary status, and artifact metadata. The detail
response contains this metadata as `report` and the full files as
`artifacts`. Each entry adds `data`. JSON retains source values including
null. CSV yields `{columns, rows}` in source order with all cells as strings.
Blank cells and source units are preserved. A zero-trade win rate is undefined.
A reported rate from a small sample can fail the prospective gate.

Unknown paths and query strings return 404. A missing, corrupt or unreadable
archive yields a generic 503 on the affected research request. These endpoints
do not accept a path, URL, dataset, or ledger selector. A research request
reads the packaged archive independently of the open paper ledger. The paired Sương Mai controller mounts the same exact GET and HEAD targets
using `tradebot.research_catalog.research_payload(path)` **after** the existing
Origin and Bearer authorization checks. Strategy Lab's bilingual research
panel uses `/lab/research` and the eight fixed `/lab/research/<report-id>`
logical targets, remapped only by the paired same-origin fetch shim. Unknown
targets return 404, write requests are refused and invalid packaged resources
raise `ResearchArchiveError` and return a generic 503; no local path or
session is exposed. The research archive is never selected by a caller-
supplied path and the paired ledger is not read for catalog requests.

## Provenance and updates

The package-data manifest in
`tradebot/resources/research/catalog.json` maps each fixed ID to an exact Git
revision, repository path, and SHA-256 of the original artifact bytes. Review
these bytes against the pinned revision when changing the manifest. Links are
reference metadata. Serving the catalog does not follow them or consult the
network. New qualifying research requires a separately reviewed archive and
an explicit update to the packaged status.

See also: [Why the best backtest can mislead: offline trial inventory](DEVELOPMENT_TRIAL_INVENTORY.md).
