"""08 변경 전파 · 누락 방지 / 증분 계산"""


def affected_checks(case: dict) -> list[str]:
    """변경된 최상위 필드를 읽는 검사 키를 오름차순으로 반환한다."""
    before = case["before"]
    after = case["after"]
    missing = object()

    changed = {
        field
        for field in before.keys() | after.keys()
        if before.get(field, missing) != after.get(field, missing)
    }

    return sorted(
        check
        for check, fields in case["reads"].items()
        if changed.intersection(fields)
    )
