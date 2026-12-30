"""같은 단자에 속한 패드들의 신호 연결 충돌을 분류한다."""
from typing import Literal

ConflictKind = Literal["multiple_nets", "partial_connection"]


def classify_signal_conflicts(
    net_ids: tuple[str | None, ...],
) -> tuple[ConflictKind, ...]:
    """이 함수 본문만 작성하세요.

    한 단자에 패드가 하나 이상 있다. 각 원소는 신호 ID 또는 미연결(None)이다.
    ID는 대소문자를 포함해 그대로 비교한다. 입력 순서와 같은 ID의 반복은 무관하다.

    - 서로 다른 실제 신호가 두 개 이상이면 "multiple_nets".
    - 실제 신호와 None이 함께 있으면 "partial_connection".
    - 둘 다 해당하면 위 순서대로 한 번씩 반환한다.
    - 해당하는 항목이 없으면 빈 튜플을 반환한다. 모두 None인 경우도 포함한다.

    예시
        ("SCL", "SCL")       -> ()
        ("SCL", "SDA")       -> ("multiple_nets",)
        ("SCL", None)        -> ("partial_connection",)
        (None, "SDA", "SCL") -> ("multiple_nets", "partial_connection")
    """
    # 1. 실제 신호의 종류
    #    is not None으로 거른다. 참·거짓으로 거르면 빈 문자열까지 미연결이 된다.
    signals = {net_id for net_id in net_ids if net_id is not None}

    # 2. 미연결 패드가 있는지 확인
    has_unconnected = None in net_ids

    conflicts: list[ConflictKind] = []

    # 3. 서로 다른 실제 신호가 둘 이상
    if len(signals) > 1:
        conflicts.append("multiple_nets")

    # 4. 연결된 패드와 미연결 패드가 혼재
    #    3과 독립된 조건이다. elif로 이으면 둘 다 해당할 때 이쪽을 놓친다.
    if signals and has_unconnected:
        conflicts.append("partial_connection")

    # 5. 발견한 종류를 정해진 순서대로 반환. 없으면 빈 튜플이다.
    return tuple(conflicts)
