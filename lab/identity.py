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


def match_footprint(case: dict):
    raise NotImplementedError("04 · match_footprint")
