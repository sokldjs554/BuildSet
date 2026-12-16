"""Run against the ASGI application in memory. No live user session or service needed."""

from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright
from urllib.parse import urlsplit
from buildset.api import app
import shutil, os


def run():
    with TestClient(app) as client, sync_playwright() as playwright:
        browser = playwright.chromium.launch(
            executable_path=shutil.which("chromium"), args=["--no-sandbox"]
        )
        page = browser.new_page(viewport={"width": 1366, "height": 768})
        page.set_default_timeout(10000)
        errors = []
        page.on(
            "pageerror", lambda exc: (errors.append(str(exc)), print(exc, flush=True))
        )

        def call(route):
            req = route.request
            u = urlsplit(req.url)
            if u.hostname != "testserver":
                route.abort()
                return
            res = client.request(
                req.method,
                u.path + "?" + u.query,
                content=req.post_data_buffer,
                headers={"content-type": req.headers.get("content-type", "")},
            )
            route.fulfill(
                status=res.status_code,
                body=res.content,
                content_type=res.headers["content-type"],
            )

        page.route("**/*", call)
        page.goto("http://testserver/")
        page.wait_for_function("loaded===true")

        def click(s):
            page.locator(s).first.click()

        def button(s, text):
            page.locator(s + " button").filter(has_text=text).first.click()

        def screen(n):
            if os.getenv("CAPTURE"):
                page.screenshot(path=os.environ["CAPTURE"] + "/" + n + ".png")

        screen("home")
        click("[data-pick=R27]")
        assert "3849" in page.locator("#inspector").inner_text()
        button("#tools", "원문 대조")
        assert "U5.16" in page.locator("#extra").inner_text()
        button("#tools", "관계 그래프")
        assert "SDA" in page.locator("#extra").inner_text()
        button("#tools", "분할 보기")
        click("[data-max=pcb]")
        for layer in ["B.Cu", "In1.Cu", "In2.Cu", "F.Cu"]:
            page.select_option("#layer", layer)
        page.keyboard.press("Escape")
        button("#tools", "조건 검토")
        page.select_option("[name=mR27]", "off")
        button("#edit", "적용")
        page.wait_for_function("revision===1")
        assert page.evaluate("channel()") == ["R26"]
        assert "미실장" in page.locator("#inspector h2").inner_text()
        button("#sources", "BOM 불러오기")
        page.fill("#inline", "Ref,Value,DNP\nR26,56k,NO")
        button("#importer", "재검증")
        page.wait_for_function("revision===2")
        assert page.evaluate("channel().length") == 0
        click("[data-nav=change]")
        for tab in ["UEXT", "Artix", "R5 출하", "C26", "생산 대조"]:
            button("#other", tab)
            if tab == "Artix":
                assert "-1.35 V" in page.locator("#other").inner_text()
                screen("flash")
                page.fill("[name=volts]", "1.8")
                button("#other", "전압 재검증")
                page.wait_for_function("revision===3")
                assert "-1.35 V" not in page.locator("#other").inner_text()
            button("#other", "전체 재검증")
            page.wait_for_selector('#match:text("근거 일치")')
        click("[data-nav=review]")
        click("#task0")
        page.fill("textarea", "작업 기록 요청")
        button("#other", "인계 초안 기록")
        assert "작업 기록 요청" in page.locator("#other").inner_text()
        click("[data-nav=main]")
        button("#sources", "근거 검색")
        page.wait_for_selector("#hits .task")
        page.keyboard.press("Escape")
        for w, h in [(1366, 768), (1024, 768), (768, 1024), (390, 844), (320, 640)]:
            page.set_viewport_size({"width": w, "height": h})
            page.wait_for_timeout(180)
            assert page.evaluate(
                'document.body.scrollWidth<=innerWidth && $("#work").clientWidth<=innerWidth'
            )
        assert not errors, errors
        browser.close()
        print("Workstation flow passed")


if __name__ == "__main__":
    run()
