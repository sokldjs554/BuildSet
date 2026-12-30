"""E-7 설계 변경 영향 분석. A, B, C의 본문만 작성하세요."""
from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass, fields
from fractions import Fraction

from buildset.constraint_rule import Direction, PinRole, PullConstraint
from buildset.trace_rule import PullTrace

Graph = Mapping[str, tuple[str, ...]]


@dataclass(frozen=True, slots=True)
class CheckInputs:
    """이 실습에서 비교할 입력. rule은 판본과 출처까지 포함한 하나의 필드입니다."""
    rule: PullConstraint
    device: str | None
    pin_role: PinRole | None
    direction: Direction | None
    nominal_ohms: Fraction | None
    bounds_ohms: tuple[Fraction, Fraction] | None


@dataclass(frozen=True, slots=True)
class CheckResult:
    check_id: str
    inputs: CheckInputs
    trace: PullTrace


@dataclass(frozen=True, slots=True)
class CheckDelta:
    changed_fields: tuple[str, ...]
    verdict_changed: bool
    reasons_changed: bool


def build_dependency_index(dependencies: Graph) -> dict[str, tuple[str, ...]]:
    """A. 항목 → 직접 의존하는 대상들을, 대상 → 직접 사용하는 항목들로 뒤집습니다.

    {"A": ("R", "R"), "B": ("R", "P")} → {"R": ("A", "B"), "P": ("B",)}
    값은 원래 항목이 등장한 순서의 튜플입니다. 같은 간선은 한 번만 남깁니다.
    사용하는 항목이 하나도 없는 키는 결과에서 뺍니다. 간접 의존은 B에서 찾습니다.
    입력은 변경하지 않습니다. 목표는 평균 O(V + E)입니다.
    """
    # 안쪽 사전은 순서를 지키는 집합으로 쓴다. 같은 간선이 다시 나와도 한 번만 남고
    # 처음 등장한 순서가 유지된다.
    users: dict[str, dict[str, None]] = {}

    for item, targets in dependencies.items():
        for target in targets:
            users.setdefault(target, {})[item] = None

    # 간선이 있을 때만 키를 만들었으므로, 사용하는 항목이 없는 키는 생기지 않는다.
    return {target: tuple(items) for target, items in users.items()}


def find_affected_checks(
    index: Graph, *, changed: frozenset[str], check_ids: frozenset[str],
) -> tuple[str, ...]:
    """B. 변경점들에서 index 방향으로 도달하는 검사 ID를 찾아 오름차순으로 반환합니다.

    변경점 자체가 검사라면 포함합니다. 검사에 도달한 뒤에도 다음 의존 항목을 탐색합니다.
    합류, 순환, 자기 참조가 있어도 각 항목을 최대 한 번 확장합니다. 재귀는 쓰지 않습니다.
    index에 키가 없으면 뒤로 이어지는 항목이 없습니다. 입력은 변경하지 않습니다.
    문자열의 접두사로 검사 여부를 추측하지 말고 check_ids로 판단합니다.
    """
    # 모든 변경점에서 동시에 출발한다. 경로는 필요 없으므로 부모 정보는 남기지 않는다.
    visited = set(changed)
    queue = deque(changed)

    while queue:
        # 검사에 도달해도 멈추지 않는다. 그 결과를 사용하는 항목이 더 있을 수 있다.
        for user in index.get(queue.popleft(), ()):
            # 큐에 넣을 때 표시해 합류, 순환, 자기 참조에서도 한 번만 확장한다.
            if user not in visited:
                visited.add(user)
                queue.append(user)

    # 변경점 자체도 visited에 있으므로 검사라면 함께 포함된다.
    return tuple(sorted(visited & check_ids))


def compare_verdicts(before: CheckResult, after: CheckResult) -> CheckDelta:
    """C. 같은 검사에 대한 입력, 판정, 사유의 변화를 각각 비교합니다.

    check_id가 다르면 ValueError입니다. 입력은 CheckInputs의 선언 순서대로 비교하고
    달라진 필드 이름만 튜플로 반환합니다. rule 내부의 변화는 "rule" 하나로 기록합니다.
    trace.verdict와 trace.reasons를 각각 비교합니다. 결과가 같아도 입력이 다를 수 있습니다.
    E-5와 E-6은 이미 실행됐으므로 재판정은 하지 않습니다. 입력은 변경하지 않습니다.
    """
    if before.check_id != after.check_id:
        raise ValueError("expected results of the same check")

    # 필드 이름을 직접 나열하지 않는다. CheckInputs에 필드가 추가되면 함께 비교된다.
    changed_fields = tuple(
        field.name
        for field in fields(CheckInputs)
        if getattr(before.inputs, field.name) != getattr(after.inputs, field.name)
    )

    return CheckDelta(
        changed_fields=changed_fields,
        verdict_changed=before.trace.verdict != after.trace.verdict,
        reasons_changed=before.trace.reasons != after.trace.reasons,
    )
