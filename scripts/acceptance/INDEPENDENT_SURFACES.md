# Independent final product surface checks

These three extra real-browser checks complement the #42 41-case suite
and the Sương Mai design's separate 12 tests. They require the integrated
candidate that includes the paired research catalog and both packaged WebP
artwork assets; the old main/baseline is not expected to expose these APIs.
Run against the exact wheel from an unchanged Git tree:

```sh
python -m pytest -q scripts/acceptance/independent_surfaces.py \
  --wheel /path/to/integrated.whl --chromium /path/to/chromium \
  --axe /path/to/verified-axe.min.js
```

At 320, 390 and 1280 px, verifies:

- Actual hero and avatar HTTP response bytes equal both packaged local WebP
  assets; HEAD byte count and MIME/nosniff.
- Read-only paired research catalog from actual API, all eight details'
  bytes parsed as JSON/CSV equal packaged data and manifest SHA values;
  unauthenticated/revoked 401, cross-Origin/Host 403, POST 405, unknown
  or traversal paths not served. Existing synthetic SQLite bytes unchanged.
- Inject a local catalog 503 through the real browser, require visible
  unavailable state and no fabricated success; remove fault and recover
  with real HTTP 200. The actual UI shows 90% **target not achieved**, 234
  blocked audit cases, no approved candidate or eligible prospective
  data; both VI/EN. Real browser downloads the exact API report JSON.
  Includes 44px targets, overflow and WCAG axe.

Initial independent result: **3/3**, exact locally frozen integration
tree `d1240cbe47c8b9d0e32ea75b716f0a6078b022ce` (local source commit
`94a874ee48d45517ab536ec54d9d482d7d36ad60`), installed wheel SHA256
`a74e70d7688856c32e7a0f6e2500c194b70a73cd25223dc86e85fc25a5712f73`.
This test file was applied to the archived checkout **after the wheel
build**, not added to product source. Chromium 158.0.8127.0, Playwright
1.62.0, pinned axe-core 4.10.3. Test execution strictly loopback with
synthetic state; no real orders or market/network data, no user credentials.
This record is not a native test or owner/release approval.
