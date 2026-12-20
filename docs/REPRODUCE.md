# 다른 환경에서 BuildSet 검증하기

기존 개발 폴더나 API 키가 필요하지 않다. 먼저 공개 보드 24쌍으로 시작한다. 추가 검사를 원하면 같은 폴더에서 전체 절차를 이어간다. 명령은 macOS와 Linux의 bash 또는 zsh 기준이다.

## 새 폴더에서 시작

Git과 Python 3.12를 준비한다. 배포판과 비교할 때는 [버전 파일](https://buildset-workstation.ykh13571.chatgpt.site/version.json)의 commit과 아래 SHA가 같은지 먼저 확인한다. 다르면 해당 SHA를 체크아웃한다.

```bash
git clone https://github.com/sokldjs554/BuildSet.git BuildSet-review
cd BuildSet-review
git rev-parse HEAD
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pip check
python -m scripts.reproduce --fetch
```

공개 EAGLE 입력 48개를 다운로드한다. 보드 24쌍에서 명명된 넷을 모두 다시 조회한다. 기기마다 달라지는 세 시간 지표만 비교에서 제외한다. 저장된 JSON의 합계와 개별 예측이 일치해야 PASS와 `raw/replay-boards.json`이 나온다. 최종용의 graph.exact는 177, fp는 0이다. 저장된 실험 집계만 다시 계산하려면 `python -m scripts.audit_final`을 사용한다. 이 명령만으로는 원천 자료를 재검증하지 않는다.

## 화면과 전체 회귀까지 확인

Node 22 이상과 Tesseract 영어 데이터를 설치한다. macOS는 Homebrew의 node와 tesseract를 사용할 수 있다. Ubuntu에서는 Node 버전을 확인하고 tesseract-ocr, tesseract-ocr-eng를 준비한다. Chromium 실행에 필요한 시스템 라이브러리가 없다면 Playwright의 설치 지침을 따른다.

```bash
node --version
tesseract --list-langs
python -m playwright install chromium
python -m scripts.reproduce --fetch --full
```

- 5개 목록의 138개 경로를 SHA-256으로 확인한다. 같은 설계의 파생본과 중복 파일이 포함된다. 다운로드본 약 434 MiB 외에 가상환경 및 브라우저 공간도 필요하다.
- Python 검사에서 건너뛴 항목이 하나라도 있으면 중단한다. Node 검사와 브라우저·서버 판정 대조 후 Chromium으로 두 화면을 실행한다. 실제 응답 데이터는 사용하지 않는다.
- PASS와 함께 생성된 `raw/replay-full.json`의 commit, tracked_changes, python_tests를 확인한다. 이전 파일이 남을 수 있으니 반드시 이번 실행의 성공 메시지와 종료 상태를 확인한다. 파일에는 OS·아키텍처와 도구 버전도 들어 있다.
- 재실행할 때는 --fetch를 생략할 수 있다. 누락된 파일은 해당 경로와 함께 알려 준다. 해시가 다르면 원본 변경 여부부터 확인한다. 입력 파일은 자동 덮어쓰지 않는다.
- 공식 모델 API 실험, 경쟁 도구 CLI 재실행, 시간 지표 일치, Kubernetes 운영은 이 명령의 범위에 포함하지 않는다. 별도 절차는 [기술 보고서](../reports/FINAL.md)를 참고한다.

## 화면만 실행할 때

```bash
python -m uvicorn buildset.api:app --host 127.0.0.1 --port 7316
```

[로컬 화면](http://127.0.0.1:7316)에서 [5분 시연](DEMO.md)을 따라간다. Compose 대안은 [README](../README.md#docker로-실행)에 있다. Docker가 no space left on device로 중단되면 디스크와 빌드 캐시 사용량을 확인한다. 기존 컨테이너나 사용자 자료를 지우지 말고 격리한 새 환경 또는 여유 공간이 있는 설치 경로를 사용한다.

## 독립 실행 결과 전달

실행자 본인이 동의한 경우 소스나 폴더 경로를 제외하고 아래 사항만 전달한다. 성공하면 replay-boards.json 또는 replay-full.json을 첨부한다. 외부에 자동 전송하지 않는다.

- 사용한 운영체제와 CPU, 실행한 명령과 SHA
- 도움 없이 성공했는지, 실패했다면 처음 막힌 단계와 비밀정보를 지운 오류 문구
- 177건의 연결 일치와 음성 오탐 0건을 확인했는지
- 개선이 필요한 설명 한 곳

개발자가 만든 새 환경에서의 자체 재현과 별도 실행자의 결과는 구분한다.

## 전달받은 JSON 대조

공개 데모와 같은 커밋의 저장소에서 다음을 실행한다. 파일명은 받은 파일에 맞춘다. 검증용 JSON은 저장소 밖에 보관한다.

```bash
python -m scripts.check_replay /path/to/replay-boards.json
```

커밋 불일치, 추적 파일 수정, 입력 수 차이, 저장된 실험 집계와 보드별 그룹 합계 오류를 구분한다. 전체 실행 파일은 도구와 Python 검사 요약도 확인한다. 실행시간은 비교하지 않는다. 이 검사는 보고된 수치와 형식의 일치만 확인한다. 파일만으로 실행자의 신원이나 독립 실행 여부를 증명할 수 없다.
