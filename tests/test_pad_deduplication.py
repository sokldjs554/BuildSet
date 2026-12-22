"""PCB 중복 패드 및 논리적 단자 회귀 테스트."""

import json
from copy import deepcopy
from pathlib import Path

from buildset.fusion import pull_paths


def load_facts():
    return json.loads(
        Path("web/facts.json").read_text()
    )


def test_duplicate_connector_pad_preserves_paths():
    """동일한 커넥터 패드가 중복되어도 기존 경로가 유지되어야 한다."""

    facts = load_facts()

    # 1. 원본 경로 탐색 결과 저장
    original_paths = pull_paths(facts)

    # 2. 원본 데이터의 깊은 복사본 생성
    modified = deepcopy(facts)

    # 3. UEXT1 패드 목록 가져오기
    pads = modified["parts"]["UEXT1"]["board"]["pads"]

    # 4. 5번 핀을 찾아 동일한 패드 추가
    pad5 = next(pad for pad in pads if pad["pin"] == "5")
    pads.append(deepcopy(pad5))

    # 5. 변경된 데이터의 경로 탐색 결과 저장
    modified_paths = pull_paths(modified)

    # 6. 원본 결과에 R26과 R27이 존재하는지 검증
    assert "R26" in original_paths
    assert "R27" in original_paths

    # 원본 데이터 보존 확인
    assert facts == load_facts()

    # 7. 변경 전후 경로 동일성 확인
    assert modified_paths == original_paths
