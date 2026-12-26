"""Exercise both the served demo and the standalone offline HTML."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from threading import Thread

from playwright.sync_api import expect, sync_playwright


def verify_demo(browser_type, url, *, offline=False):
    with browser_type.launch() as browser:
        page = browser.new_page(offline=offline)
        external = []
        if offline:
            page.on("request", lambda request: external.append(request.url)
                    if request.url.startswith(("http:", "https:")) else None)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url)
        clock = page.locator("#clock")
        expect(page.locator("#score0")).not_to_be_empty()
        expect(clock).to_have_text("000")
        page.get_by_role("button", name="1ステップ").click()
        expect(clock).to_have_text("001")
        page.get_by_role("button", name="再生").click()
        page.wait_for_function("Number(document.querySelector('#clock').textContent) > 1")
        page.get_by_role("button", name="一時停止").click()
        stopped = clock.text_content()
        # Wait longer than the model's 120 ms timer and verify that time stayed put.
        page.wait_for_timeout(300)
        expect(clock).to_have_text(stopped)
        page.get_by_role("slider").press("ArrowRight")
        expect(page.locator("#value")).to_have_text("45%")
        expect(clock).to_have_text("000")
        page.get_by_role("button", name="1ステップ").click()
        expect(clock).to_have_text("001")
        page.get_by_role("button", name="初期化").click()
        expect(clock).to_have_text("000")
        assert not errors, errors
        assert not external, external


def verify_housing(browser_type, url, *, offline=False):
    with browser_type.launch() as browser:
        page = browser.new_page(offline=offline)
        external = []
        if offline:
            page.on("request", lambda request: external.append(request.url)
                    if request.url.startswith(("http:", "https:")) else None)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url)
        status = page.locator("#status")
        rows = page.locator("#summary tr")
        expect(status).to_contain_text("完了", timeout=60_000)
        expect(rows).to_have_count(3)
        expect(page.locator("#rate_value")).to_have_text("+1.00pt")
        center = rows.first.locator("td").nth(1)
        # Default +1pt lowers the centre's index; no change gives exactly zero.
        expect(center).to_contain_text("−")
        page.get_by_role("button", name="金利 −1pt").click()
        expect(page.locator("#rate_value")).to_have_text("−1.00pt")
        expect(status).to_contain_text("完了", timeout=60_000)
        page.locator("#rate").fill("0")
        page.locator("#rate").dispatch_event("change")
        expect(center).to_contain_text("+0.0% [+0.0, +0.0]", timeout=60_000)
        assert not errors, errors
        assert not external, external


def verify_gallery(browser_type, url):
    with browser_type.launch() as browser:
        page = browser.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(url)
        clock = page.locator("#clock")
        buttons = page.locator("#models button")
        expect(buttons).to_have_count(15)
        for index in range(15):
            buttons.nth(index).click()
            expect(clock).to_have_text("0")
            expect(page.locator("#stats")).not_to_be_empty()
            page.get_by_role("button", name="1ステップ").click()
            expect(clock).to_have_text("1")
            page.get_by_role("button", name="再生").click()
            page.wait_for_function("Number(document.querySelector('#clock').textContent) > 1")
            page.get_by_role("button", name="一時停止").click()
            page.get_by_role("button", name="初期化").click()
            expect(clock).to_have_text("0")
            expect(page.locator("#error")).to_be_empty()
        buttons.first.click()
        page.locator("#p-rule").fill("RX")
        page.locator("#p-rule").dispatch_event("change")
        expect(page.locator("#error")).not_to_be_empty()
        assert not errors, errors


if __name__ == "__main__":
    directory = Path("target/demo").resolve(strict=True)
    with ThreadingHTTPServer(
        ("127.0.0.1", 0), partial(SimpleHTTPRequestHandler, directory=directory)
    ) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as playwright:
                url = f"http://127.0.0.1:{server.server_port}/"
                with TemporaryDirectory() as tmp:
                    # No sibling .wasm or JavaScript files can mask a broken bundle.
                    bundle = Path(tmp).resolve() / "shared experiment.html"
                    copyfile("target/abmseed-demo.html", bundle)
                    housing = Path(tmp).resolve() / "housing experiment.html"
                    copyfile("target/abmseed-housing-demo.html", housing)
                    for engine in (playwright.chromium, playwright.firefox):
                        verify_demo(engine, url)
                        verify_demo(engine, bundle.as_uri(), offline=True)
                        verify_housing(engine, url + "housing/")
                        verify_gallery(engine, url + "gallery/")
                        verify_housing(engine, housing.as_uri(), offline=True)
        finally:
            server.shutdown()
            thread.join()
