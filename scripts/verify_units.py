"""One pinned TI clause. 'At least' is a synthetic boundary control."""

from pathlib import Path
import json

from buildset.resistors import assess
from buildset.documents import candidates, page_region
from scripts.prepare import raw, manifest


def measure():
    ref = json.loads(Path("web/facts.json").read_text())["scope"]["source"]
    page = page_region(raw(ref["doc"]), ref["page"], ref["rows"][0]["quote"])
    assert len(page["boxes"]) == 1
    rules = candidates(page["text"])
    assert rules == ref["rows"]
    rule = rules[0]
    control = "at least " + str(int(rule["limit"])) + " Ω"
    rows = []
    for name, quote in (("source", rule["quote"]), ("synthetic_inclusive", control)):
        for notation in ("49k999", "50 kΩ", "0.05 MΩ", "50k001", "2k2", "50 V"):
            result = assess(quote, notation)
            rows.append(
                dict(
                    case=name,
                    quote=quote,
                    notation=notation,
                    ohms=result["ohms"],
                    meets=result["meets"],
                )
            )
    assert [r["meets"] for r in rows] == [
        False,
        False,
        False,
        True,
        False,
        None,
        False,
        True,
        True,
        True,
        False,
        None,
    ]
    return dict(
        document=ref["doc"],
        sha256=manifest[ref["doc"]]["sha256"],
        page=ref["page"],
        box=page["boxes"][0],
        independent_clauses=1,
        trials=rows,
    )


if __name__ == "__main__":
    report = json.dumps(measure(), ensure_ascii=False, indent=2)
    Path("reports/units.json").write_text(report + "\n")
    print(report)
