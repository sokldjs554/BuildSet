"""Read voluntary records locally. Do not grade free text or publish raw answers."""

import argparse
import json
from pathlib import Path

TASKS = ["channel", "signal", "dc", "release"]


def summarize(records):
    seen = set()
    summaries = {}
    for record in records:
        pid = record["participant"]
        if (
            record.get("schema") != "buildset-final-v1"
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
                    type(answer[k]) != int or answer[k] < 0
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
            row["n"] += 1
            row["self_reported_done"] += int(answer["outcome"] == "done")
            row["total_ms"] += answer["elapsed_ms"]
            row["clicks"] += answer["clicks"]
            row["difficulty_sum"] += int(answer["difficulty"])
    return dict(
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
            summarize([json.loads(f.read_text()) for f in p.parse_args().records]),
            indent=2,
        )
    )
