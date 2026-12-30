# DC 진단과 재현

[Render 검토실](https://buildset-review-qerc.onrender.com)에 로그인하고 **DC 회로 진단 열기**를 선택합니다. 전원·출력·접지 측 ADC 관측값을 같은 순서로 6~300줄 입력하거나 **UNO 예시 입력**과 **진단 실행**을 차례로 누릅니다. 측정 기록은 프로젝트에 저장되지 않습니다. JSON은 브라우저에서 내려받습니다.

로컬에서는 Python 3.12 환경에서 다음 명령을 실행하고 http://127.0.0.1:7316/dc.html 을 엽니다. Workstation은 로컬 사용 전용입니다.

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q tests/test_dc*.py
docker compose up --build -d --wait
```

[UNO 예제](../examples/UnoProbe/UnoProbe.ino)의 분압기는 같은 USB 전원만 사용합니다. 배선 변경 전에 전원을 모두 분리하고, 5V와 GND를 직접 연결하지 않습니다. 5V 점퍼선과 10 kΩ 사이에 A1, 두 저항 사이에 A0, 1 kΩ과 GND 점퍼선 사이에 A2를 꽂습니다. 측정선은 점퍼선을 분리해도 저항 쪽에 둡니다.

- 낮은 A0만으로 전원 점퍼선과 위쪽 저항 단선을 구별할 수 없으면 A1을 추천합니다. 높은 A0에 대해서는 A2가 접지선과 아래 저항 경로를 구분합니다.
- [절점 해석](../buildset/dc.py)은 저항 공차 ±5%와 ADC 여유 4카운트를 적용합니다. 입력이 불안정하거나 회로 가정으로 설명되지 않으면 확정을 보류합니다. 측정선 이탈과 다른 단락 등이 같은 값을 만들 수 있습니다.
- [근거 조회](../buildset/dc_review.py)는 일치하는 결함 그래프에서 전원 경로와 예측값을 찾습니다. 별도 추론 서버가 없는 Render 무료 환경은 검증된 근거를 직접 표시합니다. CI의 Workstation은 Qwen을 연결해 생성문과 근거가 맞는지도 확인합니다.
- API는 GET /api/dc/circuits와 POST /api/dc/diagnose입니다. 팀 서버는 로그인과 요청 보호를 적용합니다. 예를 들어 아래 합성 입력은 R1 경로 단선 후보를 남깁니다.

```json
{"readings":{"A0":[0,0,0,0,0,0],"A1":[1023,1023,1023,1023,1023,1023],"A2":[0,0,0,0,0,0]}}
```

ngspice 또는 libngspice.so.0을 설치한 뒤 아래 명령으로 다시 계산합니다. [공칭 전압](../reports/dc-spice.json) 246개를 독립 계산기와 대조했습니다. [합성 평가](../reports/dc-synthetic.json)는 5개 회로 67개 상태, 상태별 20개 입력입니다. 같은 회로와 단일 결함 목록 안에서 정답만 남은 수는 A0 단독 504/1,340에서 모든 지점 사용 시 1,110/1,340으로 늘었습니다. 230건은 복수 후보가 남았습니다. 미지의 생산 기판에서의 정확도는 별도 검증이 필요합니다.

```sh
python -m scripts.dc_spice
python -m scripts.dc_benchmark
```
