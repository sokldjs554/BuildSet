"""E-3-5에서 직접 작성할 연결 결정 규칙. 입력은 한 부품의 같은 핀에 속한 패드들이다."""
from typing import Literal

Status = Literal["ok", "unconnected", "conflict"]
Edge = tuple[str, str, str]  # 출발 ID, 관계 이름, 도착 ID


def terminal_edges(
    terminal_id: str,
    pads: tuple[tuple[str, str | None], ...],
) -> tuple[Status, tuple[Edge, ...]]:
    """각 (pad_id, net_id 또는 None)을 보고 단자의 상태와 관계를 돌려준다.

    패드는 하나 이상이고 ID는 서로 다르다. 핀과 소유 부품은 이미 확인됐다.
    패드마다 (terminal_id, "realized_by", pad_id)를 입력 순서대로 만든다.
    모두 같은 신호로 연결됐을 때만 마지막에 connected_to 한 건을 더한다.
    모두 미연결이면 unconnected, 연결 정보가 서로 다르면 conflict다.
    """
    # 1. 패드마다 realized_by 생성
    #    물리적 관측이다. 판정 결과와 무관하게 입력 순서대로 모두 남긴다.
    realized_by = tuple(
        (terminal_id, "realized_by", pad_id) for pad_id, _ in pads
    )

    # 2. 패드들이 가리킨 신호의 종류
    #    None(미연결)도 하나의 관측 결과다. 빼고 세면 (SCL, 미연결)이 정상이 된다.
    signals = {net_id for _, net_id in pads}

    # 3. 관측이 하나로 모이지 않으면 충돌
    #    어느 쪽이 맞는지 고르지 않는다. 다수결도, 첫 패드 우선도 쓰지 않는다.
    if len(signals) != 1:
        return "conflict", realized_by

    (signal,) = signals

    # 4. 모두 미연결
    if signal is None:
        return "unconnected", realized_by

    # 5. 모두 같은 신호일 때만 논리적 연결을 확정
    return "ok", realized_by + ((terminal_id, "connected_to", signal),)
