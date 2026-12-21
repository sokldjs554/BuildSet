"""BuildSet 검토 후보 · 원래의 pull_paths를 사용하는 AI 작성 어댑터.
실험용 입력에서 근거를 붙일 수 있는 부품번호만 반환한다.
검토 후 이 파일을 수정한다. 기존 BuildSet에는 반영되지 않는다.
"""
from paths import trace_path


def pull_paths(facts):
    """A direct signal path, supply branch and matching driver are all required."""
    s = facts["scope"]
    driver, connector = s["driver"], s["connector"]
    parts = facts["parts"]
    if not parts[driver]["board"]["value"].startswith(s["device"]):
        return {}
    pads = {
        key: parts[key]["board"]["pads"] for key in (driver, connector, *s["pulls"])
    }
    paths = {}
    for a in pads[driver]:
        for b in pads[connector]:
            if not a["net"] or a["net"] != b["net"] or a["net"] == s["rail"]:
                continue
            path = trace_path(
                dict(
                    pads=pads,
                    start=[driver, a["pin"]],
                    target=[connector, b["pin"]],
                    stop=[s["rail"]],
                )
            )
            for ref in path["branches"]:
                if ref in s["pulls"]:
                    paths.setdefault(ref, []).append(path["path"])
    return {ref: matches[0] for ref, matches in paths.items() if len(matches) == 1}


def eligible(facts, label):
    from copy import deepcopy

    snapshot = deepcopy(facts)
    device_ref = snapshot["scope"]["driver"]
    if not isinstance(label, str) or not label.strip():
        return []
    snapshot["parts"][device_ref]["board"]["value"] = label.strip()
    return sorted(pull_paths(snapshot))
