# Observed acceptance evidence (28/12/2026)

This records a draft test pass, not a release approval.

- Baseline main: `a9c6cf63e72df6ef74e437a287b467f876c72ad5`, installed
  wheel operational smoke **1/1 passed** (6.63s), outside source checkout.
- Unified candidate PR #45: remote head
  `6fdc3258a3e169e0ad5015952db91e2f462cdb41`. Built from verified identical
  local Git tree `4f69b0608dc440a60ecefc3ebec8a2652cd185cb`.
- Chromium 158.0.8127.0, Playwright 1.62.0 (hash-locked), axe-core 4.10.3
  (verified tarball and JS digests). Python 3.12, pytest 9.2.0.
- Final exact-tree rerun after fixing harness selectors: **26/32 passed,
  6 failed**. No skipped tests: 8/8 dashboard+wheel, 9/9 functional,
  9/15 visual accessibility. Tests run in the three documented disjoint shards.
- Baseline wheel SHA-256:
  `67e10a44c75d4c1a7e5f57f54dd7c24255c19fb845f88e8e30316d442b3220c0`.
  Candidate wheel SHA-256:
  `7d0bab7c3ef0f0558e5bd3f71e55dc045aae9296407073c7032e3de21885b4ee`.
  Browser binary SHA-256:
  `78af8b346e62fd075f14f898754c867a217302095cac0efb5560f9307aff3121`.
- Independent controller test confirmed 3/3 widths on real installed
  supervisor/API/SQLite: invalid and replayed codes, configuration, feed error
  and recovery, ledger, pause, restart, unpair/expiry.
- Standalone dashboard: spot 3/3, futures 3/3 with actual OHLC candle checks
  and equity switching, stale futures 1/1 and installed wheel 1/1.
- Lab 3/3 after clicking actual Setup/Results mobile controls; exported JSON
  matches API response. Real 503 and offline faults recover to real HTTP 200.
  News 3/3 including safe text rendering, filtering and file corruption/recovery.
- Accessibility: **9/15 passed**, login/bot/settings × 3 widths. Six blockers:
  Lab has no English content toggle at all three widths; News axe
  `aria-prohibited-attr` on `#sources` at all three widths, with English
  content check still required. Do not waive these failures.
- Native Android emulator + APK/wheel launch gate not run by this harness
  on this machine. It is tracked separately; a browser mobile viewport is
  not a native test.

Keep all product UI and this acceptance PR draft pending fixes and review.

## Expanded state checks (interim fix)

Additional independent 9 tests now cover populated Lab/News views and real
controller dark theme switch, axe scan and reload persistence, at all three
viewports, and exercise actual touch taps when mobile touchpoints are present.
The extra 9/9 passed (22.55s) on interim PR #45 head
`d57be6e7628a3012de12a555e17da6b23799e047`, verified tree
`e753be95d47668de4129cadf1e52b809a7c24560` built from local e3fb7df.
News accessible-region fix passes populated-state axe. This is not the full
new 41-test run; full EN and final visual integration still pending.

The hash-locked extra Python acceptance dependencies passed pip-audit:
no known vulnerabilities found at the time of check.
