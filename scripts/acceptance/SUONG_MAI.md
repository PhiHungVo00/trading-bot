# Sương Mai acceptance

The comparison baseline is PR #54 at `8cd9512add085d904a22d2275f59d7e17037bce1`. Results from that revision cover the previous design. Record the integrated product commit, Git tree and installed wheel SHA-256 when the new design is tested.

Run the #42 browser flows and the Sương Mai checks with the locked Python and browser tools. Use the loopback controller, synthetic market and news fixtures, and paper sessions.

- Verify the mascot decodes in Chromium. Cover unavailable and corrupt image responses, the visible brand fallback, and recovery with the packaged image.
- Visit Bot, Market, Lab, News and Settings. Verify the shared brand, current tab, Vietnamese and English, light and dark themes, keyboard focus, and 44 × 44 CSS-pixel primary controls at 320, 390 and 1280 pixels.
- Measure text contrast during both directions of the actual theme change, look for page overflow, and check that navigation and logout bring the next view into the viewport.
- Verify that UI and retained screenshots contain no pairing code, session credential or fixture file path.

The draft stays open until the full gate passes on the exact integrated candidate.

## Previous-design baseline

- Product commit `8cd9512add085d904a22d2275f59d7e17037bce1`, tree `268a8b4881b778889ffd1d00de48a6e5e3cbb57b`, locally built wheel SHA-256 `aaad411f6feca9e131ce75b7d4da9589670e787f728df23272914aa4023ad811`.
- Chromium 158.0.8127.0 via Playwright 1.62.0 with SHA-verified axe-core 4.10.3. The 41 existing cases passed. The restored strict contrast checks also passed separately at all three widths.
- Previous hosted [browser](https://github.com/PhiHungVo00/trading-bot/actions/runs/52281298971), [core](https://github.com/PhiHungVo00/trading-bot/actions/runs/52281298983), and [apps](https://github.com/PhiHungVo00/trading-bot/actions/runs/52281299011) results identify the same previous-design commit.

## Rerun against an installed candidate

Use the same dependency locks and pinned axe setup in `scripts/acceptance/README.md`.
Build the exact integrated tree and pass the resulting wheel to the harness.

```sh
python -m pytest -q scripts/acceptance/acceptance.py scripts/acceptance/suong_mai.py \
  --wheel /path/to/installed-candidate.whl --axe /path/to/verified-axe.min.js
```

Supply `--chromium /path/to/chromium` to use an existing executable. Set
`SUONG_MAI_EVIDENCE` to an existing directory to capture the representative states.
The hosted browser job uploads those screenshots with the resolved revisions,
wheel hashes and test XML. The image-fault cases replace only the local mascot
response while the installed server and the rest of the application continue
to run normally. Separate startup cases at all three widths make the installed
resource reads raise `FileNotFoundError` and verify that the app remains usable.
