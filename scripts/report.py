import json, statistics, collections, math
from pathlib import Path


def read(name):
    return json.loads(Path("reports/" + name + ".json").read_text())


e = read("engine")
v = read("vision")
r = read("retrieval")


def ms(key):
    s = sorted(a[key] for a in e["rows"])
    return f"{statistics.mean(s):.4f} / {s[math.ceil(0.95 * len(s)) - 1]:.4f}"


counts = collections.defaultdict(list)
for x in v["rows"]:
    counts[x["method"]].append(x["detected"])
controls = sum(x["expected"] != x["actual"] for x in e["controls"])
match = sum(x["match"] for x in e["rows"])
total = len(e["rows"])
raw = lambda n: sum(counts[n])
assert len(v["rows"]) == 18 and len(r["logs"]) == 10 and total == 108
md = f"""# BuildSet 실험 기록 · 개발 표본

실행 환경은 Linux x86_64 CPU입니다. 공개 사례를 보고 구성한 개발 질문이며 외부 평가 세트는 아직 없습니다. 전체 재현에는 네트워크와 모델 캐시가 필요합니다. 코드의 기준값과 독립적인 사전 등록 평가를 구분합니다.

| 번호 | 실험 | 관측과 한계 |
|---|---|---|
|01|OCR / VLM|행 내 정답 숫자 검출 Tesseract {raw("ocr_row")}/3, SmolVLM {raw("vlm_row")}/3. 재질문 {raw("vlm_retry")}/3. 단위와 조건의 정확도는 별개입니다.|
|02|Layout / 재인식|페이지 {raw("ocr_page")}/3, 행 {raw("ocr_row")}/3. 정답 텍스트 위치를 미리 준 셀 실험은 OCR {raw("ocr_cell_oracle")}/3, VLM {raw("vlm_cell_oracle")}/3. 이 결과는 자동 영역 검출 성능으로 사용할 수 없습니다.|
|03|표·단위|PDFium 네이티브 텍스트에서 Winbond 전압 두 행과 TI 엄격 하한 1개를 확인했습니다. OCR의 50kQ 단위 오독은 검토 대상입니다. 표 구조 TEDS·GriTS는 미측정입니다.|
|04|기호·CAD|네이티브에서 {len(e["paths"])}개 분기와 실제 핀을 대조했습니다. 이미지 단독 넷리스트 F1은 미측정입니다.|
|05|Ontology / 식별|R33→R26, R34→R27 두 표기와 Libelle 보드 분리를 확인했습니다. 범용 계층 일치율은 미측정입니다.|
|06|계보·시간|Full BOM과 배치 파일 2개의 지정 원천은 {e["origins"]}개입니다. 기준일 직전·당일과 다른 개정판은 회귀 테스트에 포함했습니다.|
|07|Retrieval|아래 10문항의 Recall@5를 참조하세요. 정답은 각 질문에 필요한 자료 ID 집합입니다.|
|08|Reranking|동일한 Hybrid 상위 10개에 교차 인코더를 적용했습니다. 숫자 포함 토큰 일치와 검색 점수를 추가한 사후 조정도 전부 기록했습니다.|
|09|Graph RAG|동일 로컬 후보와 3개 인용 예산으로 비교했습니다. 생성기는 근거 원문을 조합합니다. 자유 생성 답변 EM과 무제한 탐색 비교는 남았습니다.|
|10|설계 검증|정상 대조 항목 불일치 {controls}/{len(e["controls"])}. 6개 대조 항목은 서로 의존할 수 있습니다. JW 위험 위치 {len([x for x in e["supply"] if x[1] == "conflict"])}곳은 한 변경입니다.|
|11|BusReach / AltLimit|직접 넷 한 단계와 명목 전원 비교 기준선입니다. 49999·50000·50001 Ω 경계와 실장·모드 독립성을 확인했습니다. 전원 모드 전파와 공차 기반 적합성은 실습 이후 비교합니다.|
|12|선택 재검증|{match}/{total}개 전환에서 결과와 근거가 일치했습니다. 달라진 검사 누락 {total - match}건. 전체 실행 평균 / P95 {ms("fullMs")} ms, 선택 실행 {ms("incrementalMs")} ms. 메모리 캐시와 키 생성 포함, 프로세스 기동·네트워크 제외.|
|13|인용|R26·R27의 심볼·기판·핀 위치와 데이터시트 페이지를 확인했습니다. 독립 bbox 주석 기반 IoU는 미측정입니다.|
|14|운영·사용자|엔진 최고 RSS {e["peakKiB"] / 1024:.1f} MiB, 비전 {v["peak_kib"] / 1024:.1f} MiB, 검색 실험 {r["peak_kib"] / 1024:.1f} MiB. 외부 모델 API 비용 $0. 실제 사용자 관찰 0명입니다.|

## 검색 세부 결과

|순위 방식|평균 Recall@5|3개 안에 근거 전부 포함|MRR@5|
|---|---:|---:|---:|
"""
for k, t in r["summary"].items():
    md += f"|{k}|{t['recall5']:.4f}|{t['bundle3']:.4f}|{t['mrr5']:.4f}|\n"
md += """
첫 5줄은 MiniLM 벡터와 BM25를 비교합니다. Flat과 Graph는 서비스의 저차원 SVD 벡터, BM25, 숫자가 섞인 부품 토큰 가중치를 동일하게 사용합니다. Graph만 첫 후보의 직접 이웃을 추가합니다. GraphExplicit은 질문에서 명시한 부품을 먼저 유지한 사후 수정입니다. Graph에서 R26 R27 동시 질의가 실패했고, 개선 수치는 마지막 줄에서 확인할 수 있습니다.

## 실패와 수정

- 전원도 첫 전압을 읽으면 1.8 V가 선택돼 위험을 놓쳤습니다. 현재는 명시한 출력 라벨에서 6 mm 이내의 유일한 전압 주석만 허용합니다. 이 거리값은 해당 시트의 추출 가정입니다.
- PDF 행을 자르자 헤더와 테두리가 섞여 OCR이 한 숫자를 놓쳤습니다. 셀 위치를 아는 조건에서 개선 가능성을 시험했습니다. 정확한 좌표 없이 동일 성능을 기대할 수 없습니다.
- 영어 교차 인코더로 순위를 전부 대체하자 식별자와 전압 조건 근거가 밀렸습니다. 희소·밀집 점수와 부품 토큰을 복원한 보정은 같은 질문에 맞춘 탐색 결과입니다. 새 보드로 검증하기 전에는 기본 서비스에 반영하지 않습니다.
- 선택 실행은 검사 수가 작아 서명 계산 비용이 큽니다. 이 시험으로 대규모 속도 향상을 주장할 수 없습니다. 삭제·신규 관계는 Node 테스트에서 별도로 확인합니다.
- 입력 CSV가 바뀌어도 원설계값을 사용하던 버그를 수정하고 전체 파일 업로드 테스트에 고정했습니다.

원시 데이터는 이 폴더의 engine.json, vision.json, retrieval.json에 있습니다. 초기 실행도 별도 보관합니다. API 사용료에는 개발 장비와 전력 비용이 포함되지 않습니다.
"""
Path("reports/RESULTS.md").write_text(md)
