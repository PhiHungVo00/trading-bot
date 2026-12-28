# Paper product acceptance — draft gate

This harness deliberately runs the *installed wheel*, not the source checkout,
on loopback. It does not use a broker account, an exchange API/private data,
or real orders. Passing these tests is not evidence of investment performance.

## Reproduce

Require Python 3.12, a fresh test venv, and the existing versioned lock for CI.
The extra browser package lock is for QA only, not a runtime dependency.

```sh
python -m venv .venv-acceptance
. .venv-acceptance/bin/activate
python -m pip install --require-hashes --only-binary=:all: \
  -r requirements/ci.lock.txt -r scripts/acceptance/requirements.lock.txt
python -m playwright install chromium
# Store the published test tarball outside the repo, never install its scripts.
npm pack --ignore-scripts --pack-destination /tmp axe-core@4.10.3
python scripts/acceptance/prepare_axe.py /tmp/axe-core-4.10.3.tgz /tmp/acceptance-axe.min.js
```

Use the exact baseline and candidate wheel built from their respective git
commits in separate worktrees. Record both SHAs, wheel hashes, browser version,
and pytest results. Supply an already installed compatible Chromium with
`--chromium /absolute/path` when needed. The extraction step verifies the fixed
npm SHA-512 *and* the script's fixed SHA-256. Test fixtures inject only that
verified axe-core script.

```sh
# Baseline, which need not expose the new controller.
python -m pytest scripts/acceptance/acceptance.py::test_installed_wheel_and_persistent_paper \
  --wheel /absolute/path/to/main.whl
# Every candidate test; no skip/xfail or disabling a required assertion.
python -m pytest scripts/acceptance/acceptance.py \
  --wheel /absolute/path/to/candidate.whl --axe /tmp/acceptance-axe.min.js
```

The candidate contains 41 tests. Parallel shards are acceptable if together
they run all 41 without overlap or omissions, each in a separate basetemp:

- `-k 'installed_wheel or dashboard or futures_stale'` (8)
- `-k '(controller and not theme_persistence) or strategy_lab or test_news'` (9)
- `-k 'visual_accessibility'` (15)
- `-k 'result_accessibility or theme_persistence'` (9)

### What is real

The artifact is installed offline in a fresh isolated venv; the HTTP server,
pairing, access control, actual supervisor and ledger runner, SQLite, DOM and
rendering are the shipped implementations. The test replaces only the external
futures market feed with deterministic synthetic observations and pairing clock
with a file-controlled clock. It starts with valid five-second polling and a
synthetic feed failure, verifies that no ledger has been fabricated, restores
the feed, then verifies actual accepted synthetic bars, chart, per-market
symbol and balance, pause and restart preserving ledger bytes. This is a
recovery test, not a claim that any live feed or real exchange fills work.

- 320×800, 390×844 and 1280×900, real Chromium with touch/mobile context at
  smaller widths. Primary target dimensions ≥44×44; no horizontal overflow.
- Keyboard activation and actual touch taps; VI and EN; light/dark controller persistence and axe contrast; axe-core WCAG A/AA tags at login, bot,
  settings, strategy and news, including populated strategy results/news lists. The assertions must fail on untranslated
  content, absent language toggle or accessibility violations.
- Spot synthetic and futures actual synthetic ledger charts, OHLC candles (not
  invented prices), switching mark/equity and stale/empty data; HTTP-offline
  and 503 faults with real 200 recovery.
- One-origin pairing, invalid/replayed codes, wrong Origin, explicit
  authorization, no token in URL/storage/log artifacts, config validation and
  lock, start/pause/restart with persisted SQLite, unpair and session expiry.
- Strategy Lab runs and exports actual engine results; smaller viewports use
  the real Setup/Results controls before changing settings. News renders
  explicitly synthetic local file safely as text, filters data and shows
  corruption/recovery, with external sources never opened.
- Browser requests to nonlocal origins are aborted and fail the test; Python
  socket audit guard rejects nonnumeric/nonloopback addresses and fails the
  test on any attempted exchange access. Ephemeral pairing codes in the
  process log are scrubbed before retaining evidence.

No Android-native result is inferred from a viewport test. The separate
`android.sh` is intended only for an explicitly selected disposable Android
emulator, with the exact candidate APK and wheel. If an emulator SDK/system
image/host is unavailable, report **not run / infrastructure blocked**;
an APK build or browser device mode is not a substitute for launch E2E.
The native release gate is maintained independently.

Do not mark this draft as accepted until the exact candidate wheel, all
relevant platform E2E and required CI succeed and UI revisions are approved.
See `EVIDENCE.md` for observed results.

## GitHub Actions exact-candidate gate

`.github/workflows/product-browser-e2e.yml` uses a public Linux runner with
pinned action SHAs and locked QA dependencies, no account credentials. It runs
on product-changing PRs once the candidate stack includes this harness.
`workflow_dispatch` also takes two explicit 40-hex commit SHAs when the
workflow is available on the default branch. Only isolated artifact builds,
baseline smoke and all 41 candidate browser tests count. Artifacts retain
wheel/commit identity and JUnit outcomes, not process logs or test databases.
An unavailable runner/browser/dependency is a failed or blocked gate, not a
pass. This workflow does not modify branch protection or replace independent
Windows package and native Android emulator E2E.
