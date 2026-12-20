"""Read voluntary records locally. Do not grade free text or publish raw answers."""

import argparse
import json
import re
from pathlib import Path

TASKS = ["channel", "signal", "dc", "release"]


# Protocol checks only. Correct answers and supporting explanations require review.
TARGETS = {
    "channel": dict(index=5, enabled=True, mounted=False),
    "signal": dict(board="f11", signal="TXLED"),
    "dc": dict(index=0, volts=1.8, tolerance=0.05, io=1.81, io_tolerance=0),
    "release": dict(variant="full", bom_rev="7378ea3", pos_rev="95c6056"),
}


def target_matches(answer):
    task = answer["task"]
    q = answer.get("input")
    if not isinstance(q, dict) or q.get("kind") != task:
        return False
    return all(
        q.get(k) == v and isinstance(q.get(k), bool) == isinstance(v, bool)
        for k, v in TARGETS[task].items()
    )


def summarize(records):
    seen = set()
    summaries = {}
    if not records:
        raise ValueError("missing records")
    schema = records[0].get("schema")
    if schema not in ("buildset-final-v1", "buildset-final-v2"):
        raise ValueError("unknown protocol")
    current = schema.endswith("v2")
    commit = records[0].get("commit") if current else None
    if current and (
        not isinstance(commit, str) or not re.fullmatch("[a-f0-9]{40}", commit)
    ):
        raise ValueError("unverified build, exclude from release comparison")
    for record in records:
        pid = record["participant"]
        if (
            record.get("schema") != schema
            or (current and record.get("commit") != commit)
            or pid not in ("P01", "P02")
            or pid in seen
        ):
            raise ValueError("invalid record or duplicate participant")
        seen.add(pid)
        if record["experience"] not in ("yes", "no"):
            raise ValueError("invalid experience field")
        order = TASKS if pid == "P01" else TASKS[::-1]
        if [a["task"] for a in record["answers"]] != order:
            raise ValueError("partial or reordered record")
        for answer in record["answers"]:
            if (
                not isinstance(answer["answer"], str)
                or not answer["answer"].strip()
                or answer["answer"].strip() == "AUTOMATED TEST ONLY"
            ):
                raise ValueError("manual response required")
            if (
                any(
                    type(answer[k]) is not int or answer[k] < 0
                    for k in ("elapsed_ms", "clicks")
                )
                or answer["elapsed_ms"] == 0
            ):
                raise ValueError("invalid time or clicks")
            if answer["outcome"] not in ("done", "partial", "failed") or answer[
                "difficulty"
            ] not in list("12345"):
                raise ValueError("invalid rating")
            row = summaries.setdefault(
                answer["task"],
                dict(n=0, self_reported_done=0, total_ms=0, clicks=0, difficulty_sum=0),
            )
            if current:
                if answer.get("assisted") not in ("yes", "no"):
                    raise ValueError("missing assistance field")
                matched = target_matches(answer)
                row["matched_inputs"] = row.get("matched_inputs", 0) + int(matched)
                row["unassisted_done_on_target"] = row.get(
                    "unassisted_done_on_target", 0
                ) + int(
                    matched
                    and answer["outcome"] == "done"
                    and answer["assisted"] == "no"
                )
            row["n"] += 1
            row["self_reported_done"] += int(answer["outcome"] == "done")
            row["total_ms"] += answer["elapsed_ms"]
            row["clicks"] += answer["clicks"]
            row["difficulty_sum"] += int(answer["difficulty"])
    return dict(
        schema=schema,
        commit=commit,
        records=len(seen),
        awaiting=sorted({"P01", "P02"} - seen),
        needs_manual_scoring=True,
        tasks=summaries,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("records", nargs="+", type=Path)
    print(
        json.dumps(
            summarize(
                [
                    json.loads(f.read_text(encoding="utf-8-sig"))
                    for f in p.parse_args().records
                ]
            ),
            indent=2,
        )
    )
