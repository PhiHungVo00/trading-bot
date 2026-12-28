# Sương Mai acceptance

The comparison baseline is PR #54 at `8cd9512add085d904a22d2275f59d7e17037bce1`. Results from that revision cover the previous design. Record the integrated product commit, Git tree and installed wheel SHA-256 when the new design is tested.

Run the #42 browser flows and the Sương Mai checks with the locked Python and browser tools. Use the loopback controller, synthetic market and news fixtures, and paper sessions.

- Verify the mascot decodes in Chromium. Cover unavailable and corrupt image responses, the visible brand fallback, and recovery with the packaged image.
- Visit Bot, Market, Lab, News and Settings. Verify the shared brand, current tab, Vietnamese and English, light and dark themes, keyboard focus, and 44 × 44 CSS-pixel primary controls at 320, 390 and 1280 pixels.
- Measure text contrast during both directions of the actual theme change, look for page overflow, and check that navigation and logout bring the next view into the viewport.
- Verify that UI and retained screenshots contain no pairing code, session credential or fixture file path.

The draft stays open until the full gate passes on the exact integrated candidate.
