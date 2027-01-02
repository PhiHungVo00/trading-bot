"""Isolated browser tests with deterministic mocked scenario API responses.

Run with PYTHONPATH=. python tests/browser_lab_scenarios.py --browser /path/to/chromium.
The ordinary catalog and backtest routes use the standalone loopback server.
"""
import json
from argparse import ArgumentParser
from importlib.resources import files
from threading import Thread

from playwright.sync_api import expect, sync_playwright

from tradebot.paired_app import mount_doc
from tradebot.strategy_lab import create_server


MAKER = "maker_queue_v1"
TRIANGLE = "spot_triangle_v1"
LIST = "/api/lab/scenarios"
RUN = f"{LIST}/run"
CAPABILITIES = {
    "schema": "paper.lab.scenarios.v1",
    "scenarios": [{"id": scenario, "available": True, "reason": None} for scenario in (MAKER, TRIANGLE)],
}


def mocked_report(scenario, result):
    return {
        "schema": "paper.lab.scenario-result.v1",
        "id": scenario,
        "evidence": "synthetic",
        "fixtureSha256": "a" * 64,
        "winRate": None,
        "actualFills": 0,
        "result": result,
    }


MAKER_REPORT = mocked_report(MAKER, {
    "base": {"status": "cancelled", "quote_unit": "synthetic_quote", "filled_quantity": "1.25", "unfilled_quantity": "2.75",
             "marked_net_pnl": "-1.000001"},
    "cost_stress": {"status": "cancelled", "quote_unit": "synthetic_quote", "filled_quantity": "1.25", "unfilled_quantity": "2.75",
                    "marked_net_pnl": "-1.000002"},
    "queue_stress": {"status": "cancelled", "quote_unit": "synthetic_quote", "filled_quantity": "0", "unfilled_quantity": "4",
                     "marked_net_pnl": None},
})


def triangle_report(blocked=False):
    route = ["CASH", "ALPHA", "BETA", "CASH"]
    steps = [{"leg": i + 1, "from": route[i], "to": route[i + 1]} for i in range(3)]
    stops = [{"leg": i + 1, "no_fill_stop": {asset: "4.50"}, "partial_stop": {asset: "2.25", other: "1"}}
             for i, (asset, other) in enumerate(zip(route, route[1:]))]
    nominal = {"state": "conditional_completion", "reason": None, "blocked_leg": None, "steps": steps,
               "interruptions": stops, "conditional_balances": {"CASH": "121.003"},
               "conditional_net_start": "1.003"}
    adverse = {**nominal, "conditional_net_start": "-0.000004"}
    if blocked:
        adverse = {"state": "blocked", "reason": "insufficient_haircut_depth", "blocked_leg": 2,
                   "steps": steps[:1], "interruptions": stops[:1],
                   "conditional_balances": {"ALPHA": "5.25"}, "conditional_net_start": None}
    return mocked_report(TRIANGLE, {"route": route, "start_asset": "CASH", "start_amount": "120",
                                     "nominal": nominal, "adverse": adverse,
                                     "verdict": "not_feasible_or_not_positive"})


class MockedScenarioAPI:
    def __init__(self, page, origin, *, paired=True, routes=True):
        raw = files("tradebot").joinpath("resources", "strategy_lab.html").read_text(encoding="utf-8")
        paths = {path: path for path in ("/lab/catalog", "/lab/backtest", "/lab/research")}
        if routes:
            paths.update({"/lab/scenarios": LIST, "/lab/scenarios/run": RUN})
        self.page = page
        self.origin = origin
        self.list_status = self.run_status = 200
        self.capabilities = CAPABILITIES
        self.reports = {MAKER: MAKER_REPORT, TRIANGLE: triangle_report()}
        self.requests = []
        self.errors = []
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        if paired:
            page.add_init_script("if (location.pathname === '/lab/') "
                                 "sessionStorage.setItem('paper-session', 'isolated-frontend-test');")
        page.route(f"{origin}/lab/", lambda route: route.fulfill(
            content_type="text/html; charset=utf-8", body=mount_doc(raw, "lab", paths)))
        page.route(f"{origin}{LIST}**", self.handle)

    def handle(self, route):
        request = route.request
        assert request.headers["authorization"] == "Bearer isolated-frontend-test"
        if request.url == self.origin + LIST:
            assert request.method == "GET"
            self.requests.append(("GET", None))
            route.fulfill(status=self.list_status, json=self.capabilities)
        else:
            assert request.url == self.origin + RUN and request.method == "POST"
            body = request.post_data_json
            assert body == {"schema": "paper.lab.scenario-run.v1", "id": body["id"]}
            self.requests.append(("POST", body["id"]))
            route.fulfill(status=self.run_status, json=self.reports[body["id"]])

    def open(self):
        self.page.goto(f"{self.origin}/lab/")
        expect(self.page.locator("#quickRun")).to_be_enabled()
        expect(self.page.locator("#paper-app-nav a")).to_have_count(5)
        self.page.locator("#scenarios > summary").click()


def verify_views(browser, origin, width, language, dark, axe):
    page = browser.new_page(viewport={"width": width, "height": 800}, reduced_motion="reduce",
                            bypass_csp=bool(axe))
    try:
        page.add_init_script(
            f"localStorage.setItem('paper-look', {json.dumps('dark' if dark else 'light')});"
            f"localStorage.setItem('paperlab.ui.language', {json.dumps(language)});"
        )
        api = MockedScenarioAPI(page, origin)
        api.open()
        run = page.locator("#scenarioRun")
        result = page.locator("#scenarioResult")
        status = page.locator("#scenarioStatus")
        expect(run).to_have_attribute("aria-disabled", "false")
        assert api.requests == [("GET", None)]
        assert page.locator("html").get_attribute("lang") == language
        assert page.locator("html").evaluate("(el) => el.classList.contains('dark')") is dark
        run.focus()
        page.keyboard.press("Enter")
        expect(result).to_contain_text("−1.000001" if language == "en" else "−1,000001")
        expect(run).to_be_focused()
        assert status.get_attribute("role") == "status"
        fees = page.locator('[data-scenario-view="cost_stress"]')
        fees.focus()
        page.keyboard.press("Space")
        expect(fees).to_be_focused()
        expect(fees).to_have_attribute("aria-pressed", "true")
        expect(result).to_contain_text("−1.000002" if language == "en" else "−1,000002")
        page.locator('[data-scenario-view="queue_stress"]').click()
        expect(result).to_contain_text("No fill" if language == "en" else "Không khớp")
        expect(result).to_contain_text("Unavailable" if language == "en" else "Chưa có số liệu")
        assert api.requests == [("GET", None), ("POST", MAKER)]
        page.locator("#scenarioChoice").select_option(TRIANGLE)
        expect(result).to_be_hidden()
        run.click()
        expect(result).to_contain_text("+1.003 CASH" if language == "en" else "+1,003 CASH")
        expect(result).to_contain_text("−0.000004 CASH" if language == "en" else "−0,000004 CASH")
        leg = result.locator("article").first.locator("summary").nth(1)
        leg.click()
        expect(result).to_contain_text("4.50 ALPHA" if language == "en" else "4,50 ALPHA")
        page.locator("#lang").click()
        expect(result).to_contain_text("4,50 ALPHA" if language == "en" else "4.50 ALPHA")
        assert leg.locator("..").get_attribute("open") is not None
        assert page.evaluate("document.documentElement.scrollWidth === innerWidth")
        assert page.locator("#scenarios :is(button, summary, select, a):visible").evaluate_all(
            "(elements) => elements.every(el => el.getBoundingClientRect().height >= 44)")
        leg.focus()
        page.keyboard.press("Tab")
        assert page.evaluate("""() => {
            const active = document.activeElement.getBoundingClientRect();
            const nav = document.querySelector('#localNav').getBoundingClientRect();
            return active.top < active.bottom && (!nav.height || active.bottom <= nav.top);
        }""")
        if axe:
            page.add_script_tag(path=axe)
            assert not page.evaluate("async () => (await axe.run('#scenarios')).violations")
        page.locator("#scenarioResearch").click()
        expect(page.locator("#research > summary")).to_be_focused()
        expect(page.locator("#research")).to_have_attribute("open", "")
        page.locator("#scenarios > summary").click()
        expect(result).to_be_empty()
        assert not api.errors, api.errors
    finally:
        page.close()


def verify_unavailable(browser, origin):
    page = browser.new_page()
    try:
        page.goto(f"{origin}/lab/")
        expect(page.locator("#quickRun")).to_be_enabled()
        expect(page.locator("#scenarios")).to_be_hidden()
    finally:
        page.close()

    for status in (404, 503):
        page = browser.new_page()
        try:
            api = MockedScenarioAPI(page, origin)
            api.list_status = status
            api.open()
            expect(page.locator("#scenarioStatus")).to_contain_text("chưa khả dụng")
            expect(page.locator("#scenarioRun")).to_have_attribute("aria-disabled", "true")
            page.locator("#scenarioRun").press("Enter")
            expect(page.locator("#scenarioResult")).to_be_empty()
            assert api.requests == [("GET", None)]
        finally:
            page.close()

    page = browser.new_page()
    try:
        api = MockedScenarioAPI(page, origin)
        api.capabilities = {**CAPABILITIES, "scenarios": [
            {"id": MAKER, "available": True, "reason": None},
            {"id": TRIANGLE, "available": False, "reason": "scenario-unavailable"},
            {"id": "future_scenario", "available": True, "reason": None},
        ]}
        api.open()
        run = page.locator("#scenarioRun")
        expect(run).to_have_attribute("aria-disabled", "false")
        expect(page.locator("#scenarioChoice option")).to_have_count(2)
        page.locator("#scenarioChoice").select_option(TRIANGLE)
        expect(run).to_have_attribute("aria-disabled", "true")
        expect(page.locator("#scenarioStatus")).to_contain_text("Máy chủ chưa có dữ liệu mẫu")
        run.press("Enter")
        assert api.requests == [("GET", None)]
    finally:
        page.close()

    page = browser.new_page()
    try:
        api = MockedScenarioAPI(page, origin, routes=False)
        page.goto(f"{origin}/lab/")
        expect(page.locator("#quickRun")).to_be_enabled()
        expect(page.locator("#scenarios")).to_be_hidden()
        assert not api.requests
    finally:
        page.close()

    page = browser.new_page()
    try:
        api = MockedScenarioAPI(page, origin, paired=False)
        page.goto(f"{origin}/lab/", wait_until="commit")
        page.wait_for_url(f"{origin}/#bot")
        assert not api.requests
    finally:
        page.close()


def verify_failed_and_revoked(browser, origin):
    page = browser.new_page()
    try:
        api = MockedScenarioAPI(page, origin)
        api.reports[TRIANGLE] = triangle_report(blocked=True)
        api.open()
        run = page.locator("#scenarioRun")
        result = page.locator("#scenarioResult")
        status = page.locator("#scenarioStatus")
        expect(run).to_have_attribute("aria-disabled", "false")
        page.locator("#scenarioChoice").select_option(TRIANGLE)
        run.click()
        expect(result).to_contain_text("Không đủ thanh khoản")
        expect(result.locator("article").nth(1)).to_contain_text("5,25 ALPHA")
        expect(result.locator("article").nth(1)).not_to_contain_text("Chênh lệch có điều kiện")
        expect(result.locator("article").nth(1).locator("summary").nth(1)).to_contain_text("Bị chặn")
        api.run_status = 429
        run.click()
        expect(status).to_contain_text("Hãy thử lại")
        expect(result).to_be_empty()
        api.run_status = 200
        api.reports[TRIANGLE] = {**api.reports[TRIANGLE], "evidence": "historical"}
        run.click()
        expect(status).to_contain_text("Không đọc được")
        expect(result).to_be_empty()
        api.reports[TRIANGLE] = triangle_report()
        run.click()
        expect(result).to_contain_text("CASH")
        page.context.set_offline(True)
        expect(result).to_be_empty()
        expect(run).to_have_attribute("aria-disabled", "true")
        page.context.set_offline(False)
        expect(run).to_have_attribute("aria-disabled", "false")
        run.click()
        expect(result).to_contain_text("CASH")
        page.evaluate("""() => {
            sessionStorage.removeItem('paper-session');
            window.dispatchEvent(new StorageEvent('storage', {
                key: 'paper-session', storageArea: sessionStorage
            }));
        }""")
        expect(result).to_be_empty()
        expect(run).to_have_attribute("aria-disabled", "true")
        assert not api.errors, api.errors
    finally:
        page.close()

    page = browser.new_page()
    try:
        api = MockedScenarioAPI(page, origin)
        api.open()
        api.run_status = 401
        expect(page.locator("#scenarioRun")).to_have_attribute("aria-disabled", "false")
        page.locator("#scenarioRun").click()
        page.wait_for_url(f"{origin}/#bot")
        assert page.evaluate("sessionStorage.getItem('paper-session')") is None
    finally:
        page.close()


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--browser", required=True)
    parser.add_argument("--axe", help="optional local axe.min.js")
    args = parser.parse_args()
    with create_server(port=0) as server, sync_playwright() as playwright:
        origin = f"http://127.0.0.1:{server.server_address[1]}"
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        browser = playwright.chromium.launch(executable_path=args.browser, headless=True)
        try:
            for width in (320, 390, 1280):
                for language in ("vi", "en"):
                    for dark in (False, True):
                        verify_views(browser, origin, width, language, dark, args.axe)
            verify_unavailable(browser, origin)
            verify_failed_and_revoked(browser, origin)
        finally:
            browser.close()
            server.shutdown()
            thread.join()
    print("Mocked scenario frontend checks passed across 12 viewport/language/theme combinations.")


if __name__ == "__main__":
    main()
