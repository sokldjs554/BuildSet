# BuildSet

**PCB 설계 변경이 어떤 신호와 생산 자료에 영향을 주는지 원문까지 추적하는 검토 도구**

## DC 진단과 새 기판 질의 결과

[검증한 코드 전체 · 6e1f0d8](https://github.com/sokldjs554/BuildSet/tree/6e1f0d89e92af81a13dc5bd03943b1d9150745e2) · [개발 브랜치](https://github.com/sokldjs554/BuildSet/tree/verify/e18-graphrag) · [GitHub Actions 5개 작업](https://github.com/sokldjs554/BuildSet/actions/runs/52807597698)

아래 예제는 `verify/e18-graphrag`의 검증 버전을 사용합니다. 로컬에서 재현할 때는 위 커밋의 코드를 내려받아 각 안내의 명령을 실행하세요.

| 확인할 질문 | 관찰 결과 | 실행 방법과 근거 |
| --- | --- | --- |
| 분압기 출력이 0이면 어느 경로가 끊겼을까? | A0만으로는 전원선과 위 저항 단선이 같은 값을 냅니다. A1을 추가로 읽으면 두 후보를 구분할 수 있습니다. | [UNO 배선과 진단 예제](https://github.com/sokldjs554/BuildSet/blob/6e1f0d89e92af81a13dc5bd03943b1d9150745e2/docs/DC.md) · [ngspice 대조](https://github.com/sokldjs554/BuildSet/blob/6e1f0d89e92af81a13dc5bd03943b1d9150745e2/reports/dc-spice.json) · [합성 시험](https://github.com/sokldjs554/BuildSet/blob/6e1f0d89e92af81a13dc5bd03943b1d9150745e2/reports/dc-synthetic.json) |
| 새 기판에서 핀의 신호를 제대로 찾을까? | E-19 별도 보드 5종의 질문 25개 중 모델 초안 2건, 원문 직접 추출 11건, 적절한 보류 10건이 기대와 일치했습니다. 답할 수 있었던 2건도 보류했습니다. | [평가 절차와 한계](https://github.com/sokldjs554/BuildSet/blob/6e1f0d89e92af81a13dc5bd03943b1d9150745e2/docs/E19.md) · [질문별 결과](https://github.com/sokldjs554/BuildSet/blob/6e1f0d89e92af81a13dc5bd03943b1d9150745e2/reports/e19/holdout-checked.json) |

[Render 검토실](https://buildset-review-qerc.onrender.com)에서 DC 진단을 실행하려면 로그인이 필요합니다. 검토실은 계산 근거를 직접 표시합니다. 새 기판 질의는 별도 CLI 실험이며 Docker와 Kubernetes 재시작 시험은 [실행 기록](https://github.com/sokldjs554/BuildSet/actions/runs/52807597698/job/163460817531)에서 확인할 수 있습니다.

## 공개 설계 검토 시연

[Workstation 열기](https://buildset-workstation.ykh13571.chatgpt.site) · [5분 시연](docs/DEMO.md) · [아키텍처](docs/ARCHITECTURE.md) · [기술 감사](reports/AUDIT.md) · [검증 재현](docs/REPRODUCE.md) · [CI](https://github.com/sokldjs554/BuildSet/actions/workflows/ci.yml)

[AI 코드 검토 사례 · 모델명 한 글자가 바꾼 규격 인용 결과](docs/DEVICE_REVIEW.md) · [모델명 직접 바꿔 보기](https://buildset-workstation.ykh13571.chatgpt.site/#model)

**R27을 이번 조립에서 빼면 출하할 수 있을까?** GateMate Rev A에서 R27을 미실장으로 가정하면 SDA의 해당 분기는 검사에서 제외됩니다. SCL의 R26은 그대로 남습니다. R26이 실장됐다면 2.2 kΩ은 데이터시트에서 가져온 50 kΩ 초과 조건을 충족하지 않습니다. 실제 실장 여부와 구동 방식은 별도로 확인해야 합니다.

[![BuildSet Workstation에서 회로도, PCB, 부품과 검증 결과를 함께 확인하는 화면](docs/workstation.png)](https://buildset-workstation.ykh13571.chatgpt.site)

## 먼저 확인할 세 가지

|직접 해 볼 작업|확인할 결과|근거|
|---|---|---|
|[R26과 R27 전환](https://buildset-workstation.ykh13571.chatgpt.site/#sch/R26.2/net) 후 R27만 미실장으로 가정|선택 핀과 신호가 바뀌며 R26 검토는 남음|[원본 파싱과 조작법](docs/WORKSTATION.md)|
|[Artix 전압](https://buildset-workstation.ykh13571.chatgpt.site/#change/power)을 2.2 V, 공차 0%로 설정|동작 상한 1.95 V 대비 −0.25 V. 변경 사건 한 건이 네 위치에 영향|[사건과 위치별 평가](reports/events.json)|
|[생산 대조](https://buildset-workstation.ykh13571.chatgpt.site/#change/production)에서 수량 불일치 예제 실행|이전 BOM·현재 PCB·배치의 R28을 찾아 누락 가설과 재검토 자료 구분|[합성 예제와 한계](reports/RESULTS.md#수량-불일치-추적)|

실제 제조사 문의도 추적했습니다. [Meower 견적 대조](reports/FIELD.md)에서는 제조사가 지적한 LED2의 너비가 0.6 mm와 1.1 mm로 달랐습니다. 패키지 도면을 확인하기 전까지 보류합니다. 세 질의는 한 발주 자료에서 나왔습니다.

## 어느 환경에서 무엇을 할 수 있나

|기능|공개 Workstation|로컬 서버|
|---|---|---|
|회로도·PCB·3D 검사, 실장 가정, 변경 전후 비교|동봉된 공개 설계|동일 화면과 API|
|새 자료 대조|BOM·배치 CSV, PCB 두 판본, PDF 지정 페이지를 브라우저에서 처리|파일을 로컬 API로 전송해 분석|
|설계 연결과 검색|선정 부품과 공개 사례, 전체 PCB 탐색|다중 시트 연결, 지정 분기 분석, BM25·SVD·순위 결합과 그래프 근거|
|검토와 원문 판독|세션 검토, 인계, 브라우저 OCR|가정 이력 재실행, 전원별 표 후보, 선택적 로컬 VLM, 제조사 회신 JSON API|

새 파일을 대조해도 기본 기판은 바뀌지 않습니다. 공개판은 사용자 파일을 서버로 보내지 않습니다. 기본 API는 로컬 단일 사용자용입니다. [PostgreSQL 검토 서비스](docs/OPERATIONS.md)는 별도 실습입니다. 실제 AWS EKS와 고객망 검증은 보류 중입니다.

## Docker로 실행

Git, Docker Compose v2와 Linux 컨테이너가 필요합니다. 최초 빌드에는 인터넷이 필요하며 모델 API 키는 사용하지 않습니다.

```bash
git clone https://github.com/sokldjs554/BuildSet.git
cd BuildSet
export BUILD_SHA=$(git rev-parse HEAD)
docker compose up --build -d --wait
curl -fsS http://127.0.0.1:7316/api/health
python3 -m scripts.field_check service --port 7316
```

[로컬 화면](http://127.0.0.1:7316) · [API 명세](http://127.0.0.1:7316/docs) · [사용법과 API 예제](docs/WORKSTATION.md)

마지막 검사는 호스트의 Python 3.10 이상에서 선택적으로 실행합니다. 버전, 전압 사건, 합성 PDF OCR, 실제 회신 발췌와 잘못된 발주 범위 거부를 확인합니다. 같은 폴더에서 `docker compose down`으로 종료합니다. Docker 없이 시작하려면 [Python 설치 절차](docs/REPRODUCE.md)를 따르세요.

## 성능을 해석하는 기준

|실험|관측|해석 범위|
|---|---|---|
|[신규 EAGLE 보드 13쌍](reports/FINAL.md)|양성 177/177 일치, 음성 689건 중 오탐 0건|전수 대조도 동일한 정확도. 명명된 넷의 저항 연결 집합을 채점|
|[KiCad 계층 연결](reports/V4.md)|499개 위치 중 344개 연결, 155개 보류|경로·인스턴스가 불명확한 위치를 강제로 연결하지 않음|
|[추가 TI 문서 6건](reports/FIELD.md)|첫 자동 추출 5/8행, 수정 후 같은 자료 8/8행|지정 페이지에서 두 경계값 검사. 첫 셀 판독 16/16과 구분|
|[브라우저 OCR](reports/FINAL.md)|17개 숫자 중 16개 일치|소수점 누락 사례 포함. 전원 범위 행 단위 평가와 분모가 다름|

## 더 살펴보기

- **설계와 구현**　[데이터 흐름과 제약](docs/ARCHITECTURE.md) · [직접 구현 과제 11개](docs/LABS.md) · [기술 포트폴리오](docs/PORTFOLIO.md) · [SECA 공고 대응](docs/SECA.md)
- **실험과 실패 사례**　[초기 실험 14종](reports/RESULTS.md) · [실규모 자료](reports/SCALE.md) · [심층 실험](reports/DEEP.md) · [핀 교환](reports/PIN_AUDIT.md) · [OCR·VLM 비교](reports/PAIRED.md) · [사용자 평가](docs/USER_STUDY.md)
- **재현과 배포**　[검증 순서](docs/REPRODUCE.md) · [기능 범위와 이전 기록](docs/STATUS.md) · [배포 SHA](https://buildset-workstation.ykh13571.chatgpt.site/version.json) · [원본과 라이선스 고지](web/NOTICE.txt)
