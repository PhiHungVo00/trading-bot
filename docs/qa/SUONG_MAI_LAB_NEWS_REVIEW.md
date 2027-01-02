# Independent Sương Mai Lab / News acceptance review

## Status: standalone exercised; integrated release not signed off

The app design is approved direction A (Sương Mai). This review does not
approve any real trading, new strategy, actual market update, or release.
It tests the candidate browser through real loopback HTTP; not a static
HTML screenshot/mock. No product code modified here.

### Version-specific standalone evidence

| Candidate | Verification |
|---|---|
| Local styling commit `072ee1ff10dfd00c36c13231d61e16baee521587` | Real Chromium Lab (futures + spot comparison, matching response, JSON download), Vietnamese/English, axe, 320/390/1280; News safe fixture filters/links, malicious text literal, stale/error, no horizontal overflow or JS errors. All six width/view runs passed. |
| Local follow-up commit `765d74d`, tree `225df1e0d47046275a8b460d6788b1ab4ce0878a` | Independent 320×640, 390×844, 1280×800 in light/dark, VI/EN and keyboard. 12 browser contexts (6 Lab + 6 News); Lab setup two languages and actual replay results, News unavailable real-source snapshot, all axe WCAG 2.0/2.1/2.2 A/AA checks zero violations, no horizontal overflow. News publisher summary remained 44 px and kept focus/open state across actual refresh. |
| Remotely observed `f0e55a71fa4ec0553dad898200907ecb873e36f9` | First styling tree, **not** the locally tested follow-up tree. Must verify a later remote tree equals the final tested version before reporting release readiness. |

Detailed non-secret measurements:
[standalone geometry/axe JSON](suong-mai-lab-news-standalone-geometry.json).
Chromium rendered the actual retained collector error snapshot; no market
network retry. All three publishers reported unavailable, zero headlines,
no fabricated substitutes. Synthetic test cases remain clearly labeled.

### Reproducible open UX findings (765d74d)

**P2: quick-run invalid-state message can be invisible.** Open Lab at
320×640, uncheck the two initially selected strategy choices, focus
`#quickRun` and press Enter. It sets “Select at least one strategy.”
(`#status`) within the lower capital/risk panel. The message is below
viewport at y720.69. At 390×844 it is at y803.69 directly beneath the
fixed step navigation; elementFromPoint confirms obstruction. At
1280×800 it is below viewport at y801.89. Same measurements in dark
mode. The button stays focused and no visible text near the attempted
action explains why it did not run. Recommend a shared live message
beside quick CTA (or visible local nonduplicated validation indicator,
focus the first choice on no selection). Keep keyboard and no-order
semantics.

**P2: keyboard replay result focus.** Reset defaults and focus
`#quickRun`, press Enter. Real replay HTTP completes and cards render.
At all six geometry/theme combinations document.activeElement is BODY,
because the focused submit button is disabled/hidden during transition.
On mobile `#status` has zero width and height as it resides in the
hidden setup panel. Screen-reader/keyboard result discovery should not
depend on subsequent tabs from document start. Recommend programmatic
focus on the result heading marked tabindex="-1", with one accessible
completion message outside hidden setup. Do not scroll or steal focus
when the user merely toggles language/theme.

These are observed usability defects, not financial or security
failures. The publisher-card focus preservation was rechecked on the
follow-up and is green. Automated axe alone did not detect the above
flow issues. No changes made to the owner branches.

### Reproduction commands (exact Lab/News candidate checkout)

```sh
PYTHONPATH=. python tests/browser_strategy_lab.py --browser /path/to/chromium --axe /path/to/axe.min.js --out /tmp/lab-qa
PYTHONPATH=. python tests/browser_market_news.py --browser /path/to/chromium --axe /path/to/axe.min.js --out /tmp/news-qa
```

The axe script is pinned axe-core 4.10.3 (SHA-256
`880970c081707360e64f34cea25ff91892f5bc95675b0776925b9709dd8a68bb`);
inject only in local test browser with CSP bypass for accessibility
tooling. Functional server behaviour uses the actual local endpoints.
Manual check: use browser keyboard Tab/Enter on quick run, inspect
`document.activeElement`, bounding rectangles and fixed navigation;
rerun source summary refresh and ensure focus/open stays. No secret or
pairing token captured in evidence.

## Final candidate checklist (repeat after exact composed tree available)

- **Bilingual navigation/layout:** 320×640, 390×844, 1280×800, both
  VI/EN and light/dark; shared five tabs, correct current route, same
  origin, no duplicate overlap with Lab step navigation, no horizontal
  overflow. ≥44 px interactive targets or equally sized labels, WCAG
  axe A/AA, visible focus, logical keyboard order, no focused control
  hidden after route/step transitions, reduced motion respected.
- **Lab:** quick setup and advanced controls progressive, leverage 1x
  default, no incentives to increase risk, loss/liq caveat visible near
  submission. Actual Spot and Futures replay + response-equal download.
  No real orders or mutating/promotion actions. No stale results after
  configuration changes. Offscreen quick errors and result focus fixed.
  Test failure/retry and 0-close cash result (undefined win rate,
  never 100%). Historical/synthetic sources and sample insufficiency
  labeled in both languages; no automatic ranking or recommendation.
- **Research catalog/history:** confirmed actual repo-pinned artifact
  digest and eight allowlisted reports, 234 audit rows blocked and 0
  approved/prospective evaluation, exact ≥90% target—not claimed result.
  Explain previously inspected and overlapping data, min100 nonterminal
  closes/coverage, stress expectancy/DD/liquidation requirements and
  uncertainty. Distinguish historical holdout from prospective.
  Null win rate if 0 trades (selective candidates abstained), one-trade
  100% result insufficient, don't show as recommendation. Actual
  catalogue/report/CLI response and JSON/CSV preserving null/blank.
  Unknown routes/encoded traversal 404, corrupt/missing archive controlled
  error, no unintended path/network read, no order/promotion or real
  credentials. Verify browsing archived evidence is accessible from
  intended screen, not API-only if presented as a product feature.
- **News:** test actual unavailable official sources (nothing invented);
  explicit synthetic fixture labels and no real link, publisher
  disclosure keyboard/focus preserved, timestamp/age, stale/partial/
  offline/error distinctions, filters/search actual response. Malicious
  title literal. A failed latest poll or unmatched event report/hash
  must suppress verified risk labels; refresh recover; no direct action
  or predictions. No external network calls in QA.
- **Integrated release:** run independently installed wheel and paired
  actual loopback browser, exact tested commit/tree and CI. Do not
  claim installed Android/native acceptance from browser viewports;
  separate emulator/physical verification as available. Record
  unresolved findings and hold release until required checks pass.

Integrated catalogue/UI candidate is still pending at this checkpoint.

## Owner fix recheck: 3f3b31b

Local Codex commit `3f3b31b53b4749ddfcbc6ab60fcd57255e6ef268`, tree
`99e9c07e3ec0e451755b4c1ca702d8941ac71dbc`, was reviewed in the independent
checkout with the identical keyboard replay and real-source unavailable
news checks described above. Both P2 interaction defects are resolved
**in this standalone tree**.

| Width | Error y before → after (px) | Error hit-test | Actual result keyboard focus |
|---:|---:|---|---|
| 320×640 | 720.69 → 279.19 | Unobstructed | resultHeading |
| 390×844 | 803.69 → 381.69 | Unobstructed | resultHeading |
| 1280×800 | 801.89 → 386.89 | Unobstructed | resultHeading |

After no-selection validation first strategy INPUT receives focus, the
error appears adjacent to the strategy choices. Keyboard replay targets
the result heading. News source summary retained open state and focus
across refresh. All three widths, both light/dark, both languages rechecked:
zero axe violations, no horizontal overflow. Actual collector error
remains unavailable with zero items in all six News cases. See
[recheck measurements](suong-mai-lab-news-focus-recheck.json). No production
changes made by reviewer.

Final composition must include this fix or equivalent, mounted artwork,
shared auth/navigation, catalog adapter and applicable real-browser
checks; standalone recheck is not the final paired acceptance.

## Interim paired composition: 3167a8a

Real paired browser flow reviewed in independently cloned local stack
`3167a8a2399571c9831b24c38cf320d148953e20`, tree
`813dc556f7cbb47a571e5424d0b7cb0036fe683f` (before final dashboard
artwork/catalog UI integration). Ephemeral isolated paper state and
pairing code, no credentials or pairing codes in evidence. This is a
genuine HTTP controller mount and not an injected response.

At all three widths 320×640, 390×844, 1280×800:
- Paired Lab futures default 1x/10% allocation, bilingual EN/VI content,
  no-selection error visible/unobstructed with first checkbox focus.
  Cash-only replay real response has wins/closed `0 / 0`,
  `win_rate: null`, equity 10,000, 0% return; UI shows an em dash,
  not 100% or 0% wins. Download JSON parsed exactly equals HTTP body.
  Keyboard success focuses resultHeading.
- Shared five-tab targets unobstructed: mobile min 59×65 (320) and
  73×65 (390), desktop 160×48. No horizontal overflow, axe WCAG A/AA
  violations, browser JS errors or attempted external page requests.
- Navigating to News retains EN, toggles to VI; actual collector error
  remains unavailable and zero headlines. Publisher-focused summary
  stays open and focused after actual refresh.
- Desktop shared hero background mounted; compact phone layout leaves
  hero art out rather than crowd the content. Logout revokes Lab
  catalogue access (HTTP 401).

[Interim paired evidence](suong-mai-paired-interim-results.json) is
explicitly not approval of the final composed layout or archive. The
research API and user-facing report disclosure were not yet in this
tree. Repeat on exact final integrated candidate.

## Final independent installed-wheel acceptance — PASS (UI/API scope)

Exact composed candidate local commit
`94a874ee48d45517ab536ec54d9d482d7d36ad60`, tree
`d1240cbe47c8b9d0e32ea75b716f0a6078b022ce`. Independent clone, build,
installation and real browser ran outside source tree. Wheel SHA-256:
`303c9646c85690f5c8642033edba916c938ee470f8f13a2d111425418130a4ac`.
The preceding freeze `c27c0d36e0e5f876259425f360067a6b96032a58`
(tree `c78792058ac6e13973ddec2102c1c3b80cf2a5f7`) differs only in
acceptance fixture redaction (`scripts/acceptance/suong_mai.py`);
both independently built wheels have **80/80 identical internal file
payload digests**. The final wheel itself was installed for the tests
below. No source changes made in the product branch by reviewer.

### Actual independent browser evidence

| Measured gate | Result |
|---|---|
| Viewports and theme | 320×640, 390×844, 1280×800, light+dark (6 isolated paired browser contexts) |
| Views | 72 actual view states, 36 Vietnamese and 36 English; all five tabs (Bot, Markets, Lab, News, Settings), Lab catalogue/setup/results |
| Navigation | 360 measured targets; minimum width 59.19 px, minimum height 44 px; no obstructed target or horizontal overflow |
| Accessibility / browser | Pinned axe 4.10.3 WCAG 2.0/2.1/2.2 A/AA: zero violations on 72 states; zero page errors; zero attempted non-loopback page requests |
| Keyboard flow | Visible no-selection error + first choice INPUT focus on all 6 contexts; successful actual Lab replay resultHeading focus; News publisher summary focus/open retained across actual refresh |
| Session | Unauthorized catalogue request before pairing and after logout →401; no secrets saved/logged in evidence |

The real paired app was exercised with an isolated **paused** paper
account; no real order, exchange credentials, external data refresh or
strategy activation. No screenshots of a pairing code were captured.
News uses the previous real attempted collector snapshot, which reports
all three official sources unavailable.

### Research catalogue verified against the original pinned evidence

- Eight report IDs, actual HTTP response from the packaged research API
  for every report in each of six contexts (**48 report reads**). Every
  parsed response matched its typed read-only package artifact; same
  headers/authorization boundary as the paired app.
- Independently computed SHA-256 and Git blob SHA-1 from all **16
  packaged artifact byte streams**. Queried GitHub by exact manifest
  repository path and revision; **16/16 original Git blob SHA values
  exactly matched**, in addition to the package manifest SHA-256 and
  decoded JSON/CSV data. No source/report mismatch.
- Catalogue gate correctly displays **target not achieved ≥90%**,
  **234 historical audit rows blocked, 0 approved**, no eligible
  prospective dataset, paper-only read-only. Inline Vietnamese/English
  criteria show ≥100 nonterminal closed trades, ≥90% at both cost
  levels, ≥10% position exposure coverage, ≤10% sampled drawdown,
  positive net expectancy/return at both costs, zero liquidation/halt
  and independent review. The protocol remains the full rule source;
  not a promotion or guarantee.
- All eight title/description choices translate VI ↔ EN. Selective
  confidence detail shows BTCUSDT 1h **0/43 eligible signals accepted**
  and 4h **0/4** with **win rate undefined** in each language. Cash-only
  actual Lab replay has 0 wins/0 closed, `win_rate:null`, equity
  10000, 0 return; displayed as an em dash, not a win-rate success.
- Browser downloaded real selective report and actual cash replay JSON;
  parsed downloads exactly equaled the corresponding HTTP response
  in **all six contexts**. Injected intentional transient test-only
  HTTP 503 for catalogue and selected report, verified visible error/
  hidden stale report, removed injected fault and recovered through
  the real local API. Query-string/unknown/encoded traversal targets
  rejected with HTTP404. No browsing arbitrary paths/network requests.
- News actual prior collector failure displays Source unavailable,
  zero headlines, publisher error details. Focus/open survives refresh;
  no replacement news, signal or execution label is fabricated.

Raw evidence (no credentials or market account information):
- [Final paired view measurements and response comparisons](suong-mai-final-independent-browser.json)
- [16 exact original GitHub blob/SHA-256 provenance checks](suong-mai-final-artifact-provenance.json)

**No blocking UI/API defect found in these final tested scopes.** This
supersedes the pending integrated state noted in earlier stand-alone/
interim sections. It is not independent evidence of a profitable bot,
a claim that public market sources are live, verification on a physical
Android device, or a production/real-trading approval. CI/native tests
are separate gates owned by the integration team; compare their exact
revision and release status before merging/deploying.
