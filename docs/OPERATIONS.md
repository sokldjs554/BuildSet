# 사내망 설치 리허설

기본 Workstation은 단일 사용자용이다. 별도 프로세스인 `buildset.operations`는 고정된 GateMate 실장 가정의 등록, 계산, 검토 기록 승인에만 사용한다. 파일 업로드 API를 외부에 공개하지 않는다. 승인해도 원본과 생산 지시가 바뀌지 않는다.

## 설정

PostgreSQL 16의 전용 DB, Node 22, Python 3.12에서 저장소 루트로 이동한다. DSN은 로컬 소켓이나 사설망 DB를 사용한다. 발급한 토큰과 환경 파일을 저장소에 넣지 않는다.

```sh
python -m pip install -r requirements-ops.txt
export BUILDSET_DSN='dbname=buildset'
python -m buildset.operations init
```

다음 예시는 같은 셸에서 로컬 리허설용 계정 두 개를 만든다. 실제 운영자는 사용자별로 별도 발급하고 접근이 제한된 비밀 저장소에서 주입한다. 원본 토큰은 클라이언트에서만 사용한다.

```sh
export AUTHOR=$(python -c 'import secrets;print(secrets.token_urlsafe(32))')
export REVIEWER=$(python -c 'import secrets;print(secrets.token_urlsafe(32))')
export BUILDSET_USERS=$(python - <<'PY'
import os,hashlib,json
print(json.dumps({hashlib.sha256(os.environ[k].encode()).hexdigest():
 dict(tenant='pilot',actor=k,role=k.lower(),project='GateMateA1-EVB_Rev_A')
 for k in ('AUTHOR','REVIEWER')}))
PY
)
env -u AUTHOR -u REVIEWER -u BUILDSET_USERS python -m buildset.operations worker &
WORKER=$!
env -u AUTHOR -u REVIEWER python -m uvicorn buildset.operations:app --host 127.0.0.1 --port 7320 &
SERVICE=$!
```

`POST /jobs`의 key는 재시도 때 재사용한다. 같은 작성자가 같은 키로 입력을 바꾸면 409다. 작업자의 계산 중 종료되면 PostgreSQL 트랜잭션이 취소되고 다른 작업자가 접근할 수 있다. 일시 예외는 2초와 4초 후 재시도하고 세 번째 실패로 종료한다. 만료와 범위 오류는 바로 실패한다. 예외 원문은 기록하지 않는다.

```sh
python - <<'PY'
import json,os,uuid,time,urllib.request as req
def call(path,body=None,user='AUTHOR'):
    r=req.Request('http://127.0.0.1:7320'+path,
     data=json.dumps(body).encode() if body else None,
     headers={'Content-Type':'application/json','Authorization':'Bearer '+os.environ[user]})
    return json.load(req.urlopen(r,timeout=20))
r=dict(**json.load(open('lab/cases/11.json')),project='GateMateA1-EVB_Rev_A',
       variant='pilot',evidence='internal verification')
path='/jobs/'+call('/jobs',dict(key=str(uuid.uuid4()),review=r))['id']
for i in range(20):
    j=call(path)
    if j['state']!='queued':break
    time.sleep(1)
assert j['state']=='review',j['state']
print(j['record']['conflicts'],j['record']['checksum'])
print(call(path+'/decision',dict(action='reject',reason='verify physical population',
     checksum=j['record']['checksum']),user='REVIEWER'))
print(call('/metrics'))
PY
kill "$SERVICE" "$WORKER"
```

승인 요청에는 action을 approve로 지정한다. 검토자가 저장된 checksum을 제시한 뒤 서버에서 원본, 규칙, 판정과 만료일을 재검증한다. 본인 승인과 재승인은 차단한다. reader는 조회만 가능하다. `GET /metrics`는 같은 조직과 프로젝트의 상태별 건수, 재시도 수와 최종 시도의 실행시간 P95를 돌려준다. 운영자는 failed 증가와 queued 적체를 확인하고, 재등록 때 새 키와 재검토 사유를 남긴다.

## 회귀와 복구

- 빈 테스트 DB에서만 `BUILDSET_TEST_DB='dbname=buildset_test' python -m pytest -q tests/ops_pg.py`를 실행한다. 먼저 requirements-dev.txt도 설치한다.
- 로컬 PostgreSQL 16.2에서 작업 2개와 이벤트 6개를 `pg_dump -Fc`로 백업하고 빈 별도 DB에 `pg_restore --exit-on-error`로 복원했다. 두 테이블의 기본 키 순서 JSON을 합산한 SHA-256이 같았다. 복원 전에는 쓰기를 중지하고 백업 파일과 원본을 별도 암호화 저장소에 보관한다. 복구용 새 DB에서 건수와 내용, 계정 격리, 과거 판정 재생을 확인하고 연결 대상을 전환한다.
- 감사 이벤트의 수정과 삭제는 트리거로 막는다. DB 소유자는 통제할 수 있다. 실제 운영에는 DDL과 런타임 권한 분리, 별도 보관, RLS, 토큰 회전, TLS, 조직 인증과 요청량 제한이 더 필요하다. API 수준의 격리만 시험했다. 작업자 강제 종료 시 반복 장애의 횟수 제한과 원격 경보는 미검증이다.
- GitHub Actions의 review-service는 임시 PostgreSQL 서비스와 격리 검사를 사용한다. AWS/EKS, 고객망 실배포, 고객 데이터와 유료 서비스는 이 실습에서 사용하지 않는다.
