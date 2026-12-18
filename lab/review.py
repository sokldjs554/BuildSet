"""11 피드백 환류 · 범위 보존 / 이벤트 모델"""

from copy import deepcopy


class _Review:
    @staticmethod
    def apply_event(snapshot: dict, event: dict) -> None:
        fields = {"field", "key", "value", "kind"}
        if not isinstance(event, dict) or set(event) != fields:
            raise ValueError("event must contain only field, key, value and kind")
        if event["kind"] != "assumption":
            raise ValueError("only assumption events are supported")
        if event["field"] != "mount":
            raise ValueError("only mount assumptions are supported")

        mount = snapshot.get("mount")
        if not isinstance(mount, dict):
            raise ValueError("before.mount must be a mapping")
        key = event["key"]
        if not isinstance(key, str) or not key.strip() or key not in mount:
            raise ValueError("key must identify a component in before.mount")
        if event["value"] not in ("on", "off", "unknown"):
            raise ValueError("mount value must be on, off or unknown")
        mount[key] = event["value"]


def apply_review(case: dict) -> dict:
    """주어진 실장 가정 목록을 순서대로 한 번 적용한 새 스냅샷을 만든다.

    원본과 이력은 변경하지 않으며, 같은 부품의 나중 가정이 우선한다.
    현재 계약 밖의 사건 유형·필드·추가 메타데이터는 거부한다.
    """
    before = case.get("before")
    events = case.get("events")
    if not isinstance(before, dict):
        raise ValueError("before must be a mapping")
    if not isinstance(events, (list, tuple)):
        raise ValueError("events must be an ordered list or tuple")

    snapshot = deepcopy(before)
    for event in events:
        _Review.apply_event(snapshot, event)
    return snapshot


def replay_snapshot(case: dict) -> dict:
    """before에서 이력 전체를 재생한다. 시각·전역 상태·이전 호출에 의존하지 않는다.

    apply_review와 같은 적용 규칙을 사용해 재생 시 규칙이 달라지지 않게 한다.
    반환값은 가정을 적용한 상태이며 실제 CAD 변경이나 전기적 판정은 아니다.
    """
    return apply_review(case)
