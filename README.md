# BuildSet
Engineering Design Consistency & Change Intelligence

[공개 Workstation](https://buildset-workstation.ykh13571.chatgpt.site) · [5분 시연](docs/DEMO.md) · [새 환경에서 재현하기](docs/REPRODUCE.md) · [기술 검증 보고서](reports/FINAL.md) · [SECA 공고 대응표](docs/SECA.md) · [구현 포트폴리오](docs/PORTFOLIO.md)
[제조사 회신 추적과 OCR 추가 검증](reports/FIELD.md) · [Mac 확인 요청](docs/FIELD_MAC.md) · [EKS 담당자용 절차](docs/FIELD_EKS.md)


**R27을 이번 생산에서 제외하면 바로 출하할 수 있을까요?** BuildSet은 회로도, PCB, BOM과 데이터시트를 연결해 사양 변경 후 사라진 경고와 남은 확인 사항을 보여 줍니다. 검토용 가정은 원본과 분리합니다. 실제 장착 상태와 출하 승인은 담당자가 확인해야 합니다.

![Workstation](docs/workstation.png)

| 직접 확인할 내용 | 화면과 근거 |
|---|---|
| 한 저항의 미실장이 다른 신호에 미치는 영향 | [R26 경로](https://buildset-workstation.ykh13571.chatgpt.site/#sch/R26.2/net) · [변경 전후](https://buildset-workstation.ykh13571.chatgpt.site/#change/variant) |
| 전압 상한, 판독 충돌과 대체 보류 | [Artix 전압](https://buildset-workstation.ykh13571.chatgpt.site/#change/power) · [OCR 원문 비교](reports/FINAL.md) |
| 라이브러리 핀을 바꿨을 때 채널 추적 보류 | [TXLED 교환 실험](https://buildset-workstation.ykh13571.chatgpt.site/#deep/signal/f11/TXLED) · [35쌍 재현과 한계](reports/PIN_AUDIT.md) |
| 채널과 패키지 구분, BOM·배치 개정 혼합 | [심층 검증](https://buildset-workstation.ykh13571.chatgpt.site/#deep) · [입력과 조작](reports/WORKSTATION.md) |

신규 SparkFun 평가 보드 13쌍에서 저항 연결 집합 177건이 일치했습니다. 음성 689건 중 오탐은 0건이었고 전수 대조도 같은 정확도였습니다. 공개판 OCR 회귀 검사에서는 17개 숫자 중 16개가 일치했습니다. SHT3x 상한의 소수점 누락은 원문 재확인 대상으로 남습니다.

[직접 구현 과제 11개](docs/LABS.md) · [실험 14종](reports/RESULTS.md) · [운영 범위](docs/STATUS.md) · [CI](https://github.com/sokldjs554/BuildSet/actions)

[상용 VLM과 OCR 비교](reports/PAIRED.md) · [심층 검증 6종](reports/DEEP.md) · [Workstation 통합과 홀드아웃](reports/WORKSTATION.md) · [실규모 기술 검증 보고서](reports/SCALE.md) · [원문 변경 행과 측정값](reports/scale.json)

Artix DC-SCM 두 판본에서 미실장·배치 제외 표시가 함께 변경된 29곳을 원문과 대조했습니다. LibreVNA와 rusEFI 생산 자료의 관찰 결과와 오류 주입 시험을 별도로 기록했습니다.

## 추가 검증과 로컬 기능

- [다중 시트·검색·표 원문·경쟁 도구 재검증](reports/V4.md) · [PostgreSQL 검토 서비스와 복구 실습](docs/OPERATIONS.md)
- 로컬판 변경 분석 → C26 → 기판 파일 두 개 비교 → 다중 시트 연결 확인에서 같은 폴더의 .kicad_pcb 한 개와 루트 및 하위 .kicad_sch를 모두 선택한다. 기판 파일명이 프로젝트명과 일치해야 한다. 검색 예시는 R1이다. 경로가 모호한 부품은 보류하고 기판 연결 관측을 분리한다. 전체 근거를 JSON으로 저장한다.
- POST /api/hierarchy에 project, 반복되는 files 필드와 선택 query를 전송한다. 파일 128개, 합계 50 MiB 한도다. 하위 폴더는 API에서 상대 파일명으로 지정한다. POST /api/documents/pdf?page=5&rails=true&ocr=true는 전원별 후보와 OCR을 반환한다. 전압 검사 창에서도 지원하는 표를 표시한다. 승인에는 사용하지 않는다.
- 다중 시트 입력, 추가 전원 후보와 검토 서비스는 로컬 기능이다. 공개판은 파일을 서버로 전송하지 않는다.

## 3D 조립 검사

[기판 전체](https://buildset-workstation.ykh13571.chatgpt.site/#3d) · [R26 확대](https://buildset-workstation.ykh13571.chatgpt.site/#3d/R26) · [U1 확대](https://buildset-workstation.ykh13571.chatgpt.site/#3d/U1)

![KiCad 모델로 구성한 GateMate 3D 조립 검사](docs/assembly.png)

- 상단 **3D**에서 드래그로 회전하고 휠로 확대합니다. 우클릭 드래그로 이동하고 **전체**로 복귀합니다. 검색한 부품으로 이동하거나 몸체를 클릭해 회로도와 패드별 2D 연결망을 엽니다. WebGL 2가 필요하며 3D 자산은 이 화면에서만 요청합니다.
- **부품 띄우기**는 패드를 확인하기 위한 시각적 분리 거리입니다. R26·R27을 미실장으로 가정하면 해당 몸체를 숨깁니다. 모델이 보인다는 사실은 실제 출하 사양의 실장 근거가 되지 않습니다.
- Rev A 원본의 직사각형 외곽과 두께(120 × 80 × 1.578 mm), 양면 배선·패드·실크를 사용합니다. KiCad 내보내기로 참조 모델 31종을 265곳에 배치합니다. 같은 이름의 OLIMEX 라이브러리 파일을 고정했으며 당시 설계자의 로컬 라이브러리 판본과 동일한지는 확인할 수 없습니다. 나머지 39곳은 원본에 3D 모델이 없습니다. 색상, 표면 마감, 홀 벽과 조명은 근사치입니다. 기구 간섭이나 제조 공차를 판정하지 않습니다.
- 기본 실행에는 동봉된 데이터를 사용합니다. 다시 생성하려면 KiCad CLI 9.0.2, Node 22와 Python 개발 환경에서 아래 명령을 실행합니다. 모델 파일을 미리 받았다면 `MODEL_DIR`을 지정합니다. 원본과 해시는 `data/assembly.json`, 저작권과 변환 내역은 `web/NOTICE.txt`에서 확인할 수 있습니다.

```sh
npm ci --prefix scripts/assembly --ignore-scripts --no-audit --no-fund
python -m scripts.assembly.build --fetch
node --test tests/assembly.test.mjs
```

## 회로도 검사

[전체 시트](https://buildset-workstation.ykh13571.chatgpt.site/#sch) · [R26.2와 SCL 경로](https://buildset-workstation.ykh13571.chatgpt.site/#sch/R26.2/net) · [R27.2와 SDA 경로](https://buildset-workstation.ykh13571.chatgpt.site/#sch/R27.2/net)

![GateMate 회로도와 실제 연결 지점](docs/schematic.png)

- 회로도 돋보기에서 참조, 품명, 핀 또는 신호를 검색합니다. 핀이나 배선을 누르면 전기적으로 연결된 구간을 강조합니다. 상단의 연결망 이름을 누르면 심볼과 라이브러리 정의의 원본 행, 연결 핀, 경로 맞춤이 열립니다. 전체 화면에서는 같은 정보를 오른쪽에 표시합니다.
- 원본 `.kicad_sch`를 브라우저에서 복원하고 SHA-256을 확인합니다. 내장 라이브러리 45개 정의와 559개 심볼, 1,638개 배선, 390개 접합점, 397개 라벨을 해석합니다. 기본 Reference와 현재 프로젝트 및 루트 경로의 인스턴스 표기를 구분합니다. PCB와 경로·참조가 일치하는 심볼 297개를 연결하며, 전기 판정과 BOM 연동은 검토용 6개 위치에 적용합니다.
- GateMate Rev A 단일 시트가 대상입니다. 기호, 버스와 버스 진입선, 주석, 삽입 이미지를 그립니다. 버스 전체를 단락시키지 않습니다. 계층 시트 탐색과 임의의 업로드 파일로 메인 시트를 교체하는 기능은 지원하지 않습니다. 글꼴, 표제란과 일부 기호 장식은 KiCad의 인쇄 결과와 다를 수 있습니다.
- [넷리스트 비교 결과](reports/schematic.json)를 재현하려면 KiCad CLI 9.0.2와 Node.js를 설치하고 저장소 루트에서 `PYTHONPATH=. python scripts/verify_sheet.py --fetch`를 실행하세요. 이 비교는 회로도만 파싱하므로 PCB 연결 정보를 사용하지 않습니다. `node --test tests/schematic.test.mjs`는 원본 해시, 인스턴스 중복, 회전, 교차 배선과 접합점도 검사합니다.

## PCB 검사

[GateMate 전체 기판](https://buildset-workstation.ykh13571.chatgpt.site/#pcb) · [R26.2 패드](https://buildset-workstation.ykh13571.chatgpt.site/#pcb/R26.2) · [R27.2 패드](https://buildset-workstation.ykh13571.chatgpt.site/#pcb/R27.2)

![실제 PCB의 구리층과 선택 신호](docs/copper.png)

- PCB 제목 옆 확대 버튼으로 전체 화면을 엽니다. 돋보기로 참조·품명·패키지·연결망을 검색하고, 휠로 확대해 패드·배선·비아를 선택합니다. 연결망 이름을 누르면 핀별 좌표와 원본 행을 확인할 수 있습니다. 화면 너비 970px 이상에서는 전체 화면에 구리층과 연결 지점 목록이 함께 표시됩니다.
- R26의 1번 패드를 누르면 `+3V3`, 2번은 `/UEXT_SCL`이 강조됩니다. 선택한 연결망에 속하는 도체와 비아를 표시합니다. 구리층은 모두 위에서 내려다본 좌표이며, 저장된 채움 영역을 사용합니다. 접촉 여부를 다시 계산하거나 DRC를 실행하지 않습니다.
- 원본은 OLIMEX GateMate Rev A입니다. `web/draw.json`의 `pcb.gzip`을 base64와 gzip 순서로 풀면 원본과 같은 바이트가 복원됩니다. `PYTHONPATH=. python scripts/pack_pcb.py --fetch`로 갱신하고 `node --test tests/copper.test.mjs`로 SHA-256과 형상 개수, 실제 핀 위치, 다른 입력의 회전을 검사합니다.
- 이 기판은 풋프린트 304개, 구리 패드 1,237개, 비아 1,322개, 직선 8,908개, 원호 396개, 채움 다각형 1,547개입니다. 페이스트 전용 541개는 제외합니다. PCB 실크에만 KiCad SVG를 사용합니다. 구리층 보기는 이 판본에 사용된 형상을 지원하며 임의의 기판에 대한 제조 출력용 뷰어로 검증하지 않았습니다.

## 첫 검토

처음 표시되는 안내 또는 하단 **사용 안내**에서 부품 위치, 전압 검증, 생산 대조로 이동합니다. 용어 풀이와 선택형 과제 측정도 제공됩니다. 동의 후 **측정 준비**를 누르면 첫 포인터 또는 키 조작부터 **측정 종료**까지의 시간과 조작 수, 화면 구간을 이 탭에만 기록합니다. 조작 수에는 키 입력도 포함됩니다. 입력 내용과 파일명은 측정 기록에 넣지 않습니다. JSON으로 저장하거나 지울 수 있으며 새로고침하면 사라집니다. 수동 대조 시간과 자동으로 합치지 않습니다.

1. R26과 R27을 번갈아 선택하고 SCL/SDA, TI 원문, PCB 위치를 확인합니다. R26의 단순 회로도 표기는 R33입니다. 현재 프로젝트 인스턴스가 R26을 지정합니다.
2. 조건 검토에서 R27만 미실장으로 바꾸세요. R26의 충돌이 유지됩니다. 이어서 BOM 불러오기로 [가상 수정 BOM](data/what-if.csv)을 넣으면 R26이 56 kΩ으로 바뀝니다. 실제 생산 기록은 미확인 상태로 남습니다.
3. 변경 분석에서 Artix 전압을 3.3 V에서 1.8 V로 바꾸고 두 정격 여유와 재계산 항목을 확인합니다. R5의 출하일, C26 풋프린트, Libelle·ESP32·MicroDuck 대조 결과도 같은 화면에서 봅니다.
4. 검토·인계에 미결 항목과 요청 메모를 기록합니다. 새로고침하면 세션 기록이 사라집니다. 로컬판의 실장 가정은 별도로 저장할 수 있습니다.

### 변경 전후 확인과 인계

- [UEXT 조립 조건](https://buildset-workstation.ykh13571.chatgpt.site/#change/variant)에서 가장 최근에 바꾼 조립 조건과 현재 판정을 비교하세요. R27을 미실장으로 가정하면 R27은 검사에서 제외되고 R26의 저항 경고는 남습니다. 표에서 부품을 누르면 도면이 해당 위치로 이동합니다. 다른 프로젝트의 전압이나 출하일을 바꿔도 조립 조건 비교는 유지됩니다.
- [Artix 전압](https://buildset-workstation.ykh13571.chatgpt.site/#change/power)에서 전압 재검증을 실행하세요. 같은 축에 표시한 정상 동작 범위와 공차 적용 범위, 최소 여유를 결정한 경계를 확인합니다. 1.8 V ±6%의 하한 1.692 V는 정상 동작 하한보다 8 mV 낮습니다. 전압을 충족해도 다른 적용 조건을 검토할 때까지 대체 승인은 보류됩니다.
- [생산 대조](https://buildset-workstation.ykh13571.chatgpt.site/#change/production)에서 CSV를 대조한 뒤 **원문 대조**를 누르세요. 파일명과 행 번호, 필드별 값, CSV 원문을 비교합니다. 줄바꿈은 LF로 통일하며 여러 줄에 걸친 레코드는 행 범위로 표시합니다. 수량이 다른 묶음은 참조별 배치 행을 선택할 수 있습니다. 대조를 지우거나 교체하면 이전 파일로 돌아갈 수 없습니다. 결과 JSON에는 파일명과 전체 원문을 넣지 않지만 차이가 있는 필드 값과 식별 정보가 포함될 수 있습니다.
- [검토·인계](https://buildset-workstation.ykh13571.chatgpt.site/#review)에서 담당별 확인 전 항목과 확인한 항목을 구분합니다. 기록한 초안에는 남은 저항 경고, 검사 제외 상태와 별도 생산 자료의 차이가 포함됩니다. 인계 확인으로 경고가 해제되거나 생산이 승인되지는 않습니다.

위 링크는 화면만 선택합니다. 검토 중에는 같은 탭의 메뉴로 이동하세요. 새 탭에는 진행 중인 입력이 전달되지 않습니다.

공개판은 브라우저에서 web/engine.mjs를 실행합니다. BOM 수정은 지정된 두 위치에 적용합니다. 생산 대조에서는 현재 BOM과 배치 CSV를 비교하며 이전 BOM과 현재 PCB를 선택적으로 연결합니다. 공개판의 파일은 브라우저 안에서만 처리됩니다. 공개판 근거 검색과 회로도·BOM 검증은 6개 위치에 연결됩니다. PCB 검색은 기판 전체를 대상으로 합니다. 로컬 설치판은 같은 규칙을 FastAPI와 Node로 실행하고 원본 분석, 문서 인식, 구조화된 그래프와 근거 검색 API를 제공합니다. 새로 입력한 기판의 개정 비교와 수량 추적은 별도 작업으로 실행하며 메인 기판 도면을 교체하지 않습니다.

R26 또는 R27을 선택하고 **원문 대조 → 저항 조건 대조**를 엽니다. 시험 저항을 `0.05 MΩ`으로 입력하면 TI의 `higher than 50kΩ`에서 미충족입니다. 문구를 `at least 50 kΩ`으로 바꾸면 충족입니다. 이 대조는 원본 규칙과 작업 상태에 영향을 주지 않습니다. 저항 조건을 충족해도 구동 방식과 회로 적합성은 따로 확인하세요.

BOM 수정 입력은 `2k2`, `2.2k`, `2.2 kΩ`, `2.2k/R0402` 등을 읽습니다. `mΩ`과 `MΩ`은 다른 단위입니다. 단위가 없는 숫자나 공차를 포함한 저항값은 CSV 수정에 적용하지 않습니다. 부품 전체를 분석하는 /api/analyze에서는 해석할 수 없는 실장 저항값을 unknown으로 반환합니다. 공개 정적 데모에는 로컬 API 기능이 없습니다.

로컬판의 **조건 검토**에서 실장 여부를 바꾸고 적용 사양과 검토 근거를 입력합니다. 유효 기한은 선택 사항입니다. **판정 이력**에서 가정별로 **JSON 저장**을 누릅니다. 새로고침 후 같은 창에서 파일을 고르고 적용 사양을 입력해 **파일 재실행**을 누릅니다. 다른 사양을 검토하려면 설계 기준을 복원한 뒤 새 가정을 입력하세요.

JSON에는 해당 요청의 입력과 결과 상태, 근거 문구가 평문으로 들어갑니다. 메모와 세션 전체 이력을 포함하지 않습니다. 검토 가정은 CAD·BOM·생산 지시를 변경하거나 승인하지 않습니다. 해시는 기록과 판정의 일치 여부를 확인하는 용도입니다. 작성자 인증과 전자 서명은 지원하지 않습니다.

변경 분석의 **Artix 전압**에서 공차를 백분율로 입력합니다. 1.8 V에 ±5%를 적용하면 최악의 동작 여유는 +0.010 V이고 ±6%로 바꾸면 −0.008 V입니다. `POST /api/check`에서는 `{"state":{"supply":1.8,"tolerance":0.05}}`처럼 상대 비율을 사용합니다. 로컬 API의 Artix 입력 범위는 0~30 V와 0~100%이며 공차 생략 시 0%로 가정합니다. 주파수 조건, 과도 전압과 개별 보드 실측은 별도 확인해야 합니다.

**변경 분석 → 생산 대조 → BOM·배치 CSV 대조**에서 **연습용 CSV 채우기**를 누르거나 직접 두 파일을 선택합니다. 공개판은 CSV 합계 2 MiB, PCB 포함 합계 12 MiB, CSV 파일당 20,000개 참조, 행당 256열까지 지원합니다. 로컬 API 한도는 합계 50 MiB입니다. Qty·Quantity·Qnty·Count 중 하나가 있으면 DNP를 포함한 행별 설계 참조 개수와 대조합니다. 구매 수량이나 묶음 수량을 나타내는 열은 이 기준에 맞게 변환해야 합니다. 두 파일의 기판 ID, 판본, 조립 사양을 각각 입력합니다. 같은 조건이라면 복사 버튼을 사용할 수 있습니다. 원천 ID는 복사하지 않습니다. 대조하면 하단의 공개 사례는 접히고, 새 결과가 연습용인지 업로드한 자료인지 표시됩니다. 차이별 열람 확인은 승인 상태를 변경하지 않습니다. 한 항목이라도 다르면 비교를 중지합니다. 두 파일이 같은 내보내기에서 왔다면 동일한 원천 ID를 사용합니다. 원천을 모르면 비워 두세요. 이때도 파일 차이는 확인하며 원천 수는 미확인으로 남습니다. 최근 대조 결과는 탭에서만 유지되며 전체 JSON을 내려받을 수 있습니다. 입력한 사양과 원천 ID의 진위는 사용자가 확인해야 합니다.

**수량 불일치 예제 → 파일 대조 실행**으로 합성 실습을 실행합니다. 이전 BOM 3개 중 R28이 현재 참조 목록에서 빠졌고 수량은 3개로 남아 있습니다. 배치·PCB에도 R28이 남아 있습니다. 각 파일의 행 번호와 가설을 확인하고 **검토·인계에서 보기**로 이동하세요. 실제 발주서, 장비 프로그램, AOI 목록은 자동으로 읽지 않습니다. 적용되는 자료만 담당자가 확인하세요.

- **수량 원인 추적**에서 이전 BOM CSV와 현재 KiCad PCB를 각각 추가할 수 있습니다. 이전 BOM은 같은 기판·사양의 다른 판본이어야 합니다. 판본의 선후 관계는 입력자가 지정합니다. 현재 PCB는 현 판본과 공통 참조가 필요합니다. 참조 재번호 부여와 동일 참조 재사용은 수동 검토 대상입니다.
- 수량 열이 있는 현재 행에서 차이가 날 때만 추적합니다. 이전 행이 여러 행으로 분리됐거나 대응이 모호하면 삭제로 단정하지 않습니다. 이전 BOM이 없을 때 변경 시점은 미확정입니다. 원천 수는 현재 BOM과 배치의 ID만 셉니다.
- JSON의 `traces`에는 행별 수량 차이, 참조별 원문 위치, 관찰과 가설이 들어갑니다. `reviews`는 자료별로 해당 BOM 행과 담당 역할, 조치를 묶습니다. `cause_status`는 항상 `unconfirmed`입니다. 승인된 변경 이력 확인과 원본 수정은 별도 절차입니다. [검증 결과](reports/RESULTS.md#수량-불일치-추적)

[시험용 CSV](data/production-demo)를 사용하려면 두 파일 모두 기판 `testboard`, 판본 `v1`, 사양 `base`, 원천 `export1`을 입력하세요. 총수량은 1개씩이지만 배치 파일에서 R1이 빠지고 미실장 R2가 들어 있어 두 건의 차이가 표시됩니다. 이 예시는 합성 자료입니다. 다음 명령으로 같은 비교를 실행할 수 있습니다.

```sh
curl -fsS http://127.0.0.1:7316/api/production \
  -F 'bom=@data/production-demo/bom.csv' \
  -F 'placement=@data/production-demo/placement.csv' \
  -F 'binding=<data/production-demo/binding.json'
```

### 새 기판과 데이터시트로 검토하기

공개판은 브라우저에서 PCB 두 파일 합계 12 MiB, 텍스트 PDF 한 개 10 MiB까지 처리합니다. 로컬 기판 개정 비교 API는 두 기판을 차례로 읽으며 파일당 50 MiB까지 처리합니다. 다른 업로드는 요청당 합계 50 MiB입니다. 공개판의 PDF.js는 지정한 한 페이지의 수평 텍스트와 VCC 열 위치를 비교합니다. 스캔·회전·복합 머리글의 지원 범위는 제한적입니다. 브라우저의 Tesseract가 VCC 상한 또는 보조 전원 행의 두 경계값을 대조합니다. 별도 VLM 대조는 로컬판에서 선택하세요. 업로드한 기판은 변경 분석에만 쓰이며 기본 도면을 교체하지 않습니다.

**변경 분석 → C26 기판 개정 → 기판 파일 두 개 비교**에서 같은 설계의 KiCad PCB 판본 두 개를 선택합니다. KiCad 5의 module과 최신 footprint 형식을 읽습니다. 공통 UUID 또는 tstamp와 심볼 경로가 맞아야 연결합니다. 경로 누락은 양쪽에서 제외하고 별도 표시합니다. ID 재발급은 추가·삭제 후보로 표시하므로 실물 변경과 구분하세요. 변경된 필드의 전후 값과 원문 행, 재계산·재사용·폐기한 검사를 표시합니다. 전체 실행과의 대조도 포함합니다. 이 기능은 BOM·실장·스텐실·전기 검사의 입력을 비교합니다. 실제 제조 파일 재발행이나 부품 적합성은 별도 확인해야 합니다.

**변경 분석 → Artix 전압**에서 2.2 V와 공차 0%로 재검증한 후 **적용 근거 확인**에서 판정에 사용한 표를 확인합니다. **데이터시트 원문 보기**는 원문 PDF를 새 탭에서 엽니다. 별도 파일을 검증하려면 **새 PDF 불러와 대조**를 엽니다. [Winbond 원본](https://www.mouser.com/datasheet/2/949/w25q32jw_spi_revf_09042018-1489621.pdf)의 PDF 58쪽(인쇄 57쪽)을 지정합니다. 9.2절의 동작 상한 후보는 1.95 V이며 여유는 −0.25 V입니다. 원문 제목과 행 좌표를 확인하세요. 다른 PDF도 시험할 수 있습니다. 비교 결과는 대체 승인이나 현재 보드 규칙에 자동 반영되지 않습니다.

**판독 대조**에서 PDF 텍스트와 Tesseract가 읽은 숫자, 셀 이미지와 좌표를 확인합니다. 로컬판에서 **로컬 VLM 추가 대조**를 선택하면 같은 이미지를 SmolVLM에 전달합니다. 결과가 다르거나 요청한 판독이 빠지면 전압 여유 계산을 보류합니다. 판독 일치는 숫자 문자열의 일치만 의미합니다. 단위는 원문 표에서 가져옵니다. 셀과 단위가 올바른지 원문에서 확인하세요.

기본 Docker 이미지에는 Tesseract가 포함됩니다. VLM을 사용하려면 아래 실험 환경에서 모델을 준비하고 `BUILDSET_VISION_DIR`을 설정한 터미널에서 로컬 API를 시작하세요. 기본 이미지에서 VLM을 요청하면 해당 판독이 실행 불가로 표시되며 검토 상태가 유지됩니다. 외부 추론 API로 전송하지 않습니다.

이 기능은 텍스트가 포함된 한 페이지에서 영어 표 제목과 VCC 행, 열 머리글이 연결되는 형식을 지원합니다. 스캔 이미지, 페이지를 넘는 표, 복수의 동작 범위와 누락된 조건은 검토가 필요합니다. 전체 페이지 OCR은 별도 후보로 남습니다. VCC 동작 상한을 대조할 때는 표의 MAX 셀 하나를 잘라 OCR과 비교합니다. 주파수 및 각주가 실물에 적용되는지는 검토자가 확인해야 합니다.

로컬 **근거 검색**의 기본 선택은 현재 기판의 RRF와 회로 연결입니다. `R26의 풀업 저항값은 왜 문제가 되는가?`를 검색해 보세요. **검색 순위 확인**을 열면 BM25·SVD의 순위와 RRF 1위, 정확한 ID를 우선한 두 후보를 볼 수 있습니다. 후보만 보는 모드와 전체 사례 Hybrid 검색으로 전환할 수 있습니다. 이 화면의 출처는 원본 설계입니다. 세션에서 변경한 실장 가정이나 수정 BOM의 검증 결과는 설계 검토에서 확인합니다.

## Docker로 실행

Docker Compose v2와 Linux 컨테이너가 필요합니다. GitHub Actions의 macOS ARM64에서 Python과 Node를 실행했습니다. Apple Silicon에서 Docker Desktop 실행은 미검증입니다. Linux amd64에서 실행을 확인했습니다.

```sh
docker compose up --build -d --wait
curl -fsS http://127.0.0.1:7316/api/health
```

브라우저에서 http://127.0.0.1:7316 을 엽니다. API 문서는 /docs 에 있습니다. 포트 충돌 시 BUILDSET_PORT로 변경합니다. 종료는 `docker compose down`입니다. Git 체크아웃에서 빌드할 때 `BUILD_SHA=$(git rev-parse HEAD)`를 환경변수로 내보내면 상태 응답에 포함됩니다.

## 처음 설치한 환경의 검증

[독립 재현 안내](docs/REPRODUCE.md)에 따라 가상환경과 개발 패키지를 준비합니다. `python -m scripts.reproduce --fetch`는 공개 보드 24쌍을 다시 계산합니다. `--full`을 추가하면 생략되는 검사 없이 PDF·기판 원본, Node, API 및 Chromium 검사를 실행합니다. 외부 추론 API 키가 필요 없습니다.

## 개발 및 실습

전체 개발 환경에는 Python 3.12, Node.js 22 이상, Tesseract 영어 데이터가 필요합니다. [01 표 구조 복원, 02 저항 조건, 03 판독 대조, 04 CAD 연결, 05 문서 계보, 06 BusReach, 07 AltLimit, 08 변경 전파, 09 근거 검색, 10 사건 평가, 11 검토 이력](docs/LABS.md)의 단위 테스트는 Python과 pytest로 실행할 수 있습니다. `resolve_instance`, `match_footprint`, `trace_path`는 원본 분석 API에, `check_limits`는 로컬 전압 검사 API에, `affected_checks`는 기판 개정 비교 API에 연결했습니다. `fuse_ranks`와 `rank_evidence`는 현재 기판의 RRF 검색에 연결했습니다. `score_bundle`과 `audit_split`은 사건 집계와 평가 분할 검사에 사용합니다. 실장 가정 적용과 이력 재실행은 `apply_review`와 `replay_snapshot`을 호출합니다. PDF 정격 대조는 `align_cells`와 `inherit_headers`를 호출합니다. 저항 조건 대조와 풀업 검사는 `parse_quantity`와 `parse_guard`를 사용합니다. PDF의 VCC 동작 상한 판독은 `reconcile_readings`로 대조합니다. 문서 계보와 생산 대조는 `validate_edges`, `group_lineage`를 사용합니다. 11개 과제의 18개 함수를 모두 기본 회귀 검사에서 실행합니다. 기존 명령의 `--lab` 옵션도 지원합니다.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
export PYTHONPATH=.
python -m pytest -q tests/test_table.py tests/test_units.py tests/test_reading.py tests/test_identity.py tests/test_graph.py tests/test_paths.py tests/test_limits.py tests/test_impact.py tests/test_retrieval.py tests/test_eval.py tests/test_review.py
python -m lab.run 01
python -m lab.run 02
python -m lab.run 03
python -m lab.run 04
python -m lab.run 05
python -m lab.run 06
python -m lab.run 07
python -m lab.run 08
python -m lab.run 09
python -m lab.run 10
python -m lab.run 11
python -m scripts.verify_review
python -m scripts.verify_events
python -m scripts.verify_fusion
```

기본 회귀와 애플리케이션 실행은 다음 명령을 사용합니다.

```sh
python -m pytest -q
node --test tests/*.test.mjs
python -m playwright install chromium
python tests/workstation.py
python -m uvicorn buildset.api:app --host 127.0.0.1 --port 7316
```

원본이 없으면 해당 파일에 의존하는 통합 테스트를 건너뜁니다. 브라우저 테스트는 FastAPI 연결판과 API 없는 정적판을 별도로 실행합니다. 공개 주소의 실제 브라우저 클릭 시험과는 구분합니다.

## 원본 문서에서 판정까지

아래 명령은 저장소 루트에서 실행합니다. [원본 명세](data/sources.json)에서 25개 파일을 받아 SHA-256이 다른 경우 중단합니다. 네트워크 없이도 미리 추출한 facts.json으로 기본 검토가 가능합니다. 이미 실행 중인 서버는 새 추출물 반영 후 다시 시작합니다.

```sh
export PYTHONPATH=.
python scripts/prepare.py --fetch
python -m pytest -q tests/test_runtime.py tests/test_revisions.py
python -m scripts.verify_impact
curl -fsS http://127.0.0.1:7316/api/impact -F before=@raw/gg2pcb -F after=@raw/gfixpcb
curl -fsS http://127.0.0.1:7316/api/analyze \
 -F schematic=@raw/gateAkicad_sch -F pcb=@raw/gateAkicad_pcb \
 -F bom=@data/what-if.csv -F datasheet=@raw/g3 -F 'binding=<data/binding.json'
```

위의 `/api/analyze` 경로는 단일 시트의 명시적 부품 매핑과 영어 데이터시트의 단일 저항 하한(초과 또는 이상)에 한정됩니다. 다른 설계에서는 binding의 프로젝트, 핀 연결을 확인할 소자·커넥터·저항, 레일, 소자명, PDF 페이지를 지정합니다. 바인딩이 모호하면 422를 반환합니다. BOM 값과 설계값을 각각 돌려줍니다. R26은 within, R27은 excluded가 기대값입니다.

각 원본 분석 결과의 `records[].busreach`는 같은 넷에서 확인한 핀 경로 `path`, BOM에 실장으로 명시된 분기 `branches`, 실장 여부가 비어 있는 분기 `unknown_branches`를 구분합니다. 미실장 분기는 반환하지 않습니다. 실장 미상인 경우 저항값 판정은 장착을 가정한 위험입니다. `binding.stop`에 검토 범위 내 추가 전원과 접지 넷을 지정하세요. `rail`과 GND는 기본 제외합니다. 정적 공개판은 기존 브라우저용 규칙을 사용합니다.

|경로|입력 및 결과|
|---|---|
|POST /api/documents/pcb, sch, bom, pdf|형식에 맞는 파일 바이트를 요청 본문에 전송합니다. PDF는 page, query, ocr=true로 텍스트·위치·OCR을 확인합니다. `/api/documents/pdf?page=58&supply=2.2&tolerance=0`의 observations.vcc_table은 근거와 상태를 반환합니다. 공급 전압을 지정하면 MAX 셀 판독을 대조합니다. `vlm=true`로 로컬 모델을 추가합니다. readings.decision이 accept일 때만 comparison.margins에 여유가 포함됩니다.|
|POST /api/analyze|위의 4개 문서와 검토 범위를 multipart로 전송합니다.|
|POST /api/reviews/apply|프로젝트, 적용 사양, 근거와 실장 가정을 받아 검토 기록과 판정을 반환합니다. [형식과 실행 예](docs/LABS.md#11-피드백-환류--범위-보존--이벤트-모델)|
|POST /api/reviews/replay|저장한 record와 대상 variant를 받아 전체 검사를 다시 실행합니다. 사양 불일치, 만료, 원본·규칙 또는 판정 차이는 409로 보류합니다.|
|POST /api/resistance|`{"quote":"higher than 50kΩ","notation":"0.05 MΩ"}`의 meets는 false입니다. true는 충족, null은 판정 보류입니다. reusable은 Ω 수치로 저장할 때 정밀도를 보존할 수 있는지 표시합니다.|
|POST /api/check|state와 선택 항목 before를 JSON으로 보냅니다. voltage_event에 해당 전압 충돌 사건 수와 영향 위치, 미확인 위치가 반환됩니다.|
|POST /api/evaluate|학습·평가 분할을 검사하고 사건별·위치별 정밀도, 재현율, F1을 반환합니다. 아래 예시를 참고하세요.|
|POST /api/lineage|origins와 edges를 JSON으로 보냅니다. 유효성, 직접 원천 수 및 그룹별 문서 목록을 반환합니다. [실습 입력](lab/cases/05.json)|
|POST /api/production|현재 CSV 두 개(bom, placement)와 binding을 multipart로 전송합니다. 선택 파일 previous, pcb를 보내면 binding에도 같은 이름의 기판·판본·사양 정보를 추가합니다. 추적 실행 실패는 503입니다. 원천 수와 참조번호별 차이, 각 파일의 SHA-256을 반환합니다. 사양 불일치는 409, 입력 형식 오류는 422입니다.|
|GET /api/graph|범위별 식별자, 패드, 넷, 원천, 이력과 조건을 조회합니다.|
|GET /api/search?q=R26|BM25, 저차원 SVD 또는 hybrid 검색과 선택적 1단계 그래프 확장 및 추출형 답변입니다.|
|GET /api/search?q=R26&method=rrf|현재 기판에서 RRF 검색을 수행합니다. graph=false로 연결 검토 전의 후보를 확인합니다. scope는 현재 프로젝트명 또는 Rev A를 받습니다. 다른 판본은 근거 부족으로 반환합니다.|

## 사건 단위 평가

**변경 분석 → Artix 전압**에서 입력 조건에 따른 충돌 사건 수와 영향 위치 수를 함께 확인합니다. 네 위치가 한 변경에서 유래한 사례입니다. 실제 고장이나 출하 이력을 확정하는 수치는 아닙니다.

평가 API는 사용자가 제공한 정답과 예측을 비교합니다. 다음 예시는 서로 다른 프로젝트를 분리한 가상 입력입니다.

```sh
curl -fsS http://127.0.0.1:7316/api/evaluate -H 'Content-Type: application/json' -d '{
  "train": [{"project":"A","event":"A-01"}],
  "test": [{"project":"B","event":"B-01","revision":"2","expected":["X1","X2"],"predicted":["X1"]}]
}'
```

이 예시에서 사건은 검출됐지만 영향 위치 한 곳이 빠졌습니다. 사건 F1은 1, 위치 F1은 2/3입니다. 기본값 `split_unit=project`에서는 프로젝트와 사건이 모두 겹치지 않아야 합니다. `split_unit=event`는 동일 프로젝트 내 별도 사건 비교를 허용합니다. 분할이 비었거나 누출이 있으면 `valid=false`와 `metrics=null`을 반환합니다. 같은 원인은 판본이 바뀌어도 같은 전역 사건 ID를 부여해야 합니다. 식별자 앞뒤 공백을 제거하고 대소문자는 구분합니다. [평가 규칙](docs/LABS.md)과 [재현 결과](reports/events.json)를 참고하세요.

## 실험 재현

기본 실행에는 외부 모델 API 키가 필요 없습니다. 비전·검색 모델 실험은 로컬 전용입니다. 모델 가중치는 약 0.7 GB입니다. Linux CPU 환경에서는 PyTorch의 CPU 빌드를 먼저 설치하세요. macOS에서는 기본 PyTorch 휠을 사용합니다. 원본을 먼저 받으세요.

```sh
export PYTHONPATH=.
python -m pip install -r requirements-model.txt
python scripts/models.py
export BUILDSET_VISION_DIR="$PWD/raw/models/vision"
python -m scripts.verify_readings
python scripts/vision.py
python scripts/retrieve.py
node scripts/measure.mjs
python scripts/report.py
python scripts/live.py https://buildset-workstation.ykh13571.chatgpt.site
```

인식 실험은 라벨을 이용한 위치 상한 시험을 따로 표시합니다. 원시 결과와 새 실행의 성능값은 하드웨어에 따라 달라집니다. [출처 고지](web/NOTICE.txt)를 확인하세요.

## 릴리스 확인

[Actions](https://github.com/sokldjs554/BuildSet/actions/workflows/ci.yml)에서 Linux와 macOS ARM64 결과를 확인할 수 있습니다. [배포 메타데이터](https://buildset-workstation.ykh13571.chatgpt.site/version.json)의 commit은 GitHub 원본 SHA입니다. Sites의 배포 저장소에는 정적 산출물과 메타데이터만 커밋하므로 별도 SHA가 생깁니다. 위의 live.py는 웹 자산 전체의 바이트와 현재 Git SHA를 대조합니다. 판본별 자료는 [실험 기록](reports/RESULTS.md)과 [사용자 평가 절차](docs/USER_STUDY.md)에 있습니다.
