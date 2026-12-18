"""Audit event splits before measuring detections and their affected locations."""

from collections import defaultdict
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from lab import eval as learner


Identifier = Annotated[
    str,
    StringConstraints(strict=True, strip_whitespace=True, min_length=1, max_length=200),
]
References = Annotated[list[Identifier], Field(max_length=500)]


class Group(BaseModel):
    """Canonical IDs come from the experiment manifest, not inferred ref names."""

    model_config = ConfigDict(extra="forbid")
    project: Identifier
    event: Identifier
    revision: Identifier | None = None


class Observation(Group):
    expected: References
    predicted: References


class Evaluation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    split_unit: Literal["project", "event"] = "project"
    train: list[Group] = Field(max_length=1000)
    test: list[Observation] = Field(max_length=1000)


def voltage_summary(facts, results):
    """One reviewed part substitution in the pinned change, with multiple sites."""
    v = facts["voltage"]
    event = "/".join(
        [facts["sources"]["z8"]["sha256"], v["previous"], v["mpn"], v["rail"]]
    )
    refs = sorted(v["pins"])
    statuses = {ref: results.get("supply/" + ref, {}).get("status") for ref in refs}
    conflicts = [ref for ref in refs if statuses[ref] == "conflict"]
    return dict(
        event=event,
        events=learner.score_bundle(dict(event=event, refs=conflicts)),
        conflicts=conflicts,
        sites=len(refs),
        unknown=[ref for ref in refs if statuses[ref] not in ("conflict", "nominal")],
    )


def metrics(tp, fp, fn):
    return dict(
        tp=tp,
        fp=fp,
        fn=fn,
        precision=tp / (tp + fp) if tp + fp else None,
        recall=tp / (tp + fn) if tp + fn else None,
        f1=2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
    )


def evaluate(batch: Evaluation):
    audit = {}
    for key in ("event", "project"):
        train = [getattr(r, key) for r in batch.train]
        test = [getattr(r, key) for r in batch.test]
        audit[key] = dict(
            disjoint_nonempty=learner.audit_split(dict(train=train, test=test)),
            overlap=sorted(set(train) & set(test)),
        )
    valid = (
        audit["event"]["disjoint_nonempty"]
        and audit[batch.split_unit]["disjoint_nonempty"]
    )
    result = dict(valid=valid, split_unit=batch.split_unit, audit=audit, metrics=None)
    if not valid:
        return result

    expected = defaultdict(set)
    predicted = defaultdict(set)
    for row in batch.test:
        for target, refs in [(expected, row.expected), (predicted, row.predicted)]:
            target[row.event].update((row.project, row.revision, ref) for ref in refs)

    # Match a positive event only if at least one reported location is correct.
    # Repeating rows, reference designators or revisions cannot inflate the count.
    event_tp = truth = reported = tp = fp = fn = complete = 0
    for event, gold in expected.items():
        found = predicted[event]
        common = gold & found

        def count(locations):
            return learner.score_bundle(
                dict(event=event, refs=[item[2] for item in locations])
            )

        truth += count(gold)
        reported += count(found)
        event_tp += count(common)
        complete += int(bool(gold) and gold == found)
        tp += len(common)
        fp += len(found - gold)
        fn += len(gold - found)

    result["metrics"] = dict(
        events=metrics(event_tp, reported - event_tp, truth - event_tp),
        locations=metrics(tp, fp, fn),
        positive_events=truth,
        exact_positive_events=complete,
    )
    return result
