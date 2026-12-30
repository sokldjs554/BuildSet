# BuildSet의 데이터 흐름과 판정 경계

### E-19 회로 질의 실험

보드 지정 → PCB와 회로도에서 핀별 네트 대조 → 부품별 근거 검색 → 모델 초안 → 단일 핀과 출처 확인 → 채택·직접 추출·보류. 모델에는 정답표를 보내지 않습니다. [실험 설계](E19.md)와 [응답 판정 코드](../buildset/pin_answer.py)를 함께 확인하세요.


[시연](DEMO.md) · [API 예제](WORKSTATION.md) · [기술 감사](../reports/AUDIT.md) · [재현](REPRODUCE.md)

한 가지 질문을 따라가면 각 모듈의 역할을 확인할 수 있다. **이번 사양에서 R27을 빼면 어느 검토가 남는가?** 회로도에서 인스턴스를 찾고 PCB의 패드와 넷을 확인한 뒤, 장착 가정을 바꿔 해당 분기만 다시 계산한다. 근거를 찾는 검색기와 전기 조건을 계산하는 검증기를 분리한다.

## 실행 구조

```mermaid
flowchart TB
    Source["공개 원본과 해시 목록"] --> Prep["사전 추출 및 범위 지정"]
    Prep --> Facts["facts.json · draw.json · workbench.json"]
    Facts --> UI["Workstation"]
    UI --> Browser["정적판 · 브라우저 내부 처리"]
    UI --> API["로컬판 · FastAPI"]
    Browser --> JS["공통 판정 규칙 · engine.mjs"]
    API --> Py["Python · 식별, 단위, 전압, 검토 이력"]
    Py --> Node["Node · solve.mjs"]
    Node --> JS
    JS --> Result["검사별 상태 · 근거 · 미결 항목"]
    API --> Files["별도 API · 새 파일 검토"]
    Files --> CAD["KiCad 계층 · 개정 비교"]
    Files --> PDF["PDFium · 표 구조 · OCR"]
    Files --> BOM["BOM · 배치 · 제조사 회신"]
    CAD --> Report["입력별 분석 보고서"]
    PDF --> Report
    BOM --> Report
    Browser --> Local["CSV · PCB 개정 · PDF 대조"]
    Local --> Report
```

이 그림은 실행 경로를 나타낸다. 모든 API가 한 번에 호출되지는 않는다. [정적판](../web/start.js)은 브라우저에서 처리하고 [로컬판](../buildset/api.py)은 같은 HTML에 API 표시를 주입한다. 새 파일에서 추출한 결과는 기본 도면이나 규칙을 덮어쓰지 않는다. 기본 기판·회로도·3D 자산을 다시 생성하는 절차는 [조작 가이드](WORKSTATION.md)에 있다.

## 원문에서 판정까지

|단계|식별과 계산|실패 시 처리|
|---|---|---|
|원본과 범위|[입력 목록](../data/sources.json)의 SHA-256을 검사한다. 업로드는 프로젝트·판본·조립 사양을 명시한다.|해시가 바뀌면 재현을 중단한다. 생산 사양이 다르면 비교를 중단한다.|
|심볼과 기판|[단일 시트](../buildset/analysis.py)는 프로젝트와 루트, 심볼 UUID, 참조번호를 대조한다. [계층](../buildset/hierarchy.py)은 반복 시트마다 인스턴스 경로를 만든다.|중복 참조나 경로 누락에 대해 일치 판정을 만들지 않는다. 확인된 PCB 관측은 따로 보존한다.|
|경로와 실장|[기본 경로](../lab/paths.py)는 두 핀의 동일 넷과 전원 분기를 확인한다. [조건부 탐색](../buildset/conditional.py)은 명시적 브리지의 활성·실장 조건을 사용한다.|미상 분기와 실장 분기를 구분한다. 조건을 가정해야만 도달하는 경로는 검토 대상으로 남긴다.|
|규격과 판독|[PDF 표](../buildset/datasheet.py), [전원 후보](../buildset/rails.py), [원문 대조](../buildset/readings.py)를 구분한다. OCR과 VLM으로 같은 셀을 읽으면 근거 원천은 하나다.|요청한 판독의 누락이나 불일치는 보류한다. 추가 전원 후보는 검토 전용이다.|
|전기 조건|[저항 비교](../buildset/resistors.py)는 단위와 비교 연산자를 유지한다. [AltLimit](../lab/limits.py)은 공차 양 끝에서 남은 여유의 최솟값을 정격 종류별로 구한다.|정상 동작 범위와 절대최대를 구분한다. 전압 조건만으로 대체 승인하지 않는다.|
|생산 자료|[수량 대조](../buildset/production.py)는 행별 설계 참조 수를 검사한다. [추적기](../web/quantity.mjs)는 이전 BOM·현재 배치·현재 PCB의 위치를 연결한다.|원인이 여러 개면 관찰과 가설을 분리한다. [제조사 회신](../buildset/supplier.py)은 독립적으로 작성된 의견만 별도로 분류한다.|
|변경과 검토|[개정 비교](../buildset/revisions.py)는 변경 필드에 따라 재계산·재사용할 검사를 고른다. [검토](../buildset/reviews.py)는 가정과 원본·규칙의 해시를 기록한다.|판본, 적용 사양, 규칙, 만료일을 대조한다. 검토 파일이 원래 승인 기록임을 인증하는 기능은 없다.|

### 두 종류의 재검증

- 기본 설계의 조건 변경은 [검사별 입력 캐시](../web/engine.mjs)를 사용한다. 로컬 API는 최근 상태를 최대 32개 유지한다. 이전 상태가 없으면 다시 계산한다. [공개판·서버판 대조](../scripts/verify_portable.py)는 30개 상태에서 전체 계산과 캐시 계산의 결과를 비교한다.
- 새 PCB 두 판본은 식별 가능한 위치에서 부품값·패키지·좌표·배선 등 필드 차이를 검사한다. [의존 관계](../lab/impact.py)에 등록되지 않은 제조 공정이나 도면의 주석까지 누락이 없음을 보장하지 않는다.

## 그래프와 검색

[그래프 API](../buildset/graph.py)는 공개 자료의 노드와 관계를 메모리에서 생성한다. 그래프 DB에 고객 파일을 누적하지 않는다. 원문 근거에는 가능한 경우 파일 식별자, 행 또는 페이지와 좌표를 붙인다.

|관계|의미|
|---|---|
|Footprint → implements → Symbol|현재 설계 범위 안에서 연결한 심볼 인스턴스|
|Footprint → has_pad → Pad → on_net → Net|동일한 넷 이름도 설계 범위별로 분리|
|Constraint → observed_in → Artifact|조건을 추출한 문서의 페이지와 영역|
|Artifact → derived_from → Export 또는 Artifact|사용자가 지정한 직접 생성 원천. 원천 수와 문서 간 충돌은 따로 계산|
|supersedes / applies_to|지정된 개정 관계와 공지의 출하 적용 시점|

[하이브리드 검색](../buildset/evidence.py)은 BM25와 저차원 SVD 벡터를 결합한다. [보드 검색](../buildset/fusion.py)은 순위를 결합하고 식별자와 경로를 확인한다. Graph RAG의 답은 관련 원문을 선택해 구성한다. 신경망 임베딩·교차 인코더는 [별도 비교 실험](../scripts/retrieve.py)에서 사용한다. 검색 순위가 전기적 판정을 바꾸지 않는다.

## 운영 경계

- [Compose](../compose.yaml)는 단일 사용자용으로 루프백에 연결한다. 기본 이미지에는 Tesseract가 포함된다. 로컬 VLM 가중치와 별도 검토 DB는 포함되지 않는다.
- [PostgreSQL 서비스](OPERATIONS.md)는 검토 요청·권한·이력·복구 실습용으로 분리했다. 기본 Workstation을 그대로 외부에 노출할 때의 인증 수단이 아니다.
- [CI](../scripts/cluster-smoke.sh)는 일회용 kind 클러스터에서 onprem과 eks 설정을 각각 실행하고 재시작 전후에 검사한다. 실제 고객망, AWS IAM·EKS, 비용과 가용성은 별도 검증 대상이다.
