# BuildSet 실습

11개 과제의 제출 함수를 통합했습니다. 저장소 루트에서 Python 3.12 가상환경을 활성화하고 `python -m pip install -r requirements-dev.txt`를 실행합니다. 각 입력은 `web/facts.json`의 추출물과 명시적인 시험 조건입니다. 원문은 `data/sources.json`에서 찾습니다.

각 함수는 해당 JSON 전체를 인수 하나로 받으며 원본을 변경하면 안 됩니다. 모든 과제 테스트는 기본 회귀 검사에 포함됩니다. `python -m pytest -q -m lab_ready`로 실습 계약만 실행할 수 있습니다.

## 01 표 구조 복원 · 단위 상속 / 좌표·행렬

- **입력** [lab/cases/01.json](../lab/cases/01.json) · align_cells, inherit_headers · Winbond 9.2 셀 → VCC max 1.95 V

- **구현** [lab/table.py](../lab/table.py) · 표 좌표 정렬 → 동작 상한 선택

- **테스트** 행과 좌표 쌍을 섞어 재정렬하고 잘못된 좌표, 모호한 동작 행, 다른 표의 2.5 V 유입을 검사합니다.

- **실행** `python -m pytest --lab -q tests/test_table.py`

- **판정** 0.001 V 오차 미만. 기대 출력은 테스트에서 확인합니다.

- **분석** GriTS가 높아도 조건을 잃는 이유는 무엇인가

- **통합** `python -m lab.run 01`로 정렬과 상한을 확인합니다. `python -m pytest -q tests/test_table.py tests/test_datasheet.py`로 실습과 PDF 연결을 검사합니다. 원본 z1을 내려받은 뒤 `python -m scripts.verify_table`로 [근거 좌표와 여유](../reports/table.json)를 재현합니다.

실습 입력은 행 종류와 좌표를 이미 제공합니다. `align_cells`는 행과 박스를 한 쌍으로 유지하고 y, x 순으로 정렬합니다. `inherit_headers`는 단위가 V인 유일한 정상 동작 VCC 행을 검사합니다. guard가 누락되면 보류하며 빈 문자열은 값 후보를 허용합니다. 행 종류 자체가 틀린 경우 실습 입력만으로 정정할 수 없습니다.

`buildset/datasheet.py`는 PDF 텍스트 레이어에서 제목, 머리글과 공급 전압 행을 찾아 좌상단 기준 pt 좌표를 대조합니다. VCC와 정격 열의 배치, 표가 바뀌거나 주석이 개입하는 경우를 검사하고 조건이 빈 경우에는 전압 비교를 보류합니다. `observations.limits`는 텍스트에서 추출한 초기 후보입니다. 화면은 `observations.vcc_table`로 확인된 행만 AltLimit과 대조합니다. 범용 병합 셀 복원은 지원하지 않습니다.

## 02 단위·조건 정규화 · 부호 보존 / 차원·구간

- **입력** [lab/cases/02.json](../lab/cases/02.json) · parse_quantity, parse_guard · 2k2 → 2200 Ω, higher than → 엄격한 초과

- **구현** [lab/units.py](../lab/units.py) · SI 값 → 경계값의 통과 여부

- **테스트** 50.001 kΩ 통과 / 50 kΩ 실패, 단위 누락 보류. 단위 없는 수치와 음수 범위의 보류를 추가하세요.

- **실행** `python -m pytest --lab -q tests/test_units.py`

- **판정** 이상과 초과 구분. 기대 출력은 테스트에서 확인합니다.

- **분석** 숫자만 같을 때 엄격한 초과 조건을 이상 조건으로 바꾸면 어떤 오류를 놓치는가

- **통합** `python -m lab.run 02`의 출력은 2200과 false입니다. `python -m pytest -q tests/test_units.py tests/test_resistors.py`로 함수와 API를 시험합니다. 원본 g3가 있는 환경에서 `python -m scripts.verify_units`로 [비교 결과](../reports/units.json)를 재생성합니다.

`lab/units.py`의 판정은 문자열을 유리수로 읽어 경계의 동등성을 보존합니다. `buildset/resistors.py`가 BOM에서 저항 패키지 접미사와 단위가 생략된 소수 k/M 표기를 정리합니다. 지원 범위는 0~10⁹ Ω입니다. 여러 조건이 섞인 문장은 단일 조건 입력으로 받을 수 없습니다. CSV를 숫자 상태로 바꾸는 과정에서 값이 달라지면 가져오기를 보류합니다. 직접 /api/check에 보내는 숫자는 이미 기계 정밀도로 변환된 Ω 값입니다. 긴 소수는 문자열로 /api/resistance에서 비교하세요.

원본 분석은 명시적인 영문 저항 조건 한 개와 원문 위치를 요구하며 풀업 하한인 > 또는 >=만 사용합니다. 문구 후보 탐색은 제한된 정규식을 사용하므로 복잡한 부정문이나 문서 전체의 조건 적용 범위는 검토자가 확인해야 합니다. 단위 판정과 연결 검증은 독립적이며 미실장 부품은 전기 검사에서 제외합니다.

제출본을 직접 호출할 때 유니코드 대소문자 매칭이 영문 키와 달라질 수 있습니다. 예를 들어 `hİgher than 50 kΩ`은 비교 연산자 조회 과정에서 KeyError를 발생시킵니다. 서비스는 영문 비교 단어를 ASCII 범위로 검사해 이 경우 null을 반환합니다.

## 03 OCR·VLM 검증 · 오독 방지 / 문자 정렬

- **입력** [lab/cases/03.json](../lab/cases/03.json) · reconcile_readings · 1.95/195 후보 → 검토 상태

- **구현** [lab/reading.py](../lab/reading.py) · 불일치 시 review, 동일하면 accept

- **테스트** 동일 표기 병합 / 소수점 충돌 자동 확정 거부. 동일 문자열과 단위만 다른 후보를 비교하세요.

- **실행** `python -m pytest --lab -q tests/test_reading.py`

- **판정** 소수점 충돌 자동 수락 0건. 기대 출력은 테스트에서 확인합니다.

- **분석** 재시도 한 번이 줄인 오류와 늘린 비용은 얼마인가

- **통합** `python -m lab.run 03`은 review를 반환합니다. `python -m pytest -q tests/test_reading.py tests/test_reading_api.py`로 문자열과 API 처리 경로를 검사합니다. 실험용 모델을 설정하고 `python -m scripts.verify_readings`로 [실행 기록](../reports/readings.json)을 재현합니다.

입력의 native와 ocr은 필수이며 vlm 키는 선택입니다. 요청을 생략한 경우와 요청했으나 빈 결과를 받은 경우를 구분합니다. `accept`는 앞뒤 공백을 제거한 판독 문자열이 모두 같다는 뜻입니다. 숫자의 동치나 물리적 타당성은 검증하지 않습니다. 실습의 boxes는 각 판독이 어느 셀에서 왔는지 보장하지 않습니다.

로컬 API에서는 표 구조를 확인한 뒤 정상 동작 VCC 행의 MAX 토큰을 찾습니다. 단위를 변환하기 전의 숫자와 좌상단 기준 pt 위치를 유지합니다. `buildset/readings.py`가 토큰 주변에 좌우 7 pt, 상하 5 pt 여백을 두고 3배로 렌더링합니다. PDF 해시와 페이지, 필드, 영역 및 PNG 해시를 하나의 원문 기록으로 반환합니다. OCR과 선택한 VLM에 같은 PNG를 전달합니다. 판독별 독립 근거 수를 가산하지 않습니다.

`POST /api/documents/pdf?page=58&supply=2.2&vlm=true`에 PDF 파일을 본문으로 전송합니다. 응답의 `observations.vcc_table.readings`에서 values, source, preview, errors, decision을 확인합니다. review이면 원시 행과 판독값은 남기고 operating_max_v는 null로 비우며 comparison을 생성하지 않습니다. 원문 표와 적용 조건을 확인한 후 다시 실행하세요. OCR·VLM 결과를 이용해 CAD나 생산 사양을 수정하지 않습니다.

## 04 CAD 연결 · 잘못된 병합 방지 / KiCad 계층

- **진행 상태** 두 함수를 구현하고 `POST /api/analyze`에 연결했습니다. 루트 시트만 지원합니다. 임의의 하위 시트나 여러 유닛의 전기적 역할을 자동 추론하지 않습니다.

- **원본 대조** GateMate Rev A에서 경로가 있는 풋프린트 297개가 각각 하나의 심볼에 연결됐습니다. 경로가 없는 7개는 표시와 로고입니다. 별도 경로가 없는 U1의 7개 유닛과 RM1·RM2·RM3의 각 3개 유닛은 독립된 풋프린트로 세지 않습니다. 이 수치는 해당 보드의 구조를 대조한 결과입니다.

- **입력** [lab/cases/04.json](../lab/cases/04.json) · resolve_instance, match_footprint · R33과 instance 경로 → R26

- **구현** [lab/identity.py](../lab/identity.py) · 현재 프로젝트의 ref 문자열 → 후보 중 일치하는 footprint UUID. 입력 순서를 바꿔도 같아야 합니다.

- **테스트** UUID 일치 / 다른 루트와 중복 Ref 거부. 루트가 다른 Neo6502 인스턴스와 중복 footprint를 각각 추가해 None 보류를 검증하세요.

- **실행** `python -m pytest --lab -q tests/test_identity.py`

- **판정** 원본 33168~33206행과 PCB 3048행부터 교차 확인. 기대 출력은 테스트에서 확인합니다.

- **분석** 왜 UUID 하나 또는 이름 하나로 부족한가

- **통합** `python -m lab.run 04`으로 본인 출력을 생성합니다. 원본을 받은 뒤 `python -m pytest -q tests/test_runtime.py -k "full_bundle or whole_board"`로 API 연결과 기판 전체를 검증하세요.

## 05 Ontology · 계보 검증 / DB 관계

- **입력** [lab/cases/05.json](../lab/cases/05.json) · validate_edges, group_lineage · 공통 CAD의 PDF·BOM → 한 원천

- **구현** [lab/graph.py](../lab/graph.py) · 그래프 유효성 bool → origins의 고유 원천 수

- **테스트** 두 파일 비교 유지 / 파생 순환 거부. 두 노드의 역방향 간선을 추가해 순환 거부를 검사하세요.

- **실행** `python -m pytest --lab -q tests/test_graph.py`

- **판정** 계보를 묶어도 BOM과 배치표 비교는 유지. 기대 출력은 테스트에서 확인합니다.

- **분석** 동일 원천에서 발견한 불일치를 왜 무시하면 안 되는가

- **통합** `python -m lab.run 05`로 선언된 관계가 유효하고 원천이 2개인지 확인합니다. `python -m pytest -q tests/test_graph.py tests/test_production.py`는 함수와 API를 검증합니다. 원본을 준비한 뒤 `python -m scripts.verify_lineage`로 [실험 결과](../reports/lineage.json)를 재생성합니다.

`origins`는 문서 ID에서 바로 위 원천 ID로 향하는 선언입니다. `edges`에는 일부 관계만 명시해도 되며 선언에 없는 관계는 거부합니다. 제출 함수는 모든 연결 성분에서 진입 차수가 0인 노드를 순차적으로 제거합니다. 순환, 자기 참조, 정의되지 않은 ID나 방향 충돌은 무효입니다. 비어 있는 유효한 그래프의 원천 수는 0이고 무효인 경우 null입니다. A → B → C이면 직접 원천은 B와 C 두 개입니다. 최상위 조상 수 또는 통계적 독립성은 계산하지 않습니다.

[생산 파일 매핑](../data/production.json)은 BOM과 배치 파일을 사양별로 명시합니다. MicroDuck의 두 사양은 공통 생성 스크립트를 공유합니다. head/base와 head/full은 각각의 내보내기 범위입니다. 원천 수가 달라져도 두 문서의 비교를 수행합니다.

CSV는 Ref 또는 References와 같은 참조 열을 사용합니다. DNP 열에서 DNP로 표시한 부품은 미실장이고 NO, 빈칸 또는 열 생략은 실장 대상으로 가정합니다. 상태가 불명확하면 실장 지시를 확인한 뒤 입력하세요. 부품 참조의 중복을 거부하며 대소문자를 구분합니다. 값(Value 또는 Val)과 패키지(Footprint 또는 Package)는 양쪽에 명시된 문자열을 앞뒤 공백 제거 후 대조합니다. 표기가 다른 동등 부품, 미기재 필드, 좌표와 회전은 별도 검토가 필요합니다. `coverage`는 필드별 실제 비교 수입니다. `source_count`를 원천 수로 사용합니다. 기존 필드 `independent`는 호환용으로 같은 값을 반환합니다.

## 06 BusReach · PCB 경로 / BFS·회로

- **입력** [lab/cases/06.json](../lab/cases/06.json) · trace_path · U5.17 ↔ /UEXT_SCL ↔ UEXT1.5 · 풀업 분기 R26

- **구현** [lab/paths.py](../lab/paths.py) · 순서 있는 주경로와 별도 풀업 분기. 물리 배선과 동작 가능성을 구분하세요.

- **테스트** R26 미실장 시 branches만 비웁니다. U5와 U6는 +3V3 외에 +2V5도 공유합니다. +2V5를 stop에서 빼면 U5.2와 U6.2 사이에 전원 경로가 노출됩니다.

- **실행** `python -m pytest --lab -q tests/test_paths.py`

- **판정** U5 11432행·R26 3094행·UEXT1 6578행을 따라 수동 스케치와 대조. 기대 출력은 테스트에서 확인합니다.

- **분석** 0 Ω 점퍼, 풀업, 레벨 시프터의 통과 규칙은 어떻게 다른가

- **통합** `python -m lab.run 06`으로 확인하세요. `POST /api/analyze`에서 검토 범위에 포함된 패드를 사용하며, 응답의 `busreach`에 실장과 미상 분기를 따로 담습니다.

- **범위** 직접 연결된 단일 넷만 검토합니다. 분기 판정은 R과 숫자로 구성된 참조명, 두 패드, 지정된 전원 목록을 전제로 합니다. 사용자 정의 접지명은 접지 역할을 표시해야 합니다. 비표준 참조명, 저항 어레이, 점퍼와 활성 소자를 거치는 다단계 탐색은 남은 과제입니다.

## 07 AltLimit · 부품 대체 / 전자회로·공차

- **입력** [lab/cases/07.json](../lab/cases/07.json) · check_limits · JW 3.3 V → 상한 두 종류 위반

- **구현** [lab/limits.py](../lab/limits.py) · 공차는 상대 비율이며 0.05는 ±5%입니다. 같은 종류의 정격은 동시에 적용되는 행만 전달합니다. 음수 여유가 소수점 6자리 반올림으로 0이 되면 −0.000001 V로 표시해 위반을 보존합니다. 이 값은 반올림 전의 정확한 크기를 나타내지 않습니다.

- **테스트** ±8 V와 −7.6 V는 명목 범위 / 과도 미상은 별도. 1.95 V와 1.951 V, 단위 미상, 공차 및 과도 조건 누락을 각각 테스트하세요.

- **실행** `python -m pytest --lab -q tests/test_limits.py`

- **판정** PDF 58쪽 두 행을 구분하고 위험 위치를 공통 변경으로 묶기. 기대 출력은 테스트에서 확인합니다.

- **분석** 같은 풋프린트가 왜 충분하지 않은가

- **통합** `python -m lab.run 07`과 `python -m pytest -q tests/test_runtime.py -k altlimit`으로 확인합니다. 로컬 `POST /api/check`는 한 전원의 공통 정격을 한 번 계산하고 네 VCC 핀에 연결합니다. 원본 PDF를 받은 환경에서는 58쪽을 다시 추출합니다. 2.2 V에서 동작 여유 −0.25 V와 절대최대 여유 +0.30 V가 함께 나옵니다. 주파수와 과도 조건은 여전히 검토 대상입니다.

## 08 변경 전파 · 누락 방지 / 증분 계산

- **입력** [lab/cases/08.json](../lab/cases/08.json) · affected_checks · C26 패키지 변경 → 제조 검토 항목

- **구현** [lab/impact.py](../lab/impact.py) · 다시 계산할 검사 키를 오름차순 배열로 반환. 같은 입력이면 빈 배열.

- **테스트** 관련 출력 만료 / 새 넷·삭제 처리, 전체와 동등. 삭제된 관계만 참조하는 검사와 새 관계를 참조하는 검사를 동시에 추가하세요.

- **실행** `python -m pytest --lab -q tests/test_impact.py`

- **판정** 변경 전후 전체 실행과 판정·근거 일치, 전기 검사 불필요 실행 0건. 기대 출력은 테스트에서 확인합니다.

- **분석** 기존 의존성만 읽으면 놓치는 것은 무엇인가

- **통합** `python -m lab.run 08`은 실습 입력으로 검사 키를 출력합니다. `POST /api/check`의 `results.fab.impact`는 고정된 기판 개정 사례입니다. `POST /api/impact`는 같은 설계의 두 KiCad 기판을 비교합니다. 전체 원본 재현에는 `python -m scripts.verify_impact`를 사용합니다.

실습용 `reads`는 최상위 필드만 받습니다. 실제 비교에서는 핀 번호·역할·넷 연결과 연결된 패드 위치를 분리해 정렬합니다. 스텐실 검사에는 실장 위치도 포함합니다. 원문 행 번호는 매 판본 다시 연결합니다. UUID 중복, 공통 UUID 부재 또는 공통 부품의 심볼 경로 불일치는 비교를 보류합니다. 회로 전체의 전기적 연쇄 작용이나 패드 면적과 솔더 페이스트 개구는 이 검사 범위 밖입니다.

## 09 검색·재정렬 · 근거 묶음 / 정보검색

- **입력** [lab/cases/09.json](../lab/cases/09.json) · fuse_ranks, rank_evidence · R26 질문 → 설계+표+R27 반례

- **구현** [lab/retrieval.py](../lab/retrieval.py) · 융합 1위 → 필요한 최소 근거 ID 배열

- **테스트** 정확 품번 우선 / 다른 고객·판본 제외. 다른 테넌트의 고득점 후보를 제외하세요.

- **실행** `python -m pytest --lab -q tests/test_retrieval.py`

- **판정** 잘못된 판본 유입 0건. 기대 출력은 테스트에서 확인합니다.

- **분석** 정답 한 조각의 순위가 높아져도 왜 답은 나빠지는가

- **통합** `python -m lab.run 09`에서 RRF 1위와 근거 두 건을 확인합니다. `python -m pytest -q tests/test_board_search.py`에서 적용 범위와 회로 경로를 대조합니다. `python -m scripts.verify_fusion`은 검색 방식별 근거 묶음을 기록합니다.

제출 함수는 각 목록을 중복 제거한 뒤 1위부터 1/(60+순위)를 더합니다. `fuse_ranks`는 점수 동률일 때 질의 ID를 우선합니다. `rank_evidence`는 질의에 있는 ID를 먼저 배치하고 최대 두 건을 반환합니다. 입력은 ID 목록이므로 고객이나 판본을 검증하는 정보가 없습니다.

로컬 API에서 `method=rrf`를 지정하면 `buildset/fusion.py`가 local 표본과 현재 프로젝트에 등록된 문서로 검색 색인을 먼저 구성합니다. `graph=true`에서 단일 부품을 지정하면 부품과 적용 근거를 확인합니다. 풀업은 BusReach로 확인한 신호 경로가 하나이고 해당 규격 문서가 범위 안에 있을 때만 연결합니다. 요청한 두 부품으로 근거 한도가 소진되면 budget을 반환합니다. 등록되지 않은 판본이나 알 수 없는 참조는 보류합니다. 이 구현은 단일 사용자 시연용이며 고객 인증과 접근 권한 관리는 별도 과제입니다.

## 10 평가·오류 분석 · 공정한 비교 / 통계

- **입력** [lab/cases/10.json](../lab/cases/10.json) · score_bundle, audit_split · 위치·근거 예측 → 사건별 분자와 분모

- **구현** [lab/eval.py](../lab/eval.py) · 사건 수 → 분할 유효성 bool

- **테스트** 중복 위치 집계 / 변경판 누출 차단. 겹치지 않는 신규 프로젝트로 분할을 반복하세요.

- **실행** `python -m pytest --lab -q tests/test_eval.py`

- **판정** 위치 네 개를 사건 한 건으로 계산. 기대 출력은 테스트에서 확인합니다.

- **분석** 실제 오류가 두 건일 때 F1을 어떻게 설명할 것인가

- **통합** `python -m lab.run 10`의 기본 결과는 사건 1건과 분할 무효입니다. `python -m pytest -q tests/test_eval.py tests/test_evaluation.py tests/test_event_source.py`로 함수와 API를 확인합니다. 원본 파일이 있어야 변경 패치와 기판 UUID를 대조합니다.

제출한 `score_bundle`은 사건 ID 하나를 공유하는 위치 목록을 받습니다. 빈 목록은 0건, 위치가 있으면 1건입니다. `audit_split`은 입력 ID를 그대로 비교합니다. API에서 공백을 정리한 후 사건 ID와 프로젝트 ID를 별도로 검사합니다. 원인이 같은 사건에 다른 별칭이 붙었는지는 자동 추론하지 않습니다.

평가용 `event`는 데이터 전체에 걸쳐 동일한 원인을 나타내는 식별자입니다. `project`에는 동일 프로젝트의 모든 개정판이 공유하는 ID를 넣고 `revision`은 판본별 위치를 구분할 때 사용합니다. `expected`와 `predicted`는 해당 사건의 정답과 예측 위치 목록입니다. 정상 대조군은 빈 정답 목록을 사용합니다. 중복된 행과 위치는 집합으로 통합합니다. 부품 위치는 같은 사건 안에서 프로젝트·판본·참조번호가 모두 일치해야 합니다.

사건마다 하나 이상의 위치가 맞으면 사건 검출로 집계합니다. 위치를 전부 잘못 예측한 양성 사건은 오탐과 미탐 각 1건입니다. `exact_positive_events`는 전체 정답 위치와 예측 위치가 정확히 같은 양성 사건 수입니다. 각 단위의 F1은 2TP/(2TP+FP+FN)입니다. 분모가 0인 지표는 null입니다. 모든 성능 수치는 입력한 평가 표본에만 적용됩니다.

## 11 피드백 환류 · 범위 보존 / 이벤트 모델

- **입력** [lab/cases/11.json](../lab/cases/11.json) · apply_review, replay_snapshot · 실장 가정 → 적용 및 재생 스냅샷

- **구현** [lab/review.py](../lab/review.py) · 1회 적용 스냅샷 → 전체 재생 결과

- **테스트** 실장 가정만 적용하고 승인·교정 이벤트를 거부합니다. 만료 여부는 API에서 확인합니다.

- **실행** `python -m pytest --lab -q tests/test_review.py`

- **판정** 재생 결정성 및 원본 불변. 기대 출력은 테스트에서 확인합니다.

- **분석** 교정과 승인 예외가 섞이지 않았음을 어떻게 증명하는가

- **통합** `python -m lab.run 11`로 두 스냅샷을 확인합니다. `python -m pytest -q tests/test_review.py tests/test_review_api.py`로 함수와 API를 시험합니다. `python -m scripts.verify_review`는 [검증 기록](../reports/review.json)을 갱신합니다.

로컬 API에서 다음 본문을 `POST /api/reviews/apply`로 전송합니다. 이 예의 실장 상태와 생산 사양은 실습 조건입니다. 실제 출하 이력은 확인되지 않았습니다.

```json
{
  "project": "GateMateA1-EVB_Rev_A",
  "variant": "Pilot-A",
  "evidence": "실습 11 · 이번 생산 사양에서 R26 미실장 가정",
  "before": {"mount": {"R26": "on"}},
  "events": [{"kind": "assumption", "field": "mount", "key": "R26", "value": "off"}]
}
```

가정의 종류와 대상은 이벤트에, 사양과 근거는 요청에 둡니다. `before.mount`에 있는 지원 부품만 바꿀 수 있습니다. 선택 항목 `expires_on`은 YYYY-MM-DD로 입력하며 해당 UTC 날짜까지 유효합니다. 한 요청에 1~100개 이벤트를 입력 순서대로 적용하고, 같은 부품은 마지막 가정을 따릅니다. 화면에서는 같은 요청에서 바꾼 저항값과 구동 조건을 검토 기준에 포함합니다.

응답의 `record` 객체와 `variant`를 `POST /api/reviews/replay`로 보냅니다. 서버는 검토 기록, 설계 데이터와 규칙의 SHA-256을 확인하고 입력부터 다시 계산합니다. 선택적 재계산과 전체 실행은 수행 목록(`ran`)이 달라 판정 비교에서 이 목록만 제외합니다. 스냅샷 또는 원문 근거를 포함한 결과가 달라지면 재현을 보류합니다. 만료나 원본 변경으로 보류된 파일은 그 상태로 보존하고 새 검토를 시작합니다. 새 생산 판본 등록과 예외 승인은 지원하지 않습니다.

## 통합 절차

lab.run은 별도 프로세스에서 공개 입력에 한해 실행하고 결과를 표준 출력으로 기록합니다. 각 과제의 계약을 원본 JSON으로 고정하고 `python -m pytest -q`와 `node --test tests/*.test.mjs`도 함께 실행합니다. 04는 추출 결과의 식별자, 06은 pull의 paths와 branches, 07은 supply의 margins, 08은 ran과 전체 실행 결과를 비교합니다. 01~03은 documents, 05는 evidence 계보, 09는 search, 10은 실험 보고서, 11은 변경 스냅샷과 비교합니다. 불일치 사례를 tests에 먼저 고정하고 새 구현을 운영 경로에 연결하는 변경을 별도 커밋으로 남깁니다. 현재 운영부에 실습 정답이나 자동 승격 기능은 없습니다.
