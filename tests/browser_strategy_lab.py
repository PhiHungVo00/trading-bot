"""Optional Playwright smoke against actual loopback HTTP (not part of offline CI)."""
from argparse import ArgumentParser
from pathlib import Path
from threading import Thread

from playwright.sync_api import sync_playwright

from tradebot.strategy_lab import create_server


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--browser", required=True, help="installed Chromium executable")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--axe", type=Path, help="optional local axe.min.js for accessibility checks")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with create_server(port=0) as server, sync_playwright() as p:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        browser = p.chromium.launch(executable_path=args.browser, headless=True)
        try:
            for width in (320,390,1280):
                page = browser.new_page(viewport={"width":width,"height":640 if width == 320 else 900}, accept_downloads=True, bypass_csp=bool(args.axe))
                errors = []
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
                page.goto(f"http://127.0.0.1:{server.server_address[1]}/lab/")
                page.wait_for_function("!document.querySelector('#run').disabled")
                assert page.locator("[data-key=leverage]").input_value()=="1"
                assert page.locator("[data-key=allocation]").input_value()=="10"
                page.locator("#lang").click()
                assert page.locator("h1").inner_text()=="Compare strategies"
                assert "Virtual capital" in page.locator("#settings").inner_text()
                if args.axe:
                    page.add_script_tag(path=str(args.axe))
                    assert not page.evaluate("async()=> (await axe.run()).violations")
                page.locator("#lang").click()
                assert page.locator("h1").inner_text()=="So sánh chiến lược"
                page.screenshot(path=str(args.out/f"strategy-lab-setup-{width}.png"),full_page=True)
                page.screenshot(path=str(args.out/f"strategy-lab-setup-viewport-{width}.png"))
                page.locator("[data-key=leverage]").fill("3")
                page.get_by_text("Chi phí & ký quỹ nâng cao",exact=True).click()
                page.locator("[data-key=fee_bps]").fill("7")
                page.get_by_text("Chi phí & ký quỹ nâng cao",exact=True).click()
                choices = page.locator("#strategies input[type=checkbox]")
                checked = [i for i, choice in enumerate(choices.all()) if choice.is_checked()]
                for i in checked:
                    choices.nth(i).focus()
                    page.keyboard.press("Space")
                page.locator("#quickRun").focus()
                page.keyboard.press("Enter")
                assert choices.first.evaluate("(element) => document.activeElement === element")
                status = page.locator("#status")
                assert status.inner_text() == "Chọn ít nhất một chiến lược."
                assert status.evaluate("element => { const box = element.getBoundingClientRect(); return box.top >= 0 && box.bottom <= innerHeight }")
                assert page.locator('#form [role=status]').count() == 2  # catalog and shared run status
                for i in checked:
                    choices.nth(i).focus()
                    page.keyboard.press("Space")
                with page.expect_response(lambda r:r.url.endswith("/lab/backtest")) as response:
                    page.locator("#quickRun").focus()
                    page.keyboard.press("Enter")
                page.wait_for_function("document.activeElement.id === 'resultHeading'")
                assert response.value.json()["simulation"]["allocation"]==.10
                assert response.value.json()["simulation"]["fee_bps"]==7
                page.locator("#cards article").first.wait_for()
                assert page.locator("#cards article").count() == 2
                assert page.locator("#chart path").count() == 2
                page.locator("#lang").click()
                assert "Final equity" in page.locator("#cards").inner_text()
                assert "SYNTHETIC DATA" in page.locator("#runInfo").inner_text()
                if args.axe:
                    assert not page.evaluate("async()=> (await axe.run()).violations")
                page.locator("#lang").click()
                assert "Vốn cuối" in page.locator("#cards").inner_text()
                if args.axe:
                    assert not page.evaluate("async()=> (await axe.run()).violations")
                assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                page.screenshot(path=str(args.out/f"strategy-lab-{width}.png"), full_page=True)
                page.screenshot(path=str(args.out/f"strategy-lab-result-viewport-{width}.png"))
                with page.expect_download() as event:
                    page.locator("#download").click()
                assert event.value.suggested_filename == "paper-strategy-lab.json"
                if width<=760:
                    page.locator("#navSetup").click()
                    assert page.locator("#dataset").is_visible()
                    page.locator("#navResults").click()
                    assert page.locator("#cards article").first.is_visible()
                    page.locator("#navSetup").click()
                page.select_option("#dataset","synthetic-spot")
                assert not page.locator("#results").is_visible()
                page.locator("#run").click()
                page.locator("#cards article").first.wait_for()
                assert page.locator("#cards article").count() == 2
                assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
                assert not errors, errors
                page.close()
                print(width, "futures + spot comparison, report download, viewport, no errors")
        finally:
            browser.close()
            server.shutdown()
            thread.join()


if __name__ == "__main__":
    main()
