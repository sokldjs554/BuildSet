"""E-5. 맨 아래 evaluate_pull_constraint() 한 함수만 작성하세요."""
from dataclasses import dataclass
from fractions import Fraction
from operator import ge, gt
from typing import Literal

Direction = Literal["pull_up", "pull_down"]
PinRole = Literal["data_io", "control", "power"]
Result = Literal["pass", "fail", "unknown", "not_applicable"]


@dataclass(frozen=True, slots=True, kw_only=True)
class PullConstraint:
    """한 문서의 한 규칙. 수치는 Ω 단위로 정규화되어 있습니다."""
    device: str                   # 제조사와 제품군을 함께 식별하는 키
    pin_role: PinRole
    direction: Direction
    op: Literal[">", ">="]
    limit_ohms: Fraction
    revision: str
    page: int
    quote: str


@dataclass(frozen=True, slots=True, kw_only=True)
class PullObservation:
    """한 핀에 연결된 외부 저항의 근거. None은 미확인입니다."""
    device: str | None
    pin_role: PinRole | None
    direction: Direction | None
    # 양 끝을 포함하는 가능한 저항 범위 [최솟값, 최댓값]. 공칭값만 있으면 None.
    bounds_ohms: tuple[Fraction, Fraction] | None

    def __post_init__(self):
        if self.bounds_ohms is not None:
            low, high = self.bounds_ohms
            if not 0 < low <= high:
                raise ValueError("expected a positive ordered resistance interval")


def evaluate_pull_constraint(
    rule: PullConstraint, observation: PullObservation,
) -> Result:
    """규칙 하나를 관측 하나에 적용합니다. 입력은 이미 정규화되어 있습니다.

    1. device, pin_role, direction 중 확인된 값이 규칙과 하나라도 다르면
       "not_applicable"입니다. 다른 항목이 미확인이어도 이 판단이 우선합니다.
    2. 명확한 불일치가 없고 적용 조건이나 저항 범위가 미확인이면 "unknown"입니다.
    3. 확인된 저항 범위의 모든 값이 규칙을 만족하면 "pass",
       어떤 값도 만족하지 않으면 "fail", 두 경우가 섞이면 "unknown"입니다.
    4. >와 >=를 구분하세요. 비교 기준은 rule에서 읽고 Fraction을 유지하세요.

    문서의 인용문은 근거 표시용입니다. 문자열 분석, 파일 읽기, 그래프 탐색은 필요 없습니다.
    """
    conditions = (
        (rule.device, observation.device),
        (rule.pin_role, observation.pin_role),
        (rule.direction, observation.direction),
    )

    # 1. 확인된 값이 하나라도 다르면 적용 대상이 아니다.
    #    세 조건을 모두 본 뒤에 2로 간다. 앞 항목이 미확인이라고 먼저 끝내면
    #    뒤에 있는 명확한 불일치를 놓친다.
    if any(actual is not None and actual != expected for expected, actual in conditions):
        return "not_applicable"

    # 2. 불일치는 없지만 적용 조건이나 저항 범위가 미확인이다.
    if observation.bounds_ohms is None or any(actual is None for _, actual in conditions):
        return "unknown"

    # 3. 하한 조건이므로 저항이 클수록 만족하기 쉽다. 양 끝만 보면 범위 전체를 안다.
    satisfies = {">": gt, ">=": ge}[rule.op]
    low, high = observation.bounds_ohms

    if satisfies(low, rule.limit_ohms):  # 가장 작은 값도 만족한다.
        return "pass"
    if not satisfies(high, rule.limit_ohms):  # 가장 큰 값도 만족하지 못한다.
        return "fail"

    # 4. 만족하는 값과 만족하지 못하는 값이 섞여 있다.
    return "unknown"
