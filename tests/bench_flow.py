"""In-memory Workstation checks with ephemeral files, never participant results."""

import json
import os
from pathlib import Path

from playwright.sync_api import expect


def exercise(page, public):
    page.set_viewport_size(dict(width=1366, height=768))
    page.locator("[data-nav=deep]").click()
    out = page.locator("#benchResult")

    def mode(key):
        page.locator(f'#bench [data-mode="{key}"]').click()

    def select(key, value):
        page.select_option(f"#benchForm [name={key}]", value)

    def check(message):
        expect(out).to_contain_text(message)

    check("도통 여부 미확인")
    expect(page.locator("#benchForm [name=enabled]")).to_contain_text("전기가 통함")
    expect(page.locator("#benchForm [name=mounted]")).to_contain_text("부품 장착")
    select("enabled", "yes")
    check("신호 경로 연결")
    select("mounted", "no")
    check("경로 차단")
    check("부품이 장착되지 않아 이 경로가 끊깁니다.")
    select("mounted", "yes")
    select("index", "4")
    check("풀업 분기 연결")
    select("enabled", "no")
    check("SJ1 3번과 2번 핀 사이 차단")
    check("R1 · 4.7K")
    out.locator("[data-net]").click()
    check("4.7K")
    select("board", "f11")
    select("signal", "D13")
    check("TXLED")
    check("G$1")
    check("N$1")
    check("같은 채널의 반대편 신호")
    check("부품 전체의 다른 신호 7개 · 위 반대편 신호 포함")
    check("나머지 연결 6개")
    expect(out.locator('[data-net="N$1"]')).to_have_count(1)
    assert out.locator("a").count() >= 3
    if os.getenv("BENCH_CAPTURE"):
        page.screenshot(path=str(Path(os.environ["BENCH_CAPTURE"]) / "net.png"))
    search = page.locator("#netFilter")
    search.fill("led")
    check("일치하는 신호가 여러 개")
    expect(out.locator("h2")).to_have_count(0)
    select("signal", "TXLED")
    check("G$3")
    search.fill("no-such-net")
    search.press("Enter")
    check("일치하는 신호가 없습니다")
    expect(out.locator("a")).to_have_count(0)
    search.fill("txled")
    check("N$7")
    expect(page.locator("#benchForm [name=signal]")).to_have_value("TXLED")
    with page.expect_download() as exported:
        page.get_by_role("button", name="결과 저장", exact=True).click()
    payload = json.loads(exported.value.path().read_text())
    assert payload["input"] == dict(kind="signal", board="f11", signal="TXLED")
    assert payload["result"]["audit"]["R2"]["status"] == "verified"
    assert any(link.endswith("#L9245") for link in payload["links"])
    out.locator("[data-swap=R2]").click()
    check("교환 가정 · 채널 추적 보류")
    check("회로도 TXLED / PCB N$1")
    expect(out.locator(".signalPath")).to_have_count(0)
    with page.expect_download() as exported:
        page.get_by_role("button", name="결과 저장", exact=True).click()
    trial = json.loads(exported.value.path().read_text())
    assert trial["input"]["swap_ref"] == "R2"
    assert trial["result"]["channels"]["R2"] is None
    assert trial["result"]["audit"]["R2"]["reason"] == "conflict"
    out.get_by_text("원본으로 재검증",exact=True).click()
    check("같은 채널의 반대편 신호")
    out.locator("[data-swap=R2]").click()
    check("교환 가정")
    search.press("Escape")
    expect(search).to_have_value("")
    select("signal", "D13")
    check("G$1")
    expect(out.locator("[data-swap=R2]")).to_have_count(1)
    page.evaluate("location.hash='deep/signal/f06/VSENSOR'")
    check("같은 신호로 돌아오는 경로")
    expect(out.locator('[data-net="VSENSOR"]')).to_have_count(0)
    expect(out.locator('[data-net="SDA"]')).to_have_count(1)
    page.evaluate("location.hash='deep/signal/f11/TXLED'")
    check("같은 채널의 반대편 신호")
    expect(page.locator("#signalChoices")).to_have_value("TXLED")
    select("signal", "D13")
    mode("dc")
    check("전기 조건 위반")
    expect(page.locator("#benchForm")).to_contain_text("입출력 전원 (I/O)")
    check("Vdd_IO I/O pins supply voltage(2) 1.71 Vdd+0.1 V")
    check("I/O MAX 좌표")
    assert out.locator(".proof a").first.get_attribute("href").endswith("#page=12")
    with page.expect_download() as exported:
        page.get_by_role("button", name="결과 저장", exact=True).click()
    assert "Vdd+0.1" in json.loads(exported.value.path().read_text())["evidence"]
    check("1.71 ~ 1.89 V")
    check("상한보다 0.01 V 높음")
    check("= 1.81 V")
    page.fill("[name=io]", "1.80")
    check("상한까지 0.01 V 남음")
    page.fill("[name=io]", "1.70")
    check("하한보다 0.01 V 낮음")
    page.fill("[name=io]", "1.81")
    check("상한과 일치")
    check("입력한 범위 내")
    page.fill("[name=io]", "")
    check("측정값 확인 필요")
    expect(out).not_to_contain_text("상한과 일치")
    select("index", "1")
    check("Interface Voltage Range (VDD I/O) 1.7 1.8 VS V")
    expect(out).not_to_contain_text("Vdd+0.1")
    select("index", "2")
    check("ripple max.")
    expect(out).not_to_contain_text("I/O MAX 좌표")
    page.fill("[name=ripple_mv]", "51")
    check("전기 조건 위반")
    mode("fields")
    check("표기 검토 필요")
    page.fill("[name=other]", "no")
    check("표기 해석 완료")
    check("2200")
    mode("release")
    expect(page.locator("#benchForm")).to_contain_text("부품 목록 (BOM)")
    check("판본 혼합")
    select("variant", "full")
    check("판본 혼합")
    check("서로 다른 버전의 자료가 섞였습니다")
    assert out.locator("a").nth(1).get_attribute("href").endswith("#L22")
    select("pos_rev", "95c6056")
    check("선택 판본 일치")
    expect(out).not_to_contain_text("서로 다른 버전")
    with page.expect_download() as file:
        page.get_by_role("button", name="결과 저장", exact=True).click()
    assert not json.loads(file.value.path().read_text())["result"]["mixed"]
    page.get_by_role("button", name="연속 개정 추적").click()
    page.locator("#addRevision").click()
    for i, dnp in enumerate(["DNP", "", ""]):
        text = (
            f'(kicad_pcb (footprint "X" (path "/a") (uuid abc) (property "Reference" "R1") (property "DNP" "{dnp}")))'
            + (" " * i)
        )
        page.locator("#seriesFiles input").nth(i).set_input_files(
            dict(name=f"v{i}.kicad_pcb", mimeType="text/plain", buffer=text.encode())
        )
    page.locator("#seriesForm .primary").click()
    expect(page.locator("#seriesResult")).to_contain_text("누적 미결 4건")
    with page.expect_download() as file:
        page.locator("#downloadSeries").click()
    result = json.loads(file.value.path().read_text())
    assert len(result["pending"]) == 4 and result["steps"][1]["changed"] == 0
    page.keyboard.press("Escape")
    if os.getenv("DEEP_RAW"):
        page.locator('#bench button:has-text("PDF 대조")').click()
        for r in json.loads(Path("reports/deep/layout.json").read_text()):
            page.set_input_files(
                "#ratingsForm [name=pdf]",
                Path(os.environ["DEEP_RAW"]) / (r["doc"] + ".pdf"),
            )
            page.fill("#ratingsForm [name=page]", str(r["page"]))
            page.locator("#ratingsForm .primary").click()
            expect(page.locator("#modalBody")).to_contain_text(
                "적용 조건이 다른 행"
                if r["gold"] == "review"
                else " ~ ".join(r["gold"]) + " V",
                timeout=15000,
            )
            if r["gold"] != "review":
                expect(page.locator("#modalBody")).to_contain_text("하한 판독")
                expect(page.locator("#modalBody")).to_contain_text("상한 판독")
                if public and r["doc"] == "sht":
                    expect(page.locator("#modalBody")).to_contain_text(
                        "상한 판독 · 원문 재확인"
                    )
                    expect(page.locator("#modalBody")).to_contain_text("판독 충돌")
                else:
                    expect(page.locator("#modalBody")).not_to_contain_text("판독 충돌")
        page.keyboard.press("Escape")
    for width in [1366, 1024, 768, 390, 320]:
        page.set_viewport_size(dict(width=width, height=768))
        page.wait_for_timeout(200)
        for k in ["channel", "signal", "dc", "release", "fields"]:
            mode(k)
            expect(out.locator("h2")).to_be_visible()
            if os.getenv("BENCH_CAPTURE") and k == "channel":
                page.screenshot(
                    path=str(Path(os.environ["BENCH_CAPTURE"]) / f"bench{width}.png")
                )
            dims = page.evaluate(
                "['body','header','#other','#tools','#bench'].map(sel=>{const e=document.querySelector(sel);return [sel,e.scrollWidth,e.clientWidth]})"
            )
            assert all(a <= b + 1 for _, a, b in dims), (k, width, dims)
    page.set_viewport_size(dict(width=1366, height=768))
    page.evaluate("location.hash='study'")
    page.select_option("#finalTrial [name=person]", "P02" if public else "P01")
    page.select_option("#finalTrial [name=experience]", "no")
    page.click("#finalTrial .primary")
    tasks = ["channel", "signal", "dc", "release"]
    if public:
        tasks.reverse()
    for task in tasks:
        page.click("#startFinal")
        mode(task)
        if task == "channel":
            select("index", "5")
            select("enabled", "yes")
            select("mounted", "no")
            check("R2 미실장")
        elif task == "signal":
            select("signal", "TXLED")
            check("N$7")
            check("나머지 연결 6개")
        elif task == "dc":
            select("index", "0")
            page.fill("#bench [name=io]", "1.81")
            check("상한과 일치")
        else:
            select("bom_rev", "7378ea3")
            check("판본 혼합")
        button = page.get_by_role("button", name="답변 기록", exact=True)
        button.click()
        expect(page.locator("[name=answer]")).to_have_value("")
        page.select_option("[name=outcome]", "done")
        page.select_option("[name=assisted]", "no")
        page.fill("[name=answer]", "AUTOMATED TEST ONLY")
        page.select_option("[name=difficulty]", "3")
        page.get_by_role("button", name="검토 계속", exact=True).click()
        button.click()
        expect(page.locator("[name=answer]")).to_have_value("AUTOMATED TEST ONLY")
        page.click("#finalTrial .primary")
    with page.expect_download() as file:
        page.click("#saveFinal")
    test = json.loads(file.value.path().read_text())
    assert test["schema"] == "buildset-final-v2" and test["commit"]
    assert [a["input"]["kind"] for a in test["answers"]] == tasks
    assert len(test["answers"]) == 4 and test["answers"][0]["task"] == (
        "release" if public else "channel"
    )
    page.keyboard.press("Escape")
