# Sương Mai — integrated product acceptance checkpoint

**DRAFT — design direction A selected, implementation and actual UI approval
still pending.** This branch coordinates the real five-tab paper app; no
new UI is claimed at this checkpoint. No exchange orders, API keys, funded
account, automatic trading, or publication to app stores.

## Frozen starting point
- Normal ancestry from exact [#54 strengthened integration QA](https://github.com/PhiHungVo00/trading-bot/pull/54):
  `8cd9512add085d904a22d2275f59d7e17037bce1`, tree
  `268a8b4881b778889ffd1d00de48a6e5e3cbb57b`.
  Prior native gate [run 52281299011](https://github.com/PhiHungVo00/trading-bot/actions/runs/52281299011)
  verified the actual loaded market ledger and return to pairing form.
  This evidence belongs to that exact base, **not** future UI revisions.
- Base includes latest [#48 news integration](https://github.com/PhiHungVo00/trading-bot/pull/48)
  `38744d4b1283b41d722b7d799cb64dd64df92c77`: opt-in official collection,
  same-root worker lock, polling cooldown, incomplete-attempt stale/error
  overlay, and exact feed-digest event context.
- Design chosen: A **Studio Sương Mai** on [#49](https://github.com/PhiHungVo00/trading-bot/pull/49)
  `b1edb02dff2400932d87df78e9b678aa00e2fd5e`, selected original raster
  `docs/qa/vcb-anime-art-direction/suong-mai-master.png`
  (Git blob `a9031bd82e2180d6a71a760e41b74a6ce677faed`). Use the exact
  selected character, no reconstruction of the rejected robot art.

## Integration contract and ownership
- Controller/dashboard designer owns visual changes to the controller,
  standalone/sample/market displays and shared browser asset routes:
  `tradebot/resources/suong-mai-hero.webp`, `suong-mai-avatar.webp`
  at same-origin `/art/suong-mai-hero.webp` and `/art/suong-mai-avatar.webp`.
- Lab/News and Android/PWA/native branding are separate feature branches.
  Use the same selected character, palette (warm cream `#fffbf7`,
  surface `#fffefc`, text `#352d43`, muted `#62576e`, accent
  `#7654a6`, lavender `#f1eaf9`, peach `#fff4eb`, semantic green
  `#246b50`, red `#a33b52`), and same-origin assets. Retain the
  established bilingual labels, dark theme contrast, reduced motion,
  focus/tap sizes, and no duplicate loading/UI or fake features.
- Coordinator stacks reviewed feature heads here using **normal merges**,
  preserving parent ancestry and reconciling only integration conflicts.
  Keep exact dependency heads and all remaining blockers in this document
  and PR description. Do not overwrite another owner's branch.
- Preserve 5 real tabs Bot / Thị trường / Chiến lược / Tin tức / Cài đặt,
  root `/#bot`, `/#watch`, `/#settings`, `/lab/`, `/news/`, `/market/SYMBOL/`,
  `/sample/`; no broken route or phantom controls. Shared paired
  `paper-session` Bearer sessionStorage, exact Origin/JSON guard, no token URL,
  same-origin/CSP, logout revocation and scroll-reset still required.
  Shared VI/EN key `paperlab.ui.language`. Trust no remote HTML, no real
  checkout or account connection.

## Required final gates (current status pending)
1. Fresh wheel build from immutable final tree, verify included asset
   hashes, manifest and native icons, package size and no rejected robot
   UI. Run full unit/security/build checks, exact source and artifact IDs.
2. Independent product browser E2E (at least all 41 cases), 320/390/1280 px,
   pairing/start/pause/config/refusal, actual market ledger, Lab comparison,
   truthful News fixture/error/status, input/focus/VI/EN/light-dark/contrast,
   settings/logout/return, no horizontal overflow. Retain opt-in News
   worker tests, not a fabricated "live" feed or order capability.
3. Real Windows installed runtime and real Android emulator **same APK**
   package and strengthened E2E; no masking old failures, scroll identity,
   pairing rotation/logout, actual loaded market chart/equity/mark price,
   all five tabs, manifest and launchers. No claim physical phone iOS/store
   release without separately verified evidence.
4. Capture actual UI at small mobile/desktop in both languages, and
   Vietnamese narrated slow user-flow video with sound + subtitles. Owner
   approval of the final implementation is distinct from selection of
   design direction A. No merge or release before approval and all latest
   exact-head gates pass.

Checkpoint only: controller/dashboard visual, Lab/News, and native branding
feature heads are not yet stacked. Existing base UI remains rejected.
