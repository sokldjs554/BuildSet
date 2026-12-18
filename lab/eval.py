"""10 평가·오류 분석 · 공정한 비교 / 통계"""


class _Identifiers:
    @staticmethod
    def read(case: dict, key: str) -> set[str]:
        values = case.get(key)
        if not isinstance(values, (list, tuple)):
            raise ValueError(f"{key} must be a list or tuple of IDs")
        if any(not isinstance(value, str) or not value.strip() for value in values):
            raise ValueError(f"{key} IDs must be nonempty strings")
        return set(values)


def score_bundle(case: dict) -> int:
    """한 사건에 속한 영향 위치를 사건 ID로 묶어 센다. 빈 refs는 0건이다.

    현재 입력은 단일 event를 공유하는 refs 목록이며, 예측의 정답 여부나
    정밀도·재현율·F1을 계산할 자료는 포함하지 않는다.
    """
    event = case.get("event")
    if not isinstance(event, str) or not event.strip():
        raise ValueError("event must be a nonempty string")
    refs = _Identifiers.read(case, "refs")
    return len({event for _ in refs})


def audit_split(case: dict) -> bool:
    """양쪽 분할이 비어 있지 않고 사건 ID가 겹치지 않으면 True다.

    train/test의 값은 이미 공통 원인별로 묶인 사건 ID여야 한다.
    부품 위치나 서로 다른 ID에서 사건·프로젝트의 관계를 추론하지 않는다.
    """
    train = _Identifiers.read(case, "train")
    test = _Identifiers.read(case, "test")
    return bool(train and test) and train.isdisjoint(test)
