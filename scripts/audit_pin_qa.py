"""Re-score public E-19 transcripts without generating or downloading anything."""

import json, hashlib
from pathlib import Path
from collections import Counter
from scripts.new_board_qa import SYSTEM, grade
from scripts.compare_pin_answers import compare


def main():
    root = Path(__file__).resolve().parents[1]
    for key, part, checked in [
        ("new-boards", "questions", "checked"),
        ("holdout", "holdout", "holdout-checked"),
    ]:
        manifest = root / f"data/e19-{key}.json"
        log = json.loads((root / f"reports/e19/{part}.json").read_text())
        items = [
            (b, c)
            for b, d in json.loads(manifest.read_text()).items()
            for c in d["cases"]
        ]
        if (
            log["manifest_sha256"] != hashlib.sha256(manifest.read_bytes()).hexdigest()
            or log["prompt"] != SYSTEM
        ):
            raise ValueError("wrong inputs")
        acc = Counter()
        for r, (name, case) in zip(log["rows"], items, strict=True):
            decision = grade(case, r["context"], r["response"])
            if (name, case, decision) != (r["board"], r["case"], r["result"]):
                raise ValueError("replay mismatch")
            acc[decision] += 1
        results = compare(log["rows"])
        if dict(acc) != log["summary"] or results != json.loads(
            (root / f"reports/e19/{checked}.json").read_text()
        ):
            raise ValueError("score differs")
        print(key, dict(acc), dict(results["modes"]), results["matched"], len(items))


if __name__ == "__main__":
    main()
