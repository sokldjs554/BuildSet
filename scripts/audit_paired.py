"""Re-score an exported run offline. Emit aggregates only, never credentials or user data."""

import argparse
import json
from pathlib import Path
from statistics import median

from scripts.paired_vision import DIGEST, MODELS, PROMPTS, USD, crops, price


def audit(data):
    cases = crops(frozen=True)
    expected = {(p, c["png"]): c for p in MODELS for c in cases}
    if data["baseline"] != DIGEST or len(data["records"]) != len(expected):
        raise ValueError("baseline or count mismatch")
    matched = {}
    for r in data["records"]:
        p, image = r["provider"], r["png"]
        c = expected.pop((p, image), None)
        if (
            not c
            or r["model"] != MODELS[p][2]
            or any(r[k] != c[k] for k in ("doc", "page", "region"))
        ):
            raise ValueError("duplicate, unknown image or metadata mismatch")
        if any(
            type(r[k]) is not int or r[k] < 0
            for k in ("input_tokens", "output_tokens", "ms", "cost")
        ):
            raise ValueError("invalid counters")
        if type(r["complete"]) is not bool or (
            not r["complete"] and r["value"] is not None
        ):
            raise ValueError("invalid completion")
        if r["exact"] is not (r["value"] == c["gold"]):
            raise ValueError("incorrect score")
        if price(p, r["input_tokens"], r["output_tokens"]) != r["cost"]:
            raise ValueError("incorrect charge")
        matched[p, image] = r
    totals = {}
    summary = {}
    for p in [*MODELS, "ocr", "vlm"]:
        totals[p] = {}
        summary[p] = {}
        for region in [*PROMPTS, None]:
            subset = [c for c in cases if region is None or c["region"] == region]
            if p in MODELS:
                rows = [matched[p, c["png"]] for c in subset]
                hits = sum(r["exact"] for r in rows)
                summary[p][region or "all"] = dict(
                    n=len(rows),
                    correct=hits,
                    completed=sum(r["complete"] for r in rows),
                    input_tokens=sum(r["input_tokens"] for r in rows),
                    output_tokens=sum(r["output_tokens"] for r in rows),
                    usd=sum(r["cost"] for r in rows) / USD,
                    median_ms=median(r["ms"] for r in rows),
                    sum_ms=sum(r["ms"] for r in rows),
                )
            else:
                hits = sum(c["baseline"][p] for c in subset)
            if region:
                totals[p][region] = hits
    usd = sum(r["cost"] for r in matched.values()) / USD
    if data["estimated_usd"] != usd or data["exact_out_of_8"] != totals:
        raise ValueError("aggregate mismatch")
    return dict(
        baseline=DIGEST,
        exact_out_of_8=totals,
        estimated_usd=usd,
        anthropic_faster=sum(
            matched["anthropic", c["png"]]["ms"] < matched["openai", c["png"]]["ms"]
            for c in cases
        ),
        commercial={p: summary[p] for p in MODELS},
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    print(json.dumps(audit(json.loads(parser.parse_args().file.read_text())), indent=2))
