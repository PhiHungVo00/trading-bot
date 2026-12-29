"""Browser acceptance for the Sương Mai design on the installed paired app."""

import os
from pathlib import Path
import re
from urllib.parse import urlsplit

from playwright.sync_api import expect
import pytest

from acceptance import activate, assert_nav, axe, click_response, measure, pair, pairing_code, token_headers
from conftest import SIZES


TABS = (
    ("bot", "Bot", "Bot"),
    ("watch", "Thị trường", "Markets"),
    ("lab", "Chiến lược", "Strategy"),
    ("news", "Tin tức", "News"),
    ("settings", "Cài đặt", "Settings"),
)
BRAND = re.compile(r"Vua Cờ Bạc", re.I)
MASCOT_URL = re.compile(r"suong[-_]?mai[^/]*\.(?:webp|png|svg)(?:\?.*)?$", re.I)
HEADER = "header:visible .brand:visible"


def brand(page):
    wordmark = page.locator(HEADER)
    expect(wordmark).to_have_count(1)
    expect(wordmark).to_be_visible()
    expect(wordmark).to_contain_text(BRAND)
    return wordmark


def decoded_mascot(page):
    image = brand(page).locator("img").filter(visible=True)
    expect(image).to_have_count(1)
    expect(image).to_be_visible()
    expect(image).to_have_attribute("src", MASCOT_URL)
    src = image.evaluate(
        """async image => {
            await image.decode();
            return image.naturalWidth > 0 && image.naturalHeight > 0 && image.currentSrc;
        }"""
    )
    assert src, "Mascot has no decoded pixels"
    assert urlsplit(src).netloc == urlsplit(page.url).netloc, "Mascot is served from a different origin"
    return src


def safe_surface(page, secrets):
    private_values_omitted = page.evaluate(
        """values => values.every(value => value && !document.body.innerText.includes(value)
            && !document.documentElement.outerHTML.includes(value)
            && !location.href.includes(value)
            && !document.cookie.includes(value)
            && !Object.values(localStorage).some(item => item.includes(value)))""",
        secrets,
    )
    assert private_values_omitted, "A private fixture value appeared in the page, URL or persistent storage"


def focus_by_tab(page, target):
    def style(control):
        return control.evaluate(
            """el => {
                const css = getComputedStyle(el);
                return [css.outlineStyle, css.outlineWidth, css.outlineColor, css.boxShadow];
            }"""
        )

    page.locator("body").evaluate("body => document.activeElement.blur()")
    normal = style(target)
    for _ in range(50):
        page.keyboard.press("Tab")
        if target.evaluate("el => el === document.activeElement"):
            break
    else:
        pytest.fail("Primary navigation is unreachable by Tab")
    expect(target).to_be_focused()
    assert target.evaluate("el => el.matches(':focus-visible')")
    focused = style(target)
    assert focused != normal and (
        (focused[0] != "none" and float(focused[1].removesuffix("px")) > 0)
        or focused[3] != "none"
    ), "Keyboard focus does not visibly change the outline or focus ring"
    page.keyboard.press("Enter")


def nav_control(page, tab):
    return f'nav:visible :is([data-tab="{tab}"], [data-app-tab="{tab}"]):visible'


def current_tab(page, tab):
    selected = page.locator(nav_control(page, tab))
    expect(selected).to_have_attribute("aria-current", "page")
    expect(selected.locator("xpath=ancestor::nav[1]").locator('[aria-current="page"]')).to_have_count(1)


def in_viewport(control):
    expect(control).to_be_in_viewport(ratio=0.98)


def save_visual(page, size, tab, lang, theme):
    path = os.environ.get("SUONG_MAI_EVIDENCE")
    if path:
        page.screenshot(path=Path(path) / f"suong-mai-{size[0]}-{tab}-{lang}-{theme}.png", animations="disabled")


@pytest.mark.parametrize("size", SIZES)
def test_suong_mai_five_tabs(size, launch, open_page, tmp_path, pytestconfig):
    state = tmp_path / "private-suong-mai-state"
    with launch("tradebot.paper_control", "--root", str(state)) as (origin, log, _), open_page(origin, size) as page:
        page.goto(origin)
        mascot = decoded_mascot(page)
        in_viewport(page.locator("#code"))
        code = pairing_code(log)
        pair(page, origin, log, keyboard=True)
        token = token_headers(page)["Authorization"].removeprefix("Bearer ")
        secrets = [code, token, str(state)]
        current_tab(page, "bot")
        focus_by_tab(page, page.locator(nav_control(page, "watch")))
        current_tab(page, "watch")
        activate(page, nav_control(page, "bot"))
        current_tab(page, "bot")

        backgrounds = {}
        for lang, theme in (("vi", "light"), ("en", "dark"), ("en", "light"), ("vi", "dark")):
            expect(page.locator("#session")).to_be_visible()
            if page.locator("html").get_attribute("lang") != lang:
                activate(page, "#lang")
            if page.locator("html").evaluate("el => el.classList.contains('dark')") != (theme == "dark"):
                activate(page, "#theme")
            for tab, vi, en in TABS:
                if tab != "bot":
                    activate(page, nav_control(page, tab))
                current_tab(page, tab)
                expect(page.locator("html")).to_have_attribute("lang", lang)
                expect(page.locator(nav_control(page, tab))).to_have_accessible_name(vi if lang == "vi" else en)
                assert decoded_mascot(page) == mascot, "Tab did not use the same mascot image"
                assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") == theme
                background = page.locator("header:visible").evaluate("el => getComputedStyle(el).backgroundColor")
                backgrounds[tab, theme] = background
                in_viewport(page.locator("main:visible h1:visible, #screenTitle:visible").first)
                measure(page, size[0], ["#lang", nav_control(page, tab)])
                assert_nav(page, mounted=page.locator("#paper-app-nav").is_visible())
                safe_surface(page, secrets)
                axe(page, pytestconfig)
                if (size[0], lang, theme) in ((390, "vi", "light"), (1280, "en", "dark"), (320, "vi", "dark")):
                    save_visual(page, size, tab, lang, theme)
            activate(page, nav_control(page, "bot"))
        for tab, _, _ in TABS:
            assert backgrounds[tab, "dark"] != backgrounds[tab, "light"], f"{tab} did not restyle its header"

        activate(page, nav_control(page, "settings"))
        current_tab(page, "settings")
        measure(page, size[0], ["#logout"])
        if page.evaluate("document.documentElement.scrollHeight <= innerHeight"):
            page.set_viewport_size({"width": size[0], "height": 480})
        page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
        assert page.evaluate("scrollY") > 0, "Settings must be scrolled before logout"
        click_response(page, "#logout", "/api/logout", 200, "POST")
        expect(page.locator("#login")).to_be_visible()
        expect(page.locator("#code")).to_have_value("")
        in_viewport(page.locator("#code"))
        assert page.evaluate("scrollY") == 0
        assert page.evaluate("sessionStorage.getItem('paper-session')") is None
        revoked = page.request.get(origin + "/api/status", headers={"Authorization": "Bearer " + token})
        assert revoked.status == 401
        safe_surface(page, secrets)


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize("failure", ["missing", "corrupt"])
def test_suong_mai_mascot_fallback(size, failure, launch, open_page, tmp_path, pytestconfig):
    state = tmp_path / "private-suong-mai-state"
    with launch("tradebot.paper_control", "--root", str(state)) as (origin, log, _), open_page(origin, size) as page:
        page.goto(origin)
        asset = decoded_mascot(page)
        intercepted = []

        def broken_image(route):
            intercepted.append(True)
            if failure == "missing":
                route.fulfill(status=404, body="")
            else:
                route.fulfill(status=200, content_type="image/webp", body=b"invalid fixture image")

        page.route(asset, broken_image)
        page.reload()
        assert intercepted, "The image fault was never delivered to Chromium"
        wordmark = brand(page)
        expect(wordmark.locator("img:visible")).to_have_count(0)
        in_viewport(wordmark)
        measure(page, size[0], ["#lang", "#code", "#pairForm button"])
        axe(page, pytestconfig)

        pair(page, origin, log)
        activate(page, nav_control(page, "lab"))
        current_tab(page, "lab")
        expect(brand(page).locator("img:visible")).to_have_count(0)
        activate(page, nav_control(page, "bot"))
        current_tab(page, "bot")
        expect(brand(page).locator("img:visible")).to_have_count(0)

        page.unroute(asset, broken_image)
        page.reload()
        assert decoded_mascot(page) == asset
        expect(page.locator("#session")).to_be_visible()

@pytest.mark.parametrize("size", SIZES)
def test_suong_mai_absent_from_installed_resources(size, launch, open_page, tmp_path, pytestconfig):
    state = tmp_path / "private-suong-mai-state"
    with launch(
        "tradebot.paper_control", "--root", str(state), missing_mascot=True,
    ) as (origin, log, _), open_page(origin, size) as page:
        page.goto(origin)
        expect(brand(page).locator("img:visible")).to_have_count(0)
        in_viewport(page.locator("#code"))
        axe(page, pytestconfig)
        pair(page, origin, log)
        for tab, _, _ in TABS:
            if tab != "bot":
                activate(page, nav_control(page, tab))
            current_tab(page, tab)
            expect(brand(page).locator("img:visible")).to_have_count(0)
            measure(page, size[0], ["#lang", nav_control(page, tab)])
