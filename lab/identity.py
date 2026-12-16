"""04 CAD 연결 · 잘못된 병합 방지 / KiCad 계층"""


def resolve_instance(case: dict) -> str | None:
    """현재 프로젝트와 루트 경로에 유일하게 대응하는 Reference를 반환한다."""
    project = case["project"]
    path = f"/{case['root']}"

    matches = [
        instance
        for instance in case["symbol"].get("instances", [])
        if instance.get("project") == project and instance.get("path") == path
    ]

    if len(matches) != 1:
        return None

    ref = matches[0].get("ref")
    return ref if isinstance(ref, str) and ref.strip() else None


def match_footprint(case: dict) -> str | None:
    """Reference와 심볼 참조 경로가 일치하는 유일한 PCB UUID를 반환한다."""
    ref = resolve_instance(case)
    if ref is None:
        return None

    symbol_uuid = case["symbol"].get("uuid")
    if not isinstance(symbol_uuid, str) or not symbol_uuid.strip():
        return None

    path = f"/{symbol_uuid}"
    matches = [
        candidate
        for candidate in case.get("candidates", [])
        if candidate.get("ref") == ref and candidate.get("path") == path
    ]

    if len(matches) != 1:
        return None

    uuid = matches[0].get("uuid")
    return uuid if isinstance(uuid, str) and uuid.strip() else None
