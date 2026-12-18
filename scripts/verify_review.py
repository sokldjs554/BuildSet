"""Reproduce the scoped review twice from JSON without writing to design files."""

import json
from pathlib import Path

from fastapi import HTTPException

from buildset import api


def verify():
    case = json.loads(Path("lab/cases/11.json").read_text())
    request = api.ReviewRequest(
        **case,
        project=api.facts["project"],
        variant="Pilot-A",
        evidence="실습 11 · 이번 생산 사양에서 R26 미실장 가정",
    )
    original = request.model_dump_json()
    baseline = api.execute(api.Run(state=request.before))
    first = api.apply_assumption(request)
    saved = json.dumps(first["record"], ensure_ascii=False)
    counts = []
    for _ in range(2):
        replay = api.replay_assumption(
            api.Replay(variant=request.variant, record=json.loads(saved))
        )
        assert replay["record"] == first["record"]
        assert replay["result"]["results"] == first["result"]["results"]
        counts.append(len(replay["result"]["ran"]))
    assert request.model_dump_json() == original
    assert baseline == api.execute(api.Run(state=request.before))
    assert api.facts == json.loads(Path("web/facts.json").read_text())
    try:
        api.replay_assumption(api.Replay(variant="Pilot-B", record=json.loads(saved)))
    except HTTPException as exc:
        assert (exc.status_code, exc.detail) == (409, "variant_mismatch")
    else:
        raise AssertionError("cross-variant replay succeeded")
    return dict(
        fixture="lab/cases/11.json",
        project=request.project,
        variant=request.variant,
        before=baseline["conflicts"],
        after=first["record"]["conflicts"],
        selective=first["result"]["ran"],
        full_replay_check_counts=counts,
        matching_replays=len(counts),
        baseline_preserved=True,
        other_variant_rejected=True,
    )


if __name__ == "__main__":
    report = json.dumps(verify(), ensure_ascii=False, indent=2)
    Path("reports/review.json").write_text(report + "\n")
    print(report)
