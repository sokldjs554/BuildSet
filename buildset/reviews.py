"""Portable records for local mount assumptions. Hashes check consistency, not authorship."""

import datetime
import hashlib
import json
from pathlib import Path
from typing import Annotated, Literal

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from lab import review


Label = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)
]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MountEvent(Strict):
    kind: Literal["assumption"]
    field: Literal["mount"]
    key: Label
    value: Literal["on", "off", "unknown"]


class Context(Strict):
    project: Label
    variant: Label
    evidence: str = Field(min_length=1, max_length=1000, pattern=r"\S")
    expires_on: datetime.date | None = None
    events: list[MountEvent] = Field(min_length=1, max_length=100)


class Basis(Strict):
    facts: Digest
    rules: Digest


def digest(data):
    encoded = json.dumps(
        data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
    return hashlib.sha256(encoded.encode()).hexdigest()


def basis(root: Path, facts):
    files = (
        "web/engine.mjs",
        "buildset/applicability.py",
        "scripts/solve.mjs",
        "buildset/api.py",
        "buildset/reviews.py",
        "buildset/evaluation.py",
        "buildset/revisions.py",
        "lab/graph.py",
        "buildset/production.py",
        "lab/units.py",
        "buildset/resistors.py",
        "lab/limits.py",
        "lab/eval.py",
        "lab/impact.py",
        "lab/review.py",
    )
    hashes = {
        key: hashlib.sha256((root / key).read_bytes()).hexdigest() for key in files
    }
    return Basis(facts=digest(facts), rules=digest(hashes))


def materialize(request, project, *, replaying):
    if request.project != project:
        raise HTTPException(409, "project_mismatch")
    today = datetime.datetime.now(datetime.timezone.utc).date()
    if request.expires_on and request.expires_on < today:
        raise HTTPException(409, "expired")
    case = dict(
        before=request.before.model_dump(mode="json"),
        events=[event.model_dump() for event in request.events],
    )
    try:
        fn = review.replay_snapshot if replaying else review.apply_review
        return fn(case)
    except ValueError as exc:
        raise HTTPException(422, "invalid_mount_assumption") from exc


def verdict(report):
    # Reuse vs fresh execution affects only the list of checks run.
    return digest({k: v for k, v in report.items() if k != "ran"})
