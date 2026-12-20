# BuildSet 기술 검증 보고서

[Workstation](https://buildset-workstation.ykh13571.chatgpt.site) · [5분 시연](../docs/DEMO.md) · [공고 대응표](../docs/SECA.md) · [구현 실습](../docs/LABS.md) · [실험 14종](RESULTS.md)

검토자가 부품 하나를 바꾸면 어느 검사에 영향을 주고 어느 문서를 다시 확인해야 할까? BuildSet은 설계 개정, 조립 사양과 검토 가정을 구분하고, 바뀐 판정과 남은 확인 사항을 원문에 연결한다. 예를 들어 R27만 미실장으로 가정하면 SDA 분기의 검사를 제외해도 SCL의 R26과 실물 증빙은 남는다.

## 판정이 만들어지는 과정

1. 프로젝트·시트 경로·심볼·풋프린트를 연결한다. 참조번호가 같아도 보드가 다르거나 식별자가 중복되면 자동 병합을 중단한다. [CAD 식별](../lab/identity.py) · [신호 조회](../buildset/network.py)
2. 넷과 패드를 잇고 실장·채널 조건을 적용한다. 전원 분기와 신호 경로를 구분한다. 패키지에 접속한 넷 목록만으로 저항 어레이 내부를 연결하지 않는다. [조건부 탐색](../buildset/conditional.py) · [채널 평가](WORKSTATION.md)
3. PDF에서 표 제목, 단위, 조건, MIN/MAX 열을 연결하고 숫자 셀을 별도로 읽는다. 같은 영역을 두 번 판독해도 원천은 하나다. 전원 공차의 최악값을 적용하고 정상 동작 한계와 절대최대를 분리한다. [원문 대조](../buildset/readings.py) · [상용 모델 32건 비교](PAIRED.md)
4. 변경된 의존 대상만 다시 계산하고 전체 실행과 대조한다. 설계 오류 사건과 그 영향 위치를 분리한다. BOM 수량 오류가 있으면 참조 목록과 배치 자료에서 원인 후보를 좁힌다. 기록만으로 실제 주문 수량이나 작업자 실수까지 확정할 수 없다. [변경 전파](../lab/impact.py) · [수량 추적](../buildset/production.py) · [회귀 근거](RESULTS.md)
5. 원문 해시와 개정, 인용 위치를 유지한다. 파생본끼리의 모순도 검토한다. 검토자는 수정 가정과 생산 지시를 구분하고, 남은 조치와 근거를 인계한다. [계보](../lab/graph.py) · [가정 재실행](../lab/review.py)

## 새 설계에 대한 일반화

[채점 규칙 54f924d](final/PROTOCOL.md) → [구현 고정 daa3a03](https://github.com/sokldjs554/BuildSet/commit/daa3a03) → [첫 최종 채점 3d8511c](final/held.json). [입력 해시](../data/final-boards.json)와 [개발 결과](final/dev.json)를 함께 제공한다. SparkFun 26개 중 EAGLE XML 쌍이 없는 2개를 제외했다. 24쌍의 명명된 넷 1,251개를 검사했다. Edison 계열을 최종 그룹에 모았다.

| 입력 | 저항이 있는 넷 | 두 단계 BM25 일치 | 전수 대조 일치 | 그래프 일치 | 음성 오탐 / 음성 전체 |
|---|---:|---:|---:|---:|---:|
| 개발 11쌍 | 146 | 143 | 146 | 146 | 0 / 239 |
| 신규 평가 13쌍 | 177 | 177 | 177 | 177 | 0 / 689 |

세 방법의 음성 보류는 모두 0건이다. 회로도 pinref를 기준으로 각 넷의 저항 참조, 원문 값, 같은 부품의 다른 넷 집합이 모두 일치해야 성공이다. PCB로 연결을 찾고 부품값은 회로도와 공유한다. 실제 저항값, 전류, 설계 오류 검출률이나 제조사 간 일반화는 이 점수에서 알 수 없다. 이전 [Adafruit 보드 평가](WORKSTATION.md)에서는 동일한 후보 제한이 있는 두 단계 검색이 80/113이었다. 신규 평가에서는 세 방식의 정확도가 같았다.

**놓친 원인과 수정**　개발 보드 n06의 R3는 TRIMPOT이고 값 속성이 없다. 기존 코드는 빈 값과 부품 누락을 똑같이 처리해 5V, V0, VEE를 모두 보류했다. 값이 비었을 때도 참조와 다른 넷은 반환하고 저항값에 따른 판정은 유보한다. 부품 자체가 없으면 연결도 보류한다. 개발 그래프가 143/146에서 146/146으로 바뀌었다. [경계 테스트](../tests/test_final_boards.py)

**처리 비용**　그래프 조회 시 쓰지 않는 BM25 색인을 미리 만들었다. 요청 시 생성하도록 변경하고 동일한 답이 나오는지 매회 비교했다. Linux CPU에서 XML 파싱 후 각 보드를 8회씩 순서를 바꾸어 실행했다. 아래는 보드별 중앙값의 합이다. 구성 시간과 전체 시간의 중앙값은 별도 계산했다.

| 신규 13쌍 | 색인 구성 ms | 모든 질의 ms | 구성 포함 ms |
|---|---:|---:|---:|
| BM25를 미리 만든 그래프 | 2.233 | 1.360 | 3.715 |
| 그래프 전용 조회 | 0.220 | 1.278 | 1.549 |
| 전수 대조 | 0.302 | 2.127 | 2.455 |
| 두 단계 BM25 | 2.268 | 14.682 | 17.184 |

기존 색인을 강제로 초기화한 대조군과 비교해 합계가 약 58% 줄었다. 이는 작은 입력의 메모리 내 연산이다. API 응답과 화면 렌더링의 개선 폭은 측정하지 않았다. [계측 코드](../scripts/final_boards.py)

## 공개판 OCR에서 사라진 소수점

브라우저 PDF.js와 별도 Worker의 Tesseract를 사용한다. 단일 보조 전원 행 8개의 하한과 상한, Winbond VCC 상한 1개를 비교했다. 온도 조건이 다른 두 행이 있는 TMP117은 숫자 분모에서 빼고 행 선택 보류를 별도로 확인했다.

| 단계 | 원문과 일치 | 남은 오류 |
|---|---:|---|
| 4배, 여백 2 pt | 15/17 | Microchip과 Sensirion에서 5.5를 55로 인식 |
| 6배, 여백 2 pt | 13/17 | 배율만 높이자 3.6을 36으로 읽는 사례도 발생 |
| 채택한 6배, 여백 2.5 pt | 16/17 | Sensirion SHT3x 상한 5.5를 55로 인식 |

[배율과 자르기 32종](final/ocr-grid.json), [흰 테두리 24종](final/ocr-white.json), [이진화·획 확장 24종](final/ocr-ink.json)을 같은 자료에서 비교했다. 원본 자르기 범위를 바꾸면 같은 숫자의 결과가 달라졌다. 글꼴이나 학습 모델 중 어느 요인이 소수점 누락을 만드는지는 분리하지 못했다. 추가 전처리는 최고 점수를 높이지 못했다. 가장 작은 여백으로 최고 점수를 얻은 기본 렌더링을 골랐다. 이 수치는 같은 문서를 반복해 얻은 회귀 결과다.

확정되지 않은 숫자는 원문 셀, PDF 텍스트, OCR 출력을 함께 보여 준다. 조건부 행은 일치해도 승인에 사용하지 않는다. VCC 전용 표의 MAX가 충돌하거나 Worker가 실패하면 여유 계산을 숨긴다. OCR이 잘못된 열을 똑같이 읽을 수도 있다. 적용 조건과 각주 확인은 계속 필요하다. [로컬판의 별도 판독 결과](PAIRED.md)와 실행기 및 입력 이미지가 다르다.

## 경쟁 제품과 같은 입력으로 비교

[입력별 원시 결과](final/peers.json) · [이전 비교](DEEP.md) · [채점 입력](../scripts/deep_peers.py). CLI와 공개된 개별 함수를 비교했다. 점수는 아래 판정 기준에 한정된다. 제품 전체의 성능이나 실행 속도에 대한 순위는 산출하지 않았다.

| 도구와 기능 | 도구 | BuildSet | 실무에서 확인할 차이 |
|---|---:|---:|---|
| [KiCad Preflight](https://github.com/RakTikoo/kicad-preflight/tree/8133a397566ee584542184b7b6fd0c4fdf916680) BOM 수량 검사 | 81/81 | 81/81 | 수량 검사는 동률이다. BuildSet에서 배치 자료와 대조해 영향을 받는 검토 항목을 확인할 수 있다. |
| [KiCAD Prism](https://github.com/krishna-swaroop/KiCAD-Prism/tree/121f6c9c166e5011cf5dfcef8f15f93f90fa2d30) is_fitted | 12/14 | 14/14 | 확정 가능한 표기 12개는 모두 일치했다. 물음표와 상충하는 열을 보류로 채점했다. |
| [DeepERC](https://github.com/deeperc/deeperc/tree/68eaf2c060bd328edfffd08109bee648f43ef9f9) resistance_ohms | 14/18 | 18/18 | 이전 12/18에서 개선됐다. 복수 값 두 개, R0402, 공차가 붙은 10k ±5%에서 정책 차이가 남았다. |

LibreVNA 원본 한 개와 수량 한 열을 1씩 늘린 파생본 80개다. Preflight는 BOM, BuildSet은 동일 BOM과 배치 자료를 받았다. 두 도구의 수량 불일치 검출 유무를 비교했다. 나머지 두 비교는 개발에 사용한 작은 예제다. 명목값 추출 목적이라면 공차가 적힌 값도 유용하다. 보류를 기대하는 이 평가 기준이 제품에 따라 불리할 수 있다.

사양별 BOM 표시, DNP, 회로 검사와 단일 입력값 검사는 기존 제품과 겹친다. [SECA 공개 솔루션](https://secalabs.com/kr/solutions)도 문서 구조화와 관계 기반 검증을 다룬다. 공개 데모에서 비교할 지점은 개정 혼합을 해소한 뒤 남은 검토 항목과 원문 위치, 동일한 가정의 재실행이다. SECA 내부 제품과 동일 자료로 시험한 수치는 없다.

## 재현

Python 3.12, Node 22, Chromium, Tesseract 영어 데이터가 필요하다. 저장된 결과 검산에는 첫 명령만 사용한다. 이후 공개 자료 다운로드와 외부 도구 실행은 격리한 개발 환경에서 진행한다. 모델 API 키는 사용하지 않는다.

```bash
python -m scripts.audit_final
export PYTHONPATH=. OPENBLAS_NUM_THREADS=1 DEEP_RAW=raw/deep FINAL_RAW=raw/final
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
mkdir -p raw/results
for split in dev held; do
  python -m scripts.final_boards "$split" --fetch > "raw/results/$split.json"
done
python -m scripts.deep_inputs --fetch
python -c 'from scripts.prepare import raw; raw("z1")' --fetch
for mode in grid white ink; do
  python -m scripts.browser_bounds "--$mode" > "raw/results/ocr-$mode.json"
done
git clone https://github.com/RakTikoo/kicad-preflight.git raw/final-preflight
git -C raw/final-preflight checkout 8133a397566ee584542184b7b6fd0c4fdf916680
git clone https://github.com/deeperc/deeperc.git raw/final-deeperc
git -C raw/final-deeperc checkout 68eaf2c060bd328edfffd08109bee648f43ef9f9
python -m scripts.final_peers raw/final-preflight raw/final-deeperc > raw/results/peers.json
python tests/workstation.py
```

[검증 절차와 배포 범위](../docs/STATUS.md) · [GitHub Actions](https://github.com/sokldjs554/BuildSet/actions) · [배포 커밋](https://buildset-workstation.ykh13571.chatgpt.site/version.json)
