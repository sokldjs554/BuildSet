# 제조사 질의 추적과 전원 범위 판독

[실제 회신과 대조 결과](field-production.json) · [평가 규약](FIELD_PROTOCOL.md) · [입력과 해시](../data/field-ocr.json) · [Mac 확인](../docs/FIELD_MAC.md) · [EKS 확인](../docs/FIELD_EKS.md)

## 제조사가 제기한 이의는 어디까지 확인됐나

[Meower 이슈 8](https://github.com/nikki-uwu/Meower/issues/8)에서 공개한 PCBWay 견적 파일 L열의 제조사 질의와 [설계자 BOM·배치 원본](../data/field-production.json)을 비교했다. BOM 41그룹, 배치 157행, 견적 41그룹을 읽었다. 발주 자료 1세트에서 제조사가 직접 작성한 질의 3개다. 원본에서 복사한 열이나 같은 의견을 인용한 이슈 본문은 별도 증거로 세지 않았다.

|참조|BOM / 배치 / 견적 행|기존 → 제조사 제시|담당자가 대조할 내용|
|---|---|---|---|
|D11|16 / 81 / 17|X2-DFN1006 → 0402|치수 코드와 패키지 명칭의 차이, 패드와 극성|
|L1|19 / 141 / 20|L1008 → 0806|미터·인치 표기와 실물 도면, 랜드 패턴|
|LED2|22 / 150 / 23|1.7 × 0.6 → 1.7 × 1.1 mm|너비 0.5 mm 차이, 발주부품 도면, 풋프린트와 방향|

검토 후보를 찾은 것이며 불량, 실제 장착, 출하 오류는 확인되지 않았다. LED2도 본체와 랜드 패턴 중 무엇을 측정한 치수인지 도면에서 확인해야 한다. 회신 원본은 수정하지 않는다. 파일별 열 배치는 이 표본용이다. 일반 비교기는 단일 참조, 유일한 행, 부품번호와 기존 패키지가 맞을 때만 명시적인 영문 회신 패턴을 분류한다. 여러 참조를 묶은 질의나 다른 문장은 보류한다. 스코프는 호출자가 적은 설계·판본·발주 사양이다. 실제 계보를 자동 인증하지 않는다.

서버의 `POST /api/supplier`는 [예시](../data/supplier-sample.json)에 `scopes` 배열을 추가해 사용한다. BOM, 배치, 회신 순서로 독립 확인한 같은 발주 식별자 세 개를 전달해야 한다. 빈 값이나 다른 범위는 422다. 원본 XLS 파일은 공개 자료의 해시를 확인하는 오프라인 스크립트에서만 처리한다. Workstation 정적판에는 이 서버 기능을 추가하지 않았다.

## 실험 결과

6배 래스터, Tesseract 5.5.0, Poppler 25.03.0, Python 3.12.14에서 측정했다. 숫자는 Poppler로 정답 위치를 찾은 개별 셀의 일치 수다. 자동 행은 지정 페이지에서 PDF 텍스트 좌표로 올바른 표와 행 후보를 얻고 상·하한을 모두 OCR로 읽은 수다. 채점은 표시값과 행 위치를 사용하므로 조건 문장의 의미 전체를 검증하지 않는다.

|자료|기존 숫자 → 최초 → 수정 후|기존 자동 행 → 최초 → 수정 후|원시 기록|
|---|---|---|---|
|개발 10종|24 → 26 → 26 / 26|0 → 13 → 13 / 13|[개발](field-dev.json) · [재실행](field-dev-retest.json)|
|보류 9종|17 → 17 → 20 / 20|2 → 4 → 10 / 10|[첫 평가](field-held-first.json) · [재실행](field-held-retest.json)|
|추가 TI 6종|14 → 16 → 16 / 16|4 → 5 → 8 / 8|[첫 평가](field-confirm-first.json) · [재실행](field-confirm-retest.json)|

**가장 최근 새 문서에서 처음 측정한 자동 추출 성적은 5/8이다.** 8/8은 실패를 보고 고친 뒤 같은 표를 다시 돌린 값이다. 첫 평가의 코드가 서로 다르므로 두 평가를 합쳐 단일 정확도로 보고하지 않는다. 각 세트의 초과 행은 0개다. 첫 후보 20종 중 MCP6001은 PDF를 얻지 못해 제외했다. PCA9306의 조건부 참조 전압은 대상 행이 없는 음성 사례로 포함했다.

- 보류 표본에서 INA233과 TXU0104의 5.5가 55 또는 55.로 읽혔다. 셀 여백을 0~3.5 pt로 바꿔 확인하고 높이 8 pt 이상에서 1.5 pt를 적용했다. 빈 문자열에만 재시도한다. 기호와 병합 단위, 각주, 제품별 열을 확장하고 ADXL355에서 2.5 g이 새 절로 잘못 인식되는 문제를 고쳤다.
- 추가 표본에서는 INA228의 VS Operating supply range와 ADS124S08의 두 전원을 누락했다. 디지털 코어 전원과 아날로그 전원을 분리하고 인접한 접지 기준 행의 단위만 제한적으로 공유한다. 접지 오프셋 숫자를 전원 범위에 넣지 않는다. 수정한 결과는 검토 근거로만 사용한다.
- 선정과 라벨은 같은 평가 과정에서 작성했다. 공급사와 표 서식은 일부 겹친다. 스캔 전용 PDF, 자동 페이지 탐색, 제3자 라벨, 전체 사양 준수, VLM 성능을 측정한 결과로 확대할 수 없다.

## 재실행

전체 이력이 있는 복제본에서 requirements.txt, Tesseract 영어, Poppler의 pdftotext가 필요하다. 원문 URL이 바뀌어 해시가 다르면 중단한다.

```bash
mkdir -p raw
python -m pip install -r requirements-field.txt
python -m scripts.field_supplier --fetch
for part in dev hold confirm; do
  OMP_THREAD_LIMIT=1 python -m scripts.field_ocr "$part" --fetch > "raw/$part-check.json"
done
python -m pytest -q tests/test_field.py
```

기존 방식은 599ce28의 rails.py를 로드한다. 첫 보류는 16d7703, 추가 첫 평가는 c3f908a에서 실행했다. 최신 코드는 재실행 열을 재현한다. 외부 결과는 회신 후 해당 버전에서 `python3 -m scripts.field_check external --verify 파일경로` 또는 `python3 -m scripts.field_check eks --verify 파일경로`로 대조한다. JSON만으로 실행 주체를 인증할 수 없으므로 직접 실행 여부를 함께 기록한다. 내부 실행·CI와 외부 확인 상태는 구분한다.
