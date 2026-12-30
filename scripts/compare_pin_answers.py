"""Post-hoc check on natural questions. Keep the raw run intact."""

import json
from collections import Counter
from pathlib import Path
from buildset.pin_answer import respond


def compare(rows):
    result = []
    for r in rows:
        q = r["case"]["q"]
        out = respond(q, r["context"], r["response"])
        gold = r["case"]
        expected = None if gold["want"] is None else f"{gold['want']} [{gold['cite']}]"
        result.append(
            dict(board=r["board"], question=q, **out, match=out["answer"] == expected)
        )
    return dict(
        items=result,
        modes=Counter(r["mode"] for r in result),
        matched=sum(r["match"] for r in result),
    )


if __name__ == "__main__":
    print(
        json.dumps(
            compare(json.loads(Path("reports/e19/questions.json").read_text())["rows"]),
            ensure_ascii=False,
            indent=2,
        )
    )
