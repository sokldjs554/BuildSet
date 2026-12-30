# GateMate 회로 근거 질의와 E-18 재현

## 데모 실행

Linux x86-64와 Docker Compose v2 기준이다. 첫 실행에는 모델과 런타임을 내려받는다. 모델은 로컬에서 실행하며 호스트에 추론 포트를 열지 않는다. 내려받기 스크립트는 두 파일의 SHA-256을 검사한다. 저장소 루트에서 실행한다.

```sh
bash scripts/prepare_llm.sh raw/rag
docker build -f deploy/Dockerfile.inference -t buildset-qwen:ci raw/rag
docker compose -f compose.yaml -f deploy/rag-compose.yaml up --build -d --wait
curl -fsS http://127.0.0.1:7316/api/graphrag -H 'Content-Type: application/json' -d '{"question":"U5.17 풀업 조건"}'
```

[질의 화면](http://127.0.0.1:7316/rag.html)에서 R26의 공칭값, 신호, TI 권장 조건과 원문 위치를 대조한다. U5.17과 UEXT1.5는 같은 신호선에 있다. R26은 이 선과 +3V3 사이의 분기다. R5는 PCB 공칭값과 출하 시점에 따른 공지 수정값을 구별한다. Rev B R26은 판정을 보류해야 한다. 종료 시 다음 명령은 검토 데이터 볼륨을 유지한다.

```sh
docker compose -f compose.yaml -f deploy/rag-compose.yaml down
```

## 생성 평가

Python 3.12 환경에서 `python -m pip install -r requirements-dev.txt`로 준비한다. 아래 첫 명령을 별도 터미널에서 실행한 다음 나머지를 실행한다.

```sh
raw/rag/runner/llama-server -m raw/rag/q.gguf --host 127.0.0.1 --port 18761 -c 2048 -t 3 -np 1 --no-webui --jinja --reasoning-budget 0
BUILDSET_LLM=http://127.0.0.1:18761 python -m scripts.evaluate_rag
python -m pytest -q tests/test_graphrag.py
```

- 공개 GateMate Rev A의 R26·R27·R5에 관한 질문을 지원한다. 저장한 변경 시나리오와 임의 보드는 질의 범위에서 제외한다. 질문은 식별자와 제한된 표현으로 해석한다.
- 프로젝트와 판본을 확인하고 BM25와 SVD 검색 순위를 RRF로 합친 뒤 재정렬한다. 회로 경로와 규격 적용 조건을 확인한 사실만 모델에 제공한다. 공칭값과 하한의 비교는 코드에서 수행한다. 조립 상태와 실제 동작은 별도 확인이 필요하다.
- [개발 평가 원문](../reports/e18-rag.json)에는 검증 전 모델 답변도 들어 있다. open_text는 평가 전용이며 잘못된 기술 설명이 포함될 수 있다. 3개 주제별 5문항의 자유 생성 대조군에서 필수 문자열은 10/15, 인용 ID 집합은 7/15, 둘 다 일치한 답은 5/15였다. 이 지표로 의미 정확도를 추정할 수 없다.
- 서비스는 별도 프롬프트로 근거별 문장을 작성한다. free는 문장 형태를 지시하고 디코딩을 제한하지 않은 초안이다. 값·단위·신호·인용 위치와 문장 전체를 허용 형태와 비교한다. 9건은 첫 시도에 통과했고 6건은 GBNF 문법으로 재생성했다. 최종 15건이 통과하고 범위 밖 12건은 보류했다. 작은 개발 집합이며 모델과 하드웨어에 따라 재시도 횟수가 달라질 수 있다.
- 모델 장애, 동시 사용 또는 검증 실패 시 generated=false와 근거 추출문을 표시한다. 근거가 없으면 abstained가 반환된다. 기본 Compose 단독 실행은 모델 없이 동작한다.

## 배포 검증 범위

GitHub Actions의 kubernetes 작업은 임시 Docker Compose와 kind 클러스터를 사용한다. 서비스 이미지와 추론 이미지는 별도다. 팀 서비스는 PostgreSQL 16을, 워크스테이션은 SQLite를 사용한다. 배포 설정과 실행 검사는 [클러스터 스크립트](../scripts/cluster-smoke.sh), [E-18 절차](../scripts/e18_ci.sh), [HTTP 검증](../scripts/e18_probe.py)에 있다. ci-team.yaml은 임시 환경 전용이다. 실제 운영에서는 TLS, 인증 정보와 비공개 DB를 별도로 설정해야 한다. 두 프로필은 kind에서 검증하며 실제 AWS 계정, 사내망의 정책 집행이나 Render 운영 서버를 변경하지 않는다.

공개 보드 목록과 해시는 data/board-suite.json에 있다. scripts.board_suite와 scripts.board_challenges는 KiCad 9 CLI와 원본 파일이 필요하다. CI의 team.evaluate는 저장된 47개 보드 결과와 58개 통제 사례를 재집계하고 GateMate 시나리오를 계산한다. 원본 재검증은 별도로 진행한다.

```sh
python -m scripts.board_suite --fetch --cache raw/boards --out raw/review.json --native-python /usr/bin/python3
python -m scripts.board_challenges --cache raw/boards --out raw/trials.json
python -m team.evaluate raw/review.json raw/trials.json raw/results.html
```

마지막 명령은 오프라인 HTML과 JSON을 작성한다. --native-python에는 pcbnew를 가져올 수 있는 Python을 지정한다. 공개 원본의 해시가 다르면 분석을 중단한다.

## 추가 검증

- 서비스는 검색된 값과 보관한 KiCad 판독 결과(evidence/board.json)의 부품 UUID, 패키지, 값, 핀, 신호, 원본 줄을 비교한다. 원본 PCB와 공지의 출처 및 해시, 검토한 데이터시트의 문서 정보와 규칙을 확인한다. 확인된 자료와 다른 값이 들어오면 답변을 보류한다.
- 개발 평가의 수치 검사는 숫자 및 신호 이름의 경계를 구별한다. 예를 들어 150 kΩ은 50 kΩ과 일치하지 않는다. 최초의 저장된 15개 자유 생성 답변을 다시 채점했을 때 집계는 같았다.
- Compose는 모델의 준비 상태를 확인한 뒤 앱을 시작한다. GitHub Actions에서는 전체 27문항을 실행 중인 API로 다시 보낸다. 매 실행마다 처음부터 생성한 서비스 답변과 보류 여부를 검사한다. 자유 생성 대조군은 별도 로컬 실험 기록이다.
- kind 검증의 추론 컨테이너는 Pod의 루프백에서만 수신한다. 추론 서버를 직접 외부에 노출하지 않는다.
