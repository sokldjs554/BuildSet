# 심층 검증을 Workstation에서 실행하기

[공개 검증 화면](https://buildset-workstation.ykh13571.chatgpt.site/#deep) · [평가 참여](https://buildset-workstation.ykh13571.chatgpt.site/#study) · [자료 분리 규칙](TRANSFER_PROTOCOL.md) · [선행 실험](DEEP.md)

## 직접 확인할 수 있는 변화

| 화면 | 조작 | 확인할 결과 |
|---|---|---|
| 조건부 경로 | SparkFun BME280의 U1.P$3에서 SJ1.2까지 R1 실장 상태와 점퍼 도통을 변경 | 실장과 도통이 모두 알려진 경우만 연결을 확정한다. 차단과 정보 부족을 구분한다. |
| 신호 추적 | Grand Central의 D13 선택 | R2의 패드 8에서 G$1을 거쳐 패드 1로 연결되는 N$1을 표시한다. 패키지 전체의 나머지 넷 7개도 구분해 표시한다. |
| 전원 한계 | LIS3DH에서 주전원 1.8 V ±5%, I/O 1.82 V를 1.81 V로 낮춘 뒤 삭제 | 상한 여유가 −10 mV에서 0으로 바뀐다. 빈 입력은 보류한다. |
| 생산 판본 | MicroDuck Full의 수정 BOM과 이전 배치를 비교한 뒤 두 판본을 맞춤 | 불일치 위치로 BOM 13행, 배치 22행을 제시한다. 같은 판본으로 바꾸면 충돌이 해소된다. |
| BOM 표기 | DNP 열에 NO, Do not place 열에 yes를 입력한 뒤 두 값을 일치시킴 | 모순을 검토로 남기고 해소되면 실장용 BOM 포함 여부를 계산한다. 실제 생산 사양에는 반영하지 않는다. |
| 연속 개정 추적 | 같은 프로젝트와 조립 사양의 PCB 2~5개를 순서대로 입력 | 경로 단절을 보류하고 사용자 DNP 변경과 미결 검토 목록을 판본 해시와 함께 저장한다. |

공개판은 탭에서 직접 계산한다. 서버판의 같은 화면은 `POST /api/workbench`를 호출한다. 16개 보드에서 추출한 신호·부품·패드·라이브러리 핀 정보, 세 전원 제약식과 MicroDuck 두 사양의 원문 행을 사용한다. [원문과 해시](../web/workbench.json)에 정답은 넣지 않았다. 새 EAGLE 프로젝트는 현재 자료 생성 단계에서 추가한다. 임의의 EAGLE 파일이나 임의의 자연어 질의를 직접 처리하는 기능은 제공하지 않는다.

경로 탐색 UI는 확인된 핀쌍 8개에 대해 가정을 변경한다. 정적판은 한 채널씩 계산하며 서버는 조건부 그래프를 사용한다. 새 KiCad 개정과 PDF는 별도로 열 수 있다. 공개판 PDF 판독은 텍스트 레이어와 표 좌표를 이용한다. [공개판의 숫자 셀 OCR](FINAL.md)은 브라우저에서 실행한다. 선택적 로컬 VLM은 서버판 전용이다. 판독이 일치해도 적용 조건이 남은 행은 자동 승인하지 않는다. 연속 개정 추적은 두 모드 모두 브라우저에서 처리하고 세션 닫기 전 미결 목록을 내보낼 수 있다.

## 신규 보드 홀드아웃

자료 선정과 채점 규칙은 `d2918d2`, 개발 결과와 검색 코드는 `2dad229`, 첫 홀드아웃 결과는 `c20731c`에 분리했다. [원본 URL과 SHA-256](../data/transfer.json), [개발 결과](transfer/dev.json), [첫 홀드아웃 결과](transfer/held.json)를 제공한다.

| 방법 | 개발 5개 보드 | 홀드아웃 6개 보드 |
|---|---:|---:|
| 신호명으로 BM25 1회 | 0/83 | 0/113 |
| 저항 번호를 다시 질의하고 참조당 후보 2개 유지 | 55/83 | 80/113 |
| 전체 텍스트를 참조번호로 대조 | 83/83 | 113/113 |
| 신호·부품 역색인 그래프 | 83/83 | 113/113 |

홀드아웃 PCB 신호 422개와 회로도 부품 658개를 읽었다. 회로도에서 작성한 양성 113건과 음성 261건을 검사했다. 각 방법의 음성 오탐과 보류는 0건이다. 같은 PCB에서 저항이 없는 신호를 먼저 거르는 공통 로직을 사용한다. BM25 1회는 참조번호가 빠진 질문으로 회로도 값 문서를 찾기 어렵다는 진단용 하한이다.

원인은 저항 어레이에 신호가 세 개 이상 연결되면 제한된 후보 수에서 근거가 잘리는 것이었다. 전체 식별자를 대조하는 방법도 전부 맞혔다. 그래프의 장점은 경로와 원문 위치를 직접 따라갈 수 있다는 점이다. 이 평가는 Graph RAG의 **추출형 근거 검색**을 측정한다. 생성형 답변이나 다른 회사의 설계에 대한 보편적 정확도를 증명하지 않는다. 분리한 프로젝트는 모두 Adafruit이고 일부 부품 라이브러리가 공유된다. 같은 CAD에서 나온 PCB와 회로도는 독립적인 설계 의도 근거로 세지 않는다.

## 저항 어레이 채널 후속 실험

패키지의 다른 넷 목록만으로는 같은 저항 소자의 반대편 핀을 알 수 없다. 회로도 부품의 library, deviceset, device가 가리키는 connect 항목을 PCB 패드와 연결하고 회로도 pinref에서 별도로 구한 두 단자의 넷과 비교했다.

| 방법 | 방향별 반대편 신호 집합 일치 |
|---|---:|
| 패키지의 다른 신호를 모두 반환 | 176/246 |
| 핀과 게이트를 연결 | 242/246 |
| 같은 패드와 같은 신호의 중복 기록만 병합 | 246/246 |

Circuit Playground Express에서 R2와 R6의 1번 패드가 3.3V에 중복 기록돼 있었다. 서로 다른 신호가 한 패드에 묶이면 보류한다. 123개 게이트를 양방향으로 센 회귀 시험이다. f06의 VSENSOR 양단이 같은 게이트 1개는 대상에서 제외하고 원자료에 남겼다. 기존 홀드아웃을 열어 본 뒤 수행했으므로 블라인드 점수와 분리한다.

[개선 전](transfer/gates-before.json) · [개선 후](transfer/gates.json) · [게이트 판독기](../buildset/gates.py)

## 용량과 판독 실패

- Artix DC-SCM PCB 5개는 각각 1,200만 개 이상의 토큰을 포함했다. 브라우저 파서가 이전 450만 토큰 제한에서 중단됐다. 원본 스캔과 메모리에 유지하는 항목의 제한을 분리하고 개정 비교와 무관한 그래픽을 건너뛰었다. 파일당 50 MiB 제한과 작업 시간 제한을 유지한다. 판본 누적 미결 수 72, 411, 538, 538과 검사별 집계가 [Python 결과](deep/history.json)에 일치하는지 검사한다.
- PDF.js가 Sensirion의 Units와 Comments를 하나로 합쳤다. 단위 열의 위치를 분리했다. 기존 VCC 로직이 Bosch의 다른 공급 기호에도 행 없음 상태를 반환해 보조 판독기가 실행되지 않던 문제를 수정했다. 신규 단일 범위 8개와 온도에 따라 두 행이 있는 TMP117을 검증 대상으로 유지한다.
- 상용 모델 비교의 입력 기준은 [8개 원문 행과 8개 셀](deep/vision.json)이다. [상용 모델 32건의 결과와 하한 검증](PAIRED.md)을 별도로 기록했다. [참여자 평가](../docs/USER_STUDY.md)는 비공개로 분리했다.

## 재현

Python 3.12와 Node 22 이상으로 저장소 루트에서 실행한다. 공개 자료를 내려받고 해시를 검사한다. 시험용 API 서버와 정적판을 메모리에서 각각 확인한다. E2E는 Chromium과 Tesseract 영어 모델이 필요하다.

```bash
export PYTHONPATH=. TRANSFER_RAW=raw/transfer DEEP_RAW=raw/deep OPENBLAS_NUM_THREADS=1
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
python -m scripts.deep_inputs --fetch
python -m scripts.transfer dev --fetch > raw/dev.json
python -m scripts.transfer held --fetch > raw/held.json
python -m scripts.workbench
python -m scripts.verify_gates
python -m pytest -q tests/test_workbench.py
node --test tests/series.test.mjs
python tests/workstation.py
```

`tests/test_workbench.py`는 생성 자료 재구축, 고정 결과와 재실행 대조, API 오류 처리, 서버와 브라우저 계산 1,012개 입력의 동등성을 확인한다. CI는 외부 자료를 요구하는 항목을 건너뛴다.
