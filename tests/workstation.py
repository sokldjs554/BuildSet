"""Run against the ASGI application in memory. No live user session or service needed."""

from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright
from urllib.parse import urlsplit
from buildset.api import app
from unittest.mock import patch
import json, shutil, os
from pathlib import Path


def run(public=False):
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

        requests = []

        def call(route):
            req = route.request
            u = urlsplit(req.url)
            if u.hostname != "testserver":
                route.abort()
                return
            if public:
                requests.append((req.method,u.path))
                if u.path == "/":
                    route.fulfill(path="web/index.html", content_type="text/html")
                    return
                if req.method != "GET" or u.path.startswith("/api/"):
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
        page.goto("https://testserver/")
        page.wait_for_function("loaded===true")

        def click(s):
            page.locator(s).first.click()

        def button(s, text):
            page.locator(s + " button").filter(has_text=text).first.click()

        def screen(n):
            if not public and os.getenv("CAPTURE"):
                page.screenshot(path=os.environ["CAPTURE"] + "/" + n + ".png")

        for width in [320, 390, 768, 1024, 1366]:
            page.set_viewport_size({"width": width, "height": 768})
            page.wait_for_timeout(230)
            assert page.evaluate("""() => {
                const el = document.querySelector('#quickStart')
                return el && el.offsetWidth > 0 && el.scrollWidth <= el.clientWidth &&
                    document.body.scrollWidth <= innerWidth
            }"""), width
        screen("home")
        click("#quickStart button")
        assert "검토 시작" in page.inner_text("#modalTitle")
        click("#measurement summary")
        button("#measurement", "측정 준비")
        click("[data-nav=change]")
        assert "측정 종료" in page.inner_text("#guide")
        click("#guide")
        click("#guide")
        click("#measurement summary")
        with page.expect_download() as saved:
            button("#measurement", "기록 JSON 저장")
        session = json.loads(saved.value.path().read_text())
        trial, = session["trials"]
        assert trial["duration_ms"] >= 0 and trial["actions"] == 1
        assert trial["steps"] == [{"stage": "dual", "offset_ms": 0}]
        button("#measurement", "기록 지우기")
        assert not page.inner_text("#trialHistory")
        button(".guideSteps", "R26 위치")
        assert not page.locator("#quickStart").count()
        assert page.evaluate("!trial && sel==='R26' && !revision")
        assert page.evaluate("!assembly")
        button("#tools", "3D")
        page.wait_for_function("!!assembly", timeout=60000)
        assert page.evaluate("assembly.models.size===265 && assemblyTarget.ref==='R26'")
        button("#studio", "앞면")
        # Physical ray hit on the central BGA, followed by a link to its schematic.
        page.wait_for_function("document.querySelector('#orbit').clientWidth>0")
        page.locator("#orbit").click()
        page.wait_for_function("assemblyTarget.ref==='U1'")
        assert "U1" in page.locator("#status").inner_text()
        button("#assemblyDock", "회로도")
        assert page.evaluate("chosenSymbol().ref==='U1'")
        page.evaluate("location.hash='#3d'")
        page.wait_for_function("focus==='assembly' && !assemblyTarget")
        screen("assembly")
        click("#showParts")
        assert page.evaluate("[...assembly.models.values()].every(m=>!m.visible)")
        click("#showParts")
        page.locator("#lift").press("End")
        assert page.evaluate("assembly.models.get('R26').position.z>12")
        page.locator("#lift").press("Home")
        button("#studio", "뒷면")
        button("#studio", "검색")
        page.fill("#pcbFind", "R26")
        page.press("#pcbFind", "Enter")
        assert page.evaluate("assemblyTarget.ref==='R26' && chosenSymbol().ref==='R26'")
        click("[data-asm-pad='1']")
        assert page.evaluate("boardNet()==='/UEXT_SCL' && probe.pin==='2'")
        button("#tools", "분할 보기")
        page.evaluate("pick('R26')")
        assert page.evaluate("sheet.parts.filter(p=>p.board).length") == 297
        assert page.locator("#schstage image").count() == 0
        assert page.evaluate("sheetGroup().name") == "/UEXT_SCL"
        click("[data-max=sch]")
        page.wait_for_function("focus==='sch'")
        # Physical clicks test the transform and hit testing separately from search.
        for y, net, contact in [(254.0, "+3V3", "1"), (261.62, "/UEXT_SCL", "2")]:
            page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(true))))")
            point = page.evaluate("""y=>{
                const b=document.querySelector('#sheetCanvas').getBoundingClientRect(),p=pos.sch
                return [b.x+b.width/2+(30.48-p.x)*p.scale,b.y+b.height/2+(y-p.y)*p.scale]
            }""", y)
            page.mouse.click(*point)
            assert page.evaluate("[sel, sheetGroup()?.name, boardNet(),probe?.pin]") == ["R26",net,net,contact]
        assert "UEXT1.5" in page.locator("#sheetDock").inner_text()
        screen("schematic")
        button("#sheetDock","경로 맞춤")
        page.wait_for_timeout(120)
        screen("signal")
        button("#sheetDock","U5.17")
        assert page.evaluate("sel==='U5' && probe.pin==='17' && sheetSelection.pin==='17'")
        click("#sch [title='회로도 부품·신호 검색']")
        page.fill("#schFind","R27.2")
        page.press("#schFind","Enter")
        assert page.evaluate("sel==='R27' && boardNet()==='/UEXT_SDA' && sheetGroup().name===boardNet()")
        click("#sheetBadge")
        assert "R34" in page.locator("#modalBody").inner_text()
        button("#modalBody","UEXT1.6")
        assert page.evaluate("sel==='UEXT1' && probe.pin==='6'")
        for flag in ["notes","grid","pinText","highlight"]:
            click(f"#sch [data-sch-option={flag}]")
            click(f"#sch [data-sch-option={flag}]")
        click("#sch [title='전체 보기']")
        assert page.evaluate("pos.sch.whole")
        page.keyboard.press("Escape")
        click("[data-pick=R27]")
        assert "3849" in page.locator("#inspector").inner_text()
        button("#tools", "원문 대조")
        assert "U5.16" in page.locator("#extra").inner_text()
        before_trial = page.evaluate("JSON.stringify([data,state,result])")
        button("#extra", "모델명 대조")
        assert "SCES643L" in page.inner_text("#modelResult")
        click("#modelExample")
        assert "규격 인용 보류" in page.inner_text("#modelResult")
        assert "SCES643L" not in page.inner_text("#modelResult")
        page.fill("#modelForm input", " TXB0108 ")
        button("#modelForm", "인용 조건 확인")
        assert "등록 표기 일치" in page.inner_text("#modelResult")
        click("#modelRestore")
        assert page.input_value("#modelForm input") == "TXB0108PWR(TSSOP-20)"
        page.keyboard.press("Escape")
        assert page.evaluate("JSON.stringify([data,state,result])") == before_trial
        button("#extra", "저항 조건 대조")
        page.fill("#guardForm [name=notation]", "0.05 MΩ")
        button("#guardForm", "조건 판정")
        page.wait_for_selector(
            '#guardResult:has-text("조건 미충족 · 입력 50000 Ω · 기준 > 50000 Ω")'
        )
        page.fill("#guardForm [name=quote]", "at least 50 kΩ")
        button("#guardForm", "조건 판정")
        page.wait_for_selector(
            '#guardResult:has-text("조건 충족 · 입력 50000 Ω · 기준 ≥ 50000 Ω")'
        )
        screen("units02")
        page.fill("#guardForm [name=notation]", "50 V")
        button("#guardForm", "조건 판정")
        page.wait_for_selector('#guardResult:has-text("판정 보류")')
        page.keyboard.press("Escape")
        assert page.evaluate("revision===0 && channel().length===2")
        button("#tools", "관계 그래프")
        assert "SDA" in page.locator("#extra").inner_text()
        button("#tools", "분할 보기")
        click("[data-max=pcb]")
        page.wait_for_function("pos.pcb.whole && pcbModel.pads.length === 1237")
        assert "U5.16" in page.locator("#boardDock").inner_text()
        screen("native-board")
        click("#pcb [title='선택 부품으로 이동']")
        page.wait_for_function("!pos.pcb.whole")
        # Hit by physical coordinates, without calling any selection functions.
        for y, net, line in [(116.492, "+3V3", 3091), (117.508, "/UEXT_SCL", 3093)]:
            page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(true))))")
            x_px, y_px = page.evaluate("""y=>{
                const b=document.querySelector('#copper').getBoundingClientRect(),p=pos.pcb
                return [b.x+b.width/2+(186.8-p.x)*p.scale,b.y+b.height/2+(y-p.y)*p.scale]
            }""", y)
            page.mouse.click(x_px, y_px)
            assert page.evaluate("[sel,boardNet(),probe?.line]") == ["R26", net, line]
            assert page.evaluate("sheetGroup()?.name===boardNet() && sheetSelection.pin===probe.pin")
        assert "U5.17" in page.locator("#boardDock").inner_text()
        screen("native-detail")
        click("#netBadge")
        assert "UEXT1.5" in page.locator("#modalBody").inner_text()
        button("#modalBody", "U5.17")
        assert page.evaluate("sel==='U5' && probe.pin==='17' && sub==='R26'")
        click("#pcb [title='PCB 부품·신호 검색']")
        assert page.input_value("#pcbFind") == ""
        page.fill("#pcbFind", "C124")
        page.press("#pcbFind", "Enter")
        assert page.evaluate("probe.ref === 'C124' && sel==='U5'")
        click("#pcb [title='PCB 부품·신호 검색']")
        page.fill("#pcbFind", "R27")
        page.press("#pcbFind", "Enter")
        assert page.evaluate("sel==='R27' && boardNet()==='/UEXT_SDA'")
        for option in ["grid", "pins", "fill", "silk"]:
            click(f"#pcb [data-option={option}]")
            click(f"#pcb [data-option={option}]")
        for layer in ["B.Cu", "In1.Cu", "In2.Cu", "F.Cu"]:
            page.select_option("#layer", layer)
        page.keyboard.press("Escape")
        button("#tools", "조건 검토")
        page.select_option("[name=mR27]", "off")
        assert "경고 유지" in page.inner_text("#delta")
        assert "조건 충돌 → 검사 제외" in page.inner_text("#delta")
        if not public:
            page.fill("#edit [name=variant]", "Pilot-A")
            page.fill("#edit [name=evidence]", "REQ-27 · 검토용 <가정>")
            screen("assumption")
        button("#edit", "적용")
        page.wait_for_function("revision===1")
        assert page.evaluate("channel()") == ["R26"]
        assert "미실장" in page.locator("#inspector h2").inner_text()
        click("[data-nav=change]")
        assert "경고 유지" in page.inner_text(".pullDiff")
        assert "R26" in page.inner_text(".remaining")
        assert "R27" in page.inner_text(".remaining")
        screen("change")
        button(".pullDiff", "R27")
        assert page.evaluate("sel==='R27' && pos.pcb.z>1 && pos.sch.z>1")
        button("#tools", "3D")
        assert page.evaluate("!assembly.models.get('R27').visible && assembly.models.get('R26').visible")
        assert "미실장 가정" in page.locator("#assemblyDock").inner_text()
        button("#tools", "분할 보기")
        button("#sources", "BOM 불러오기")
        page.fill("#inline", "Ref,Value,DNP\nR26,56k/2%,NO")
        button("#importer", "재검증")
        page.wait_for_selector('#problem:has-text("저항 표기")')
        assert page.evaluate("revision===1")
        page.fill("#inline", "Ref,Value,DNP\nR26,56k0,NO")
        button("#importer", "재검증")
        page.wait_for_function("revision===2")
        assert page.evaluate("channel().length") == 0
        click("[data-nav=change]")
        for tab in ["UEXT", "Artix", "R5 출하", "C26", "생산 대조"]:
            button("#other", tab)
            if tab == "Artix":
                assert "-1.35 V" in page.locator("#other").inner_text()
                assert (
                    "전압 충돌 사건 1건 · 영향 4/4곳"
                    in page.locator("#other").inner_text()
                )
                screen("flash")
                link = page.locator(".ratingTools a")
                assert link.get_attribute("href") == page.evaluate("data.sources[data.voltage.source.doc].url+'#page='+data.voltage.source.page")
                assert link.get_attribute("target") == "_blank"
                click("#ratingBasis summary")
                assert "1.95 V" in page.inner_text("#ratingBasis")
                assert "2.5 V" in page.inner_text("#ratingBasis")
                assert not page.locator("#modal").is_visible()
                screen("evidence")
                click("#ratingBasis summary")
                page.fill("[name=volts]", "2.2")
                assert page.locator("#voltagePending").is_visible()
                button("#other", "전압 재검증")
                page.wait_for_function("revision===3")
                assert not page.locator("#voltagePending").is_visible()
                assert "정상 동작 범위 이탈" in page.locator("#other").inner_text()
                assert page.get_by_text("-0.25 V", exact=True).count() == 4
                assert page.get_by_text("0.3 V", exact=True).count() == 4
                if public:
                    button("#other", "새 PDF 불러와 대조")
                    pdf = Path(os.environ.get("RAW", "raw")) / "z1"
                    if pdf.exists():
                        page.set_input_files("#ratingsForm [name=pdf]",
                            dict(name="voltage.pdf", mimeType="application/pdf", buffer=pdf.read_bytes()))
                        button("#ratingsForm", "표와 동작 여유 확인")
                        page.wait_for_selector('#ratingEvidence:has-text("동작 상한 후보 1.95 V · 동작 여유 -0.25 V")')
                        assert "MAX [" in page.locator("#ratingEvidence").inner_text()
                        page.fill("#ratingsForm [name=page]", "1")
                        button("#ratingsForm", "표와 동작 여유 확인")
                        page.wait_for_selector('#ratingEvidence:has-text("판정 보류")')
                    page.keyboard.press("Escape")
                if not public:
                    button("#other", "새 PDF 불러와 대조")
                    pdf = Path(os.environ.get("RAW", "raw")) / "z1"
                    if pdf.exists():
                        page.set_input_files(
                            "#ratingsForm [name=pdf]",
                            dict(
                                name="voltage.pdf",
                                mimeType="application/pdf",
                                buffer=pdf.read_bytes(),
                            ),
                        )
                        button("#ratingsForm", "표와 동작 여유 확인")
                        page.wait_for_selector(
                            '#ratingEvidence:has-text("동작 상한 후보 1.95 V · 동작 여유 -0.25 V")'
                        )
                        assert (
                            "9.1 Absolute Maximum"
                            in page.locator("#ratingEvidence").inner_text()
                        )
                        assert (
                            "9.2 Operating Ranges"
                            in page.locator("#ratingEvidence").inner_text()
                        )
                        page.wait_for_selector('#cellReview:has-text("판독 일치")')
                        assert page.locator("#cellReview img").evaluate(
                            "el=>el.naturalWidth > 0"
                        )
                        screen("table01")
                        # Controlled decimal-point loss. No change to the real PDF.
                        with (
                            patch("buildset.readings.read_ocr", return_value="195"),
                            patch("buildset.readings.read_vlm", return_value="1.95"),
                        ):
                            page.check("#ratingsForm [name=vlm]")
                            button("#ratingsForm", "표와 동작 여유 확인")
                            page.wait_for_selector('#cellReview:has-text("판독 보류")')
                            assert page.locator(
                                "#cellReview strong"
                            ).all_text_contents() == ["1.95", "195", "1.95"]
                            assert (
                                "-0.25 V"
                                not in page.locator("#ratingEvidence").inner_text()
                            )
                            screen("conflict03")
                        page.uncheck("#ratingsForm [name=vlm]")
                        page.fill("#ratingsForm [name=page]", "1")
                        button("#ratingsForm", "표와 동작 여유 확인")
                        page.wait_for_selector('#ratingEvidence:has-text("판정 보류")')
                    if Path("raw/new/txs0102.pdf").exists():
                        page.set_input_files("#ratingsForm [name=pdf]", "raw/new/txs0102.pdf")
                        page.fill("#ratingsForm [name=page]", "5")
                        button("#ratingsForm", "표와 동작 여유 확인")
                        page.wait_for_selector('#ratingEvidence:has-text("전원별 동작 범위 후보")')
                        text = page.inner_text("#ratingEvidence")
                        assert "1.65 ~ 3.6 V" in text and "2.3 ~ 5.5 V" in text
                        screen("rails")
                    page.keyboard.press("Escape")
                assert page.evaluate("revision===3")
                page.fill("[name=volts]", "1.8")
                page.fill("[name=percent]", "5")
                button("#other", "전압 재검증")
                page.wait_for_function("revision===4")
                assert "전압 범위 충족" in page.locator("#other").inner_text()
                assert page.get_by_text("0.01 V", exact=True).count() == 4
                panel = page.inner_text("#voltagePanel")
                assert "1.710 ~ 1.890 V" in panel and "10 mV 남음" in panel
                assert "대체 승인" in panel and "보류" in panel
                screen("power-ok")
                assert (
                    "전압 충돌 사건 0건 · 영향 0/4곳"
                    in page.locator("#other").inner_text()
                )
                page.fill("[name=percent]", "6")
                button("#other", "전압 재검증")
                page.wait_for_function("revision===5")
                assert page.get_by_text("-0.008 V", exact=True).count() == 4
                panel = page.inner_text("#voltagePanel")
                assert "1.692 ~ 1.908 V" in panel and "8 mV 부족" in panel
                assert "하한" in panel and "대체 보류" in panel
                assert page.evaluate("previousPulls.rows[0].status==='conflict'")
                assert len(page.evaluate("result.ran")) == 4
                assert "전압 충돌 4곳" in page.locator("body").inner_text()
                assert (
                    "전압 충돌 사건 1건 · 영향 4/4곳"
                    in page.locator("#other").inner_text()
                )
                screen("tolerance")
            if tab == "C26":
                assert "재계산 3 / 4건" in page.locator("#other").inner_text()
                assert "제조사 부품번호 미기재" in page.locator("#other").inner_text()
                screen("c26")
                button("#other", "기판 파일 두 개 비교")
                for field, value in [("before", "1uF"), ("after", "10uF")]:
                    payload = f'(kicad_pcb (footprint "0805" (uuid one) (path "/stable") (property "Reference" "C42") (property "Value" "{value}")))'
                    page.set_input_files(
                        f"#pcbPair [name={field}]",
                        dict(
                            name=field + ".kicad_pcb",
                            mimeType="application/octet-stream",
                            buffer=payload.encode(),
                        ),
                    )
                button("#pcbPair", "영향 분석 실행")
                page.wait_for_selector("#impactResult details")
                assert (
                    "C42 · 변경 · BOM · 값·핀 연결"
                    in page.locator("#impactResult").inner_text()
                )
                click("#impactResult summary")
                assert "원문 행 1 → 1" in page.locator("#impactResult").inner_text()
                assert "1uF → 10uF" in page.locator("#impactResult").inner_text()
                screen("upload08")
                actual = Path(os.environ.get("RAW", "raw"))
                if (actual/"gg2pcb").exists() and (actual/"gfixpcb").exists():
                    for field,key in [("before","gg2pcb"),("after","gfixpcb")]:
                        page.set_input_files(f"#pcbPair [name={field}]",
                            dict(name=key+".kicad_pcb", mimeType="application/octet-stream",
                                 buffer=(actual/key).read_bytes()))
                    button("#pcbPair", "영향 분석 실행")
                    page.wait_for_selector('#impactResult:has-text("재계산 34 / 276건")')
                root = Path("raw/new/multichannel")
                if not public and root.is_dir():
                    click("#hierarchy summary")
                    page.set_input_files("#multiSheet [name=files]", [dict(name=p.name, mimeType="application/octet-stream", buffer=p.read_bytes()) for p in root.glob("*.kicad_*")])
                    page.fill("#multiSheet [name=query]", "R1")
                    button("#multiSheet", "경로 대조")
                    page.wait_for_selector('#sheetEvidence:has-text("연결 114 / 114곳")')
                    with page.expect_download() as saved:
                        button("#sheetEvidence","전체 근거 JSON 저장")
                    assert json.loads(saved.value.path().read_text())["answer"]["anchor"]["ref"]=="R1"
                    screen("hierarchy")
                page.keyboard.press("Escape")
            if tab == "생산 대조":
                assert page.get_by_text("원천 1건", exact=True).count() == 2
                button("#other", "BOM·배치 CSV 대조")
                button("#productionForm", "수량 불일치 예제")
                button("#productionForm", "파일 대조 실행")
                page.wait_for_selector('#productionResult .qtyTrace:has-text("현재 PCB에 존재")')
                assert "원인 미확정" in page.locator(".qtyTrace").inner_text()
                assert "R28" in page.locator(".qtyTable").inner_text()
                with page.expect_download() as q_download:
                    button("#productionResult", "전체 결과 JSON 저장")
                q_log = json.loads(q_download.value.path().read_text())
                assert q_log["traces"][0]["removed"] == ["R28"]
                assert q_log["traces"][0]["evidence"][-1]["pcb_lines"] == [4]
                screen("trace")
                button("#issues", "수량과 참조")
                page.wait_for_selector("#sourcePair pre")
                page.select_option("#csvPart", label="R27")
                page.wait_for_selector('[data-csv=placement] pre:has-text("R27,2.2k,0402")')
                assert "R26 R27" in page.inner_text("[data-csv=bom] pre")
                page.keyboard.press("Escape")
                button("#productionResult", "검토·인계에서 보기")
                page.wait_for_selector('.quantityReview:has-text("발주서")')
                button("#other", "인계 초안 기록")
                assert q_log["sha256"]["bom"] in page.locator("#other").inner_text()
                click("[data-nav=change]")
                button("#other", "생산 대조")
                button("#productionResult", "대조 기록 지우기")
                assert page.evaluate("!reviewed && !productionHandoff()")
                button("#other", "BOM·배치 CSV 대조")
                button("#productionForm", "연습용 CSV 채우기")
                button("#productionForm", "파일 대조 실행")
                page.wait_for_selector('#productionResult:has-text("합성 실습")')
                assert "누락 1 · 초과 1" in page.locator("#productionResult").inner_text()
                assert "training-bom.csv" in page.inner_text(".filePair")
                assert "연습용 CSV 결과" in page.inner_text(".ownCsv")
                assert not page.locator("#examples").evaluate("el=>el.open")
                screen("production")
                button("#issues", "배치 누락")
                page.wait_for_selector('[data-csv=bom] pre:has-text("C1")')
                assert "해당 행 없음" in page.inner_text("[data-csv=placement]")
                page.check("#markIssue")
                button("#modal", "다음 차이")
                assert not page.locator("#markIssue").is_checked()
                page.wait_for_selector('[data-csv=placement] pre:has-text("C22")')
                assert "52행" in page.inner_text("[data-csv=bom]")
                assert "50행" in page.inner_text("[data-csv=placement]")
                assert "DNP" in page.inner_text("[data-csv=bom] pre")
                screen("source-pair")
                page.set_viewport_size({"width":390,"height":844})
                assert page.evaluate("modal.scrollWidth<=modal.clientWidth")
                page.set_viewport_size({"width":1366,"height":768})
                page.keyboard.press("Escape")
                assert "열람 확인 1건" in page.inner_text("#issues")
                assert page.evaluate("productionHandoff().includes('C22')")
                button("#productionResult", "대조 기록 지우기")
                button("#other", "BOM·배치 CSV 대조")
                for key, content in [
                    ("bom", "Ref,Value,DNP,Notes\nR1,2k2,,<img src=x>\nR2,10k,DNP,\n"),
                    ("placement", "Ref,Val\nR2,10k\n"),
                ]:
                    page.set_input_files(
                        f"#productionForm [name={key}]",
                        dict(
                            name=key + ".csv",
                            mimeType="text/csv",
                            buffer=content.encode(),
                        ),
                    )
                    for field, val in dict(
                        project="testboard",
                        revision="v1",
                        variant="base",
                        origin="export1",
                    ).items():
                        page.fill(f"[name={key}_{field}]", val)
                page.fill("[name=placement_origin]", "other")
                page.fill("[name=placement_project]", "")
                click("#copyScope")
                assert page.input_value("[name=placement_project]") == "testboard"
                assert page.input_value("[name=placement_origin]") == "other"
                page.fill("[name=placement_origin]", "export1")
                page.fill("[name=placement_variant]", "full")
                button("#productionForm", "파일 대조 실행")
                page.wait_for_selector('#productionError:has-text("보류")')
                assert page.locator("#productionResult").count() == 0
                page.fill("[name=placement_variant]", "base")
                screen("inputs05")
                button("#productionForm", "파일 대조 실행")
                page.wait_for_selector('#productionResult:has-text("누락 1 · 초과 1")')
                text = page.locator("#productionResult").inner_text()
                for value in (
                    "선언된 원천 1건",
                    "BOM 2행",
                    "배치 누락",
                    "미실장 부품 배치",
                    "배치 2행",
                ):
                    assert value in text
                assert "업로드한 CSV 결과" in page.inner_text(".ownCsv")
                assert "열람 확인 0건" in page.inner_text("#issues")
                screen("result05")
                with page.expect_download() as event:
                    button("#productionResult", "전체 결과 JSON 저장")
                saved = json.loads(event.value.path().read_text())
                assert saved["source_count"] == 1 and saved["extra"] == ["R2"]
                assert "bom.csv" not in json.dumps(saved)
                button("#issues","배치 누락")
                page.wait_for_selector('[data-csv=bom] pre:has-text("R1,2k2,")')
                assert "training-" not in page.inner_text("#sourcePair")
                assert "<img src=x>" in page.inner_text("#sourcePair")
                assert not page.locator("#sourcePair img").count()
                page.keyboard.press("Escape")
                button("#productionResult", "대조 기록 지우기")
                assert page.locator("#productionResult").count() == 0
                if "SCALE_RAW" in os.environ:
                    root = Path(os.environ["SCALE_RAW"])
                    button("#other", "BOM·배치 CSV 대조")
                    for key, name in [("bom", "vnaBom"), ("placement", "vnaPos")]:
                        page.set_input_files(f"#productionForm [name={key}]",
                            dict(name=name+".csv", mimeType="text/csv", buffer=(root/name).read_bytes()))
                    for field, val in dict(project="LibreVNA", revision="b282c4c", variant="snapshot").items():
                        page.fill(f"[name=bom_{field}]", val)
                    click("#copyScope")
                    button("#productionForm", "파일 대조 실행")
                    page.wait_for_selector('#productionResult:has-text("누락 4")')
                    assert "원천 미확인" in page.inner_text("#productionResult")
                    assert page.evaluate("lastProduction.coverage.value===568 && lastProduction.count===572")
                    screen("scale")
                    button("#issues", "JP1")
                    page.wait_for_selector('[data-csv=bom] pre:has-text("JP1")')
                    assert "73행" in page.inner_text("[data-csv=bom]")
                    assert "해당 행 없음" in page.inner_text("[data-csv=placement]")
                    page.keyboard.press("Escape")
                    button("#productionResult", "대조 기록 지우기")
            button("#other", "전체 재검증")
            page.wait_for_selector('#match:text("근거 일치")')
        click("[data-nav=review]")
        click("#task0")
        assert "인계 확인 1 /" in page.inner_text("#counter")
        assert page.evaluate("handoff().includes('[인계 확인] 생산 · R26') && handoff().includes('[확인 전] 생산 · R27')")
        screen("review")
        page.fill("textarea", "작업 기록 요청")
        button("#other", "인계 초안 기록")
        assert "작업 기록 요청" in page.locator("#other").inner_text()
        click("[data-nav=main]")
        button("#tools", "조건 검토")
        assert "저항 충돌" in page.locator("#delta").inner_text()
        button("#edit", "적용")
        page.wait_for_function("revision===6")
        assert page.evaluate("state.tolerance") == 0.06
        button("#sources", "근거 검색")
        page.wait_for_selector("#hits .task")
        if not public:
            page.fill("#lookup [name=q]", "R26의 풀업 저항값은 왜 문제가 되는가?")
            button("#lookup", "검색")
            page.wait_for_selector('#hits .paper:text("/UEXT_SCL")')
            assert page.locator("#hits .task a").all_text_contents() == [
                "R26 ↗",
                "pull-spec ↗",
            ]
            assert (
                page.locator("#hits .task a")
                .last.get_attribute("href")
                .endswith("#page=17")
            )
            click("#hits summary")
            screen("rrf")
            page.fill("#lookup [name=q]", "R27")
            page.select_option("#lookup select", "flat")
            page.wait_for_selector('#hits p:text("연결 확인 전 후보")')
            page.select_option("#lookup select", "rrf")
            page.wait_for_selector('#hits .paper:text("/UEXT_SDA")')
            assert page.locator("#hits .task a").all_text_contents() == [
                "R27 ↗",
                "pull-spec ↗",
            ]
            page.fill("#lookup [name=q]", "R27 Rev B")
            button("#lookup", "검색")
            page.wait_for_selector('#hits p:text("판본과 다릅니다")')
            assert page.locator("#hits .task").count() == 0
            page.fill("#lookup [name=q]", "C26")
            page.select_option("#lookup select", "hybrid")
            page.wait_for_selector("#hits .task")
            click("#modal .modalTop button")
            click("button[onclick='historyBox()']")
            assert "R27 미상 → 미실장" in page.locator("#modalBody").inner_text()
            assert "REQ-27 · 검토용 <가정>" in page.locator("#modalBody").inner_text()
            screen("review-history")
            with page.expect_download() as saved:
                button("#modalBody", "JSON 저장")
            record = saved.value.path().read_bytes()
            button("#modalBody", "기록 재실행")
            page.wait_for_function("revision===7")
            assert page.evaluate("state.mount.R27==='off' && channel().join()==='R26'")
            assert page.evaluate("handoff().includes('Pilot-A')")
            click("button[onclick='historyBox()']")
            button("#modalBody", "설계 기준 복원")
            page.wait_for_function("revision===8")
            assert page.evaluate("channel().length===2")
            page.reload()
            page.wait_for_function("loaded===true")
            click("button[onclick='historyBox()']")
            page.set_input_files(
                "#replayForm [name=file]",
                dict(name="review.json", mimeType="application/json", buffer=record),
            )
            page.fill("#replayForm [name=variant]", "Pilot-B")
            button("#replayForm", "파일 재실행")
            page.wait_for_selector('#reviewError:text("일치하지 않습니다")')
            assert page.evaluate("revision===0 && channel().length===2")
            page.fill("#replayForm [name=variant]", "Pilot-A")
            button("#replayForm", "파일 재실행")
            page.wait_for_function("revision===1")
            assert page.evaluate("state.mount.R27==='off' && channel().join()==='R26'")
        else:
            # The static search ends here. Close it before navigating to another task.
            click("#modal .modalTop button")
        assert not page.locator("#modal").is_visible()
        for w, h in [(1366, 768), (1024, 768), (768, 1024), (390, 844), (320, 640)]:
            page.set_viewport_size({"width": w, "height": h})
            page.wait_for_timeout(180)
            assert page.evaluate(
                'document.body.scrollWidth<=innerWidth && $("#work").clientWidth<=innerWidth'
            )
        page.set_viewport_size({"width": 390, "height": 844})
        before = page.evaluate("JSON.stringify(state)")
        for anchor, target in [
            ("change/power", "#voltagePanel"),
            ("change/production", "button:has-text('BOM·배치 CSV 대조')"),
            ("change/variant", ".pullDiff"),
            ("review", "#handoffGroups"),
        ]:
            page.evaluate("(anchor) => {location.hash=anchor}", anchor)
            page.wait_for_selector("#other " + target)
            assert page.evaluate("document.body.scrollWidth<=innerWidth && $('#other').scrollWidth<=$('#other').clientWidth"), anchor
            screen("mobile-" + anchor.split("/")[-1])
        assert page.evaluate("JSON.stringify(state)") == before
        from bench_flow import exercise
        exercise(page,public)
        assert page.evaluate("JSON.stringify(state)") == before
        if public:
            # Exercise packaged OCR even on CI machines without the original PDFs.
            import base64
            crop = base64.b64encode(Path("data/paired/bosch-cell.png").read_bytes()).decode()
            read = page.evaluate("""async crop=>{
                const worker=new Worker('./cell-worker.js')
                try{
                  return await new Promise((resolve,reject)=>{
                    const timeout=setTimeout(()=>reject(Error('OCR timeout')),20000)
                    worker.onerror=reject
                    worker.onmessage=e=>{clearTimeout(timeout);resolve(e.data)}
                    worker.postMessage([Uint8Array.from(atob(crop),c=>c.charCodeAt(0)).buffer])
                  })
                }finally{worker.terminate()}
            }""",crop)
            assert read==["3.6"],read
            assert all(m == "GET" and not u.startswith("/api/") for m,u in requests)
            assert page.evaluate("!server")
        assert not errors, errors
        browser.close()
        print("Workstation flow passed", "public" if public else "API")


if __name__ == "__main__":
    run()
    run(public=True)
