"""Compare an unscoped maximum with scoped evidence on one pinned datasheet."""

import hashlib
import json
import os
from pathlib import Path

from buildset.documents import page_region, candidates
from lab.limits import check_limits


def verify():
    source = json.loads(Path("web/facts.json").read_text())["voltage"]["source"]
    file = source["doc"]
    digest = json.loads(Path("data/sources.json").read_text())[file]["sha256"]
    content = (Path(os.getenv("RAW", "raw")) / file).read_bytes()
    if hashlib.sha256(content).hexdigest() != digest:
        raise ValueError("Unexpected source revision")
    page = page_region(content, source["page"], tables=True)
    result = page["vcc_table"]
    rows = [r for r in candidates(page["text"]) if r.get("signal") == "VCC"]
    target = next(r for r in source["rows"] if r["kind"] == "operating")
    assert result["operating_max_v"] == target["high"]
    assert [r["quote"] for r in result["rows"]] == [r["quote"] for r in source["rows"]]
    return dict(
        document=file,
        sha256=digest,
        pdf_page=page["page"],
        independent_pages=1,
        native_text_unscoped_max_v=max(r["high"] for r in rows),
        operating_max_v=result["operating_max_v"],
        guard=target["guard"],
        supply_v=2.2,
        tolerance=0,
        margins_v=check_limits(dict(volts=2.2, tolerance=0, ratings=result["rows"])),
        anchors=[
            {k: r[k] for k in ("header", "header_box", "quote", "box")}
            for r in result["rows"]
        ],
    )


if __name__ == "__main__":
    output = json.dumps(verify(), ensure_ascii=False, indent=2)
    Path("reports/table.json").write_text(output + "\n")
    print(output)
