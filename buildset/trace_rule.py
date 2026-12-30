"""E-6. 맨 아래 trace_pull_constraint() 본문만 작성하세요."""
from dataclasses import dataclass
from typing import Literal

from buildset.constraint_rule import (
    PullConstraint, PullObservation, Result, evaluate_pull_constraint,
)

Reason = Literal[
    "device_mismatch", "pin_role_mismatch", "direction_mismatch",
    "device_missing", "pin_role_missing", "direction_missing", "bounds_missing",
    "range_mixed", "all_satisfy", "none_satisfy",
]


@dataclass(frozen=True, slots=True)
class PullTrace:
    verdict: Result
    reasons: tuple[Reason, ...]


def trace_pull_constraint(rule: PullConstraint, observation: PullObservation) -> PullTrace:
    """E-5의 판정 하나에 그 판정을 설명하는 사유를 빠짐없이 붙입니다.

    evaluate_pull_constraint(rule, observation)를 한 번 호출하고 결과를 유지하세요.
    판정 자체를 다시 계산하지 않습니다. 반환값은 PullTrace(verdict, reasons)입니다.

    - not_applicable → 확인된 불일치만 모두 기록합니다. None은 불일치가 아닙니다.
      device_mismatch, pin_role_mismatch, direction_mismatch 순서입니다.
    - unknown → 누락된 항목만 모두 기록합니다. device_missing, pin_role_missing,
      direction_missing, bounds_missing 순서입니다. bounds_missing은 bounds_ohms가
      None인 경우입니다. 누락이 전혀 없다면 range_mixed 한 개만 기록합니다.
    - pass → all_satisfy 한 개입니다.
    - fail → none_satisfy 한 개입니다.

    사유는 중복 없는 튜플입니다. 원문, 부품 번호, 계산값, 설명 문장은 넣지 않습니다.
    """
    verdict = evaluate_pull_constraint(rule, observation)
    reasons: list[Reason] = []

    if verdict == "not_applicable":
        # 확인된 불일치만 모은다. None은 아직 모르는 값이지 다른 값이 아니다.
        if observation.device is not None and observation.device != rule.device:
            reasons.append("device_mismatch")
        if observation.pin_role is not None and observation.pin_role != rule.pin_role:
            reasons.append("pin_role_mismatch")
        if observation.direction is not None and observation.direction != rule.direction:
            reasons.append("direction_mismatch")

    elif verdict == "unknown":
        if observation.device is None:
            reasons.append("device_missing")
        if observation.pin_role is None:
            reasons.append("pin_role_missing")
        if observation.direction is None:
            reasons.append("direction_missing")
        if observation.bounds_ohms is None:
            reasons.append("bounds_missing")
        # 빠진 정보가 없는데도 unknown이면 저항 범위가 기준에 걸쳐 있다.
        if not reasons:
            reasons.append("range_mixed")

    elif verdict == "pass":
        reasons.append("all_satisfy")

    elif verdict == "fail":
        reasons.append("none_satisfy")

    return PullTrace(verdict, tuple(reasons))
