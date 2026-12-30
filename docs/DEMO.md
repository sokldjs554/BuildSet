# 5분 시연 · 조립 조건을 바꿔도 출하를 보류하는 이유

### 90초 추가 시연

1. 30초 동안 final/BuildSet-GraphRAG.html의 질문 11에서 R5의 판본 근거를 비교합니다.
2. 30초 동안 [채점 기록](../reports/e19/holdout-checked.json)에서 모델이 맞힌 사례와 직접 추출한 사례, 불필요한 보류를 구별합니다.
3. 30초 동안 `python -m scripts.audit_pin_qa`를 실행합니다. 별도 평가 결과 23/25와 모델 단독 정답 2건의 차이를 설명합니다. [재현 절차](E19.md)


[Workstation 열기](https://buildset-workstation.ykh13571.chatgpt.site) · [측정 결과와 실패 사례](../reports/FINAL.md) · [공고 대응표](SECA.md)

공개 예제만으로 진행한다. 같은 탭에서 상단 메뉴로 이동한다. 새로고침하면 세션 가정이 사라진다. 각 사례의 프로젝트와 생산 사양은 서로 다르다.

### 0:00–1:15　GateMate의 두 분기

1. R26과 R27을 번갈아 선택한다. 회로도와 기판에서 SCL과 SDA가 바뀌고 선택한 부품의 BOM과 원문 위치가 따라오는지 확인한다. [R26의 회로도](https://buildset-workstation.ykh13571.chatgpt.site/#sch/R26.2/net)와 [기판 패드](https://buildset-workstation.ykh13571.chatgpt.site/#pcb/R26.2)를 따로 볼 수도 있다.
2. R27만 미실장으로 가정한다. R26은 2.2 kΩ으로 남아 외부 풀업이 50 kΩ을 초과해야 한다는 실습 조건을 충족하지 못한다. R27의 원본은 바뀌지 않는다.
3. 변경 분석의 UEXT 조립 조건을 연다. 이번 가정에서 제외한 검사와 실장 확인이 필요한 항목을 구분한다.

### 1:15–2:25　[Artix 전압](https://buildset-workstation.ykh13571.chatgpt.site/#change/power)

2.2 V, 공차 0%로 재검증한다. 정상 동작 상한 1.95 V에 대한 여유는 −0.25 V다. 절대최대 2.5 V까지 0.30 V가 남아도 이 조건에서는 대체를 승인할 수 없다. 같은 변경 사건 한 건이 네 위치에 영향을 준다. 1.8 V로 바꾸고 전압 검사 결과와 남은 검토 항목을 비교한다.

시간이 허용되면 [Winbond PDF](https://www.mouser.com/datasheet/2/949/w25q32jw_spi_revf_09042018-1489621.pdf)를 받아 새 PDF 대조에서 58쪽을 선택한다. 원문의 MAX 셀과 OCR 결과를 확인한다. 공개판은 PDF를 서버에 보내지 않는다. 첫 사용에는 OCR 자산 다운로드가 필요하다.

### 2:25–3:45　[심층 검증](https://buildset-workstation.ykh13571.chatgpt.site/#deep)

- [Grand Central의 TXLED](https://buildset-workstation.ykh13571.chatgpt.site/#deep/signal/f11/TXLED)를 연다. R2 패키지에는 입력 외 신호 7개가 있지만 G$3의 상대 단자는 N$7 하나다. **핀 교환 실험**을 눌러 두 곳의 충돌과 보류를 확인한 뒤 **원본으로 재검증**한다. [핀 대조 절차](../reports/PIN_AUDIT.md)
- 생산 판본에서 MicroDuck Full의 수정 BOM과 이전 배치를 섞는다. BOM 13행과 배치 22행을 확인한 뒤 배치도 수정 판본으로 맞춘다. 혼합 경고가 해소된다. 이 조합은 시험을 위해 만들었다.

### 3:45–5:00　[생산 대조](https://buildset-workstation.ykh13571.chatgpt.site/#change/production)와 [검토·인계](https://buildset-workstation.ykh13571.chatgpt.site/#review)

BOM·배치 CSV 대조에서 연습용 CSV를 채워 실행한다. 양쪽이 각각 49개여도 누락 한 곳과 미실장 부품 배치 한 곳이 남는다. 원문 대조에서 행 번호를 확인한다. 직접 원천은 하나다. 실제 원본에 이 오류가 있었다고 해석하면 안 된다.

검토·인계에서 생산 담당자에게 요청할 증빙을 남긴다. 예를 들어 “이번 사양에서 R27 미실장을 확인할 승인 BOM과 실장 지시의 개정 번호를 요청합니다.”라고 쓸 수 있다. 승인 기록을 확보하기 전에는 검토 가정으로 유지한다.
