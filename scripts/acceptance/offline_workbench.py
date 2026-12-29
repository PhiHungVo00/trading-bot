"""Real paired HTTP and installed wheel: two examples, no exchange connection."""
from hashlib import sha256
import os
from pathlib import Path

from playwright.sync_api import expect
import pytest

from acceptance import activate, axe, click_response, measure, pair
from conftest import SIZES

LIST = "/api/lab/scenarios"
RUN = LIST + "/run"
MAKER = "maker_queue_v1"
TRIANGLE = "spot_triangle_v1"


def ledger_bytes(root):
    return {p.name: sha256(p.read_bytes()).hexdigest() for p in root.glob("*.sqlite*") if p.is_file()}


def evidence(page, name):
    destination = os.environ.get("SUONG_MAI_EVIDENCE")
    if destination:
        path = Path(destination)
        path.mkdir(exist_ok=True, parents=True)
        page.screenshot(path=path / (name + ".png"), animations="disabled")


def envelope(response, scenario):
    assert response.status == 200 and response.headers["cache-control"] == "no-store"
    assert len(response.body()) <= 32 * 1024
    data = response.json()
    assert set(data) == {"schema", "id", "evidence", "actualFills", "winRate", "fixtureSha256", "result"}
    assert (data["schema"], data["id"], data["evidence"], data["actualFills"], data["winRate"]) == (
        "paper.lab.scenario-result.v1", scenario, "synthetic", 0, None)
    assert len(data["fixtureSha256"]) == 64
    return data["result"]


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("lang,theme", [("vi", "light"), ("en", "dark"), ("vi", "dark"), ("en", "light")])
def test_paired_offline_examples(size, lang, theme, launch, open_page, tmp_path, pytestconfig):
    state = tmp_path / "paper"
    with launch("tradebot.paper_control", "--root", str(state)) as (origin, log, _), open_page(origin, size) as page:
        page.emulate_media(reduced_motion="reduce")
        page.goto(origin)
        pair(page, origin, log)
        if lang == "en":
            activate(page, "#lang")
        if theme == "dark":
            activate(page, "#theme")
        activate(page, 'nav:visible [data-app-tab="lab"]')
        expect(page.locator("html")).to_have_attribute("lang", lang)
        assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") == theme
        assert page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches")
        expect(page.locator("#paper-app-nav a")).to_have_count(5)
        seen = []
        page.on("request", lambda req: seen.append(req.post_data_json["id"]) if req.url == origin + RUN else None)
        listed = click_response(page, "#scenarios > summary", LIST, 200)
        assert listed == {"schema": "paper.lab.scenarios.v1", "scenarios": [
            {"id": id_, "available": True, "reason": None} for id_ in (MAKER, TRIANGLE)]}
        expect(page.locator("#scenarioSynthetic")).to_have_text(
            "Dữ liệu giả lập · Không đặt lệnh" if lang == "vi" else "Synthetic data · No orders placed")
        assert seen == []
        initial = ledger_bytes(state)
        assert initial, "ledger snapshot must include the real control DB"
        run = page.locator("#scenarioRun")
        result = page.locator("#scenarioResult")
        with page.expect_response(lambda r: r.url == origin + RUN) as first:
            if size[0] == 1280:
                run.press("Enter")
            else:
                run.tap()
        maker = envelope(first.value, MAKER)
        assert (maker["base"]["filled_quantity"], maker["base"]["unfilled_quantity"],
                maker["base"]["marked_net_pnl"], maker["cost_stress"]["marked_net_pnl"],
                maker["queue_stress"]["filled_quantity"]) == ("1.5", "1.5", "-8.985", "-9.075", "0")
        dot = "," if lang == "vi" else "."
        expect(result).to_contain_text(f"−8{dot}985")
        expect(page.locator("#scenarioStatus")).to_have_attribute("role", "status")
        measure(page, size[0], ["#scenarioRun", "#scenarioChoice", '[data-scenario-view="cost_stress"]'])
        result.scroll_into_view_if_needed()
        evidence(page, f"workbench-{size[0]}-{lang}-{theme}-maker")
        fees = page.locator('[data-scenario-view="cost_stress"]')
        fees.press("Space")
        expect(fees).to_be_focused()
        expect(fees).to_have_attribute("aria-pressed", "true")
        expect(result).to_contain_text(f"−9{dot}075")
        activate(page, '[data-scenario-view="queue_stress"]')
        expect(result).to_contain_text("Không khớp" if lang == "vi" else "No fill")
        assert seen == [MAKER], "changing assumption views must not run another scenario"
        page.locator("#scenarioChoice").select_option(TRIANGLE)
        expect(result).to_be_hidden()
        with page.expect_response(lambda r: r.url == origin + RUN) as second:
            activate(page, "#scenarioRun")
        triangle = envelope(second.value, TRIANGLE)
        assert triangle["route"] == ["CASH", "ALPHA", "BETA", "CASH"]
        assert triangle["verdict"] == "not_feasible_or_not_positive"
        expect(result).to_contain_text(f"+2{dot}485511 CASH")
        expect(result).to_contain_text(f"−6{dot}479326288 CASH")
        expect(page.locator("#scenarioVerdict")).to_contain_text(
            "Không còn lãi" if lang == "vi" else "positive difference disappears")
        leg = result.locator("article").first.locator("summary").nth(1)
        leg.press("Enter")
        expect(leg.locator("..")).to_have_attribute("open", "")
        expect(leg.locator("..")).to_contain_text("ALPHA")
        assert seen == [MAKER, TRIANGLE]
        assert ledger_bytes(state) == initial
        measure(page, size[0], ["#scenarioRun", "#scenarioChoice"])
        axe(page, pytestconfig)
        page.locator("#scenarioVerdict").scroll_into_view_if_needed()
        evidence(page, f"workbench-{size[0]}-{lang}-{theme}-triangle")
        # Reload must drop both results, without re-running. Revoke the real
        # current token from a second view while the first has an active result.
        page.reload()
        expect(result).to_be_empty()
        click_response(page, "#scenarios > summary", LIST, 200)
        click_response(page, "#scenarioRun", RUN, 200, "POST")
        expect(result).to_contain_text(f"−8{dot}985")
        # Use same-origin fetch so Origin is present; disclose no bearer in a
        # failure message/evidence. This simulates revocation outside the Lab UI.
        logout_status = page.evaluate("""async () => (await fetch('/api/logout', {
            method:'POST', headers:{'Content-Type':'application/json',
            Authorization:'Bearer '+sessionStorage.getItem('paper-session')}, body:'{}'})).status""")
        assert logout_status == 200
        with page.expect_response(lambda r: r.url == origin + RUN) as revoked:
            activate(page, "#scenarioRun")
        assert revoked.value.status == 401
        expect(page.locator("#scenarioResult:visible")).to_have_count(0)
        expect(page.locator("body")).not_to_contain_text(f"−8{dot}985")
