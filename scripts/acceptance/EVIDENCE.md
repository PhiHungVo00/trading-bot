# Observed acceptance evidence (28/12/2026)

This records a draft test pass, not a release approval.

- Baseline main: `a9c6cf63e72df6ef74e437a287b467f876c72ad5`, installed
  wheel operational smoke **1/1 passed** (6.63s), outside source checkout.
- Unified candidate PR #45: remote head
  `6fdc3258a3e169e0ad5015952db91e2f462cdb41`. Built from verified identical
  local Git tree `4f69b0608dc440a60ecefc3ebec8a2652cd185cb`.
- Chromium 158.0.8127.0, Playwright 1.62.0 (hash-locked), axe-core 4.10.3
  (verified tarball and JS digests). Python 3.12, pytest 9.2.0.
- First independent controller test confirmed 3/3 widths on real installed
  supervisor/API/SQLite: invalid and replayed codes, configuration, feed error
  and recovery, ledger, pause, restart, unpair/expiry.
- First standalone dashboard test passed spot 3/3, stale futures 1/1 and
  installed wheel 1/1. Updating stale price-line assertion to actual OHLC
  candle checks passed all 3/3 futures dashboard widths on the same wheel.
- News functionality 3/3 passed in the first run, including safe rendering
  and file corruption/recovery. The all-width Lab test is being rerun using
  actual Setup/Results mobile controls, instead of acting on hidden inputs.
- Accessibility: **9/15 passed**, login/bot/settings × 3 widths. Six blockers:
  Lab has no English content toggle at all three widths; News axe
  `aria-prohibited-attr` on `#sources` at all three widths, with English
  content check still required. Do not waive these failures.
- Native Android emulator + APK/wheel launch gate not run by this harness
  on this machine. It is tracked separately; a browser mobile viewport is
  not a native test.

Keep all product UI and this acceptance PR draft pending fixes and review.
