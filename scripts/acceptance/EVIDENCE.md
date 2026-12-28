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

## Exact bilingual integrated candidate

PR #45 published head `8e106af217ef201f92c4b0a9e34b2368434015f1`, checked
tree `96d3e1592573eaa7432dd0c076a36842e8a58eec`, wheel built from the identical
local 7f7a054 tree; wheel SHA-256
`2d06529aff05a6ecf4c3823f47a360c9fd941497da4770438e5ac7a637ebc2eb`.

- Independent exact-tree full suite initially 35/41: 8/8 standalone+installed,
  9/9 functional, 9/9 populated result/dark, 9/15 visual. Six red were the
  harness itself looking up an obsolete English accessible language-toggle name;
  the actual localized Vietnamese name is "Chuyển sang tiếng Anh". No product
  modification was needed.
- That selector was corrected to the actual accessible Vietnamese name, with
  additional assertion of the English accessible name "Switch to Vietnamese"
  after switching. The same six then passed **6/6** on the identical wheel
  (13.06s), retaining 44px, no overflow, WCAG axe and translated content
  headings in both languages.
- Union of independent verified cases on identical artifact: **41/41 green**
  using corrected harness. The published candidate must still include the
  corrected harness and rerun full hosted and final exact-tree E2E; no claim
  of hosted green yet. No native Android conclusion.

## Theme contrast defect and repaired exact artifact

- A later full independent 41/41 pass on published #45
  `8cef89956dfb8d65f399cdd70de5ffbe482a2aec`
  (tree `e17314325d8db5a6fa4bd6baee49cbc3f29908f4`, wheel SHA-256
  `67602b0d319f9c6e187967fbb3a6114eb8603a17300a14f1e738a23bfaabfdcb`)
  did **not** prove the theme transition was accessible. Hosted run
  [52272713234](https://github.com/PhiHungVo00/trading-bot/actions/runs/52272713234)
  failed the immediate WCAG axe contrast check at every width (38/41).
  Computed foreground and background of the active Bot tab interpolate
  through approximately 1.5:1 for a few frames before settling at 6.875:1,
  even though the dark class and storage update immediately. This was a
  genuine transient product defect, not an axe false positive.
- Product fix disables color/background interpolation on the theme-sensitive
  controls, keeping transform feedback. Exact published #45 head
  `1989972caecb6726e2d9d4a7b70819f7f379d02e`,
  tree `1ca0c55f769c73c32fc94ecdf6b6dcc9fdbc6fed`,
  installed wheel SHA-256
  `f15d52bb381077ddbe571e824cac06f09bf8a95c009bdb25558ed4261a1b4d0b`:
  independent full 41/41 green (8, 9, 15, 9 across four disjoint shards);
  hosted browser E2E
  [52273691324](https://github.com/PhiHungVo00/trading-bot/actions/runs/52273691324)
  green, security and paper-trading CI green. Native artifact gate and UI
  approval are separate.
- This harness now also samples 16 actual browser frames through each user
  theme switch in both directions, requiring at least 4.5:1 contrast at
  every sample with opaque computed RGB, checks the persisted storage value
  and reload state, and retains immediate WCAG axe checks. The targeted
  regression independently rejected the old wheel **3/3** widths
  (observed min 1.515:1), then passed **3/3** on the fixed exact product
  wheel. These 3-case runs use the amended harness; the full 41-case figure
  above is the previously frozen harness on the same fixed product tree.
  Neither claim combines test results from different product artifacts.
