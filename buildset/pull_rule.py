"""저항 하나를 거치는 직접 경로의 방향을 판정한다."""
from typing import Literal

PullKind = Literal["pull_up", "pull_down", "other", "unknown"]


def classify_pull_path(
    *,
    signal_id: str,
    ends: tuple[str | None, str | None],
    supply_ids: frozenset[str],
    ground_ids: frozenset[str],
) -> PullKind:
    """이 함수의 마지막 줄을 본문으로 교체하세요.

    ends는 저항 양쪽의 Net ID입니다. None은 연결을 확정할 수 없는 단자입니다.
    전원과 접지 집합은 서로 겹치지 않고, 대상 신호는 어느 집합에도 없습니다.
    미실장 표시와 0옴 링크는 호출 전에 따로 처리합니다.

    1. 양쪽 중 정확히 한쪽만 signal_id와 같아야 합니다. 그 외에는 "other".
    2. 반대쪽이 None이면 "unknown".
    3. 반대쪽이 supply_ids에 있으면 "pull_up", ground_ids에 있으면 "pull_down".
    4. 그 외에는 "other". 이름 모양으로 전원이나 접지를 추측하지 마세요.

    저항은 방향이 없으므로 ends의 순서를 바꿔도 결과가 같아야 합니다.
    """
    first, second = ends
    first_is_signal = first == signal_id
    second_is_signal = second == signal_id

    # 1. 정확히 한쪽만 대상 신호여야 한다.
    #    둘 다 아니면 이 신호의 저항이 아니고, 둘 다면 양쪽이 같은 신호다.
    if first_is_signal == second_is_signal:
        return "other"

    # 대상 신호의 반대쪽. 이후로는 어느 쪽이 먼저 왔는지 쓰지 않는다.
    opposite = second if first_is_signal else first

    # 2. 연결을 확정할 수 없는 단자
    if opposite is None:
        return "unknown"

    # 3. 전원과 접지는 전달받은 ID 집합으로만 판단
    if opposite in supply_ids:
        return "pull_up"
    if opposite in ground_ids:
        return "pull_down"

    # 4. 다른 신호로 이어지는 저항
    return "other"
