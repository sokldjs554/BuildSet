# BuildSet 심층 기술 검증 6종

[집계 JSON](deep/summary.json) · [공개 자료의 URL과 SHA-256](../data/deep.json) · [집계 코드](../scripts/deep_summary.py) · [기존 실규모 검증](SCALE.md)

가장 의미 있는 결과는 구형 KiCad 사용자 속성에만 남은 변경 15건을 찾아낸 것이다. 단순 수량 검사에서는 Preflight와 동률이었다. 단일 신호에서 저항값을 찾는 문제는 두 번의 텍스트 검색으로도 풀렸다. 이 결과만으로 Graph RAG나 VLM을 기본으로 둘 이유는 부족하다.

공개 자료로 실패를 분석하고 같은 자료로 수정 효과를 확인했다. 답을 본 뒤 수정한 개발용 회귀 시험이다. 독립적인 블라인드 성적, 전기적 승인, 양산 불량률을 뜻하지 않는다. 참가자 기록과 유료 API를 사용하지 않았다. 같은 설계에서 나온 여러 위치와 여러 주입 조건을 독립 사건으로 세지 않았다.

## 1. OCR과 소형 VLM

[판독 원문과 이미지 해시](deep/vision.json) · [실행 코드](../scripts/deep_vision.py)

| 처리 | 상한값 정확 일치 | 판독 시간 중앙값 |
|---|---:|---:|
| Tesseract 행 + 엄격한 단위 패턴 | 1/8 | 183.90 ms |
| 같은 OCR 출력에서 구분선과 Vv 허용 | 8/8 | 위 출력 재사용 |
| SmolVLM 행 질의 | 0/8 | 2337.60 ms |
| Tesseract 최댓값 셀 | 8/8 | 126.50 ms |
| SmolVLM 최댓값 셀 | 8/8 | 2113.95 ms |

같은 영역의 두 판독기에 동일한 PNG를 제공했다. 페이지 번호를 지정했고 정답 숫자나 좌표로 자르지 않았다. 네이티브 PDF의 글자 위치로 영역을 구했다. 스캔 전용 PDF의 자동 위치 탐지는 평가하지 않았다. 행 질의와 셀 전사는 프롬프트도 달라서 차이 전체를 이미지 크기로 설명할 수 없다. 숫자 문자열을 그대로 비교했다. 8개 상한은 3.6 V와 5.5 V 두 값에 집중돼 있다.

- ST 원문 상한 3.6 V를 행 질의에서 120 V로 답했다. 긴 행을 512픽셀 입력으로 줄이면서 글자가 작아지고 다른 수치가 함께 들어간다. 셀 분리 후 이 사례는 해소됐다. OCR은 같은 행에 이미 3.6을 출력했다. 주된 실패 지점은 표 구분선과 잘못 읽은 단위였다.
- 기존 Winbond 58쪽 두 셀과 TXB0108 17쪽을 다시 확인했다. TXB0108의 50은 여백 3 pt에서 OCR이 50!로, 0.5 pt에서 5O로 읽었다. 인접 문자를 더 넣지 않고 흰 테두리 10픽셀을 덧붙여 세 필드 모두 세 판독이 일치했다. 첫 실패도 보존했다. 이 보정은 실험 옵션이다.
- Linux CPU, PyTorch 3스레드, SmolVLM-256M-Instruct 로컬 가중치, Tesseract 영문 PSM 6, 3배 렌더링을 사용했다. 전체 판독 프로세스 최대 RSS 1,924,344 KiB. 시간은 모델 초기화가 포함될 수 있는 단회 관측으로 렌더링은 제외했다. 다른 검사와 자원을 공유했다. 운영 처리량으로 환산하지 않는다.
- 판독끼리 충돌하면 검토로 남긴다. 세 판독은 한 원문의 관측이다. 이 시험에서 셀 VLM이 OCR보다 더 맞힌 항목은 없다.

## 2. 새 제조사와 레이아웃

[페이지별 검출 및 원문 좌표](deep/layout.json) · [추출기](../buildset/supply.py)

먼저 Bosch BME280 8쪽, ST LIS3DH 12쪽, ADI ADXL345 4쪽, Microchip MCP9808 3쪽, Sensirion SHT3x 6쪽을 사용했다. 추가로 LIS2DH12 12쪽, ADXL375 3쪽, BMP280 7쪽, TI TMP117 5쪽을 시험했다. 추가 수집 중 Sensirion SHT4x 링크는 HTTP 404로 제외했다.

9개 PDF 408쪽을 두 번 훑었다. 기존 VCC 전용 추출기는 지정한 9쪽에서 모두 앵커를 찾지 못했다. 첫 좌표 기반 구현은 단일 공급 범위 6/8을 추출했다. ADXL375의 헤더와 행은 223 pt 떨어져 있어 210 pt 제한을 넘었다. BMP280은 Sensor supply voltage와 Parameter specification 표제를 썼다. 헤더 범위와 표제 처리를 수정하자 8/8의 최솟값과 최댓값이 일치했다. 다른 페이지에 추가 단일 후보는 없었다. 모든 페이지의 모든 전원 항목을 별도로 전수 라벨링한 결과는 아니다.

TMP117의 절대최대 6 V와 권장 범위를 분리했다. 권장 범위는 −55~150°C에서 1.8~5.5 V, −55~70°C에서 1.7~5.5 V다. 온도 조건이 없으면 두 행과 좌표를 남기고 검토를 요청한다. 자동 전압 비교에 넣지 않는다. 로컬 API의 `POST /api/documents/pdf?page=5`에서 기존 VCC 기준점이 없을 때 `observations.supply_candidate`를 반환한다.

## 3. 근거 그래프와 검색

[32개 질의와 인용 경로](deep/graph.json) · [검색기](../buildset/board_graph.py)

SparkFun BME280과 OLED, Adafruit BME280, LIS3DH, MCP9808의 공개 EAGLE 보드와 회로도를 같은 커밋끼리 연결했다. 신호명과 프로젝트 범위를 주고 저항 참조번호와 표기값을 찾았다. 전 방식에 인용 두 개, 같은 문서 집합과 답 검증기를 적용했다.

| 방식 | 두 출처를 찾아 정답 반환 | 답 보류 대조군 |
|---|---:|---:|
| BM25 + 저차원 SVD 순위 결합 | 3/17 | 15/15 |
| 신호 원문 고정 후 나머지 검색 | 7/17 | 15/15 |
| 신호 원문의 저항 번호로 2차 텍스트 조회 | 17/17 | 15/15 |
| 신호·패드·부품 관계 탐색 | 17/17 | 15/15 |

첫 검색은 신호와 관계없는 부품의 값 문서를 함께 골랐다. 정확한 식별자가 있는 경우 2차 텍스트 조회도 충분했다. 범위 오류 5건, 없는 신호 5건, 저항이 없거나 여럿인 신호 5건은 보류했다. 공통 검증기가 양쪽 자료의 관계와 값 일치를 확인하므로 보류 성적을 검색기 단독 성능으로 볼 수 없다. 추출형 Graph RAG의 근거 검색 단계까지 검증했다. 자유문장 생성과 복잡한 한글 질의는 별도 평가가 필요하다.

## 4. 조건부 BusReach와 AltLimit

[조건별 입력과 출력](deep/circuit.json) · [구현](../buildset/conditional.py)

- 실제 패드 8경로에 도통, 차단, 도통 미상, 미실장, 실장 미상의 5조건을 적용했다. 같은 넷과 직결 분기만 보는 기준은 16/40, 명시적 핀쌍을 따라가는 탐색은 40/40이었다. 전원과 접지는 중간 신호로 통과하지 않는다. 불명확한 스위치를 닫아야 도달하는 경로는 검토로 돌린다. 실장과 채널 상태는 실험 입력이다. MOSFET의 실제 바이어스나 파형을 시뮬레이션하지 않았다.
- 주전원 범위만 비교하면 5/14, I/O 전원과 리플을 더하면 14/14였다. ST 주전원 1.8 V ±5%의 하한은 1.71 V다. 독립 I/O 상한은 1.81 V이고 1.82 V는 10 mV 초과다. ADXL345의 I/O 상한은 VS, BME280 리플 상한은 50 mVpp다. 주전원 표는 추출했고 상대식은 해당 원문에서 사람이 옮긴 시험 조건이다. 공유 전원처럼 오차가 연동되는 회로에는 이 독립 최악 조건을 그대로 적용할 수 없다.
- 기준 구현이 모르는 상태를 차단으로 매핑하고 주전원 검사는 해당 범위 내 여부로 채점했다. 두 실험은 확장된 요구사항에 대한 적용 범위 검사다.

## 5. 개정과 생산 자료

[5개 판본, 미결 내역, MicroDuck 대조](deep/history.json) · [변경 관리](../buildset/ledger.py)

- Antmicro Artix DC-SCM의 판본당 풋프린트 546개를 파싱했다. 첫 두 판본에서 기존 비교가 J9의 심볼 경로 변경 때문에 멈췄다. 이후 전환에서도 경로 변경 76개가 나타났다. 이력 모듈은 해당 항목의 연결을 보류하고 새 판본 쪽을 다시 계산한다. 경로 자체가 없는 2개는 매번 계산 범위에서 제외한다.
- 첫 전환에서 기본 속성만 보면 연결된 검사 변경이 0건이다. 사용자 DNP 필드 44개가 29개로 줄었다. TP 13개와 MP 2개에서 4종씩 60개 검토 항목이 생성됐다. 사용자 필드와 KiCad 기본 실장 플래그를 구분한다. 로컬 두 판본 비교는 `POST /api/impact?track_properties=true`로 선택할 수 있다. 두 판본 API는 경로 불일치 시 기존처럼 중단하며 항목별 격리는 이력 모듈에 적용된다.
- 네 전환 모두 전체 계산과 선택 결과가 일치했다. 새 판본 기준 8,704개 중 8,182개를 재사용할 수 있고 522개를 다시 계산했다. 삭제에 따른 캐시 폐기 4개는 별도다. 감사 실행은 전체 계산도 수행하므로 실제 시간 절감률을 뜻하지 않는다. 파싱은 판본당 5.70~9.27초였다.
- 마지막 두 판본의 신규 변경은 0개였지만 검토 완료 증빙을 넣지 않은 실험에서는 538개가 남았다. 연결 검토 320개와 생산·전기 입력 검토 218개다. 중복 포인트가 있는 검토 작업 수로 실제 설계 오류 건수가 아니다. BOM·배치·스텐실·전기 검사 입력의 일치를 검증했다. 실제 스텐실 제조 파일까지 대조하지 않았다.
- MicroDuck 두 개정과 base/full 사양의 BOM·배치 파일 8개를 대조했다. R3가 100k에서 10k로 바뀌며 제조사 부품번호도 바뀌었다. BOM 13행, 배치 base 15행과 full 22행에서 찾았다. 동일 판본 4쌍은 일치했고, 이전 BOM 또는 이전 배치를 의도적으로 섞은 네 조합에서만 R3 값 차이가 나타났다. 한 변경 사건으로 해석한다. 실제 출하 사고나 독립 자료 4건으로 해석할 근거는 없다.

## 6. 동일 입력 비교

[전체 입력별 결과](deep/peers.json) · [실행 코드](../scripts/deep_peers.py)

| 동일 과제 | 비교 대상 | 기존 BuildSet | 확장 구현 |
|---|---:|---:|---:|
| LibreVNA 수량 불일치 유무 | KiCad Preflight CLI 81/81 | 81/81 | 동일 |
| 저항 표기와 보류 | DeepERC resistance_ohms 12/18 | 13/18 | 18/18 |
| 실장 대상 BOM 포함 여부 | KiCAD Prism is_fitted 12/14 | 6/14 | 14/14 |

Preflight에는 원본 BOM과 각 그룹 수량만 1씩 늘린 80개를 넣었다. BuildSet은 같은 BOM에 배치 자료도 입력받지만 수량은 참조 목록으로만 검사한다. 기존과 동률이고 80개 변이는 한 BOM에서 파생됐다. 나머지 비교는 해시를 확인한 두 프로젝트의 순수 함수만 실행했다. 애플리케이션 전체의 비교가 아니다.

저항은 소수 쉼표와 패키지 접두어, 실장은 대체 열 이름에서 기존 구현이 놓쳤다. 별도 가져오기 모듈에서 이를 처리했다. R0402 단독 표기, 불명확한 구분자, 모순된 실장 표기를 보류하는 자체 채점 기준이 포함된다. Prism은 불리언만 반환하며 보류 2건을 제외하면 12/12다. DeepERC의 일반 표기 규약도 다르다. 이 자료에 맞춘 결과로 제품 우열을 주장할 수 없다.

## 재현과 범위

Python 3.12, Node, Tesseract 영어 모델을 사용했다. 저장소 루트에서 실행한다. 외부 파일 해시가 달라지면 원문을 다시 확인한다. 모델과 비교 도구는 로컬에 준비한 경우만 실행한다. 원본 자료 및 외부 구현 코드는 저장소에 복제하지 않았다.

```bash
export PYTHONPATH=. DEEP_RAW=raw/deep OPENBLAS_NUM_THREADS=1
python -m pip install -r requirements-dev.txt
python -m scripts.deep_inputs --fetch
mkdir -p raw/results
for task in layout graph circuit history; do
  python -m scripts.deep_$task > raw/results/$task.json
done
python -m pip install -r requirements-model.txt
python -c 'from scripts.models import fetch,repos; fetch(("vision",repos["vision"]))'
python -c 'from scripts.prepare import raw; raw("z1"); raw("g3")' --fetch
export BUILDSET_VISION_DIR=raw/models/vision HF_HUB_OFFLINE=1
python -m scripts.deep_vision > raw/results/vision.json
git clone https://github.com/RakTikoo/kicad-preflight.git raw/preflight
git -C raw/preflight checkout 36df0c13f5ac6b8761fa1773bba6169271397e38
python -m scripts.deep_peers raw/preflight > raw/results/peers.json
python -m scripts.deep_summary raw/results
python -m scripts.deep_summary
python -m pytest -q tests/test_deep.py
```

마지막 두 집계는 각각 재실행과 저장된 관측값을 읽는다. 측정 시간과 메모리는 기기에 따라 달라진다. CI는 외부 다운로드 없이 고정 결과 집계와 소형 회귀 시험을 실행한다. 전체 코퍼스 재생에는 별도 내려받기가 필요하다. 로컬 API에 연결한 두 기능 외에 새 경로 탐색, 조건 검사, 그래프, 이력 관리, 가져오기 프로필은 Python 모듈과 실행 스크립트에서 사용한다. 공개 Workstation에는 아직 배포하지 않았다.
